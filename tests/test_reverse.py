from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from tests.test_p1_api import POINT

URL = "/sightings/photo"


def ago(hours: int) -> str:
    return (datetime.now(UTC) - timedelta(hours=hours)).isoformat()


def create(api: TestClient, photo: bytes, lost: str) -> dict:
    response = api.post(
        "/listings",
        data=dict(
            species="dog", area_lat=55.751, area_lng=37.617, lost_at=lost, description="Ричи"
        ),
        files={"photo": photo},
    )
    assert response.status_code == 201
    return response.json()


def witness(api: TestClient, photo: bytes, **changes: str) -> dict:
    data = POINT | dict(species="dog", seen_at=ago(1), allow_future="true") | changes
    response = api.post(URL, data=data, files={"photo": photo})
    assert response.status_code == 201
    return response.json()


@pytest.fixture(autouse=True)
def threshold(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MATCH_THRESHOLD", "0.821")


def test_report_before_listing(api: TestClient, photo: bytes, tables: dict) -> None:
    assert witness(api, photo)["status"] == "empty"
    links = create(api, photo, ago(2))
    owner = links["manage_url"]
    assert "private" not in api.get(links["public_url"]).text
    match = api.get(owner).json()["matches"][0]
    assert match["owner_verdict"] == "pending"
    assert match["sighting"]["contact"] == POINT["contact"]
    assert api.post(owner + "/matches/1", data={"verdict": "possible"}).is_success
    assert api.get(owner).json()["listing"]["status"] == "active"
    for _ in range(3):
        create(api, photo, ago(2))
    assert len(tables["match_suggestions"]) == 3


@pytest.mark.parametrize(
    "changes,lost_hours",
    [
        ({"species": "cat"}, 2),
        ({"lat": "54"}, 2),
        ({"allow_future": "false"}, 2),
        ({"seen_at": ago(169)}, 200),
        ({"seen_at": ago(3)}, 2),
    ],
)
def test_exclusions(api: TestClient, photo: bytes, changes: dict, lost_hours: int) -> None:
    witness(api, photo, **changes)
    link = create(api, photo, ago(lost_hours))
    assert not api.get(link["manage_url"]).json()["matches"]


def test_forward_time_and_limit(api: TestClient, photo: bytes, tables: dict) -> None:
    links = create(api, photo, ago(2))
    assert witness(api, photo, seen_at=ago(4))["status"] == "empty"
    assert witness(api, photo)["status"] == "matched"
    for _ in range(4):
        create(api, photo, ago(2))
    assert len(tables["match_suggestions"]) == 3
    assert len(api.get(links["manage_url"]).json()["matches"]) == 1


@pytest.mark.parametrize("when", [ago(-3), "invalid", "2025-01-01T10:00"])
def test_bad_loss_time(api: TestClient, photo: bytes, when: str) -> None:
    response = api.post(
        "/listings",
        data=dict(species="dog", area_lat=55, area_lng=37, lost_at=when, description="Ричи"),
        files={"photo": photo},
    )
    assert response.status_code == 422


def test_direct_and_legacy_reports_stay_private(api: TestClient, photo: bytes) -> None:
    first = create(api, photo, ago(2))
    api.post(
        first["public_url"] + "/sightings", data=POINT | {"seen_at": ago(1)}, files={"photo": photo}
    )
    api.post(URL, data=POINT | {"species": "dog", "seen_at": ago(1)}, files={"photo": photo})
    second = create(api, photo, ago(2))
    assert not api.get(second["manage_url"]).json()["matches"]


def test_reverse_respects_threshold(
    api: TestClient, photo: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    witness(api, photo)
    monkeypatch.setenv("MATCH_THRESHOLD", "1")
    links = create(api, photo, ago(2))
    assert not api.get(links["manage_url"]).json()["matches"]


def test_reverse_error_keeps_private_link(
    api: TestClient, photo: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    witness(api, photo)
    monkeypatch.delenv("MATCH_THRESHOLD", raising=False)
    links = create(api, photo, ago(2))
    assert "Не удалось" in links["message"]
    assert api.get(links["manage_url"]).status_code == 200
    assert api.get(links["public_url"] + "/photo").status_code == 200
