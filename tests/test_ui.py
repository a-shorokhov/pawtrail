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
