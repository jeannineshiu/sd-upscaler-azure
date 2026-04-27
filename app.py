import asyncio
import io
import logging
import os
from contextlib import asynccontextmanager

import torch
from diffusers import StableDiffusionUpscalePipeline
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from PIL import Image

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
MAX_PROMPT_LENGTH = 500
ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}
MODEL_ID = "stabilityai/stable-diffusion-x4-upscaler"

logger.info("Loading model %s …", MODEL_ID)
pipeline = StableDiffusionUpscalePipeline.from_pretrained(
    MODEL_ID,
    torch_dtype=torch.float32,
    token=os.getenv("HF_TOKEN"),
)
pipeline = pipeline.to("cpu")
logger.info("Model loaded.")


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
    prompt: str = "high quality, detailed",
):
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail="Unsupported media type")

    if len(prompt) > MAX_PROMPT_LENGTH:
        raise HTTPException(status_code=400, detail=f"Prompt too long (max {MAX_PROMPT_LENGTH} chars)")

    image_bytes = await file.read()

    if len(image_bytes) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="File too large (max 10MB)")

    try:
        low_res_img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception as exc:
        logger.warning("Invalid image upload: %s", exc)
        raise HTTPException(status_code=400, detail="Invalid image file")

    if low_res_img.size != (128, 128):
        low_res_img = low_res_img.resize((128, 128), Image.LANCZOS)

    logger.info("Starting inference (prompt=%r)", prompt)
    async with request.app.state.semaphore:
        upscaled = await asyncio.get_running_loop().run_in_executor(
            None,
            lambda: pipeline(prompt=prompt, image=low_res_img).images[0],
        )
    logger.info("Inference complete.")

    buf = io.BytesIO()
    upscaled.save(buf, format="PNG")
    buf.seek(0)
    return Response(content=buf.read(), media_type="image/png")
