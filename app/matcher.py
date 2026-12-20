import math
import os
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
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


def nearby(db: Client, species: str, lat: float, lng: float, seen_at: str) -> list[dict[str, Any]]:
    result = []
    offset = 0
    while True:
        rows = (
            db.table("listings")
            .select("id,area_lat,area_lng,lost_at,photo_path,photo_embedding")
            .eq("species", species)
            .eq("status", "active")
            .order("id")
            .range(offset, offset + 99)
            .execute()
            .data
        )
        result.extend(
            r
            for r in rows
            if (
                not r["lost_at"]
                or datetime.fromisoformat(r["lost_at"]) <= datetime.fromisoformat(seen_at)
            )
            and distance_km(lat, lng, r["area_lat"], r["area_lng"]) <= 5
        )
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


def threshold_value() -> float:
    try:
        threshold = float(os.getenv("MATCH_THRESHOLD", ""))
    except ValueError as exc:
        raise Unavailable("threshold") from exc
    if not -1 <= threshold <= 1:
        raise Unavailable("threshold")
    return threshold


def match(
    db: Client, candidates: list[dict[str, Any]], jpeg: bytes, vector: list[float] | None = None
) -> tuple[list[tuple[int, float]], float | None]:
    if not candidates:
        return [], None
    threshold = threshold_value()
    query = vector if vector is not None else encoder.encode(jpeg)
    scores = []
    for row in candidates:
        vector = row["photo_embedding"]
        if vector is None:
            vector = encoder.encode(download_photo(db, row["photo_path"]))
            db.table("listings").update({"photo_embedding": vector}).eq("id", row["id"]).execute()
        scores.append((row["id"], similarity(query, vector)))
    return top_three(scores, threshold), max(score for _, score in scores)


def suggest(db: Client, listing_id: int, sighting_id: int, score: float) -> bool:
    return (
        db.rpc(
            "suggest_recent",
            {
                "target": listing_id,
                "observation": sighting_id,
                "score": score,
            },
        )
        .execute()
        .data
    )


def match_recent(db: Client, listing: dict[str, Any]) -> None:
    if not listing["photo_embedding"] or not listing["lost_at"]:
        return
    since = max(datetime.now(UTC) - timedelta(days=7), datetime.fromisoformat(listing["lost_at"]))
    offset = 0
    while True:
        rows = (
            db.table("sightings")
            .select("id,lat,lng,photo_embedding")
            .eq("source_type", "homepage_ai")
            .eq("species", listing["species"])
            .eq("allow_future", True)
            .gte("seen_at", since.isoformat())
            .order("id")
            .range(offset, offset + 99)
            .execute()
            .data
        )
        for row in rows:
            if distance_km(listing["area_lat"], listing["area_lng"], row["lat"], row["lng"]) > 5:
                continue
            score = similarity(listing["photo_embedding"], row["photo_embedding"])
            if score > threshold_value():
                suggest(db, listing["id"], row["id"], score)
        if len(rows) < 100:
            return
        offset += len(rows)
