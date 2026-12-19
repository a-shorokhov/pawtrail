"""Rebuild two animal-disjoint local samples. Run from repository root."""

import hashlib
import json
import subprocess
from collections import defaultdict
from io import BytesIO
from pathlib import Path
from urllib.parse import quote
from zipfile import ZipFile, is_zipfile

from PIL import Image

DATA = Path("data")
KAGGLE = "https://api.kaggle.com/v1/datasets/"
CATS = "timost1234/cat-individuals"
DOGS = "https://data.mendeley.com/public-api/zip/v5j6m8dzhv/download/1"


def fetch(url: str, dest: Path) -> Path:
    if not dest.exists():
        part = dest.with_suffix(".part")
        subprocess.run(
            ["curl", "-fsSL", "--retry", "3", "--max-time", "120", url, "-o", str(part)], check=True
        )
        part.replace(dest)
    return dest


def cats() -> dict[str, list[str]]:
    groups = defaultdict(list)
    token = ""
    for page in range(20):
        url = f"{KAGGLE}list/{CATS}?pageSize=1000" + token
        batch = json.loads(fetch(url, DATA / f"cat-page-{page}.json").read_bytes())
        for item in batch["datasetFiles"]:
            name = item["name"]
            if name.lower().endswith((".jpg", ".jpeg", ".png")):
                groups[Path(name).parent.name].append(name)
        if len(groups) > 75 or not batch.get("nextPageToken"):
            break
        token = "&pageToken=" + quote(batch["nextPageToken"], safe="")
    return {k: [v[0], v[-1]] for k, v in sorted(groups.items()) if len(v) > 1}


def dogs(archive: ZipFile) -> dict[str, list[str]]:
    parts = {}
    for folder in ("gallery", "query"):
        parts[folder] = {
            Path(f).name.split("_")[0]: f
            for f in sorted(archive.namelist())
            if f"/{folder}/" in f and f.endswith(".jpg")
        }
    return {
        k: [parts["gallery"][k], parts["query"][k]]
        for k in sorted(parts["gallery"], key=int)
        if k in parts["query"]
    }


# Visually chosen distractors by coat only. Do not select by embedding scores.
EXTRA = {
    "dog": (
        [6, 28, 174, 15, 22, 33, 19, 45, 126, 130, 65, 136],
        [68, 127, 122, 56, 70, 27, 82, 108, 110, 63, 96, 131],
    ),
    "cat": (
        [31, 37, 36, 42, 35, 38, 43, 34, 45, 46, 50, 51],
        [49, 55, 60, 39, 57, 62, 59, 63, 65, 52, 64, 58],
    ),
}


def main() -> None:
    DATA.mkdir(exist_ok=True)
    with ZipFile(fetch(DOGS, DATA / "mpdd.zip")) as outer:
        blob = outer.read("Multi-pose dog dataset/MPDD.zip")
    if (
        hashlib.sha256(blob).hexdigest()
        != "6c800c1b4aa67629544dec7444dee85bc57781abde1ae1d077ea9ef1804284cd"
    ):
        raise ValueError("Unexpected MPDD archive")
    rows = []
    with ZipFile(BytesIO(blob)) as archive:
        for species, groups in (("dog", dogs(archive)), ("cat", cats())):
            if len(groups) < 30:
                raise ValueError("Need at least 30 animals per species")
            samples = list(groups.items())[:30]
            for group in EXTRA[species]:
                for n in group:
                    if species == "dog":
                        filename = next(
                            f
                            for f in sorted(archive.namelist())
                            if f.startswith(f"MPDD/pytorch/train/{n}_")
                        )
                        samples.append((str(n), [filename, ""]))
                    else:
                        samples.append((f"{n:04}", groups[f"{n:04}"]))
            for i, (ident, names) in enumerate(samples):
                split = "calibration" if i < 15 else "control"
                slot = i % 15
                if i >= 30:
                    split = "calibration" if i < 42 else "control"
                    slot = 9
                for role, name in zip(("gallery", "query"), names, strict=True):
                    if (role == "gallery" and slot >= 10) or (role == "query" and 5 <= slot < 10):
                        continue
                    dest = DATA / split / species / role / Path(name).name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    if species == "dog":
                        dest.write_bytes(archive.read(name))
                    else:
                        fetch(f"{KAGGLE}download/{CATS}/" + quote(name, safe=""), dest)
                    if is_zipfile(dest):
                        with ZipFile(dest) as single:
                            payload = single.read(dest.name)
                        dest.write_bytes(payload)
                    with Image.open(dest) as image:
                        image.verify()
                    rows.append(
                        dict(
                            split=split,
                            species=species,
                            role=role,
                            animal=ident,
                            path=str(dest),
                            source=name,
                            sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),
                        )
                    )
    if len({r["sha256"] for r in rows}) != 128:
        raise ValueError("Duplicate images")
    (DATA / "samples.json").write_text(json.dumps(rows, indent=2))
    print("128 photos, 108 animals")


if __name__ == "__main__":
    main()
