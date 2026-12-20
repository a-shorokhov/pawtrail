"""Time P2 with pre-existing embeddings, FastAPI and an in-memory Supabase transport."""

import os
import resource
import sys
from time import perf_counter
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import encoder
from app.db import get_db
from app.main import app
from spikes.p2_benchmark import jpeg, photos, stats
from tests.local_api import memory_db


def main() -> None:
    tables = {k: [] for k in ("listings", "sightings", "match_suggestions", "events")}
    listings = tables["listings"]
    for species in ("cat", "dog"):
        for path in photos(species, "gallery").values():
            listings.append(
                dict(
                    id=len(listings) + 1,
                    area_lat=55.75,
                    area_lng=37.61,
                    status="active",
                    species=species,
                    photo_path="unused.jpg",
                    photo_embedding=encoder.encode(jpeg(path), timeout=60),
                )
            )
    db = memory_db(tables)
    app.dependency_overrides[get_db] = lambda: db
    times = []
    matched = 0
    try:
        with (
            TestClient(app) as client,
            patch.dict(os.environ, MATCH_THRESHOLD="0.821"),
            patch.object(encoder, "encode", wraps=encoder.encode) as encode,
        ):
            for species in ("cat", "dog"):
                for path in photos(species, "query").values():
                    image = path.read_bytes()
                    start = perf_counter()
                    response = client.post(
                        "/sightings/photo",
                        files={"photo": image},
                        data={
                            "lat": 55.75,
                            "lng": 37.61,
                            "species": species,
                            "seen_at": "2025-01-01T10:00:00Z",
                        },
                    )
                    times.append(perf_counter() - start)
                    response.raise_for_status()
                    matched += response.json()["status"] == "matched"
                    if encode.call_count != 1:
                        raise RuntimeError("Unexpected gallery re-encoding")
                    encode.reset_mock()
    finally:
        app.dependency_overrides.pop(get_db, None)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(
        "API",
        stats(times),
        "matched",
        matched,
        "peak MiB",
        round(peak / (1024**2 if sys.platform == "darwin" else 1024), 1),
    )


if __name__ == "__main__":
    main()
