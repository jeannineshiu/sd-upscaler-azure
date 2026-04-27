# Architecture

## System Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                          Client                                 │
│              (curl / Python / any HTTP client)                  │
└──────────────────────────┬──────────────────────────────────────┘
                           │  HTTP  POST /upscale
                           │  (multipart: image file + prompt)
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│              Azure Container Instances (ACI)                    │
│                  4 vCPU · 16 GB RAM · Public IP                 │
│                                                                 │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │                  Docker Container                        │   │
│  │                                                          │   │
│  │   FastAPI + Uvicorn (:8000)                             │   │
│  │      │                                                   │   │
│  │      ├── GET  /health  ──► {"status": "ok"}             │   │
│  │      │                                                   │   │
│  │      └── POST /upscale                                   │   │
│  │              │                                           │   │
│  │              ├── Validate MIME type + file size          │   │
│  │              ├── Resize input → 128×128                  │   │
│  │              ├── Acquire asyncio.Semaphore(1)            │   │
│  │              └── Run inference in thread pool            │   │
│  │                      │                                   │   │
│  │   StableDiffusionUpscalePipeline (diffusers)            │   │
│  │   stabilityai/stable-diffusion-x4-upscaler              │   │
│  │   torch.float32 · CPU                                    │   │
│  │                      │                                   │   │
│  │              ◄── 512×512 PNG image                       │   │
│  └──────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
                           │
                (model weights fetched once on cold start)
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│                    Hugging Face Hub                             │
│      stabilityai/stable-diffusion-x4-upscaler (~5 GB)          │
└─────────────────────────────────────────────────────────────────┘
```

## Component Breakdown

### FastAPI Application (`app.py`)

| Component | Purpose |
|-----------|---------|
| `lifespan` context | Creates `asyncio.Semaphore(1)` on startup — limits to one concurrent inference |
| `GET /health` | Liveness probe for load balancers and ACI restart policies |
| `POST /upscale` | Validates input, resizes to 128×128, runs pipeline, returns 512×512 PNG |
| `run_in_executor` | Runs blocking PyTorch inference in a thread pool without blocking the event loop |

### Why Semaphore(1)?

The SD X4 Upscaler model requires ~12–14 GB of RAM on CPU. Without the semaphore, two concurrent requests would exceed the 16 GB ACI limit and cause OOM errors. The semaphore serializes inference while still allowing the event loop to handle other requests (e.g., `/health`).

### Input/Output Contract

| | Detail |
|---|---|
| Input size | Resized to exactly 128×128 (LANCZOS) |
| Output size | 512×512 (4× upscale) |
| Input formats | JPEG, PNG, WebP |
| Output format | PNG |
| Max input file size | 10 MB |
| Text prompt | Optional; guides upscaling style |

## Azure Infrastructure

```
Azure Resource Group: sd-upscaler-rg
├── Azure Container Registry (ACR)  — stores Docker images
│     sdupscalerregistry.azurecr.io/sd-upscaler:v1
└── Azure Container Instances (ACI)
      sd-upscaler-instance
      · 4 vCPU, 16 GB RAM
      · Public IP, port 8000
      · Env: HF_TOKEN
```

## GPU Upgrade Path

To reduce inference time from ~5 minutes (CPU) to ~10 seconds (GPU):

1. Switch the Dockerfile base image to `pytorch/pytorch:2.1.0-cuda11.8-cudnn8-runtime`
2. Change `torch_dtype=torch.float32` → `torch.float16`
3. Change `pipeline.to("cpu")` → `pipeline.to("cuda")`
4. Deploy on an Azure NC-series VM (`Standard_NC6`) instead of ACI
