"""Opt-in local CPU smoke test, with no external API calls."""

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import encoder
from tests.test_p1_api import POINT, publish

real_encode = encoder.encode


@pytest.mark.skipif(os.getenv("RUN_DINO") != "1", reason="requires pinned local model and samples")
def test_cpu_api(api: TestClient, monkeypatch: pytest.MonkeyPatch, tables: dict) -> None:
    monkeypatch.setattr(encoder, "encode", real_encode)
    monkeypatch.setenv("MATCH_THRESHOLD", "0.745")
    assert api.get("/docs").status_code == 200
    assert "/sightings/photo" in api.get("/openapi.json").json()["paths"]
    photo = Path("data/calibration/cat/gallery/0001_000.JPG").read_bytes()
    links = publish(api, photo)
    assert len(tables["listings"][0]["photo_embedding"]) == 384
    assert api.post(links["public_url"] + "/sightings", data=POINT).status_code == 201
    result = api.post("/sightings/photo", data=POINT | {"species": "cat"}, files={"photo": photo})
    assert result.json()["status"] == "matched"
    owner = api.get(links["manage_url"]).json()
    assert len(owner["matches"]) == len(owner["sightings"]) == 1
    assert tables["match_suggestions"][0]["similarity_score"] > 0.999
