# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Pruebas del inicio de sesión, sin red: Entra lo imita una función."""

import stat
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from pathlib import Path

from antispam.auth import AuthError, Session


class Clock:
    """A fake time that moves only when someone sleeps."""

    def __init__(self):
        self.t = 1000.0

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s


class AuthTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.cache = Path(self.dir.name) / "state" / "token.json"
        self.clock = Clock()
        self.calls = []
        self.answers = []

    def tearDown(self):
        self.dir.cleanup()

    def post(self, url, data):
        self.calls.append((url, data))
        return self.answers.pop(0)

    def session(self):
        return Session("example.edu", "cid", self.cache, post=self.post,
                       sleep=self.clock.sleep, now=self.clock.now)

    def test_device_flow_waits_then_saves(self):
        self.answers = [
            {"device_code": "dc", "user_code": "ABC", "interval": 5,
             "expires_in": 900, "message": "Go and type ABC"},
            {"error": "authorization_pending"},
            {"error": "slow_down"},
            {"access_token": "AT", "refresh_token": "RT", "expires_in": 3600},
        ]
        said = []
        self.session().login_device(say=said.append)
        self.assertEqual(said, ["Go and type ABC"])
        self.assertIn("/example.edu/oauth2/v2.0/devicecode", self.calls[0][0])
        # El token queda guardado y solo lo puede leer el dueño
        mode = stat.S_IMODE(self.cache.stat().st_mode)
        self.assertEqual(mode, 0o600)
        self.assertEqual(self.session().token(), "AT")

    def test_device_flow_refused(self):
        self.answers = [
            {"device_code": "dc", "user_code": "ABC", "expires_in": 900},
            {"error": "access_denied", "error_description": "AADSTS65001: no consent\ntrace"},
        ]
        with self.assertRaisesRegex(AuthError, "AADSTS65001: no consent$"):
            self.session().login_device(say=lambda s: None)

    def test_device_code_expires(self):
        self.answers = [{"device_code": "dc", "user_code": "A", "expires_in": 10,
                         "interval": 5}] + [{"error": "authorization_pending"}] * 5
        with self.assertRaisesRegex(AuthError, "expired"):
            self.session().login_device(say=lambda s: None)

    def test_refresh_when_expired(self):
        self.session().save({"access_token": "old", "refresh_token": "RT1",
                             "expires_in": 3600})
        self.clock.t += 3600
        self.answers = [{"access_token": "new", "expires_in": 3600}]
        self.assertEqual(self.session().token(), "new")
        self.assertEqual(self.calls[0][1]["refresh_token"], "RT1")
        # Sin token nuevo de actualización, se conserva el anterior
        self.assertEqual(self.session().load()["refresh_token"], "RT1")

    def test_refresh_refused(self):
        self.session().save({"access_token": "old", "refresh_token": "RT",
                             "expires_in": 0})
        self.answers = [{"error": "invalid_grant"}]
        with self.assertRaisesRegex(AuthError, "login"):
            self.session().token()

    def test_no_session(self):
        with self.assertRaisesRegex(AuthError, "not signed in"):
            self.session().token()

    def test_logout(self):
        self.session().save({"access_token": "a", "refresh_token": "r"})
        self.assertTrue(self.session().logout())
        self.assertFalse(self.session().logout())

    def test_browser_flow(self):
        self.answers = [{"access_token": "AT", "refresh_token": "RT", "expires_in": 3600}]

        def browser(url):
            # Hace lo que haría el navegador: volver a localhost con el código
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
            back = (q["redirect_uri"].replace("localhost", "127.0.0.1")
                    + "/?code=CODE&state=" + q["state"])
            threading.Thread(target=lambda: urllib.request.urlopen(back).read()).start()

        s = Session("organizations", "cid", self.cache, post=self.post)
        s.login_browser(say=lambda m: None, open_url=browser, wait=20)
        data = self.calls[0][1]
        self.assertEqual(data["code"], "CODE")
        self.assertEqual(data["grant_type"], "authorization_code")
        self.assertTrue(data["redirect_uri"].startswith("http://localhost:"))
        self.assertTrue(data["code_verifier"])

    def test_browser_flow_bad_state(self):
        def browser(url):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
            back = q["redirect_uri"].replace("localhost", "127.0.0.1") + "/?code=C&state=x"
            threading.Thread(target=lambda: urllib.request.urlopen(back).read()).start()

        s = Session("organizations", "cid", self.cache, post=self.post)
        with self.assertRaisesRegex(AuthError, "does not match"):
            s.login_browser(say=lambda m: None, open_url=browser, wait=20)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
