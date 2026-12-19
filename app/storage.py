import logging
from collections.abc import Iterator
from contextlib import contextmanager
from io import BytesIO
from typing import BinaryIO
from uuid import uuid4

from PIL import Image, ImageOps
from supabase import Client

MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 50_000_000


class InvalidPhoto(ValueError):
    pass


def prepare_photo(file: BinaryIO) -> bytes:
    raw = file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise InvalidPhoto("Размер фото не должен превышать 10 МБ.")
    try:
        with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > MAX_PIXELS:
                raise InvalidPhoto("Слишком большое разрешение фото (до 50 Мп).")
            ImageOps.exif_transpose(image, in_place=True)
            image.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
            clean = image.convert("RGB")
            clean.info.clear()
            output = BytesIO()
            clean.save(output, "JPEG", quality=85, optimize=True)
            return output.getvalue()
    except InvalidPhoto:
        raise
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise InvalidPhoto("Выберите исправное фото JPEG, PNG или WebP.") from exc


@contextmanager
def uploaded_photo(db: Client, jpeg: bytes) -> Iterator[str]:
    """Wrap only the database insert so later failures cannot delete a linked photo."""
    bucket = db.storage.from_("photos")
    key = f"{uuid4().hex}.jpg"
    bucket.upload(key, jpeg, file_options={"content-type": "image/jpeg"})
    try:
        yield key
    except Exception:
        try:
            bucket.remove([key])
        except Exception:
            logging.getLogger(__name__).error("Не удалось удалить несвязанное фото")
        raise


def download_photo(db: Client, key: str) -> bytes:
    return db.storage.from_("photos").download(key)
