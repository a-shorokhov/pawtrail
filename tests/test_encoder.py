from threading import Event

import pytest

from app import encoder


def test_timeout_keeps_worker_busy(monkeypatch: pytest.MonkeyPatch) -> None:
    release = Event()

    def wait(_: bytes) -> list[float]:
        release.wait(5)
        return []

    monkeypatch.setattr(encoder, "_encode", wait)
    try:
        with pytest.raises(encoder.Unavailable, match="timeout"):
            encoder.encode(b"", timeout=0.01)
        with pytest.raises(encoder.Unavailable, match="busy"):
            encoder.encode(b"")
    finally:
        release.set()
        encoder._worker.submit(lambda: None).result(timeout=2)


def test_failed_model(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_: bytes) -> list[float]:
        raise ValueError

    monkeypatch.setattr(encoder, "_encode", fail)
    with pytest.raises(encoder.Unavailable, match="model"):
        encoder.encode(b"")
