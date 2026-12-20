import logging
import secrets
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from supabase import Client

from app import encoder, matcher
from app.access_log import PrivatePathFilter
from app.db import get_db, log_event
from app.storage import download_photo, uploaded_photo
from app.submissions import guard
from app.views import templates, wants_html
from app.witness import checked_time, read_photo, report_opened, router

ROOT = Path(__file__).parent
logging.getLogger("uvicorn.access").addFilter(PrivatePathFilter())
app = FastAPI(title="Где видели питомца", redirect_slashes=False)
app.include_router(router)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


Database = Annotated[Client, Depends(get_db)]


@app.middleware("http")
async def protect_private_routes(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    path = request.scope["path"]
    try:
        response = await call_next(request)
    except Exception:
        # Never pass database URLs, request bodies or exception details to the client/log.
        logging.getLogger(__name__).error("Ошибка обработки запроса")
        response = JSONResponse({"detail": "Сервис временно недоступен. Повторите позже."}, 503)
    if path == "/listings" and request.method == "GET" and wants_html(request):
        if response.status_code in (422, 503):
            response = templates.TemplateResponse(
                request, "catalog.html", {"error": response.status_code},
                status_code=response.status_code, headers={"Vary": "Accept"},
            )
    if path.startswith("/manage/") or path == "/listings":
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    labels = {
        "photo": "Выберите фото.",
        "verdict": "Выберите possible или not_mine.",
        "species": "Выберите кошку или собаку.",
        "description": "Укажите приметы.",
        "area_lat": "Отметьте точку пропажи на карте.",
        "area_lng": "Отметьте точку пропажи на карте.",
        "lat": "Укажите точку встречи.",
        "lng": "Укажите точку встречи.",
        "seen_at": "Проверьте дату и время.",
    }
    field = str(exc.errors()[0]["loc"][-1])
    return JSONResponse(
        {
            "detail": labels.get(field, "Проверьте введённые данные."),
            "field": field if field in labels else None,
        },
        422,
    )


PAGE_SIZE = 12


@app.get("/listings", response_model=dict[str, Any])
def browse_listings(
    request: Request,
    response: Response,
    db: Database,
    species: Literal["cat", "dog"] | None = None,
    page: Annotated[int, Query(ge=1, le=1000000)] = 1,
) -> dict[str, Any] | Response:
    offset = (page - 1) * PAGE_SIZE
    query = (
        db.table("listings").select("public_slug,species,title,description").eq("status", "active")
    )
    if species:
        query = query.eq("species", species)
    # Supabase ranges include the end. One extra row tells us whether to offer Next.
    rows = query.order("id", desc=True).range(offset, offset + PAGE_SIZE).execute().data
    items = [
        {
            "species": row["species"],
            "title": row["title"],
            "description": row["description"],
            "public_url": f"/p/{row['public_slug']}",
            "photo_url": f"/p/{row['public_slug']}/photo",
        }
        for row in rows[:PAGE_SIZE]
    ]
    data = {"items": items, "page": page, "has_more": len(rows) > PAGE_SIZE}
    if wants_html(request):
        return templates.TemplateResponse(
            request, "catalog.html", {**data, "species": species}, headers={"Vary": "Accept"}
        )
    response.headers["Vary"] = "Accept"
    return data


@app.post("/listings", status_code=201, dependencies=[Depends(guard)])
def create_listing(
    db: Database,
    species: Annotated[Literal["cat", "dog"], Form()],
    description: Annotated[str, Form()],
    area_lat: Annotated[float, Form(ge=-90, le=90)],
    area_lng: Annotated[float, Form(ge=-180, le=180)],
    photo: UploadFile,
    title: Annotated[str, Form()] = "",
    lost_at: Annotated[str, Form()] = "",
) -> dict[str, str]:
    lost = checked_time(lost_at) if lost_at else None
    if not description.strip():
        raise HTTPException(422, "Укажите приметы.")
    jpeg = read_photo(photo)
    try:
        embedding = encoder.encode(jpeg)
    except encoder.Unavailable:
        embedding = None
    slug = secrets.token_urlsafe(12)
    token = secrets.token_urlsafe(24)
    with uploaded_photo(db, jpeg) as key:
        result = (
            db.table("listings")
            .insert(
                {
                    "species": species,
                    "title": title.strip() or None,
                    "description": description.strip(),
                    "area_lat": area_lat,
                    "area_lng": area_lng,
                    "photo_path": key,
                    "photo_embedding": embedding,
                    "public_slug": slug,
                    "owner_token": token,
                    "search_radius_km": 5.0,
                    "lost_at": lost,
                }
            )
            .execute()
        )
    log_event(
        db,
        "listing_created",
        listing_id=result.data[0]["id"],
        species=species,
        search_radius_km=5.0,
    )
    links = {"public_url": f"/p/{slug}", "manage_url": f"/manage/{token}"}
    if lost:
        try:
            if embedding is None:
                raise encoder.Unavailable("model")
            matcher.match_recent(db, result.data[0])
        except Exception:
            # Publication is committed. Never lose the private URL or delete its photo.
            logging.getLogger(__name__).warning("Проверка прошлых наблюдений не завершена")
            links["message"] = "Объявление создано. Не удалось проверить все ранние фото."
    return links


def owned_listing(db: Client, token: str) -> dict[str, Any]:
    rows = (
        db.table("listings")
        .select("id,public_slug,title,species,description,status,area_lat,area_lng")
        .eq("owner_token", token)
        .limit(1)
        .execute()
        .data
    )
    if not rows:
        raise HTTPException(404, "Страница не найдена")
    return rows[0]


@app.get("/manage/{owner_token}", response_model=dict[str, Any])
def manage(
    request: Request, response: Response, owner_token: str, db: Database, refresh: bool = False
) -> dict[str, Any] | Response:
    listing = owned_listing(db, owner_token)
    rows = (
        db.table("sightings")
        .select("id,lat,lng,seen_at,seen_at_approx,location_note,comment,contact,photo_path")
        .eq("listing_id", listing["id"])
        .eq("source_type", "direct_link")
        .order("seen_at", desc=True)
        .execute()
        .data
    )
    for row in rows:
        row["has_photo"] = bool(row.pop("photo_path"))
    matches = (
        db.table("match_suggestions")
        .select(
            "id,owner_verdict,sighting:sightings!inner(id,lat,lng,seen_at,seen_at_approx,"
            "location_note,comment,contact)"
        )
        .eq("listing_id", listing["id"])
        .eq("sighting.source_type", "homepage_ai")
        .order("id", desc=True)
        .execute()
        .data
    )
    if not refresh:
        log_event(
            db,
            "owner_map_opened",
            listing_id=listing["id"],
            sightings_count=len(rows),
            matches_count=len(matches),
        )
    if wants_html(request):
        timeline = rows + [
            dict(
                item["sighting"], match_id=item["id"], verdict=item["owner_verdict"], has_photo=True
            )
            for item in matches
        ]
        timeline.sort(key=lambda row: datetime.fromisoformat(row["seen_at"]), reverse=True)
        return templates.TemplateResponse(
            request,
            "feed.html" if refresh else "manage.html",
            {"listing": listing, "timeline": timeline},
            headers={"Vary": "Accept"},
        )
    response.headers["Vary"] = "Accept"
    return {"listing": listing, "sightings": rows, "matches": matches}


@app.get(
    "/manage/{owner_token}/sightings/{sighting_id}/photo",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}}},
)
def private_photo(owner_token: str, sighting_id: int, db: Database) -> Response:
    listing = owned_listing(db, owner_token)
    rows = (
        db.table("sightings")
        .select("photo_path")
        .eq("listing_id", listing["id"])
        .eq("source_type", "direct_link")
        .eq("id", sighting_id)
        .limit(1)
        .execute()
        .data
    )
    if not rows:
        links = (
            db.table("match_suggestions")
            .select("sighting:sightings!inner(photo_path)")
            .eq("listing_id", listing["id"])
            .eq("sighting_id", sighting_id)
            .eq("sighting.source_type", "homepage_ai")
            .limit(1)
            .execute()
            .data
        )
        rows = [link["sighting"] for link in links]
    if not rows or not rows[0]["photo_path"]:
        raise HTTPException(404, "Фото не найдено")
    return Response(download_photo(db, rows[0]["photo_path"]), media_type="image/jpeg")


