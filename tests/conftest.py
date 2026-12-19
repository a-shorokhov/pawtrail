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


@pytest.fixture
def photo() -> bytes:
    raw = BytesIO()
    Image.new("RGB", (32, 32), "red").save(raw, "PNG")
    return raw.getvalue()


@pytest.fixture
def tables() -> dict[str, list[dict]]:
    return {name: [] for name in ("listings", "sightings", "match_suggestions", "events")}


@pytest.fixture
def api(tables: dict, offline_model: None) -> Iterator[TestClient]:
    photos = {}

    def handle(req: httpx.Request) -> httpx.Response:
        path = req.url.path
        if "/storage/v1/" in path:
            key = path.split("/")[-1]
            if req.method == "POST":
                photos[key] = req.content[
                    req.content.index(b"\xff\xd8") : req.content.rindex(b"\xff\xd9") + 2
                ]
                return httpx.Response(200, json={"Key": key})
            return httpx.Response(200, content=photos[key])
        table = path.split("/")[-1]
        if table == "submit_photo":
            body = json.loads(req.content)
            sid = len(tables["sightings"]) + 1
            tables["sightings"].append(
                dict(body["report"], id=sid, source_type="homepage_ai", listing_id=None)
            )
            suggestions = tables["match_suggestions"]
            ids = []
            for match in body["candidates"]:
                ids.append(match["id"])
                suggestions.append(
                    dict(
                        id=len(suggestions) + 1,
                        listing_id=match["id"],
                        sighting_id=sid,
                        owner_verdict="pending",
                        similarity_score=match["score"],
                    )
                )
            return httpx.Response(200, json={"sighting_id": sid, "matched_listing_ids": ids})
        rows = tables[table]
        if req.method == "POST":
            row = json.loads(req.content)
            row["id"] = len(rows) + 1
            if table == "listings":
                row["status"] = "active"
            rows.append(row)
            return httpx.Response(201, json=[row])
        params = req.url.params
        found = [
            r
            for r in rows
            if all(
                str(r[k]) == v[3:]
                for k, v in params.items()
                if v.startswith("eq.") and "." not in k
            )
        ]
        if req.method == "PATCH":
            for r in found:
                r.update(json.loads(req.content))
        if params.get("order") == "seen_at.desc":
            found.sort(key=lambda r: r["seen_at"], reverse=True)
        fields = params.get("select")
        if fields and "sighting:sightings!inner(" in fields:
            parent, _, child = fields.partition("sighting:sightings!inner(")
            merged = []
            for row in found:
                for sighting in tables["sightings"]:
                    if (
                        sighting["id"] == row["sighting_id"]
                        and params["sighting.source_type"] == "eq." + sighting["source_type"]
                    ):
                        result = {k: row[k] for k in parent.split(",") if k}
                        result["sighting"] = {k: sighting[k] for k in child[:-1].split(",")}
                        merged.append(result)
            return httpx.Response(200, json=merged)
        if fields:
            found = [{k: r[k] for k in fields.split(",")} for r in found]
        return httpx.Response(200, json=found)

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        db = create_client("https://example.test", "dummy", ClientOptions(httpx_client=http))
        app.dependency_overrides[get_db] = lambda: db
        try:
            with TestClient(app) as c:
                yield c
        finally:
            app.dependency_overrides.clear()


@pytest.fixture
def offline_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.encoder.encode", lambda _: [1.0] + [0.0] * 383)
