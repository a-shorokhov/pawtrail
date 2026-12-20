"""Offline-only comparison. Never load control or change MATCH_THRESHOLD."""

import json
from dataclasses import dataclass
from itertools import product
from pathlib import Path

from app.encoder import REVISION
from app.matcher import top_three


@dataclass(frozen=True)
class Query:
    species: str
    truth: int | None
    scores: list[tuple[int, float]]

    @property
    def gap(self) -> float:
        return self.scores[0][1] - self.scores[1][1] if len(self.scores) >= 2 else 0.0


@dataclass(frozen=True)
class Rule:
    threshold: float
    dog: float | None = None
    gap: float | None = None
    minimum_gap: float | None = None

    def select(self, q: Query) -> list[int]:
        cutoff = self.dog if self.dog is not None and q.species == "dog" else self.threshold
        if self.minimum_gap is not None and q.gap <= self.minimum_gap:
            return []
        ids = [i for i, _ in top_three(q.scores, cutoff)]
        if not ids and self.gap is not None and q.gap > self.gap:
            return [q.scores[0][0]]
        return ids


def metrics(rows: list[Query], rule: Rule) -> tuple[int, int, int]:
    hits = false = extras = 0
    for q in rows:
        result = rule.select(q)
        hit = q.truth in result
        hits += hit
        false += bool(result) and q.truth is None
        extras += len(result) - hit
    return hits, false, extras


def cuts(values: list[float]) -> list[float]:
    # Only the grid points immediately below observed scores can change the optimum.
    import math

    return sorted(
        {1.0, *(max(-1000, math.ceil(x * 1000) - 1) / 1000 for x in values)}, reverse=True
    )


def fit(rows: list[Query], method: str) -> Rule:
    thresholds = cuts([s for q in rows for _, s in q.scores[:3]])
    gaps = cuts([q.gap for q in rows])
    if method == "production":
        return Rule(0.821)
    if method == "shared":
        rules = [Rule(t) for t in thresholds]
    elif method == "species":
        ranges = [
            cuts([s for q in rows if q.species == kind for _, s in q.scores[:3]])
            for kind in ("cat", "dog")
        ]
        rules = [Rule(c, d) for c, d in product(*ranges)]
    elif method == "gap":
        rules = [Rule(1, gap=g) for g in gaps]
    elif method == "combined":
        rules = [Rule(t, minimum_gap=g) for t, g in product(thresholds, gaps)]
    elif method == "fallback":
        rules = [Rule(t, gap=g) for t, g in product(thresholds, gaps)]
    else:
        raise ValueError(method)

    def objective(rule: Rule) -> tuple[int, int, int]:
        hits, false, extras = metrics(rows, rule)
        return (hits if false <= 1 else -1, -extras, -false)

    return max(rules, key=objective)


def folds(rows: list[Query]) -> list[list[Query]]:
    groups = [
        [q for q in rows if q.species == species and (q.truth is None) == unpaired]
        for species, unpaired in product(("cat", "dog"), (False, True))
    ]
    if any(len(group) != 5 for group in groups):
        raise ValueError("Expected five queries per species and pairing status")
    return [list(fold) for fold in zip(*groups, strict=True)]


def main() -> None:
    data = json.loads(Path("data/calibration-scores.json").read_text())
    if data["report"]["revision"] != REVISION:
        raise ValueError("Regenerate calibration scores")
    rows = [
        Query(q["species"], q["truth"], sorted(q["scores"], key=lambda x: (-x[1], x[0])))
        for q in data["queries"]
    ]
    groups = folds(rows)
    print("method | fit (hits,false,extras) | held-out queries | rule")
    for method in ("production", "shared", "species", "gap", "combined", "fallback"):
        rule = fit(rows, method)
        results = []
        for i, test in enumerate(groups):
            train = [q for j, group in enumerate(groups) if j != i for q in group]
            results.append(metrics(test, fit(train, method)))
        print(method, metrics(rows, rule), tuple(map(sum, zip(*results, strict=True))), rule)
    for t in (0.75, 0.7, 0.6, -1):
        print("fixed", t, metrics(rows, Rule(t)))


if __name__ == "__main__":
    main()
