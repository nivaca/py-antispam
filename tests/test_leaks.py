# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Pruebas de que los secretos no salgan de donde deben: los tokens no
siguen redirecciones ni enlaces a otros sitios, cada cuenta IMAP usa su
propia contraseña, y lo que se guarda queda solo para el dueño."""

import importlib.util
import json
import os
import stat
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from antispam import config, imap, net, private
from antispam.graph import Graph, GraphError
from antispam.history import History

ROOT = Path(__file__).resolve().parent.parent


class Recorder(BaseHTTPRequestHandler):
    """A server that records the Authorization header it gets, and
    redirects to self.server.target if it has one."""

    def do_GET(self):
        self.server.seen.append(self.headers.get("Authorization"))
        if self.server.target:
            self.send_response(302)
            self.send_header("Location", self.server.target)
            self.end_headers()
            return
        body = b"{}"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def server(target=None) -> ThreadingHTTPServer:
    s = ThreadingHTTPServer(("127.0.0.1", 0), Recorder)
    s.seen, s.target = [], target
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def url(s: ThreadingHTTPServer) -> str:
    return f"http://127.0.0.1:{s.server_port}/"


class RedirectTest(unittest.TestCase):
    def setUp(self):
        # Otro sitio, y uno que redirige allí
        self.other = server()
        self.first = server(target=url(self.other))
        for s in (self.other, self.first):
            self.addCleanup(s.server_close)
            self.addCleanup(s.shutdown)

    def request(self) -> urllib.request.Request:
        req = urllib.request.Request(url(self.first))
        req.add_header("Authorization", "Bearer TOKEN")
        return req

    def test_plain_urllib_would_leak(self):
        # Lo que se evita: urllib lleva el token al otro sitio
        urllib.request.urlopen(self.request(), timeout=10).read()
        self.assertEqual(self.other.seen, ["Bearer TOKEN"])

    def test_net_does_not_follow(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            net.open(self.request(), timeout=10)
        self.assertEqual(caught.exception.code, 302)
        caught.exception.close()
        self.assertEqual(self.first.seen, ["Bearer TOKEN"])
        self.assertEqual(self.other.seen, [])

    def test_same_origin(self):
        base = "https://graph.microsoft.com/v1.0"
        self.assertTrue(net.same_origin("https://graph.microsoft.com/v1.0/me", base))
        self.assertTrue(net.same_origin("https://GRAPH.microsoft.com:443/x", "https://graph.microsoft.com:443"))
        for bad in ("http://graph.microsoft.com/v1.0/me", "https://graph.microsoft.com.evil.org/v1.0",
                    "https://evil.org/v1.0?https://graph.microsoft.com", "https://graph.microsoft.com:8443/v1.0",
                    "https://graph.microsoft.com:bad/v1.0"):
            self.assertFalse(net.same_origin(bad, base), bad)


class GraphLinksTest(unittest.TestCase):
    def test_foreign_next_link_is_refused(self):
        sent = []

        def opener(req, timeout):
            sent.append((req.full_url, req.get_header("Authorization")))
            raise AssertionError("no request should go out")

        g = Graph(lambda force=False: "TOKEN", opener=opener)
        for link in ("https://evil.org/v1.0/me/messages", "http://graph.microsoft.com/v1.0/me",
                     "https://graph.microsoft.com/beta/me"):
            with self.subTest(link=link), self.assertRaisesRegex(GraphError, "refusing"):
                g.request("GET", link)
        self.assertEqual(sent, [])


def load_zenodo():
    spec = importlib.util.spec_from_file_location("zenodo_tool", ROOT / "tools" / "zenodo.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ZenodoLinksTest(unittest.TestCase):
    def test_token_only_to_the_server(self):
        z = load_zenodo()
        api = z.Zenodo("https://zenodo.org", "TOKEN")
        with mock.patch.object(api, "opener") as opener:
            for link in ("https://evil.org/api/files/b1/x", "http://zenodo.org/api/files/b1/x",
                         "https://zenodo.org.evil.org/api/files"):
                with self.subTest(link=link), self.assertRaisesRegex(z.Failed, "refusing"):
                    api.call("PUT", link)
        opener.open.assert_not_called()

    def test_no_redirect(self):
        z = load_zenodo()
        other, first = server(), None
        first = server(target=url(other))
        for s in (other, first):
            self.addCleanup(s.server_close)
            self.addCleanup(s.shutdown)
        api = z.Zenodo(url(first).rstrip("/"), "TOKEN")
        with self.assertRaises(z.Failed):
            api.call("GET", "deposit/depositions")
        self.assertEqual(first.seen, ["Bearer TOKEN"])
        self.assertEqual(other.seen, [])


class ImapPasswordTest(unittest.TestCase):
    def test_each_account_its_variable(self):
        env = {"ANTISPAM_IMAP_PASSWORD": "main-secret", "ANTISPAM_IMAP_PASSWORD_GMAIL": "gmail-secret"}
        with mock.patch.dict(os.environ, env, clear=False):
            self.assertEqual(imap.password_from({}, "gmail", main=False), "gmail-secret")
            self.assertEqual(imap.password_from({}, "work", main=True), "main-secret")
            # The bare variable belongs to the main account only
            with self.assertRaisesRegex(imap.ImapError, "no IMAP password"):
                imap.password_from({}, "fastmail", main=False)

    def test_variable_names(self):
        self.assertEqual(imap.variables("my-mail.box", main=False), ["ANTISPAM_IMAP_PASSWORD_MY_MAIL_BOX"])
        self.assertEqual(imap.variables(None), ["ANTISPAM_IMAP_PASSWORD"])

    def test_command_comes_first(self):
        with mock.patch.dict(os.environ, {"ANTISPAM_IMAP_PASSWORD": "env"}):
            self.assertEqual(imap.password_from({"password_command": "echo from-command"}), "from-command")


class PrivateFilesTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        # Una umask abierta, como la de muchos sistemas
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)

    def tearDown(self):
        self.dir.cleanup()

    def mode(self, path: Path) -> int:
        return stat.S_IMODE(path.stat().st_mode)

    def test_history_and_spared(self):
        h = History(self.root / "state" / "history.jsonl", self.root / "state" / "spared.json")
        h.append(action="trash", subject="Private subject")
        h.spare("id1")
        self.assertEqual(self.mode(self.root / "state"), 0o700)
        self.assertEqual(self.mode(h.path), 0o600)
        self.assertEqual(self.mode(h.spared_path), 0o600)
        self.assertEqual(h.spared(), {"id1"})

    def test_old_open_files_are_closed(self):
        path = self.root / "history.jsonl"
        path.write_text(json.dumps({"time": "x"}) + "\n")
        path.chmod(0o644)
        History(path, self.root / "spared.json").append(action="trash")
        self.assertEqual(self.mode(path), 0o600)
        self.assertEqual(len(path.read_text().splitlines()), 2)

    def test_tighten_only_when_open(self):
        path = self.root / "f"
        path.write_text("x")
        path.chmod(0o400)
        private.tighten(path, 0o600)
        # Already closed: left as it was
        self.assertEqual(self.mode(path), 0o400)
        private.tighten(self.root / "missing", 0o600)

    def test_close_up(self):
        from antispam import cli
        env = {"XDG_CONFIG_HOME": str(self.root / "c"), "XDG_STATE_HOME": str(self.root / "s")}
        with mock.patch.dict(os.environ, env):
            for d in (config.config_dir(), config.state_dir()):
                d.mkdir(parents=True, mode=0o755)
                d.chmod(0o755)
            (config.config_dir() / "config.toml").write_text('tenant = "example.edu"\n')
            (config.config_dir() / "config.toml").chmod(0o644)
            s = config.load()
            s.history.write_text("")
            s.history.chmod(0o644)
            cli.close_up([s])
            self.assertEqual(self.mode(config.config_dir()), 0o700)
            self.assertEqual(self.mode(config.state_dir()), 0o700)
            self.assertEqual(self.mode(s.history), 0o600)
            self.assertEqual(self.mode(config.config_dir() / "config.toml"), 0o600)

    def test_password_in_a_readable_config(self):
        path = self.root / "config.toml"
        path.write_text('[imap]\nhost = "imap.example.org"\nuser = "me@example.org"\npassword = "secret"\n')
        path.chmod(0o644)
        with self.assertRaisesRegex(ValueError, "other users can read it: chmod 600"):
            config.load(path)
        path.chmod(0o600)
        self.assertEqual(config.load(path).imap["password"], "secret")


if __name__ == "__main__":
    unittest.main()
