import pytest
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


def test_create_page_uses_map_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEFAULT_MAP_LAT", "56.78")
    with TestClient(app) as client:
        page = client.get("/listings/new")
        assert page.status_code == 200
        assert 'data-lat="56.78"' in page.text
        assert 'type="datetime-local" name="lost_at"' in page.text
        assert "общем списке" in page.text
        assert 'action="/listings"' in page.text
        assert 'aria-label="Поиск по адресу"' in page.text


HTML = {"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}


def test_report_event_and_missing_card(api: TestClient, tables: dict) -> None:
    report = api.get("/report")
    assert report.status_code == 200
    consent = report.text.split('name="allow_future"')[1].split(">")[0]
    assert "checked" not in consent and "required" not in consent
    assert 'action="/sightings/photo"' in report.text
    assert 'aria-label="Поиск по адресу"' in report.text
    assert 'aria-describedby="address-help"' in report.text
    assert report.text.index("Photon") < report.text.index('type="search"')
    assert "даже без совпадений" in report.text
    assert "максимум трёх объявлений" in report.text
    assert tables["events"][-1]["event_name"] == "sighting_form_opened"
    missing = api.get("/p/unknown", headers=HTML)
    assert missing.status_code == 404
    assert "Объявление не найдено" in missing.text


def test_card_negotiation_privacy_and_closure(api: TestClient, photo: bytes) -> None:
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
    assert page.text.count('aria-label="Поиск по адресу"') == 1
    assert "54.12345" not in page.text
    assert "allow_future" not in page.text
    assert "личная ссылка на карту владельца" in page.text
    assert links["manage_url"] not in page.text
    assert "&lt;b&gt;Мурка&lt;/b&gt;" in page.text
    assert f'action="{path}/sightings"' in page.text
    api.post(links["manage_url"] + "/close")
    closed = api.get(path, headers=HTML)
    assert "Питомец найден, сбор наблюдений закрыт" in closed.text
    assert "/sightings" not in closed.text


def test_private_map_html(api: TestClient, photo: bytes) -> None:
    links = api.post(
        "/listings",
        data=dict(species="cat", description="Белые лапы", area_lat=54.12345, area_lng=33),
        files={"photo": ("cat.png", photo)},
    ).json()
    path = links["manage_url"]
    assert api.get(path, headers=HTML).headers["referrer-policy"] == "no-referrer"
    assert "Откликов пока нет" in api.get(path, headers=HTML).text
    response = api.post(
        links["public_url"] + "/sightings",
        data=dict(lat=54.12, lng=33, seen_at="2025-01-01T10:00Z", comment="<script>test</script>"),
        files={"photo": ("cat.png", photo)},
    )
    assert response.status_code == 201
    page = api.get(path, headers=HTML)
    assert page.headers["cache-control"] == "no-store"
    assert "&lt;script&gt;test&lt;/script&gt;" in page.text
    assert path + "/sightings/1/photo" in page.text
    assert api.get("/manage/no", headers=HTML).status_code == 404
    assert "script&gt;test" not in api.get(links["public_url"], headers=HTML).text


def test_review_controls_only_on_owner_page(
    api: TestClient, photo: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MATCH_THRESHOLD", "0.821")
    links = api.post(
        "/listings",
        data=dict(species="cat", description="Белые лапы", area_lat=54, area_lng=33),
        files={"photo": photo},
    ).json()
    point = dict(lat=54, lng=33, seen_at="2025-01-01T10:00Z", comment="Старое сообщение")
    api.post(links["public_url"] + "/sightings", data=point)
    report = point | dict(species="cat", seen_at="2025-01-01T11:00Z", comment="Новое сообщение")
    api.post("/sightings/photo", data=report, files={"photo": photo})
    owner = api.get(links["manage_url"], headers=HTML).text
    assert owner.index("Новое сообщение") < owner.index("Старое сообщение")
    assert 'value="possible"' in owner and 'value="not_mine"' in owner
    assert 'id="reference"' in owner and "Сравнить фотографии" in owner
    fragment = api.get(links["manage_url"] + "?refresh=true", headers=HTML).text
    assert fragment.count("data-id=") == 2 and "Сравнить фотографии" in fragment
    public = api.get(links["public_url"], headers=HTML).text
    assert "Новое сообщение" not in public and "Старое сообщение" not in public
    assert "Сравнить фотографии" not in public and 'id="reference"' not in public


def test_feed_refresh_is_private_and_not_a_visit(
    api: TestClient, photo: bytes, tables: dict
) -> None:
    from tests.test_p1_api import POINT, publish

    owner = publish(api, photo)
    path = owner["manage_url"] + "?refresh=true"
    assert "Откликов пока нет" in api.get(path, headers=HTML).text
    api.post(owner["public_url"] + "/sightings", data=POINT)
    events = len(tables["events"])
    fragment = api.get(path, headers=HTML)
    assert 'id="entries"' in fragment.text and "private-note" in fragment.text
    assert fragment.headers["cache-control"] == "no-store"
    assert len(tables["events"]) == events
    other = publish(api, photo)
    assert "private-note" not in api.get(other["manage_url"] + "?refresh=true", headers=HTML).text
    assert api.get("/manage/invalid?refresh=true", headers=HTML).status_code == 404
