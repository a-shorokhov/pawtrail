import os
from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates


def map_defaults(request: Request) -> dict[str, object]:
    return {
        "map_lat": float(os.getenv("DEFAULT_MAP_LAT", "55.751244")),
        "map_lng": float(os.getenv("DEFAULT_MAP_LNG", "37.618423")),
        "map_zoom": int(os.getenv("DEFAULT_MAP_ZOOM", "12")),
    }


templates = Jinja2Templates(
    directory=Path(__file__).parent / "templates", context_processors=[map_defaults]
)


def wants_html(request: Request) -> bool:
    for item in request.headers.get("accept", "").lower().split(","):
        media, *params = item.split(";")
        if media.strip() == "text/html":
            return not any(p.strip() in {"q=0", "q=0.0", "q=0.00", "q=0.000"} for p in params)
    return False
