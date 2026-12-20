import logging
from contextlib import nullcontext
from datetime import UTC, datetime
from time import perf_counter
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response, UploadFile
from postgrest.exceptions import APIError
from supabase import Client

from app import encoder, matcher
from app.db import get_db, log_event
from app.storage import InvalidPhoto, download_photo, prepare_photo, uploaded_photo
from app.submissions import guard
from app.views import templates, wants_html

router = APIRouter()
Database = Annotated[Client, Depends(get_db)]
CLOSED = "Питомец найден, сбор наблюдений закрыт"


def public_listing(db: Client, slug: str) -> dict[str, Any]:
    rows = (
        db.table("listings")
        .select("id,status,species,title,description,area_lat,area_lng,photo_path")
        .eq("public_slug", slug)
        .limit(1)
        .execute()
        .data
    )
    if not rows:
        raise HTTPException(404, "Объявление не найдено")
    return rows[0]


@router.get("/p/{public_slug}", response_model=dict[str, Any])
def card(
    request: Request, response: Response, public_slug: str, db: Database
) -> dict[str, Any] | Response:
    headers = {"Vary": "Accept", "Cache-Control": "no-store"}
    data = card_data(db, public_slug)
    if wants_html(request):
        return templates.TemplateResponse(
            request, "public_listing.html", {"listing": data}, headers=headers
        )
    response.headers.update(headers)
    return data


def card_data(db: Client, public_slug: str) -> dict[str, Any]:
    row = public_listing(db, public_slug)
    if row["status"] != "active":
        return {"status": "closed", "message": CLOSED}
    log_event(db, "sighting_form_opened", source_type="direct_link", listing_id=row["id"])
    return {
        "status": "active",
        "species": row["species"],
        "title": row["title"],
        "description": row["description"],
        "photo_url": f"/p/{public_slug}/photo",
        "area_lat": round(row["area_lat"], 2),
        "area_lng": round(row["area_lng"], 2),
    }


@router.get(
    "/p/{public_slug}/photo",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}}},
)
def cover(public_slug: str, db: Database) -> Response:
    row = public_listing(db, public_slug)
    if row["status"] != "active":
        raise HTTPException(404, "Фото не найдено")
    return Response(download_photo(db, row["photo_path"]), media_type="image/jpeg")


def checked_time(seen_at: str) -> str:
    try:
        when = datetime.fromisoformat(seen_at)
        if when.tzinfo is None or when.astimezone(UTC) > datetime.now(UTC):
            raise ValueError
    except (ValueError, OverflowError) as exc:
        raise HTTPException(422, "Укажите дату и время с часовым поясом, не в будущем.") from exc
    return when.isoformat()


def observation(
    lat: Annotated[float, Form(ge=-90, le=90)],
    lng: Annotated[float, Form(ge=-180, le=180)],
    seen_at: Annotated[str, Form(description="ISO 8601, например 2025-01-01T18:59:00+03:00")],
    seen_at_approx: Annotated[bool, Form()] = False,
    location_note: Annotated[str, Form()] = "",
    contact: Annotated[str, Form()] = "",
    comment: Annotated[str, Form()] = "",
) -> dict[str, Any]:
    return dict(
        lat=lat,
        lng=lng,
        seen_at=checked_time(seen_at),
        seen_at_approx=seen_at_approx,
        location_note=location_note.strip() or None,
        contact=contact.strip() or None,
        comment=comment.strip() or None,
    )


Observation = Annotated[dict[str, Any], Depends(observation)]


def read_photo(photo: UploadFile) -> bytes:
    try:
        return prepare_photo(photo.file)
    except InvalidPhoto as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/p/{public_slug}/sightings", status_code=201, dependencies=[Depends(guard)])
