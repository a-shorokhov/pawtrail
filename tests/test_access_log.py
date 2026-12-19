import logging
import unittest

from app.access_log import PrivatePathFilter


class AccessLogTest(unittest.TestCase):
    def test_mask_private_links_and_strip_query(self) -> None:
        for path, expected in [
            ("/manage/key", "/manage/<redacted>"),
            ("/manage/key/sightings/1/photo", "/manage/<redacted>"),
            ("/%6Danage%2Fkey/close", "/manage/<redacted>"),
            ("/p/abc?contact=private", "/p/abc"),
        ]:
            with self.subTest(path=path):
                args = ("client", "GET", path, "1.1", 200)
                record = logging.LogRecord(
                    "uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d', args, None
                )
                self.assertTrue(PrivatePathFilter().filter(record))
                self.assertEqual(record.getMessage(), f'client - "GET {expected} HTTP/1.1" 200')
