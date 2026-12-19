import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.access_log import PrivatePathFilter

ROOT = Path(__file__).parent
logging.getLogger("uvicorn.access").addFilter(PrivatePathFilter())
app = FastAPI(title="Где видели питомца", redirect_slashes=False)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
templates = Jinja2Templates(directory=ROOT / "templates")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
