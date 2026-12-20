"""Local API exercise only. Nothing here is loaded by the production entry point."""

import argparse
import json
from datetime import datetime
from threading import Lock

import httpx
from supabase import Client, ClientOptions, create_client


def memory_db(tables: dict) -> Client:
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
        if table == "suggest_recent":
            body = json.loads(req.content)
            lid, sid = body["target"], body["observation"]
            rows = tables["match_suggestions"]
            recipients = [r["listing_id"] for r in rows if r["sighting_id"] == sid]
            if (
                lid in recipients
                or len(recipients) >= 3
                or tables["listings"][lid - 1]["status"] != "active"
            ):
                return httpx.Response(200, json=False)
            rows.append(
                dict(
                    id=len(rows) + 1,
                    listing_id=lid,
                    sighting_id=sid,
                    owner_verdict="pending",
                    similarity_score=body["score"],
                )
            )
            return httpx.Response(200, json=True)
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
                str(r.get(k, "")).lower() == v[3:].lower()
                if k == "allow_future"
                else str(r[k]) == v[3:]
                for k, v in params.items()
                if v.startswith("eq.") and "." not in k
            )
        ]
        if params.get("seen_at", "").startswith("gte."):
            since = datetime.fromisoformat(params["seen_at"][4:])
            found = [r for r in found if datetime.fromisoformat(r["seen_at"]) >= since]
        if req.method == "PATCH":
            for r in found:
                r.update(json.loads(req.content))
        if params.get("order") == "seen_at.desc":
            found.sort(key=lambda r: datetime.fromisoformat(r["seen_at"]), reverse=True)
        if params.get("order") == "id.desc":
            found.reverse()
        offset = int(params.get("offset", 0))
        found = found[offset : offset + int(params.get("limit", len(found)))]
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

    lock = Lock()

    def dispatch(request: httpx.Request) -> httpx.Response:
        with lock:
            return handle(request)

    http = httpx.Client(transport=httpx.MockTransport(dispatch))
    return create_client("https://example.test", "dummy", ClientOptions(httpx_client=http))


def main() -> None:
    import uvicorn

    from app.db import get_db
    from app.main import app

    db = memory_db({k: [] for k in ("listings", "sightings", "match_suggestions", "events")})
    app.dependency_overrides[get_db] = lambda: db
    parser = argparse.ArgumentParser(description="Локальный стенд с данными в памяти")
    parser.add_argument("--port", type=int, default=8000)
    uvicorn.run(app, host="127.0.0.1", port=parser.parse_args().port)


if __name__ == "__main__":
    main()
