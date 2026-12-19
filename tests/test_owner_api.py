import json
from collections.abc import Iterator
from io import BytesIO

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from supabase import ClientOptions, create_client

from app.db import get_db
from app.main import app

FORM = {"species": "cat", "area_lat": "55", "area_lng": "37", "description": "Белые лапы"}


@pytest.fixture
def client(offline_model: None) -> Iterator[TestClient]:
    listings = []
    sightings = [
        dict(
            id=10,
            listing_id=1,
            source_type="direct_link",
            seen_at="2026-01-01T18:59:00+03:00",
            seen_at_approx=True,
            photo_path="private.jpg",
            contact="private",
            lat=55,
            lng=37,
            location_note=None,
            comment=None,
        )
    ]
    events = []

    def handle(req: httpx.Request) -> httpx.Response:
        if "/storage/v1/" in req.url.path:
            if req.method == "POST":
                assert b"image/jpeg" in req.content and b"\xff\xd8" in req.content
                return httpx.Response(200, json={"Key": "photos/test"})
            assert req.url.path.endswith("/photos/private.jpg")
            return httpx.Response(200, content=b"photo")
        table = req.url.path.split("/")[-1]
        if table == "match_suggestions":
            return httpx.Response(200, json=[])
        rows = {"listings": listings, "sightings": sightings, "events": events}[table]
        if req.method == "POST":
            row = json.loads(req.content)
            row["id"] = len(rows) + 1
            row["status"] = "active"
            rows.append(row)
            return httpx.Response(201, json=[row])
        params = req.url.params
        filtered = [
            r
            for r in rows
            if all(str(r[k]) == v[3:] for k, v in params.items() if v.startswith("eq."))
        ]
        if req.method == "PATCH":
            for row in filtered:
                row.update(json.loads(req.content))
        fields = params.get("select", "").split(",")
        return httpx.Response(200, json=[{k: r[k] for k in fields if k} for r in filtered])

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        db = create_client("https://example.test", "dummy", ClientOptions(httpx_client=http))
        app.dependency_overrides[get_db] = lambda: db
        try:
            with TestClient(app) as c:
                yield c
        finally:
            app.dependency_overrides.clear()
    if listings:
        assert events and listings[0]["search_radius_km"] == 5
        assert listings[0]["owner_token"] not in str(events)
        assert "private" not in str(events)


def publish(client: TestClient) -> str:
    img = BytesIO()
    Image.new("RGB", (20, 20)).save(img, "PNG")
    response = client.post("/listings", data=FORM, files={"photo": ("cat.png", img.getvalue())})
    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["public_url"].startswith("/p/")
    assert data["manage_url"].startswith("/manage/")
    assert len(data["manage_url"].split("/")[-1]) == 32
    return data["manage_url"]


def test_isolated_owners(client: TestClient) -> None:
    first, second = publish(client), publish(client)
    assert first != second
    result = client.get(first)
    assert result.headers["referrer-policy"] == "no-referrer"
    assert result.json()["sightings"][0]["seen_at_approx"]
    assert "private.jpg" not in result.text
    assert client.get(second).json()["sightings"] == []
    path = "/sightings/10/photo"
    photo = client.get(first + path)
    assert photo.content == b"photo"
    assert photo.headers["cache-control"] == "no-store"
    for url in (second + path, "/manage/invalid", "/manage/invalid/extra"):
        error = client.get(url)
        assert error.status_code == 404
        assert error.headers["referrer-policy"] == "no-referrer"
    assert client.post(first + "/close").status_code == 200
    assert client.get(first).json()["listing"]["status"] == "closed"
    assert client.get(second).json()["listing"]["status"] == "active"


@pytest.mark.parametrize(
    "changes",
    [{"description": " "}, {"area_lat": "NaN"}, {"area_lng": "181"}, {"species": "other"}, {}],
)
def test_bad_input(client: TestClient, changes: dict[str, str]) -> None:
    img = BytesIO()
    Image.new("RGB", (20, 20)).save(img, "PNG")
    files = {"photo": ("pet.png", img.getvalue())} if changes else {}
    assert client.post("/listings", data=FORM | changes, files=files).status_code == 422
