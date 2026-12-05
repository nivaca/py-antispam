# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Pruebas de las cuentas: varias en config.toml, cada una con su estado,
y los comandos que pasan por todas o por las que diga -a."""

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from antispam import cli, config, notify
from antispam.imap import ImapError
from fakes import FakeGraph, message

CONFIG = """\
name = "work"
tenant = "example.edu"

[accounts.gmail.imap]
host = "imap.gmail.com"
user = "someone@gmail.com"
password_command = "secret-tool lookup service py-antispam account gmail"

[accounts.fastmail]
days = 30
[accounts.fastmail.imap]
host = "imap.fastmail.com"
user = "someone@fastmail.com"
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = Path(self.dir.name)
        env = {"XDG_CONFIG_HOME": str(d / "config"), "XDG_STATE_HOME": str(d / "state")}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.config = config.config_dir() / "config.toml"
        self.config.parent.mkdir(parents=True)
        self.config.write_text(CONFIG)

    def tearDown(self):
        self.dir.cleanup()


class ConfigTest(Base):
    def test_accounts(self):
        found = config.load_all()
        self.assertEqual([s.name for s in found], ["work", "gmail", "fastmail"])
        work, gmail, fastmail = found
        self.assertEqual((work.backend, work.tenant), ("graph", "example.edu"))
        # Una tabla imap basta para que la cuenta sea IMAP
        self.assertEqual(gmail.backend, "imap")
        self.assertEqual(gmail.imap["host"], "imap.gmail.com")
        self.assertEqual(fastmail.days, 30)
        self.assertIsNone(gmail.days)
        # Estado propio para cada cuenta de más; las reglas, compartidas
        self.assertEqual(work.history, config.state_dir() / "history.jsonl")
        self.assertEqual(gmail.history,
                         config.state_dir() / "accounts" / "gmail" / "history.jsonl")
        self.assertNotEqual(gmail.spared, fastmail.spared)
        self.assertEqual({s.rules for s in found}, {config.config_dir() / "rules.txt"})

    def test_no_file_is_one_account(self):
        self.config.unlink()
        self.assertEqual([s.name for s in config.load_all()], ["main"])

    def test_bad_names(self):
        for text in ('[accounts."my mail".imap]\nhost = "x"\n',
                     'name = "gmail"\n[accounts.gmail.imap]\nhost = "x"\n',
                     'accounts = 3\n'):
            with self.subTest(text=text):
                self.config.write_text(text)
                with self.assertRaises(ValueError):
                    config.load_all()

    def test_choose(self):
        found = config.load_all()
        self.assertEqual(len(cli.choose(found, None, "run")), 3)
        self.assertEqual(len(cli.choose(found, None, "summary")), 3)
        # login y las reglas, sin -a: la cuenta principal
        self.assertEqual([s.name for s in cli.choose(found, None, "login")], ["work"])
        self.assertEqual([s.name for s in cli.choose(found, None, "block")], ["work"])
        self.assertEqual([s.name for s in cli.choose(found, ["fastmail", "gmail", "gmail"],
                                                     "run")], ["fastmail", "gmail"])
        with self.assertRaisesRegex(ValueError, "no account 'yahoo'.*work, gmail"):
            cli.choose(found, ["yahoo"], "run")


