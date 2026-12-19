from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app import encoder, matcher
from tests.test_p1_api import publish


def test_radius_and_ranking() -> None:
    assert matcher.distance_km(0, 0, 0.018, 0) == pytest.approx(2, abs=0.01)
    assert matcher.distance_km(0, 0, 0.081, 0) > 5
    assert matcher.distance_km(0, -179.99, 0, 179.99) < 5
    assert matcher.top_three([(1, 0.7), (2, 0.9), (3, 0.8), (4, 0.95), (5, 0.85)], 0.7) == [
        (4, 0.95),
        (2, 0.9),
        (5, 0.85),
    ]
    assert not matcher.top_three([(1, 0.7)], 0.7)


def test_backfill(
    api: TestClient, photo: bytes, tables: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(_: bytes) -> list[float]:
        raise encoder.Unavailable

    with monkeypatch.context() as m:
        m.setattr(encoder, "encode", fail)
        publish(api, photo)
    assert tables["listings"][0]["photo_embedding"] is None
    publish(api, photo, "dog")
    assert len(tables["listings"][1]["photo_embedding"]) == 384
    monkeypatch.setenv("MATCH_THRESHOLD", "0.5")
    db = Mock()
    matches, score = matcher.match(db, tables["listings"][:1], photo)
    assert matches == [(1, 1)] and score == 1
    db.table.return_value.update.assert_called_once()


def test_no_threshold(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MATCH_THRESHOLD", raising=False)
    assert matcher.match(Mock(), [], b"") == ([], None)
    with pytest.raises(encoder.Unavailable, match="threshold"):
        matcher.match(Mock(), [{}], b"")
