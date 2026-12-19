"""One CPU worker, with no pending queue. A timed-out job keeps its slot until done."""

import os
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from threading import Lock
from typing import Any

from PIL import Image

REVISION = "ed25f3a31f01632728cabb09d1542f84ab7b0056"
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="dino")
_slot = Lock()


class Unavailable(Exception):
    pass


@lru_cache(maxsize=1)
def _load() -> tuple[Any, Any]:
    folder = Path(os.getenv("DINO_MODEL_DIR") or "data/dino")
    if not (folder / "model.safetensors").is_file():
        raise Unavailable("weights")
    import torch
    from transformers import AutoImageProcessor, AutoModel

    torch.set_num_threads(2)
    processor = AutoImageProcessor.from_pretrained(folder, local_files_only=True, use_fast=False)
    model = AutoModel.from_pretrained(folder, local_files_only=True, use_safetensors=True)
    return processor, model.cpu().eval()


def _encode(jpeg: bytes) -> list[float]:
    processor, model = _load()
    import torch

    with Image.open(BytesIO(jpeg)) as image, torch.inference_mode():
        inputs = processor(images=image.convert("RGB"), return_tensors="pt")
        vector = model(**inputs).last_hidden_state[0, 0, :]
        norm = vector.norm()
        if vector.shape != (384,) or not torch.isfinite(norm) or norm <= 0:
            raise Unavailable("vector")
        return (vector / norm).tolist()


def encode(jpeg: bytes, timeout: float = 15.0) -> list[float]:
    if not _slot.acquire(blocking=False):
        raise Unavailable("busy")
    try:
        job = _worker.submit(_encode, jpeg)
    except RuntimeError as exc:
        _slot.release()
        raise Unavailable("worker") from exc
    job.add_done_callback(lambda _: _slot.release())
    try:
        return job.result(timeout=timeout)
    except TimeoutError as exc:
        raise Unavailable("timeout") from exc
    except Unavailable:
        raise
    except Exception as exc:
        raise Unavailable("model") from exc
