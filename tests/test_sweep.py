# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Pruebas de una pasada contra un buzón falso."""

import tempfile
import unittest
from pathlib import Path

from antispam import sweep
from antispam.rules import Rule
from fakes import FakeGraph, message


class SweepTest(unittest.TestCase):
    def setUp(self):
        self.graph = FakeGraph({
            "inbox": [message("1", "promo@casacultural.com", "Oferta"),
                      message("2", "colega@example.edu", "Clase")],
            "junkemail": [message("3", "news@mail.casacultural.com"),
                          message("4", "otro@spam.net")],
        })
        self.rules = [Rule("domain", "casacultural.com")]
        self.dir = tempfile.TemporaryDirectory()
        self.log = Path(self.dir.name) / "moved.log"
        self.said = []

    def tearDown(self):
        self.dir.cleanup()

    def test_moves_matches_from_both_folders(self):
        n = sweep.sweep(self.graph, self.rules, ("inbox", "junkemail"), 7,
                        log=self.log, say=self.said.append)
        self.assertEqual(n, 2)
        self.assertEqual({m["id"] for m in self.graph.trash}, {"1", "3"})
        # Lo demás se queda donde estaba
        self.assertEqual([m["id"] for m in self.graph.folders["inbox"]], ["2"])
        self.assertEqual([m["id"] for m in self.graph.folders["junkemail"]], ["4"])
        log = self.log.read_text()
        self.assertEqual(len(log.splitlines()), 2)
        self.assertIn("[domain:casacultural.com]", log)

    def test_marks_read_before_moving(self):
        self.graph.folders["inbox"].append(
            dict(message("5", "x@casacultural.com"), isRead=True))
        sweep.sweep(self.graph, self.rules, ("inbox",), say=self.said.append)
        # El no leído se marca primero; el ya leído solo se mueve
        self.assertEqual(self.graph.actions,
                         [("read", "1"), ("move", "1"), ("move", "5")])
        self.assertTrue(all(m["isRead"] for m in self.graph.trash))

    def test_dry_run_moves_nothing(self):
        n = sweep.sweep(self.graph, self.rules, ("inbox", "junkemail"), 7,
                        dry_run=True, log=self.log, say=self.said.append)
        self.assertEqual(n, 2)
        self.assertEqual(self.graph.trash, [])
        self.assertEqual(self.graph.actions, [])
        self.assertFalse(self.log.exists())
        self.assertTrue(all(s.startswith("would move") for s in self.said))

    def test_any_age_by_default(self):
        self.graph.folders["inbox"].append(
            message("9", "old@casacultural.com", when="2015-03-01T08:00:00Z"))
        n = sweep.sweep(self.graph, self.rules, ("inbox", "junkemail"),
                        say=self.said.append)
        self.assertEqual(n, 3)
        self.assertIn("9", {m["id"] for m in self.graph.trash})
        self.assertEqual(set(self.graph.since), {None})

    def test_days_limits_the_age(self):
        self.graph.folders["inbox"].append(
            message("9", "old@casacultural.com", when="2015-03-01T08:00:00Z"))
        sweep.sweep(self.graph, self.rules, ("inbox",), 30, say=self.said.append)
        self.assertNotIn("9", {m["id"] for m in self.graph.trash})

    def test_since(self):
        self.assertIsNone(sweep.since(None))
        self.assertIsNone(sweep.since(0))

    def test_only_given_folders(self):
        n = sweep.sweep(self.graph, self.rules, ("junkemail",), 7, say=self.said.append)
        self.assertEqual(n, 1)

    def test_no_rules_does_nothing(self):
        n = sweep.sweep(self.graph, [], ("inbox",), 7, say=self.said.append)
        self.assertEqual(n, 0)
        self.assertIn("No rules", self.said[0])

    def test_top_senders(self):
        self.graph.folders["inbox"].append(message("5", "PROMO@casacultural.com"))
        count = sweep.top_senders(self.graph, ("inbox", "junkemail"), 30)
        self.assertEqual(count["promo@casacultural.com"], 2)
        self.assertEqual(count.most_common(1)[0][0], "promo@casacultural.com")


if __name__ == "__main__":
    unittest.main()
