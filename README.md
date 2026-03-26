# Stable Diffusion X4 Upscaler — Azure Deployment

A production-ready REST API that upscales low-resolution images using the [Stable Diffusion X4 Upscaler](https://huggingface.co/stabilityai/stable-diffusion-x4-upscaler) model from Hugging Face, deployed on Azure Container Instances.

This project demonstrates end-to-end integration of Hugging Face's `diffusers` library with Azure cloud infrastructure, containerized with Docker and served via FastAPI.

---

## Architecture

```
Client (curl / Python)
        │
        │ HTTP POST /upscale
        ▼
Azure Container Instances (ACI)
        │
        │ FastAPI + Uvicorn
        ▼
StableDiffusionUpscalePipeline (diffusers)
        │
        │ model weights fetched from
        ▼
Hugging Face Hub
(stabilityai/stable-diffusion-x4-upscaler)
```

**Stack:**
- **Model:** `stabilityai/stable-diffusion-x4-upscaler` via Hugging Face `diffusers`
- **API framework:** FastAPI + Uvicorn
- **Containerization:** Docker
- **Registry:** Azure Container Registry (ACR)
- **Deployment:** Azure Container Instances (ACI)

---

## Project Structure

```
sd-upscaler-azure/
├── app.py              # FastAPI application
├── requirements.txt    # Python dependencies
├── Dockerfile          # Container definition
└── README.md
```

---

## Local Development

### Prerequisites

- Docker Desktop
- Python 3.10+
- A Hugging Face account and access token ([get one here](https://huggingface.co/settings/tokens))

### 1. Clone the repository

```bash
git clone https://github.com/jeannineshiu/sd-upscaler-azure
cd sd-upscaler-azure
```

### 2. Build the Docker image

```bash
docker build -t sd-upscaler .
```

### 3. Run locally

```bash
docker run -p 8000:8000 \
  -e HF_TOKEN=your_hf_token_here \
  -v ~/.cache/huggingface:/root/.cache/huggingface \
  sd-upscaler
```

The `-v` flag mounts your local Hugging Face cache into the container, so the model is only downloaded once.

### 4. Verify the server is running

```bash
curl http://localhost:8000/health
# Expected: {"status": "ok"}
```

### 5. Test the upscale endpoint

```bash
curl -X POST http://localhost:8000/upscale \
  -F "file=@your_image.jpg" \
  -F "prompt=high quality, detailed" \
  --output result.png
```

> **Note:** On CPU, inference takes several minutes per image. This is expected behavior — see the Deployment Notes section for GPU recommendations.

---

## Azure Deployment

### Prerequisites

- [Azure CLI](https://learn.microsoft.com/en-us/cli/azure/install-azure-cli) installed
- An active Azure subscription

### 1. Log in to Azure

```bash
az login
```

### 2. Create a resource group

```bash
az group create --name sd-upscaler-rg --location westeurope
```

### 3. Create Azure Container Registry

```bash
az acr create \
  --resource-group sd-upscaler-rg \
  --name sdupscalerregistry \
  --sku Basic \
  --admin-enabled true
```

### 4. Build and push the image

Build for Linux AMD64 (required for ACI):

```bash
docker buildx build --platform linux/amd64 -t sd-upscaler .
docker tag sd-upscaler sdupscalerregistry.azurecr.io/sd-upscaler:v1
```

Push to ACR:

```bash
az acr login --name sdupscalerregistry
docker push sdupscalerregistry.azurecr.io/sd-upscaler:v1
```

### 5. Retrieve registry credentials

```bash
az acr credential show --name sdupscalerregistry
```

Note the `username` and `passwords[0].value` from the output.

### 6. Register the ContainerInstance provider (first time only)

```bash
az provider register --namespace Microsoft.ContainerInstance

# Wait until this returns "Registered"
az provider show --namespace Microsoft.ContainerInstance --query registrationState
```

### 7. Deploy to Azure Container Instances

```bash
az container create \
  --resource-group sd-upscaler-rg \
  --name sd-upscaler-instance \
  --image sdupscalerregistry.azurecr.io/sd-upscaler:v1 \
  --os-type Linux \
  --cpu 4 --memory 16 \
  --registry-login-server sdupscalerregistry.azurecr.io \
  --registry-username <your-acr-username> \
  --registry-password <your-acr-password> \
  --environment-variables HF_TOKEN=<your-hf-token> \
  --ports 8000 \
  --protocol TCP \
  --ip-address Public
```

### 8. Get the public IP

```bash
az container show \
  --resource-group sd-upscaler-rg \
  --name sd-upscaler-instance \
  --query ipAddress.ip \
  --output tsv
```

### 9. Verify deployment

```bash
curl http://20.67.2.144:8000/health
# Expected: {"status": "ok"}
```

---

## API Usage

### Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |
| POST | `/upscale` | Upscale an image 4x |

### POST `/upscale`

**Parameters:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `file` | image file | Yes | Input image (JPG or PNG) |
| `prompt` | string | No | Text prompt to guide upscaling (default: `"high quality, detailed"`) |

**Returns:** PNG image (4x upscaled)

---

### curl example

```bash
curl -X POST http://<your-public-ip>:8000/upscale \
  -F "file=@input.jpg" \
  -F "prompt=high quality, detailed, sharp" \
  --output upscaled.png
```

### Python client example

```python
import requests

API_URL = "http://<your-public-ip>:8000"

def upscale_image(image_path: str, prompt: str = "high quality, detailed") -> bytes:
    with open(image_path, "rb") as f:
        response = requests.post(
            f"{API_URL}/upscale",
            files={"file": f},
            data={"prompt": prompt}
        )
    response.raise_for_status()
    return response.content

# Save the result
result = upscale_image("input.jpg", prompt="high quality, sharp, detailed")
with open("upscaled.png", "wb") as f:
    f.write(result)

print("Saved to upscaled.png")
```

---

## Cost Estimate

| Resource | SKU | Estimated cost |
|----------|-----|----------------|
| Azure Container Registry | Basic | ~$0.17/day |
| Azure Container Instances | 4 vCPU, 16GB RAM | ~$0.18/hour |
| **Total (1 hour test)** | | **~$0.35** |

Costs are approximate and vary by region. Always clean up resources after testing.

---

## Clean Up

Delete the container instance when done to stop billing:

```bash
# Delete the container instance
az container delete \
  --resource-group sd-upscaler-rg \
  --name sd-upscaler-instance \
  --yes

# Optionally delete the entire resource group (removes ACR as well)
az group delete --name sd-upscaler-rg --yes
```

---

## Deployment Notes

This demo runs on CPU for accessibility and cost efficiency. For production use:

- Replace the ACI CPU instance with a GPU-enabled Azure VM (NC-series, e.g. `Standard_NC6`)
- Switch `torch_dtype` to `torch.float16` and move the pipeline to `"cuda"`
- Expected inference time improvement: from ~5 minutes (CPU) to ~10 seconds (GPU)

---

## Related

- [Hugging Face Notebook: Super Resolution with Stable Diffusion X4 Upscaler](https://github.com/huggingface/notebooks/pull/622) — the original notebook this project is based on
- [stabilityai/stable-diffusion-x4-upscaler](https://huggingface.co/stabilityai/stable-diffusion-x4-upscaler) — model card
- [Hugging Face diffusers](https://github.com/huggingface/diffusers) — library used for inference
