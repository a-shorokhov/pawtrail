"""Run python -m spikes.download_model before starting the API."""

import hashlib
import subprocess
from pathlib import Path

from app.encoder import REVISION

FILES = {
    "config.json": "1809f83e3bdb1609a501a610ad4a742f4fd8ae44d72ca4aa0df52d1f2ac8628d",
    "model.safetensors": "ae1e99fcefd534ed978cdeb8326f08030c96e28b7a81ffcbc98a857c84d14be1",
    "preprocessor_config.json": "14e780d86fa1861f8751f868d7f45425b5feb55c38ca26f152ca5097ab30f828",
}


def main() -> None:
    folder = Path("data/dino")
    folder.mkdir(parents=True, exist_ok=True)
    for name, digest in FILES.items():
        dest = folder / name
        if dest.exists() and hashlib.file_digest(dest.open("rb"), "sha256").hexdigest() == digest:
            continue
        part = dest.with_suffix(".part")
        url = f"https://huggingface.co/facebook/dinov2-small/resolve/{REVISION}/{name}"
        subprocess.run(["curl", "-fsSL", "--retry", "3", url, "-o", str(part)], check=True)
        with part.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != digest:
                raise ValueError(f"Unexpected checksum for {name}")
        part.replace(dest)


if __name__ == "__main__":
    main()
