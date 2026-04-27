# Stable Diffusion X4 Upscaler — Azure Deployment

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![CI](https://github.com/jeannineshiu/sd-upscaler-azure/actions/workflows/ci.yml/badge.svg)](https://github.com/jeannineshiu/sd-upscaler-azure/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Docker](https://img.shields.io/badge/docker-ready-2496ED?logo=docker&logoColor=white)](https://hub.docker.com/)
[![Azure](https://img.shields.io/badge/Azure-Container%20Instances-0078D4?logo=microsoftazure&logoColor=white)](https://azure.microsoft.com/en-us/products/container-instances)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

A production-ready REST API that upscales low-resolution images **4×** using the [Stable Diffusion X4 Upscaler](https://huggingface.co/stabilityai/stable-diffusion-x4-upscaler) model, deployed on Azure Container Instances.

**Input:** 128×128 image + optional text prompt → **Output:** 512×512 PNG

---

## Quickstart

```bash
git clone https://github.com/jeannineshiu/sd-upscaler-azure && cd sd-upscaler-azure
docker build -t sd-upscaler .
docker run -p 8000:8000 -e HF_TOKEN=<your_token> -v ~/.cache/huggingface:/root/.cache/huggingface sd-upscaler
curl http://localhost:8000/health                                       # → {"status":"ok"}
curl -X POST http://localhost:8000/upscale -F "file=@photo.jpg" --output result.png
```

> Get your Hugging Face token at <https://huggingface.co/settings/tokens>.
> First run downloads ~5 GB of model weights; subsequent runs use the mounted cache.

---

## Architecture

```
┌──────────────────────┐
│   Client             │  curl / Python / any HTTP client
│   POST /upscale      │
└──────────┬───────────┘
           │ multipart: image + prompt
           ▼
┌──────────────────────────────────────────────────────┐
│  Azure Container Instances (ACI)                     │
│  4 vCPU · 16 GB RAM · Public IP :8000               │
│                                                      │
│  ┌────────────────────────────────────────────────┐  │
│  │  Docker Container  (python:3.10-slim)          │  │
│  │                                                │  │
│  │  FastAPI + Uvicorn                             │  │
│  │    ├── GET  /health  ──► {"status":"ok"}       │  │
│  │    └── POST /upscale                           │  │
│  │            ├── validate MIME + size (≤10 MB)   │  │
│  │            ├── resize → 128×128                │  │
│  │            ├── asyncio.Semaphore(1)             │  │
│  │            └── run_in_executor (non-blocking)  │  │
│  │                    │                           │  │
│  │  StableDiffusionUpscalePipeline                │  │
│  │  (diffusers · torch.float32 · CPU)             │  │
│  │                    │                           │  │
│  │            ◄── 512×512 PNG                     │  │
│  └────────────────────────────────────────────────┘  │
└──────────────────────┬───────────────────────────────┘
                       │ weights fetched on cold start (~5 GB)
                       ▼
           ┌───────────────────────┐
           │   Hugging Face Hub    │
           │   sd-x4-upscaler      │
           └───────────────────────┘
```

**Stack**

| Layer | Technology |
|-------|-----------|
| Model | `stabilityai/stable-diffusion-x4-upscaler` (Hugging Face `diffusers`) |
| API | FastAPI + Uvicorn |
| Container | Docker (`python:3.10-slim`) |
| Registry | Azure Container Registry (ACR) |
| Hosting | Azure Container Instances (ACI) |

> See [docs/architecture.md](docs/architecture.md) for a deeper component breakdown and the GPU upgrade path.

---

## API Reference

Interactive docs are available at **`http://<your-ip>:8000/docs`** (Swagger UI) once the server is running.

### Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Liveness check — returns `{"status":"ok"}` |
| `POST` | `/upscale` | Upscale an image 4× |

### `POST /upscale`

**Request** — `multipart/form-data`

| Field | Type | Required | Constraints | Default |
|-------|------|----------|-------------|---------|
| `file` | image file | Yes | JPEG / PNG / WebP, ≤ 10 MB | — |
| `prompt` | string | No | Text guidance for upscaling style | `"high quality, detailed"` |

**Response** — `image/png` (512×512)

**Error codes**

All errors return JSON: `{"detail": "<message>"}`

| Code | Meaning | Example detail |
|------|---------|----------------|
| `400` | Invalid or corrupt image, or prompt too long | `"Invalid image file"` / `"Prompt too long (max 500 chars)"` |
| `413` | File exceeds 10 MB | `"File too large (max 10MB)"` |
| `415` | Unsupported MIME type | `"Unsupported media type"` |

### curl

```bash
curl -X POST http://<your-ip>:8000/upscale \
  -F "file=@input.jpg" \
  -F "prompt=high quality, sharp, detailed" \
  --output upscaled.png
```

### Python

```python
import requests

def upscale(image_path: str, prompt: str = "high quality, detailed") -> bytes:
    with open(image_path, "rb") as f:
        r = requests.post(
            "http://<your-ip>:8000/upscale",
            files={"file": f},
            data={"prompt": prompt},
        )
    r.raise_for_status()
    return r.content

with open("upscaled.png", "wb") as f:
    f.write(upscale("input.jpg"))
```

---

## Azure Deployment

### Prerequisites

- [Azure CLI](https://learn.microsoft.com/en-us/cli/azure/install-azure-cli)
- Active Azure subscription

```bash
az login
az group create --name sd-upscaler-rg --location westeurope

# Create registry
az acr create --resource-group sd-upscaler-rg --name sdupscalerregistry --sku Basic --admin-enabled true

# Build & push (linux/amd64 required for ACI)
docker buildx build --platform linux/amd64 -t sd-upscaler .
docker tag sd-upscaler sdupscalerregistry.azurecr.io/sd-upscaler:v1
az acr login --name sdupscalerregistry
docker push sdupscalerregistry.azurecr.io/sd-upscaler:v1

# Deploy
az provider register --namespace Microsoft.ContainerInstance
az container create \
  --resource-group sd-upscaler-rg \
  --name sd-upscaler-instance \
  --image sdupscalerregistry.azurecr.io/sd-upscaler:v1 \
  --os-type Linux --cpu 4 --memory 16 \
  --registry-login-server sdupscalerregistry.azurecr.io \
  --registry-username <acr-username> \
  --registry-password <acr-password> \
  --secure-environment-variables HF_TOKEN=<your-hf-token> \
  --ports 8000 --ip-address Public

# Get public IP
az container show --resource-group sd-upscaler-rg --name sd-upscaler-instance \
  --query ipAddress.ip --output tsv
```

### Clean Up

```bash
az container delete --resource-group sd-upscaler-rg --name sd-upscaler-instance --yes
az group delete --name sd-upscaler-rg --yes   # removes ACR too
```

---

## Cost Estimate

| Resource | SKU | Rate | 1-hour test |
|----------|-----|------|-------------|
| Azure Container Registry | Basic | ~$0.17 / day | ~$0.01 |
| Azure Container Instances | 4 vCPU · 16 GB RAM | ~$0.18 / hour | ~$0.18 |
| **Total** | | | **~$0.19** |

> Prices are approximate (West Europe, 2024) and vary by region. Always delete resources when done.

**GPU upgrade economics** — switching to `Standard_NC6` (1× T4 GPU):

| | CPU (ACI) | GPU (NC6 VM) |
|-|-----------|--------------|
| Inference time | ~5 min / image | ~10 sec / image |
| Hourly cost | ~$0.18 | ~$0.90 |
| Cost per image | ~$0.015 | ~$0.0025 |

GPU pays off at roughly 4+ images per hour. See [docs/architecture.md](docs/architecture.md) for migration steps.

---

## Project Structure

```
sd-upscaler-azure/
├── app.py                       # FastAPI application (62 lines)
├── requirements.txt             # Python dependencies
├── Dockerfile                   # Container definition
├── .env.example                 # Environment variable template
├── LICENSE                      # MIT License
├── CONTRIBUTING.md              # Contribution guide
├── .pre-commit-config.yaml      # ruff lint/format on commit
├── .github/
│   ├── ISSUE_TEMPLATE/
│   │   ├── bug_report.md
│   │   └── feature_request.md
│   └── workflows/
│       ├── ci.yml               # Lint + Docker build + smoke test
│       └── docker-publish.yml   # Publish image on version tags
└── docs/
    └── architecture.md          # Detailed component breakdown
```

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---------|-------------|-----|
| Container exits on startup | Invalid or missing `HF_TOKEN` | Check token at <https://huggingface.co/settings/tokens> |
| `/health` returns 200 but `/upscale` hangs | Previous request still running (semaphore held) | Wait for the in-progress request to finish; on CPU this takes ~5 min |
| `413 Request Entity Too Large` | Image > 10 MB | Resize or compress before uploading |
| `415 Unsupported Media Type` | Wrong file format | Use JPEG, PNG, or WebP |
| `OOMKilled` / container crashes mid-inference | Insufficient memory | Ensure ACI has ≥ 16 GB RAM; only one request runs at a time |
| Slow first startup (~10 min) | Model weights (~5 GB) downloading | Mount local HF cache with `-v ~/.cache/huggingface:/root/.cache/huggingface` |

## Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) for the local setup, commit style, and PR workflow.

- Bug? → [open a bug report](.github/ISSUE_TEMPLATE/bug_report.md)
- Idea? → [open a feature request](.github/ISSUE_TEMPLATE/feature_request.md)

## License

[MIT](LICENSE) © jeannineshiu

## Related

- [docs/architecture.md](docs/architecture.md) — detailed architecture + GPU upgrade path
- [stabilityai/stable-diffusion-x4-upscaler](https://huggingface.co/stabilityai/stable-diffusion-x4-upscaler) — model card
- [Hugging Face diffusers](https://github.com/huggingface/diffusers) — inference library
- [Original Hugging Face notebook](https://github.com/huggingface/notebooks/pull/622) — inspiration for this project
