# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Pruebas de la línea de comandos con un buzón falso."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from antispam import cli, config, notify, timer
from fakes import FakeGraph, message


def settings_in(d: Path) -> config.Settings:
    return config.Settings(rules=d / "rules.txt", token=d / "token.json",
                           log=d / "moved.log", history=d / "history.jsonl",
                           spared=d / "spared.json", notified=d / "expired-notified")


class CliTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.settings = settings_in(Path(self.dir.name))
        self.graph = FakeGraph({
            "inbox": [message("1", "promo@casacultural.com", "Oferta",
                              headers={"List-Unsubscribe": "<https://x.org/u?1>",
                                       "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"})],
            "junkemail": [message("2", "a@spam.net"), message("3", "b@spam.net", read=True),
                          message("4", "news@jstor.org")],
        })
        self.posted = []

    def tearDown(self):
        self.dir.cleanup()

    def post(self, url):
        self.posted.append(url)
        return True, "HTTP 200"

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv), settings=self.settings, mailbox=self.graph,
                            post=self.post)
        return code, out.getvalue(), err.getvalue()

    def test_block_then_run(self):
        code, out, _ = self.run_cli("block", "casacultural.com", "contains:spam.net")
        self.assertEqual(code, 0)
        self.assertIn("added domain:casacultural.com", out)
        _, out, _ = self.run_cli("run", "--dry-run")
        self.assertIn("3 messages would be moved to the trash.", out)
        self.assertEqual(self.graph.trash, [])
        self.run_cli("run")
        self.assertEqual(len(self.graph.trash), 3)
        _, out, _ = self.run_cli("log")
        self.assertEqual(len(out.splitlines()), 3)
        self.assertIn("trash", out)

    def test_allow_keep_and_run(self):
        self.run_cli("block", "spam.net")
        self.run_cli("allow", "b@spam.net")
        self.run_cli("keep", "jstor.org")
        _, out, _ = self.run_cli("run")
        self.assertIn("1 messages moved to the trash, 1 taken out of Junk Email.", out)
        _, out, _ = self.run_cli("status")
        self.assertIn("3 rules", out)
        self.assertIn("1 block, 1 allow, 1 keep", out)

    def test_unblock(self):
        self.run_cli("block", "spam.net", "x.com")
        code, out, _ = self.run_cli("unblock", "domain:spam.net")
        self.assertEqual((code, out.strip()), (0, "removed domain:spam.net"))
        _, out, _ = self.run_cli("rules")
        self.assertNotIn("spam.net", out)
        code, _, _ = self.run_cli("unblock", "spam.net")
        self.assertEqual(code, 1)

    def test_restore(self):
        self.run_cli("block", "spam.net")
        self.run_cli("run")
        _, out, _ = self.run_cli("restore", "--dry-run")
        self.assertIn("2 messages would be restored", out)
        _, out, _ = self.run_cli("restore", "--from", "a@spam")
        self.assertIn("1 messages restored", out)
        self.assertIn("2", {m["id"] for m in self.graph.folders["junkemail"]})
        self.run_cli("run")
        self.assertIn("2", {m["id"] for m in self.graph.folders["junkemail"]})
        _, out, _ = self.run_cli("restore", "--rule", "spam.net")
        self.assertIn("1 messages restored", out)
        _, out, _ = self.run_cli("restore")
        self.assertIn("Nothing to restore", out)

    def test_quiet_run_says_nothing_when_idle(self):
        self.run_cli("block", "nobody.com")
        _, out, _ = self.run_cli("run", "--quiet")
        self.assertEqual(out, "")

    def test_bad_rule_is_an_error(self):
        code, _, err = self.run_cli("block", "subject:(")
        self.assertEqual(code, 1)
        self.assertIn("bad regular expression", err)

    def test_senders(self):
        self.run_cli("block", "spam.net")
        _, out, _ = self.run_cli("senders")
        lines = out.splitlines()
        self.assertIn("unread", lines[0])
        self.assertTrue(any("a@spam.net  [domain:spam.net]" in x for x in lines))
        _, out, _ = self.run_cli("senders", "--never-read")
        self.assertNotIn("b@spam.net", out)
        self.assertIn("a@spam.net", out)

    def test_unsubscribe(self):
        self.run_cli("block", "casacultural.com")
        _, out, _ = self.run_cli("unsubscribe", "--dry-run")
        self.assertIn("one-click", out)
        self.assertEqual(self.posted, [])
        _, out, _ = self.run_cli("unsubscribe")
        self.assertIn("unsubscribed", out)
        self.assertEqual(self.posted, ["https://x.org/u?1"])
        # Una vez basta
        _, out, _ = self.run_cli("unsubscribe")
        self.assertIn("No blocked sender", out)
        self.run_cli("unsubscribe", "--again")
        self.assertEqual(len(self.posted), 2)

    def test_unsubscribe_also_looks_in_the_trash(self):
        self.run_cli("block", "casacultural.com")
        self.run_cli("run")
        _, out, _ = self.run_cli("unsubscribe", "--dry-run")
        self.assertIn("promo@casacultural.com", out)

    def test_stats_and_summary(self):
        self.run_cli("block", "spam.net", "never.com")
        self.run_cli("run")
        _, out, _ = self.run_cli("stats")
        self.assertIn("    2", out)
        self.assertIn("never  ", out)
        with mock.patch.object(notify, "send", return_value=True) as send:
            _, out, _ = self.run_cli("summary", "--notify")
        self.assertIn("2 trashed in the last 7 days.", out)
        send.assert_called_once()

    def test_summary_quiet_when_nothing_done(self):
        with mock.patch.object(notify, "send", return_value=True) as send:
            self.run_cli("summary", "--notify")
        send.assert_not_called()

    def test_run_without_login(self):
        out, err = io.StringIO(), io.StringIO()
        self.run_cli("block", "spam.net")
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["run"], settings=self.settings)
        self.assertEqual(code, 1)
        self.assertIn("not signed in", err.getvalue())

    def test_config_file(self):
        path = Path(self.dir.name) / "config.toml"
        path.write_text('tenant = "example.edu"\nfolders = ["junkemail"]\ndays = 3\n'
                        'backend = "imap"\n[imap]\nhost = "imap.example.org"\n')
        s = config.load(path)
        self.assertEqual((s.tenant, s.folders, s.days, s.backend, s.imap["host"]),
                         ("example.edu", ("junkemail",), 3, "imap", "imap.example.org"))
        self.assertIsNone(config.Settings().days)
        path.write_text('backend = "pop3"\n')
        with self.assertRaises(ValueError):
            config.load(path)


