"""Fit only on calibration. Control requires a frozen threshold."""

import argparse
import json
import resource
import sys
from pathlib import Path
from statistics import median
from time import perf_counter

from app.encoder import REVISION, encode
from app.matcher import similarity, top_three
from app.storage import prepare_photo


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--control", type=float, metavar="FROZEN_THRESHOLD")
    args = parser.parse_args()
    split = "calibration" if args.control is None else "control"
    rows = json.loads(Path("data/samples.json").read_text())
    ids = [
        {(r["species"], r["animal"]) for r in rows if r["split"] == s}
        for s in ("calibration", "control")
    ]
    if ids[0] & ids[1] or len({r["sha256"] for r in rows}) != 128:
        raise ValueError("Check dataset separation")
    timings = []
    queries = []
    for species in ("cat", "dog"):
        gallery = {}
        animals = {}
        for r in rows:
            if r["species"] != species or r["split"] != split:
                continue
            with open(r["path"], "rb") as f:
                jpeg = prepare_photo(f)
            start = perf_counter()
            vector = encode(jpeg, timeout=60)
            timings.append(perf_counter() - start)
            (gallery if r["role"] == "gallery" else animals)[int(r["animal"])] = vector
        assert (
            len(gallery) == 22 and len(animals) == 10 and len(gallery.keys() & animals.keys()) == 5
        )
        for animal, vector in animals.items():
            scores = [(i, similarity(vector, v)) for i, v in gallery.items()]
            queries.append((animal if animal in gallery else None, scores))

    def measure(t: float) -> dict:
        hits = false = extras = 0
        for truth, scores in queries:
            selected = [i for i, _ in top_three(scores, t)]
            hits += truth in selected
            false += truth is None and bool(selected)
            extras += len(selected) - (truth in selected)
        return dict(threshold=t, hits=hits, false=false, extras=extras)

    if args.control is None:
        trials = [measure(i / 1000) for i in range(-1000, 1001)]
        result = max(
            (r for r in trials if r["false"] <= 1),
            key=lambda r: (r["hits"], -r["extras"], r["threshold"]),
        )
    else:
        result = measure(args.control)
    print(
        json.dumps(
            dict(
                split=split,
                revision=REVISION,
                **result,
                cold_s=timings[0],
                warm_median_s=median(timings[1:]),
                warm_max_s=max(timings[1:]),
                peak_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                / (1024**2 if sys.platform == "darwin" else 1024),
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