class RunTest(Base):
    def setUp(self):
        super().setUp()
        self.boxes = {
            "work": FakeGraph({"inbox": [message("1", "promo@spam.net")],
                               "junkemail": []}),
            "gmail": FakeGraph({"inbox": [message("g1", "deals@spam.net"),
                                          message("g2", "friend@example.org")],
                                "junkemail": [message("g3", "x@spam.net")]}),
            "fastmail": FakeGraph({"inbox": [], "junkemail": []}),
        }
        patcher = mock.patch.object(cli, "open_mailbox", lambda s: self.boxes[s.name])
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_run_goes_through_every_account(self):
        self.run_cli("block", "spam.net")
        code, out, _ = self.run_cli("run")
        self.assertEqual(code, 0)
        self.assertEqual({m["id"] for m in self.boxes["work"].trash}, {"1"})
        self.assertEqual({m["id"] for m in self.boxes["gmail"].trash}, {"g1", "g3"})
        # Una cabecera por cuenta
        self.assertIn("== work\n", out)
        self.assertIn("== gmail\n", out)
        self.assertIn("2 messages moved to the trash.", out)
        # Cada cuenta, su historial
        _, log, _ = self.run_cli("log", "-a", "gmail")
        self.assertIn("deals@spam.net", log)
        self.assertNotIn("promo@spam.net", log)
        self.assertNotIn("==", log)

    def test_quiet_says_nothing_for_idle_accounts(self):
        self.run_cli("block", "spam.net")
        _, out, _ = self.run_cli("run", "--quiet")
        # fastmail no hizo nada: ni siquiera su cabecera
        self.assertNotIn("fastmail", out)
        self.assertIn("== gmail", out)

    def test_one_account(self):
        self.run_cli("block", "spam.net")
        _, out, _ = self.run_cli("run", "-a", "gmail", "--dry-run")
        self.assertNotIn("==", out)
        self.assertEqual(self.boxes["gmail"].actions, [])
        self.assertIn("2 messages would be moved", out)

    def test_a_failing_account_does_not_stop_the_others(self):
        self.run_cli("block", "spam.net")

        def broken(s):
            if s.name == "gmail":
                raise ImapError("login refused")
            return self.boxes[s.name]

        with mock.patch.object(cli, "open_mailbox", broken):
            code, out, err = self.run_cli("run")
        self.assertEqual(code, 1)
        self.assertIn("antispam: gmail: login refused", err)
        self.assertEqual(len(self.boxes["work"].trash), 1)

    def test_summary_adds_up_the_accounts(self):
        self.run_cli("block", "spam.net")
        self.run_cli("run")
        with mock.patch.object(notify, "send", return_value=True) as send:
            _, out, _ = self.run_cli("summary", "--notify")
        self.assertIn("3 trashed", out)
        # Un solo aviso para todas
        self.assertEqual(send.call_count, 1)



class SwitchTest(RunTest):
    """enabled = false: an account the commands for all of them skip."""

    def switch_off(self, *names):
        text = self.config.read_text()
        for name in names:
            if name == "work":
                # La cuenta principal: la clave va arriba, antes de las tablas
                text = "enabled = false\n" + text
            elif f"[accounts.{name}]\n" in text:
                # La tabla ya existe: la clave va dentro (otra igual no es TOML)
                text = text.replace(f"[accounts.{name}]\n",
                                    f"[accounts.{name}]\nenabled = false\n")
            else:
                text += f"\n[accounts.{name}]\nenabled = false\n"
        self.config.write_text(text)

    def test_config(self):
        self.switch_off("gmail")
        found = {s.name: s.enabled for s in config.load_all()}
        self.assertEqual(found, {"work": True, "gmail": False, "fastmail": True})

    def test_only_true_or_false(self):
        self.config.write_text(self.config.read_text() + '\n[accounts.gmail]\nenabled = "no"\n')
        with self.assertRaisesRegex(ValueError, "enabled must be true or false"):
            config.load_all()

    def test_run_skips_it(self):
        self.switch_off("gmail", "fastmail")
        self.run_cli("block", "spam.net")
        _, out, _ = self.run_cli("run")
        self.assertEqual(len(self.boxes["work"].trash), 1)
        self.assertEqual(self.boxes["gmail"].actions, [])
        # Una sola cuenta: sin cabeceras
        self.assertNotIn("==", out)

    def test_named_it_still_works(self):
        self.switch_off("gmail")
        self.run_cli("block", "spam.net")
        self.run_cli("run", "-a", "gmail")
        self.assertEqual({m["id"] for m in self.boxes["gmail"].trash}, {"g1", "g3"})

    def test_status_names_them(self):
        self.switch_off("gmail", "fastmail")
        _, out, _ = self.run_cli("status")
        self.assertIn("disabled: gmail, fastmail", out)
        _, out, _ = self.run_cli("status", "-a", "work")
        self.assertNotIn("disabled", out)

    def test_main_account_off(self):
        self.switch_off("work")
        self.run_cli("block", "spam.net")
        self.run_cli("run")
        self.assertEqual(self.boxes["work"].actions, [])
        self.assertEqual(len(self.boxes["gmail"].trash), 2)
        # Las reglas siguen siendo de la cuenta principal
        _, out, _ = self.run_cli("rules")
        self.assertIn("domain:spam.net", out)

    def test_all_off(self):
        self.switch_off("work", "gmail", "fastmail")
        code, out, _ = self.run_cli("run")
        self.assertEqual(code, 0)
        self.assertIn("All accounts are disabled", out)
        _, out, _ = self.run_cli("summary")
        self.assertIn("All accounts are disabled", out)


