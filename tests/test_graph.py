# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Pruebas del cliente de Graph con un 'opener' falso, sin red."""

import email.message
import io
import json
import unittest
import urllib.error
import urllib.parse
from datetime import datetime, timezone

from antispam.graph import Graph, GraphError


class Answer(io.BytesIO):
    """A urlopen answer usable in 'with'."""


def http_error(code, body=b"", retry_after=None):
    headers = email.message.Message()
    if retry_after:
        headers["Retry-After"] = retry_after
    return urllib.error.HTTPError("https://x", code, "err", headers, io.BytesIO(body))


class GraphTest(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.answers = []
        self.slept = []
        self.forced = []

    def opener(self, req, timeout):
        self.requests.append(req)
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return Answer(json.dumps(a).encode())

    def token(self, force=False):
        self.forced.append(force)
        return "T2" if force else "T1"

    def graph(self):
        return Graph(self.token, opener=self.opener, sleep=self.slept.append)

    def test_messages_follow_pages(self):
        self.answers = [
            {"value": [{"id": "1"}], "@odata.nextLink": "https://graph.microsoft.com/v1.0/next"},
            {"value": [{"id": "2"}]},
        ]
        since = datetime(2026, 11, 1, tzinfo=timezone.utc)
        ids = [m["id"] for m in self.graph().messages("junkemail", since)]
        self.assertEqual(ids, ["1", "2"])
        first = urllib.parse.unquote(self.requests[0].full_url)
        self.assertIn("/me/mailFolders/junkemail/messages?", first)
        self.assertIn("receivedDateTime ge 2026-11-01T00:00:00Z", first)
        self.assertEqual(self.requests[1].full_url, "https://graph.microsoft.com/v1.0/next")
        self.assertEqual(self.requests[0].get_header("Authorization"), "Bearer T1")
        # Identificadores que no cambian al mover
        self.assertEqual(self.requests[0].get_header("Prefer"), 'IdType="ImmutableId"')
        self.assertNotIn("internetMessageHeaders", first)

    def test_no_date_filter_by_default(self):
        self.answers = [{"value": [{"id": "1"}]}]
        list(self.graph().messages("inbox"))
        url = urllib.parse.unquote(self.requests[0].full_url)
        self.assertNotIn("$filter", url)
        self.assertIn("$top=1000", url)

    def test_headers_when_asked(self):
        self.answers = [{"value": []}]
        list(self.graph().messages("inbox", headers=True))
        url = urllib.parse.unquote(self.requests[0].full_url)
        self.assertIn("internetMessageHeaders", url)
        self.assertIn("$top=100&", url + "&")

    def test_headers_of_one(self):
        self.answers = [{"internetMessageHeaders": [{"name": "List-Id", "value": "x"}]}]
        self.assertEqual(self.graph().headers("M")[0]["name"], "List-Id")
        self.assertTrue(self.requests[0].full_url.endswith(
            "/me/messages/M?$select=internetMessageHeaders"))

    def test_find(self):
        self.answers = [{"value": [{"id": "F"}]}, {"value": []}]
        self.assertEqual(self.graph().find("deleteditems", "<a'b@x>"), "F")
        url = urllib.parse.unquote(self.requests[0].full_url)
        self.assertIn("internetMessageId eq '<a''b@x>'", url)
        self.assertIsNone(self.graph().find("deleteditems", "<none@x>"))

    def test_move(self):
        self.answers = [{"id": "new"}]
        self.assertEqual(self.graph().move("A/B="), "new")
        req = self.requests[0]
        self.assertEqual(req.get_method(), "POST")
        self.assertTrue(req.full_url.endswith("/me/messages/A%2FB%3D/move"))
        self.assertEqual(json.loads(req.data), {"destinationId": "deleteditems"})

    def test_mark_read(self):
        self.answers = [{"id": "A"}]
        self.graph().mark_read("A/B=")
        req = self.requests[0]
        self.assertEqual(req.get_method(), "PATCH")
        self.assertTrue(req.full_url.endswith("/me/messages/A%2FB%3D"))
        self.assertEqual(json.loads(req.data), {"isRead": True})

    def test_waits_when_throttled(self):
        self.answers = [http_error(429, retry_after="7"), http_error(503), {"ok": 1}]
        self.assertEqual(self.graph().request("GET", "/me"), {"ok": 1})
        self.assertEqual(self.slept, [7, 2])

    def test_refreshes_token_once_on_401(self):
        self.answers = [http_error(401), {"ok": 1}]
        self.graph().request("GET", "/me")
        self.assertEqual(self.forced, [False, True])
        self.answers = [http_error(401), http_error(401)]
        with self.assertRaises(GraphError):
            self.graph().request("GET", "/me")

    def test_error_message(self):
        body = json.dumps({"error": {"code": "ErrorAccessDenied",
                                     "message": "Access is denied."}}).encode()
        self.answers = [http_error(403, body)]
        with self.assertRaisesRegex(GraphError, "403: Access is denied."):
            self.graph().request("GET", "/me")


if __name__ == "__main__":
    unittest.main()
