"""Short-lived guards for the single Uvicorn process specified in ADR-03."""

from collections import deque
from collections.abc import AsyncIterator
from time import monotonic
from typing import Annotated
from uuid import UUID

from fastapi import Header, HTTPException, Request

_attempts: dict[str, deque[float]] = {}
_submissions: dict[tuple[str, UUID], float] = {}


async def guard(
    request: Request, idempotency_key: Annotated[UUID | None, Header()] = None
) -> AsyncIterator[None]:
    # Access is serialized on the event loop, with no awaits during check and insert.
    now = monotonic()
    host = request.client.host if request.client else "unknown"
    for ip in list(_attempts):
        if _attempts[ip][-1] <= now - 60:
            del _attempts[ip]
    recent = _attempts.setdefault(host, deque())
    while recent and recent[0] <= now - 60:
        recent.popleft()
    if len(recent) >= 30:
        raise HTTPException(
            429, "Слишком много отправок. Подождите минуту.", headers={"Retry-After": "60"}
        )
    recent.append(now)
    if idempotency_key is None:
        yield
        return
    for existing, expiry in list(_submissions.items()):
        if expiry <= now:
            del _submissions[existing]
    key = (request.url.path, idempotency_key)
    if key in _submissions:
        raise HTTPException(409, "Эта форма уже отправлена или обрабатывается.")
    _submissions[key] = float("inf")
    success = False
    try:
        yield
        success = True
    finally:
        if success:
            _submissions[key] = monotonic() + 300
        else:
            _submissions.pop(key, None)