class EnableTest(Base):
    """antispam enable / disable: only the enabled line of config.toml changes."""

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def states(self):
        return {s.name: s.enabled for s in config.load_all()}

    def test_round_trip(self):
        before = self.config.read_text()
        code, out, _ = self.run_cli("disable", "gmail", "fastmail")
        self.assertEqual(code, 0)
        self.assertEqual(out, "gmail: disabled\nfastmail: disabled\n")
        self.assertEqual(self.states(), {"work": True, "gmail": False, "fastmail": False})
        _, out, _ = self.run_cli("enable", "gmail", "fastmail")
        self.assertEqual(self.states(), {"work": True, "gmail": True, "fastmail": True})
        # Lo demás del archivo queda como estaba
        after = self.config.read_text()
        for line in before.splitlines():
            self.assertIn(line, after)

    def test_existing_table_gets_the_line(self):
        self.run_cli("disable", "fastmail")
        text = self.config.read_text()
        # Bajo su cabecera, no en una tabla repetida
        self.assertEqual(text.count("[accounts.fastmail]"), 1)
        self.assertIn("[accounts.fastmail]\nenabled = false\ndays = 30\n", text)

    def test_main_account(self):
        self.config.write_text("# my settings\n" + self.config.read_text())
        self.run_cli("disable", "work")
        text = self.config.read_text()
        self.assertFalse(self.states()["work"])
        # Arriba, antes de la primera tabla, después del comentario
        self.assertTrue(text.startswith("# my settings\n"))
        self.assertLess(text.index("enabled = false"), text.index("[accounts."))
        self.run_cli("enable", "work")
        self.assertIn("enabled = true", self.config.read_text())
        self.assertTrue(self.states()["work"])

    def test_already(self):
        before = self.config.stat().st_mtime_ns
        _, out, _ = self.run_cli("enable", "gmail")
        self.assertEqual(out, "gmail: already enabled\n")
        # Nada cambió: el archivo ni se reescribe
        self.assertEqual(self.config.stat().st_mtime_ns, before)

    def test_unknown_account(self):
        before = self.config.read_text()
        code, _, err = self.run_cli("disable", "yahoo")
        self.assertEqual(code, 1)
        self.assertIn("no account 'yahoo'", err)
        self.assertEqual(self.config.read_text(), before)

    def test_file_stays_private(self):
        import stat
        self.run_cli("disable", "gmail")
        self.assertEqual(stat.S_IMODE(self.config.stat().st_mode), 0o600)
        self.assertEqual([p.name for p in self.config.parent.iterdir()], ["config.toml"])

    def test_no_config_file(self):
        self.config.unlink()
        self.run_cli("disable", "main")
        self.assertEqual(self.config.read_text(), "enabled = false\n")
        self.assertEqual(self.states(), {"main": False})

    def test_switched(self):
        # Cases the command meets: a spaced header, a key already there,
        # a table only through its subtables
        text = '[ accounts . "gmail" ]\nenabled = true # mine\n[accounts.x.imap]\nhost = "h"\n'
        out = config.switched(text, "gmail", False)
        self.assertIn('[ accounts . "gmail" ]\nenabled = false\n', out)
        out = config.switched(text, "x", False)
        self.assertTrue(out.endswith('host = "h"\n\n[accounts.x]\nenabled = false\n'))
        import tomllib
        self.assertFalse(tomllib.loads(out)["accounts"]["x"]["enabled"])

if __name__ == "__main__":
    unittest.main()
