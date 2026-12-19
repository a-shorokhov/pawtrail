import math
import os
from collections.abc import Iterable
from typing import Any

from supabase import Client

from app import encoder
from app.encoder import Unavailable
from app.storage import download_photo


def distance_km(lat: float, lng: float, x: float, y: float) -> float:
    a = math.sin(math.radians(x - lat) / 2) ** 2
    a += (
        math.cos(math.radians(lat))
        * math.cos(math.radians(x))
        * math.sin(math.radians(y - lng) / 2) ** 2
    )
    return 12742 * math.asin(min(1.0, math.sqrt(a)))


def nearby(db: Client, species: str, lat: float, lng: float) -> list[dict[str, Any]]:
    result = []
    offset = 0
    while True:
        rows = (
            db.table("listings")
            .select("id,area_lat,area_lng,photo_path,photo_embedding")
            .eq("species", species)
            .eq("status", "active")
            .order("id")
            .range(offset, offset + 99)
            .execute()
            .data
        )
        result.extend(r for r in rows if distance_km(lat, lng, r["area_lat"], r["area_lng"]) <= 5)
        if len(rows) < 100:
            return result
        offset += len(rows)


def similarity(a: list[float], b: list[float]) -> float:
    if len(a) != 384 or len(b) != 384:
        raise Unavailable("vector")
    score = sum(x * y for x, y in zip(a, b, strict=True))
    if not math.isfinite(score) or abs(score) > 1.00001:
        raise Unavailable("vector")
    return min(1.0, max(-1.0, score))


def top_three(scores: Iterable[tuple[int, float]], threshold: float) -> list[tuple[int, float]]:
    return sorted(((i, s) for i, s in scores if s > threshold), key=lambda p: (-p[1], p[0]))[:3]


def match(
    db: Client, candidates: list[dict[str, Any]], jpeg: bytes
) -> tuple[list[tuple[int, float]], float | None]:
    if not candidates:
        return [], None
    try:
        threshold = float(os.getenv("MATCH_THRESHOLD", ""))
    except ValueError as exc:
        raise Unavailable("threshold") from exc
    if not -1 <= threshold <= 1:
        raise Unavailable("threshold")
    query = encoder.encode(jpeg)
    scores = []
    for row in candidates:
        vector = row["photo_embedding"]
        if vector is None:
            vector = encoder.encode(download_photo(db, row["photo_path"]))
            db.table("listings").update({"photo_embedding": vector}).eq("id", row["id"]).execute()
        scores.append((row["id"], similarity(query, vector)))
    return top_three(scores, threshold), max(score for _, score in scores)
