from contextlib import asynccontextmanager
from fastapi import FastAPI, File, UploadFile, HTTPException, Request
from fastapi.responses import Response
from diffusers import StableDiffusionUpscalePipeline
import torch
from PIL import Image
import io
import asyncio

model_id = "stabilityai/stable-diffusion-x4-upscaler"
pipeline = StableDiffusionUpscalePipeline.from_pretrained(
    model_id,
    torch_dtype=torch.float32
)
pipeline = pipeline.to("cpu")

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.semaphore = asyncio.Semaphore(1)
    yield

app = FastAPI(lifespan=lifespan)

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/upscale")
async def upscale(
    request: Request,
    file: UploadFile = File(...),
    prompt: str = "high quality, detailed"
):
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail="Unsupported media type")

    image_bytes = await file.read()

    if len(image_bytes) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="File too large (max 10MB)")

    try:
        low_res_img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid image file")

    if low_res_img.size != (128, 128):
        low_res_img = low_res_img.resize((128, 128), Image.LANCZOS)

    async with request.app.state.semaphore:
        upscaled = await asyncio.get_running_loop().run_in_executor(
            None,
            lambda: pipeline(prompt=prompt, image=low_res_img).images[0]
        )

    buf = io.BytesIO()
    upscaled.save(buf, format="PNG")
    buf.seek(0)
    return Response(content=buf.read(), media_type="image/png")