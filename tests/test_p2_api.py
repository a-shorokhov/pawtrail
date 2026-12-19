import json

import pytest
from fastapi.testclient import TestClient

from app import encoder
from tests.test_p1_api import POINT, publish

URL = "/sightings/photo"
DATA = POINT | {"species": "cat"}


def test_filter_and_restore(
    api: TestClient, photo: bytes, tables: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MATCH_THRESHOLD", "0.821")
    for _ in range(6):
        publish(api, photo)
    publish(api, photo, "dog")
    rows = tables["listings"]
    rows[0]["area_lat"] += 0.018
    rows[0]["photo_embedding"] = None
    rows[1]["area_lat"] += 0.081
    rows[2]["status"] = "closed"
    response = api.post(URL, data=DATA, files={"photo": photo})
    assert response.status_code == 201
    assert response.json()["status"] == "matched"
    assert rows[0]["photo_embedding"]
    assert [r["listing_id"] for r in tables["match_suggestions"]] == [1, 4, 5]
    event = json.loads(tables["events"][-1]["payload_json"])
    assert event["geo_candidates_count"] == 4 and event["error"] is None
    assert "private" not in str(tables["events"])


def test_empty_and_failure(
    api: TestClient, photo: bytes, tables: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {"photo": photo}
    monkeypatch.delenv("MATCH_THRESHOLD", raising=False)
    empty = api.post(URL, data=DATA, files=files)
    assert empty.json()["message"] == "Среди активных объявлений совпадений пока не найдено"
    publish(api, photo)
    assert api.post(URL, data=DATA, files=files).status_code == 503
    monkeypatch.setenv("MATCH_THRESHOLD", "1")
    assert api.post(URL, data=DATA, files=files).json()["status"] == "empty"

    def fail(_: bytes) -> list[float]:
        raise encoder.Unavailable("timeout")

    monkeypatch.setattr(encoder, "encode", fail)
    assert api.post(URL, data=DATA, files=files).status_code == 503
    assert json.loads(tables["events"][-1]["payload_json"])["error"] == "timeout"
    assert not tables["match_suggestions"] and len(tables["sightings"]) == 2


def test_required_photo(api: TestClient, photo: bytes) -> None:
    assert api.post(URL, data=DATA).status_code == 422
    assert api.post(URL, data=POINT, files={"photo": photo}).status_code == 422
    assert api.post(URL, data=DATA, files={"photo": b"bad"}).status_code == 422
    assert (
        api.post(
            URL, data=DATA | {"seen_at": "2099-01-01T10:00Z"}, files={"photo": photo}
        ).status_code
        == 422
    )


def test_private_matches(api: TestClient, photo: bytes, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MATCH_THRESHOLD", "0.821")
    owner = publish(api, photo)["manage_url"]
    outsider = publish(api, photo, "dog")["manage_url"]
    assert api.post(URL, data=DATA, files={"photo": photo}).status_code == 201
    result = api.get(owner).json()
    assert not result["sightings"]
    match = result["matches"][0]
    assert match["owner_verdict"] == "pending"
    assert not api.get(outsider).json()["matches"]
    path = f"/sightings/{match['sighting']['id']}/photo"
    assert api.get(outsider + path).status_code == 404
    assert api.get(owner + path).content.startswith(b"\xff\xd8")
    route = f"/matches/{match['id']}"
    assert api.post(outsider + route, data={"verdict": "possible"}).status_code == 404
    assert api.post(owner + route, data={"verdict": "close"}).status_code == 422
    for verdict in ("possible", "not_mine"):
        assert api.post(owner + route, data={"verdict": verdict}).status_code == 200
        current = api.get(owner).json()
        assert current["listing"]["status"] == "active"
        assert current["matches"][0]["owner_verdict"] == verdict


def test_report_opened(api: TestClient, tables: dict) -> None:
    from app.db import get_db
    from app.main import app
    from app.witness import report_opened

    report_opened(app.dependency_overrides[get_db]())
    event = tables["events"][0]
    assert event["event_name"] == "sighting_form_opened"
    assert json.loads(event["payload_json"]) == {"source_type": "homepage_ai", "listing_id": None}
