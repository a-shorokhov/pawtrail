from fastapi.testclient import TestClient

from tests.test_p1_api import POINT, publish


def test_catalog_privacy_and_closure(api: TestClient, photo: bytes, tables: dict) -> None:
    assert api.get("/listings").json() == {"items": [], "page": 1, "has_more": False}
    cat = publish(api, photo)
    dog = publish(api, photo, "dog")
    assert api.post(cat["public_url"] + "/sightings", data=POINT).status_code == 201
    events = len(tables["events"])
    response = api.get("/listings")
    assert len(tables["events"]) == events
    assert response.headers["cache-control"] == "no-store"
    items = response.json()["items"]
    assert [item["public_url"] for item in items] == [dog["public_url"], cat["public_url"]]
    assert items[1] == {
        "title": None,
        "species": "cat",
        "description": "Белые лапы",
        "public_url": cat["public_url"],
        "photo_url": cat["public_url"] + "/photo",
    }
    assert api.get(items[1]["photo_url"]).status_code == 200
    assert api.get("/listings?species=cat").json()["items"] == items[1:]
    assert api.post(cat["manage_url"] + "/close").status_code == 200
    assert api.get("/listings").json()["items"] == items[:1]
    assert api.get(items[1]["photo_url"]).status_code == 404


def test_catalog_pages(api: TestClient, photo: bytes) -> None:
    links = [publish(api, photo)["public_url"] for _ in range(13)]
    first = api.get("/listings").json()
    second = api.get("/listings?page=2").json()
    assert first["has_more"] and not second["has_more"]
    assert len(first["items"]) == 12
    assert [r["public_url"] for r in first["items"] + second["items"]] == links[::-1]
    assert api.get("/listings?page=0").status_code == 422
    assert api.get("/listings?species=other").status_code == 422


def test_html_board(api: TestClient, photo: bytes, tables: dict) -> None:
    html = {"Accept": "text/html"}
    assert "Открытых объявлений пока нет" in api.get("/listings", headers=html).text
    cat = publish(api, photo)
    dog = publish(api, photo, "dog")
    tables["listings"][0].update(title=None, description="<script>test</script>")
    events = len(tables["events"])
    page = api.get("/listings?species=cat", headers=html)
    assert page.headers["vary"] == "Accept" and page.headers["cache-control"] == "no-store"
    assert cat["public_url"] + "/photo" in page.text and dog["public_url"] not in page.text
    assert cat["manage_url"] not in page.text and "&lt;script&gt;" in page.text
    assert "<h2>Кошка</h2>" in page.text and len(tables["events"]) == events
    bad = api.get("/listings?page=0", headers=html)
    assert bad.status_code == 422 and "Такой страницы нет" in bad.text
