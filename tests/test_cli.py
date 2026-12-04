# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Pruebas de la línea de comandos con un buzón falso."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from antispam import cli, config, timer
from fakes import FakeGraph, message


class CliTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = Path(self.dir.name)
        self.settings = config.Settings(rules=d / "rules.txt", token=d / "token.json",
                                        log=d / "moved.log",
                                        notified=d / "expired-notified")
        self.graph = FakeGraph({
            "inbox": [message("1", "promo@casacultural.com", "Oferta")],
            "junkemail": [message("2", "a@spam.net"), message("3", "b@spam.net")],
        })

    def tearDown(self):
        self.dir.cleanup()

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv), settings=self.settings, graph=self.graph)
        return code, out.getvalue(), err.getvalue()

    def test_block_then_run(self):
        code, out, _ = self.run_cli("block", "casacultural.com", "contains:spam.net")
        self.assertEqual(code, 0)
        self.assertIn("added domain:casacultural.com", out)
        code, out, _ = self.run_cli("run", "--dry-run")
        self.assertIn("3 messages would be moved.", out)
        self.assertEqual(self.graph.trash, [])
        code, out, _ = self.run_cli("run")
        self.assertEqual(len(self.graph.trash), 3)
        _, out, _ = self.run_cli("log")
        self.assertEqual(len(out.splitlines()), 3)

    def test_quiet_run_says_nothing_when_idle(self):
        self.run_cli("block", "nobody.com")
        _, out, _ = self.run_cli("run", "--quiet")
        self.assertEqual(out, "")

    def test_bad_rule_is_an_error(self):
        code, _, err = self.run_cli("block", "subject:(")
        self.assertEqual(code, 1)
        self.assertIn("bad regular expression", err)

    def test_senders_marks_blocked(self):
        self.run_cli("block", "spam.net")
        _, out, _ = self.run_cli("senders")
        lines = out.splitlines()
        self.assertIn("    1  promo@casacultural.com", lines)
        self.assertTrue(any("[domain:spam.net]" in x for x in lines))

    def test_run_without_login(self):
        out, err = io.StringIO(), io.StringIO()
        self.run_cli("block", "spam.net")
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["run"], settings=self.settings)
        self.assertEqual(code, 1)
        self.assertIn("not signed in", err.getvalue())

    def test_config_file(self):
        path = Path(self.dir.name) / "config.toml"
        path.write_text('tenant = "example.edu"\nfolders = ["junkemail"]\ndays = 3\n')
        self.assertIsNone(config.Settings().days)
        s = config.load(path)
        self.assertEqual((s.tenant, s.folders, s.days),
                         ("example.edu", ("junkemail",), 3))
        self.assertEqual(config.load(Path(self.dir.name) / "none.toml").tenant,
                         "organizations")


class TimerTest(unittest.TestCase):
    def test_units(self):
        u = timer.units(15)
        self.assertIn("-m antispam run --quiet --notify", u["py-antispam.service"])
        self.assertIn("OnUnitActiveSec=15min", u["py-antispam.timer"])

    def test_install_and_remove(self):
        with tempfile.TemporaryDirectory() as d:
            calls = []
            old = timer.unit_dir
            timer.unit_dir = lambda: Path(d)
            try:
                written = timer.install(10, run=lambda cmd, check: calls.append(cmd))
                self.assertEqual(len(written), 2)
                self.assertIn(["systemctl", "--user", "enable", "--now",
                               "py-antispam.timer"], calls)
                self.assertEqual(len(timer.remove(run=lambda cmd, check: None)), 2)
                self.assertEqual(list(Path(d).iterdir()), [])
            finally:
                timer.unit_dir = old


if __name__ == "__main__":
    unittest.main()
