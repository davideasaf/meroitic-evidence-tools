"""Synthetic provider responses. No network or account needed."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
import unittest
from unittest.mock import patch

from packages.evidence import discover as d


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        factory = patch.object(d, "HTTPSConnection")
        self.factory = factory.start()
        self.addCleanup(factory.stop)
        env = patch.dict(d.os.environ, {"EXA_API_KEY": "fixture-only"})
        env.start()
        self.addCleanup(env.stop)
        self.conn = self.factory.return_value
        self.response = self.conn.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = b'{"results":[]}'

    def test_request_and_unverified_results(self):
        self.response.read.return_value = json.dumps({"results": [
            {"url": "https://example.org/a", "author": "Example", "title": "A",
             "publishedDate": "2026", "text": "discard", "status": "verified"},
            {"url": "https://example.org/a"}, {"url": "https://example.org/b"},
        ]}).encode()
        output = d.discover("example script", 2)
        self.factory.assert_called_once_with("api.exa.ai", timeout=20)
        self.conn.request.assert_called_once()
        args, kwargs = self.conn.request.call_args
        self.assertEqual(args, ("POST", "/search"))
        self.assertEqual(kwargs["headers"]["x-api-key"], "fixture-only")
        self.assertEqual(json.loads(kwargs["body"]), {
            "query": "Scholarly papers and academic publications about example script",
            "type": "auto", "numResults": 2})
        first, second = output["candidates"]
        self.assertEqual(first, {"title": "A", "author": "Example", "published_date": "2026",
                                 "url": "https://example.org/a", "status": "unverified"})
        self.assertIsNone(second["author"])
        self.assertNotIn("fixture-only", json.dumps(output))

    def test_demo_never_calls_exa(self):
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(d.main(["--demo"]), 0)
        self.assertEqual(len(json.loads(out.getvalue())["candidates"]), 2)
        self.factory.assert_not_called()

    def test_invalid_requests_never_connect(self):
        for topic, limit in [("", 1), ("a", 0), ("a", 11), ("a", True)]:
            with self.assertRaises(d.DiscoveryError):
                d.discover(topic, limit)
        del d.os.environ["EXA_API_KEY"]
        with self.assertRaises(d.DiscoveryError):
            d.discover("example")
        self.factory.assert_not_called()

    def test_errors_redact_key_and_do_not_retry(self):
        self.response.status = 429
        with redirect_stderr(io.StringIO()) as err:
            self.assertEqual(d.main(["--live", "example"]), 1)
        self.assertIn("429", err.getvalue())
        self.assertNotIn("fixture-only", err.getvalue())
        self.conn.request.assert_called_once()
        self.conn.close.assert_called_once()
        self.response.read.assert_not_called()

    def test_malformed_results(self):
        self.response.read.return_value = b"not json"
        with self.assertRaises(d.DiscoveryError):
            d.discover("example")
        with self.assertRaises(d.DiscoveryError):
            d.candidates({"results": None})
        self.assertEqual(d.candidates({"results": [None, {}, {"url": "file:///local"},
                         {"url": "https://["}, {"url": "https://me@example.org"}]}), [])

    def test_empty_results(self):
        self.assertEqual(d.discover("example")["candidates"], [])
