"""Offline Docker check with a live CPU encoder and an in-memory Supabase transport."""

import os
from io import BytesIO
from pathlib import Path
from statistics import median
from time import perf_counter

from fastapi.testclient import TestClient

from app.db import get_db
from app.encoder import encode
from app.main import app
from app.storage import prepare_photo
from tests.local_api import memory_db


def main() -> None:
    assert os.getuid() != 0 and not Path(".env").exists()
    assert not os.getenv("SUPABASE_SECRET_KEY")
    photo = Path("/tmp/sample.jpg").read_bytes()
    jpeg = prepare_photo(BytesIO(photo))
    times = []
    for _ in range(11):
        start = perf_counter()
        vector = encode(jpeg, timeout=120 if not times else 15)
        times.append(perf_counter() - start)
        assert len(vector) == 384
    print(f"cold={times[0]:.3f}s warm_median={median(times[1:]) * 1000:.1f}ms")
    tables = {k: [] for k in ("listings", "sightings", "match_suggestions", "events")}
    db = memory_db(tables)
    app.dependency_overrides[get_db] = lambda: db
    point = {"lat": 55.75, "lng": 37.61, "seen_at": "2025-01-01T18:59:00+03:00"}
    files = {"photo": ("cat.jpg", photo, "image/jpeg")}
    with TestClient(app) as api:
        assert api.get("/health").status_code == 200
        listing = api.post(
            "/listings",
            data={"species": "cat", "area_lat": 55.75, "area_lng": 37.61, "description": "Test"},
            files=files,
        )
        assert listing.status_code == 201
        public = listing.json()["public_url"]
        owner = listing.json()["manage_url"]
        assert api.post(public + "/sightings", data=point).status_code == 201
        report = api.post("/sightings/photo", data=point | {"species": "cat"}, files=files)
        assert report.status_code == 201 and report.json()["status"] == "matched"
        data = api.get(owner).json()
        assert len(data["sightings"]) == len(data["matches"]) == 1
        assert api.post(owner + "/close").status_code == 200
        assert api.post(public + "/sightings", data=point).status_code == 409
    print("P1 + P2 OK")
    peak = Path("/sys/fs/cgroup/memory.peak")
    if peak.exists():
        print(f"cgroup_peak={int(peak.read_text()) / 2**20:.1f} MiB")


if __name__ == "__main__":
    main()
