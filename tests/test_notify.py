# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Pruebas del aviso de sesión caducada, sin mostrar nada en pantalla."""

import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from antispam import cli, config, notify
from fakes import FakeGraph


class SendTest(unittest.TestCase):
    def run_with(self, tools, code=0):
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, code)

        ok = notify.send("T", "B", run=run,
                         which=lambda name: f"/usr/bin/{name}" if name in tools else None)
        return ok, calls

    def test_notify_send_first(self):
        ok, calls = self.run_with({"notify-send", "gdbus"})
        self.assertTrue(ok)
        self.assertEqual(calls[0][0], "notify-send")
        self.assertIn("--urgency=critical", calls[0])
        self.assertEqual(calls[0][-2:], ["T", "B"])

    def test_gdbus_when_no_notify_send(self):
        ok, calls = self.run_with({"gdbus"})
        self.assertTrue(ok)
        self.assertIn("--method=org.freedesktop.Notifications.Notify", calls[0])

    def test_nothing_available(self):
        self.assertEqual(self.run_with(set()), (False, []))

    def test_command_fails(self):
        ok, _ = self.run_with({"notify-send"}, code=1)
        self.assertFalse(ok)


class OnceTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.marker = Path(self.dir.name) / "state" / "expired-notified"
        self.shown = []

    def tearDown(self):
        self.dir.cleanup()

    def show(self, title, body):
        self.shown.append(title)
        return True

    def test_only_once_until_cleared(self):
        self.assertTrue(notify.expired(self.marker, self.show))
        self.assertFalse(notify.expired(self.marker, self.show))
        self.assertEqual(len(self.shown), 1)
        notify.clear(self.marker)
        self.assertTrue(notify.expired(self.marker, self.show))
        self.assertEqual(len(self.shown), 2)

    def test_failed_notification_is_tried_again(self):
        self.assertFalse(notify.expired(self.marker, lambda t, b: False))
        self.assertFalse(self.marker.exists())

    def test_clear_without_marker(self):
        notify.clear(self.marker)


class CliNotifyTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = Path(self.dir.name)
        self.settings = config.Settings(rules=d / "rules.txt", token=d / "token.json",
                                        log=d / "moved.log", history=d / "history.jsonl",
                                        spared=d / "spared.json",
                                        notified=d / "expired-notified")
        (d / "rules.txt").write_text("spam.net\n")

    def tearDown(self):
        self.dir.cleanup()

    def main(self, *argv, graph=None):
        with contextlib.redirect_stdout(io.StringIO()), \
             contextlib.redirect_stderr(io.StringIO()):
            return cli.main(list(argv), settings=self.settings, mailbox=graph)

    def test_expired_session_notifies_once(self):
        with mock.patch.object(notify, "send", return_value=True) as send:
            self.assertEqual(self.main("run", "--quiet", "--notify"), 1)
            self.assertEqual(self.main("run", "--quiet", "--notify"), 1)
        self.assertEqual(send.call_count, 1)
        self.assertTrue(self.settings.notified.exists())

    def test_without_flag_no_notification(self):
        with mock.patch.object(notify, "send", return_value=True) as send:
            self.main("run")
        send.assert_not_called()

    def test_good_run_clears_marker(self):
        self.settings.notified.touch()
        self.assertEqual(self.main("run", "--notify", graph=FakeGraph({})), 0)
        self.assertFalse(self.settings.notified.exists())


if __name__ == "__main__":
    unittest.main()