@app.post("/manage/{owner_token}/close")
def close_listing(owner_token: str, db: Database) -> dict[str, str]:
    listing = owned_listing(db, owner_token)
    db.table("listings").update({"status": "closed"}).eq("id", listing["id"]).execute()
    return {"status": "closed"}


@app.post("/manage/{owner_token}/matches/{match_id}")
def verdict(
    owner_token: str,
    match_id: int,
    db: Database,
    verdict: Annotated[Literal["possible", "not_mine"], Form()],
) -> dict[str, str]:
    listing = owned_listing(db, owner_token)
    updated = (
        db.table("match_suggestions")
        .update({"owner_verdict": verdict})
        .eq("listing_id", listing["id"])
        .eq("id", match_id)
        .execute()
        .data
    )
    if not updated:
        raise HTTPException(404, "Совпадение не найдено")
    log_event(db, "match_verdict_set", listing_id=listing["id"], match_id=match_id, verdict=verdict)
    return {"owner_verdict": verdict}


@app.get("/", include_in_schema=False)
def home(request: Request) -> Response:
    return templates.TemplateResponse(request, "index.html")


@app.get("/listings/new", include_in_schema=False)
def new_listing(request: Request) -> Response:
    return templates.TemplateResponse(request, "create.html")


@app.get("/report", dependencies=[Depends(report_opened)], include_in_schema=False)
def report(request: Request) -> Response:
    return templates.TemplateResponse(request, "report_found.html")


@app.exception_handler(404)
async def not_found(request: Request, exc: HTTPException) -> Response:
    if wants_html(request):
        message = (
            "Объявление не найдено" if request.url.path.startswith("/p/") else "Страница не найдена"
        )
        return templates.TemplateResponse(
            request, "not_found.html", {"message": message}, status_code=404
        )
    return JSONResponse({"detail": exc.detail}, status_code=404)
