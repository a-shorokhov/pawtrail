"""Start one Uvicorn process, optionally warming its in-process CPU model."""

import logging
import os
from io import BytesIO

import uvicorn
from PIL import Image

from app import encoder
from app.main import app


def warmup() -> None:
    with BytesIO() as data:
        Image.new("RGB", (224, 224)).save(data, format="JPEG")
        try:
            encoder.encode(data.getvalue(), timeout=120)
        except encoder.Unavailable:
            logging.warning("DINOv2 warmup failed. Direct reports remain available.")


if __name__ == "__main__":
    if os.getenv("DINO_WARMUP") == "1":
        warmup()
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "7860")), access_log=False)