class TimerTest(unittest.TestCase):
    def test_units(self):
        u = timer.units(15)
        self.assertIn("-m antispam run --quiet --notify", u["py-antispam.service"])
        self.assertIn("OnUnitActiveSec=15min", u["py-antispam.timer"])
        self.assertIn("summary --days 7 --notify", u["py-antispam-summary.service"])
        self.assertIn("Persistent=true", u["py-antispam-summary.timer"])
        self.assertEqual(len(timer.units(10, summary=False)), 2)

    def test_weekly(self):
        u = timer.units("weekly")
        self.assertIn("OnCalendar=Mon *-*-* 00:00:00", u["py-antispam.timer"])
        self.assertIn("Persistent=true", u["py-antispam.timer"])
        self.assertNotIn("OnUnitActiveSec", u["py-antispam.timer"])
        self.assertIn("first login on Monday", u["py-antispam.timer"])

    def test_daily_at_first_login(self):
        u = timer.units("daily")
        t = u["py-antispam.timer"]
        # Medianoche, y lo perdido se recupera al entrar
        self.assertIn("OnCalendar=*-*-* 00:00:00\nPersistent=true", t)
        # Atado a la sesión del escritorio, no al arranque
        for name in ("py-antispam.timer", "py-antispam-summary.timer"):
            self.assertIn("PartOf=graphical-session.target", u[name])
            self.assertIn("WantedBy=graphical-session.target", u[name])
            self.assertNotIn("timers.target", u[name])
        self.assertIn("ExecStartPre=/usr/bin/sleep 60", u["py-antispam.service"])
        # Cada tantos minutos: desde que empieza la sesión
        self.assertIn("OnActiveSec=2min", timer.units(15)["py-antispam.timer"])

    def test_parse_every(self):
        self.assertEqual(timer.parse_every("15"), 15)
        self.assertEqual(timer.parse_every("Weekly"), "weekly")
        for bad in ("0", "monthly", "-3", "1.5"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                timer.parse_every(bad)

    def test_install_and_remove(self):
        with tempfile.TemporaryDirectory() as d:
            calls = []
            with mock.patch.object(timer, "unit_dir", lambda: Path(d)):
                written = timer.install(10, run=lambda cmd, check: calls.append(cmd))
                self.assertEqual(len(written), 4)
                self.assertIn(["systemctl", "--user", "enable", "py-antispam.timer",
                               "py-antispam-summary.timer"], calls)
                self.assertIn(["systemctl", "--user", "restart", "py-antispam.timer",
                               "py-antispam-summary.timer"], calls)
                # Sin resumen: el de antes se quita
                written = timer.install(10, summary=False, run=lambda cmd, check: None)
                self.assertEqual(sorted(p.name for p in Path(d).iterdir()),
                                 ["py-antispam.service", "py-antispam.timer"])
                self.assertEqual(len(timer.remove(run=lambda cmd, check: None)), 2)
                self.assertEqual(list(Path(d).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
