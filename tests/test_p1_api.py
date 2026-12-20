import pytest
from fastapi.testclient import TestClient

POINT = {
    "lat": "55.7511",
    "lng": "37.6172",
    "seen_at": "2025-01-01T18:59:00+03:00",
    "seen_at_approx": "true",
    "contact": "private-contact",
    "comment": "private-note",
}


def publish(api: TestClient, photo: bytes, species: str = "cat") -> dict:
    response = api.post(
        "/listings",
        data={
            "species": species,
            "area_lat": "55.75123",
            "area_lng": "37.61723",
            "description": "Белые лапы",
        },
        files={"photo": photo},
    )
    assert response.status_code == 201
    return response.json()


def test_full_p1(api: TestClient, photo: bytes, tables: dict) -> None:
    cat = publish(api, photo)
    dog = publish(api, photo, "dog")
    for links, with_photo in [(cat, True), (dog, False)]:
        url = links["public_url"]
        owner = links["manage_url"]
        files = {"photo": photo} if with_photo else {}
        assert api.post(url + "/sightings", data=POINT, files=files).status_code == 201
        card = api.get(url)
        assert not any(v in card.text for v in ("private", "55.751", "photo_path", owner[8:]))
        assert api.get(card.json()["photo_url"]).content.startswith(b"\xff\xd8")
        rows = api.get(owner).json()["sightings"]
        assert len(rows) == 1
        row = rows[0]
        assert row["seen_at"] == POINT["seen_at"] and row["seen_at_approx"]
        assert (row["lat"], row["lng"]) == (55.7511, 37.6172)
        assert row["has_photo"] == with_photo
        path = f"/sightings/{row['id']}/photo"
        assert api.get(owner + path).status_code == (200 if with_photo else 404)
        assert api.get((dog if with_photo else cat)["manage_url"] + path).status_code == 404
        assert api.post(owner + "/close").status_code == 200
        assert api.post(url + "/sightings", data=POINT).status_code == 409
        assert api.get(url).json()["status"] == "closed"
    assert api.get("/p/missing").status_code == 404
    assert [s["species"] for s in tables["sightings"]] == ["cat", "dog"]
    assert "private" not in str(tables["events"])


@pytest.mark.parametrize(
    "changes",
    [
        {"lat": ""},
        {"lng": "-181"},
        {"seen_at": "2099-01-01T01:00Z"},
        {"seen_at": "2024-01-01T18:59"},
        {"seen_at": ""},
        {"lat": "NaN"},
    ],
)
def test_bad_point(api: TestClient, photo: bytes, changes: dict, tables: dict) -> None:
    url = publish(api, photo)["public_url"]
    assert api.post(url + "/sightings", data=POINT | changes).status_code == 422
    assert not tables["sightings"]


def test_repeat_after_error_and_duplicate(api: TestClient, photo: bytes, tables: dict) -> None:
    url = publish(api, photo)["public_url"] + "/sightings"
    headers = {"Idempotency-Key": "4a14b3e8-edb3-4f66-9c4a-114279fe9af3"}
    assert api.post(url, data=POINT | {"lat": "91"}, headers=headers).status_code == 422
    assert api.post(url, data=POINT, headers=headers).status_code == 201
    assert api.post(url, data=POINT, headers=headers).status_code == 409
    assert len(tables["sightings"]) == 1


def test_rate_limit(api: TestClient) -> None:
    for _ in range(30):
        assert api.post("/listings").status_code == 422
    assert api.post("/listings").status_code == 429
    assert api.get("/health").status_code == 200


def test_private_links_and_server_keys(
    api: TestClient, photo: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    marker = "isolated-test-key"
    monkeypatch.setenv("SUPABASE_SECRET_KEY", marker)
    created = api.post(
        "/listings",
        data={"species": "cat", "area_lat": 55, "area_lng": 37, "description": "test"},
        files={"photo": photo},
    )
    assert created.status_code == 201
    links = created.json()
    private = links["manage_url"]
    public = links["public_url"]
    assert api.get("/manage/" + public.split("/")[-1]).status_code == 404
    assert api.get("/.env").status_code == 404
    assert api.get("/static/.env").status_code == 404
    owner = api.get(private)
    assert owner.status_code == 200
    for response in (created, owner):
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["referrer-policy"] == "no-referrer"
    for response in (created, owner, api.get(public), api.get("/openapi.json")):
        assert marker not in response.text
    assert private.split("/")[-1] not in api.get(public).text
