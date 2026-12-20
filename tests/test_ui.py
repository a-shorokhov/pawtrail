from fastapi.testclient import TestClient

from app.main import app


def test_home_works_without_secrets() -> None:
    with TestClient(app) as client:
        home = client.get("/")
        assert home.status_code == 200
        assert 'href="/listings/new"' in home.text
        assert 'href="/report"' in home.text
        assert "https://" not in home.text
        for path in ["photos/dog.webp", "photos/cat.webp", "vendor/leaflet/leaflet.js"]:
            assert client.get("/static/" + path).status_code == 200


def test_create_page_uses_map_config(monkeypatch) -> None:
    monkeypatch.setenv("DEFAULT_MAP_LAT", "56.78")
    with TestClient(app) as client:
        page = client.get("/listings/new")
        assert page.status_code == 200
        assert 'data-lat="56.78"' in page.text
        assert 'action="/listings"' in page.text
