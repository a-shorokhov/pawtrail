from unittest.mock import Mock

import pytest

from app import encoder, serve


def test_warmup_uses_jpeg(monkeypatch: pytest.MonkeyPatch) -> None:
    encode = Mock()
    monkeypatch.setattr(encoder, "encode", encode)
    serve.warmup()
    encode.assert_called_once()
    assert encode.call_args.args[0].startswith(b"\xff\xd8")
    assert encode.call_args.kwargs["timeout"] > 15


def test_warmup_failure_allows_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(encoder, "encode", Mock(side_effect=encoder.Unavailable("weights")))
    serve.warmup()
