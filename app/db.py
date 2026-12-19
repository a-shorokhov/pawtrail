import json
import logging
import os
from functools import lru_cache
from urllib.parse import urlsplit

from supabase import Client, create_client

# PostgREST filter URLs may contain private values.
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_db() -> Client:
    url = os.getenv("SUPABASE_URL", "")
    key = os.getenv("SUPABASE_SECRET_KEY")
    parsed = urlsplit(url)
    if not key or parsed.scheme != "https" or not parsed.hostname or parsed.port not in (443, None):
        raise RuntimeError("Настройте SUPABASE_URL (HTTPS) и SUPABASE_SECRET_KEY")
    return create_client(url, key)


EVENT_FIELDS = {
    "listing_created": {"listing_id", "species", "search_radius_km"},
    "sighting_form_opened": {"source_type", "listing_id"},
    "sighting_submitted": {
        "sighting_id",
        "source_type",
        "species",
        "has_photo",
        "seen_at_approx",
        "client_duration_ms",
        "client_validation_errors",
    },
    "owner_map_opened": {"listing_id", "sightings_count", "matches_count"},
    "ai_match_evaluated": {
        "sighting_id",
        "species",
        "geo_candidates_count",
        "matched_listing_ids",
        "top_score",
        "latency_ms",
        "error",
    },
    "match_verdict_set": {"match_id", "listing_id", "verdict"},
}


def log_event(db: Client, name: str, **fields: object) -> None:
    allowed = EVENT_FIELDS[name]
    payload = {}
    for key, value in fields.items():
        if key not in allowed:
            continue
        if key == "error":
            allowed_errors = (
                "busy",
                "timeout",
                "threshold",
                "model",
                "vector",
                "weights",
                "worker",
            )
            payload[key] = value if value in allowed_errors else ("unavailable" if value else None)
        elif key == "matched_listing_ids":
            if isinstance(value, list) and all(type(i) is int for i in value):
                payload[key] = value
        elif value is None or isinstance(value, (bool, int, float)):
            payload[key] = value
        elif isinstance(value, str) and value in {
            "cat",
            "dog",
            "direct_link",
            "homepage_ai",
            "possible",
            "not_mine",
            "pending",
        }:
            payload[key] = value
    try:
        db.table("events").insert(
            {"event_name": name, "payload_json": json.dumps(payload, allow_nan=False)}
        ).execute()
    except Exception:
        # A telemetry failure must not prompt a second submission.
        logger.warning("Не удалось записать событие %s", name)
