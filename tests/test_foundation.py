import json
import re
from io import BytesIO
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.db import get_db, log_event
from app.main import app
from app.storage import MAX_BYTES, InvalidPhoto, prepare_photo, uploaded_photo


def test_health_without_secrets() -> None:
    assert TestClient(app).get("/health").json() == {"status": "ok"}


def test_https_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SUPABASE_URL", "http://example.test")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "dummy")
    with pytest.raises(RuntimeError):
        get_db()


def test_gps_removed_and_orientation_applied() -> None:
    raw = BytesIO()
    exif = Image.Exif()
    exif[274] = 6
    exif[34853] = {1: "N", 2: (55, 45, 0)}
    Image.new("RGB", (2560, 1280)).save(raw, "JPEG", exif=exif)
    assert Image.open(BytesIO(raw.getvalue())).getexif().get_ifd(34853)
    raw.seek(0)
    photo = Image.open(BytesIO(prepare_photo(raw)))
    assert photo.size == (640, 1280)
    assert photo.format == "JPEG"
    assert not photo.getexif()


@pytest.mark.parametrize("fmt", ["PNG", "WEBP"])
def test_conversion(fmt: str) -> None:
    raw = BytesIO()
    Image.new("RGBA", (16, 16)).save(raw, fmt)
    raw.seek(0)
    assert Image.open(BytesIO(prepare_photo(raw))).format == "JPEG"


def test_invalid_files(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(InvalidPhoto, match="10 МБ"):
        prepare_photo(BytesIO(bytes(MAX_BYTES + 1)))
    with pytest.raises(InvalidPhoto, match="JPEG"):
        prepare_photo(BytesIO(b"bad"))
    raw = BytesIO()
    Image.new("RGB", (3, 3)).save(raw, "GIF")
    raw.seek(0)
    with pytest.raises(InvalidPhoto, match="JPEG"):
        prepare_photo(raw)
    monkeypatch.setattr("app.storage.MAX_PIXELS", 8)
    raw = BytesIO()
    Image.new("RGB", (3, 3)).save(raw, "PNG")
    raw.seek(0)
    with pytest.raises(InvalidPhoto, match="разрешение"):
        prepare_photo(raw)


def test_cleanup_after_failed_insert() -> None:
    db = Mock()
    bucket = db.storage.from_.return_value
    with pytest.raises(RuntimeError):
        with uploaded_photo(db, b"jpeg") as key:
            assert re.fullmatch(r"[a-f0-9]{32}\.jpg", key)
            raise RuntimeError
    db.storage.from_.assert_called_once_with("photos")
    bucket.remove.assert_called_once_with([key])


def test_event_privacy(caplog: pytest.LogCaptureFixture) -> None:
    db = Mock()
    insert = db.table.return_value.insert
    insert.side_effect = RuntimeError("private")
    log_event(
        db,
        "listing_created",
        listing_id=1,
        owner_token="private",
        contact="private",
        species={"contact": "private"},
    )
    assert json.loads(insert.call_args.args[0]["payload_json"]) == {"listing_id": 1}
    assert "private" not in caplog.text
