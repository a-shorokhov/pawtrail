from collections.abc import Iterator
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.db import get_db
from app.main import app
from tests.local_api import memory_db


@pytest.fixture
def photo() -> bytes:
    raw = BytesIO()
    Image.new("RGB", (32, 32), "red").save(raw, "PNG")
    return raw.getvalue()


@pytest.fixture
def tables() -> dict[str, list[dict]]:
    return {name: [] for name in ("listings", "sightings", "match_suggestions", "events")}


@pytest.fixture
def api(tables: dict, offline_model: None) -> Iterator[TestClient]:
    db = memory_db(tables)
    app.dependency_overrides[get_db] = lambda: db
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def offline_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.encoder.encode", lambda _: [1.0] + [0.0] * 383)


@pytest.fixture(autouse=True)
def reset_guards(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.submissions._attempts", {})
    monkeypatch.setattr("app.submissions._submissions", {})
