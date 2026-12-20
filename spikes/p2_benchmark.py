"""Measure production preprocessing, encoding and search on calibration data only."""

import json
import resource
import sys
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter

from app.encoder import REVISION, encode
from app.matcher import similarity, top_three
from app.storage import prepare_photo

ROOT = Path("data/calibration")


def photos(species: str, role: str) -> dict[int, Path]:
    files = [
        p
        for p in (ROOT / species / role).iterdir()
        if p.suffix.lower() in {".jpg", ".jpeg", ".png"}
    ]
    result = {int(p.name.split("_")[0]): p for p in sorted(files)}
    if len(files) != len(result) or len(result) != (22 if role == "gallery" else 10):
        raise ValueError(f"Unexpected {species} {role} sample")
    return result


def jpeg(path: Path) -> bytes:
    with path.open("rb") as source:
        return prepare_photo(source)


def stats(times: list[float]) -> dict[str, float]:
    return {
        "median_ms": round(median(times) * 1000, 2),
        "p95_ms": round(quantiles(times, n=20, method="inclusive")[18] * 1000, 2),
        "max_ms": round(max(times) * 1000, 2),
    }


def main() -> None:
    timings = []
    totals = []
    search = []
    queries = []
    for species in ("cat", "dog"):
        gallery = {}
        for animal, path in photos(species, "gallery").items():
            data = jpeg(path)
            start = perf_counter()
            vector = encode(data, timeout=60)
            timings.append(perf_counter() - start)
            # Same JSON representation as listings.photo_embedding over PostgREST.
            stored = json.loads(json.dumps(vector, allow_nan=False))
            if len(stored) != 384 or stored != vector or abs(similarity(stored, vector) - 1) > 1e-5:
                raise ValueError("Invalid stored embedding")
            gallery[animal] = stored

        images = photos(species, "query")
        if len(images.keys() & gallery.keys()) != 5:
            raise ValueError("Expected five pairs for each species")
        for animal, path in images.items():
            start = perf_counter()
            data = jpeg(path)
            ready = perf_counter()
            query = encode(data)
            encoded = perf_counter()
            scores = [(i, similarity(query, v)) for i, v in gallery.items()]
            top_three(scores, 0.821)
            done = perf_counter()
            timings.append(encoded - ready)
            totals.append(done - start)
            search.append(done - encoded)
            queries.append(
                dict(species=species, truth=animal if animal in gallery else None, scores=scores)
            )
    report = dict(
        revision=REVISION,
        cold_s=round(timings[0], 3),
        warm=stats(timings[1:]),
        search=stats(search),
        query_total=stats(totals),
        peak_mib=round(
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            / (1024**2 if sys.platform == "darwin" else 1024),
            1,
        ),
    )
    print(json.dumps(report, indent=2))
    Path("data/calibration-scores.json").write_text(
        json.dumps(dict(report=report, queries=queries))
    )


if __name__ == "__main__":
    main()
