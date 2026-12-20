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


HTML = {"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}


def test_report_event_and_missing_card(api, tables) -> None:
    report = api.get("/report")
    assert report.status_code == 200
    assert 'action="/sightings/photo"' in report.text
    assert tables["events"][-1]["event_name"] == "sighting_form_opened"
    missing = api.get("/p/unknown", headers=HTML)
    assert missing.status_code == 404
    assert "Объявление не найдено" in missing.text


def test_card_negotiation_privacy_and_closure(api, photo) -> None:
    links = api.post(
        "/listings",
        data=dict(species="cat", description="<b>Мурка</b>", area_lat=54.12345, area_lng=33.12121),
        files={"photo": ("cat.png", photo)},
    ).json()
    path = links["public_url"]
    assert api.get(path).json()["status"] == "active"
    page = api.get(path, headers=HTML)
    assert page.headers["vary"] == "Accept"
    assert 'data-lat="54.12"' in page.text
    assert "54.12345" not in page.text
    assert links["manage_url"] not in page.text
    assert "&lt;b&gt;Мурка&lt;/b&gt;" in page.text
    assert f'action="{path}/sightings"' in page.text
    api.post(links["manage_url"] + "/close")
    closed = api.get(path, headers=HTML)
    assert "Питомец найден, сбор наблюдений закрыт" in closed.text
    assert "/sightings" not in closed.text