def report_direct(
    public_slug: str, db: Database, fields: Observation, photo: UploadFile | None = None
) -> dict[str, str]:
    row = public_listing(db, public_slug)
    if row["status"] != "active":
        raise HTTPException(409, CLOSED)
    upload = uploaded_photo(db, read_photo(photo)) if photo else nullcontext(None)
    try:
        with upload as key:
            saved = (
                db.table("sightings")
                .insert(
                    {
                        **fields,
                        "photo_path": key,
                        "source_type": "direct_link",
                        "species": row["species"],
                        "listing_id": row["id"],
                    }
                )
                .execute()
                .data[0]
            )
    except APIError as exc:
        if exc.code == "23514" and exc.message == "Listing unavailable":
            raise HTTPException(409, CLOSED) from exc
        raise
    log_event(
        db,
        "sighting_submitted",
        sighting_id=saved["id"],
        source_type="direct_link",
        species=row["species"],
        has_photo=bool(photo),
        seen_at_approx=fields["seen_at_approx"],
    )
    return {"message": "Наблюдение передано владельцу"}


@router.post("/sightings/photo", status_code=201, dependencies=[Depends(guard)])
def report_photo(
    db: Database,
    fields: Observation,
    species: Annotated[Literal["cat", "dog"], Form()],
    photo: UploadFile,
    allow_future: Annotated[bool, Form()] = False,
) -> dict[str, str]:
    jpeg = read_photo(photo)
    start = perf_counter()
    count = 0

    def nearby() -> list[dict[str, Any]]:
        return matcher.nearby(db, species, fields["lat"], fields["lng"], fields["seen_at"])

    try:
        candidates = nearby()
        vector = encoder.encode(jpeg) if allow_future else None
        count = len(candidates)
        selected, score = matcher.match(db, candidates, jpeg, vector)
        with uploaded_photo(db, jpeg) as key:
            saved = (
                db.rpc(
                    "submit_photo",
                    {
                        "report": {
                            **fields,
                            "species": species,
                            "photo_path": key,
                            "allow_future": allow_future,
                            "photo_embedding": vector,
                        },
                        "candidates": [{"id": i, "score": s} for i, s in selected],
                    },
                )
                .execute()
                .data
            )
    except Exception as exc:
        error = str(exc) if isinstance(exc, encoder.Unavailable) else "unavailable"
        log_event(
            db,
            "ai_match_evaluated",
            species=species,
            sighting_id=None,
            geo_candidates_count=count,
            matched_listing_ids=[],
            top_score=None,
            latency_ms=round((perf_counter() - start) * 1000),
            error=error,
        )
        raise HTTPException(
            503, "Сравнение временно недоступно. Повторите отправку позже."
        ) from exc

    ids = saved["matched_listing_ids"]
    # Cover listings committed between the initial scan and the report commit.
    if vector is not None and len(ids) < 3:
        try:
            checked = {r["id"] for r in candidates}
            fresh = [r for r in nearby() if r["id"] not in checked and r["lost_at"]]
            extra, _ = matcher.match(db, fresh, jpeg, vector)
            for lid, value in extra:
                if matcher.suggest(db, lid, saved["sighting_id"], value):
                    ids.append(lid)
        except Exception:
            logging.getLogger(__name__).warning("Не удалось перепроверить новые объявления")
    elapsed = round((perf_counter() - start) * 1000)
    log_event(
        db,
        "sighting_submitted",
        sighting_id=saved["sighting_id"],
        source_type="homepage_ai",
        species=species,
        has_photo=True,
        seen_at_approx=fields["seen_at_approx"],
    )
    log_event(
        db,
        "ai_match_evaluated",
        sighting_id=saved["sighting_id"],
        species=species,
        geo_candidates_count=count,
        matched_listing_ids=ids,
        top_score=score,
        latency_ms=elapsed,
        error=None,
    )
    if ids:
        return {"status": "matched", "message": "Наблюдение передано владельцам"}
    return {"status": "empty", "message": "Среди активных объявлений совпадений пока не найдено"}


def report_opened(db: Database) -> None:
    log_event(db, "sighting_form_opened", source_type="homepage_ai", listing_id=None)
