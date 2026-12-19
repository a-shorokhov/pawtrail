"""Protect private links before Uvicorn formats the request line."""

import logging
from urllib.parse import unquote


class PrivatePathFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) == 5:
            client, method, target, version, status = args
            path = str(target).partition("?")[0]
            if unquote(path).startswith("/manage/"):
                path = "/manage/<redacted>"
            record.args = (client, method, path, version, status)
        return True
