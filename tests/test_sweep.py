# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Pruebas de una pasada, del historial y de deshacer, con un buzón falso."""

import tempfile
import unittest
from pathlib import Path

from antispam import history as H, rules, sweep
from fakes import FakeGraph, message


class Base(unittest.TestCase):
    def setUp(self):
        self.graph = FakeGraph({
            "inbox": [message("1", "promo@casacultural.com", "Oferta"),
                      message("2", "colega@example.edu", "Clase")],
            "junkemail": [message("3", "news@mail.casacultural.com"),
                          message("4", "otro@spam.net"),
                          message("5", "alerts@jstor.org", "New issue")],
        })
        self.rules = [rules.parse("domain:casacultural.com")]
        self.dir = tempfile.TemporaryDirectory()
        d = Path(self.dir.name)
        self.hist = H.History(d / "history.jsonl", d / "spared.json", legacy=d / "moved.log")
        self.said = []

    def tearDown(self):
        self.dir.cleanup()

    def run_sweep(self, rule_texts=None, **kw):
        found = [rules.parse(x) for x in rule_texts] if rule_texts else self.rules
        return sweep.sweep(self.graph, found, ("inbox", "junkemail"),
                           history=self.hist, say=self.said.append, **kw)


class SweepTest(Base):
    def test_moves_matches_from_both_folders(self):
        done = self.run_sweep()
        self.assertEqual(done[H.TRASH], 2)
        self.assertEqual({m["id"] for m in self.graph.trash}, {"1", "3"})
        # Lo demás se queda donde estaba
        self.assertEqual([m["id"] for m in self.graph.folders["inbox"]], ["2"])
        entries = self.hist.entries()
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["rule"], "domain:casacultural.com")
        self.assertEqual(entries[0]["folder"], "inbox")
        self.assertEqual(entries[0]["message_id"], "<1@example>")
        # Una pasada, un solo identificador
        self.assertEqual(entries[0]["run"], entries[1]["run"])

    def test_marks_read_before_moving(self):
        self.graph.folders["inbox"].append(message("6", "x@casacultural.com", read=True))
        self.run_sweep()
        moves = [a for a in self.graph.actions if a[1] in ("1", "6")]
        # El no leído se marca primero; el ya leído solo se mueve
        self.assertEqual(moves, [("read", "1"), ("move", "1", "deleteditems"),
                                 ("move", "6", "deleteditems")])

    def test_dry_run_does_nothing(self):
        done = self.run_sweep(dry_run=True)
        self.assertEqual(done[H.TRASH], 2)
        self.assertEqual(self.graph.actions, [])
        self.assertEqual(self.hist.entries(), [])
        self.assertTrue(all(s.startswith("would trash") for s in self.said))

    def test_allow_protects(self):
        done = self.run_sweep(["spam.net", "contains:casacultural",
                               "allow:from:promo@casacultural.com"])
        self.assertEqual({m["id"] for m in self.graph.trash}, {"3", "4"})
        self.assertEqual(done[H.TRASH], 2)

    def test_keep_rescues_from_junk_only(self):
        self.graph.folders["inbox"].append(message("7", "other@jstor.org"))
        done = self.run_sweep(["keep:jstor.org"])
        self.assertEqual(done[H.RESCUE], 1)
        self.assertIn("5", {m["id"] for m in self.graph.folders["inbox"]})
        # El que ya estaba en la bandeja no se toca, y nada se marca como leído
        self.assertEqual(self.graph.actions, [("move", "5", "inbox")])
        self.assertEqual(self.hist.entries()[0]["action"], H.RESCUE)

    def test_header_rules_ask_for_headers(self):
        self.graph.folders["inbox"].append(
            message("8", "a@news.org", headers={"List-Id": "<promo.news.org>"}))
        self.run_sweep(["header:List-Id=promo"])
        self.assertTrue(self.graph.asked_headers)
        self.assertEqual([m["id"] for m in self.graph.trash], ["8"])
        self.graph.asked_headers = False
        self.run_sweep()
        self.assertFalse(self.graph.asked_headers)

    def test_any_age_by_default(self):
        self.graph.folders["inbox"].append(
            message("9", "old@casacultural.com", when="2015-03-01T08:00:00Z"))
        self.assertEqual(self.run_sweep()[H.TRASH], 3)
        self.assertEqual(set(self.graph.since), {None})

    def test_days_limits_the_age(self):
        self.graph.folders["inbox"].append(
            message("9", "old@casacultural.com", when="2015-03-01T08:00:00Z"))
        self.run_sweep(days=30)
        self.assertNotIn("9", {m["id"] for m in self.graph.trash})

    def test_since(self):
        self.assertIsNone(sweep.since(None))
        self.assertIsNone(sweep.since(0))

    def test_no_rules_does_nothing(self):
        done = sweep.sweep(self.graph, [], ("inbox",), say=self.said.append)
        self.assertEqual(sum(done.values()), 0)
        self.assertIn("No rules", self.said[0])


class RestoreTest(Base):
    def test_restore_last_run_and_spare(self):
        self.run_sweep()
        self.graph.folders["inbox"].append(message("10", "late@casacultural.com"))
        self.run_sweep()
        chosen = sweep.restorable(self.hist)
        # Solo la última pasada
        self.assertEqual([e["id"] for e in chosen], ["10"])
        n = sweep.restore(self.graph, self.hist, chosen, say=self.said.append)
        self.assertEqual(n, 1)
        self.assertIn("10", {m["id"] for m in self.graph.folders["inbox"]})
        # Las pasadas siguientes lo dejan en paz
        self.run_sweep()
        self.assertIn("10", {m["id"] for m in self.graph.folders["inbox"]})
        # Y no se puede devolver dos veces
        self.assertEqual([e["id"] for e in sweep.restorable(self.hist)], ["1", "3"])

    def test_restore_by_rule_sender_all(self):
        self.run_sweep(["casacultural.com", "spam.net"])
        self.assertEqual(len(sweep.restorable(self.hist, every=True)), 3)
        self.assertEqual([e["id"] for e in sweep.restorable(self.hist, rule="domain:spam.net")], ["4"])
        self.assertEqual([e["id"] for e in sweep.restorable(self.hist, sender="news@")], ["3"])

    def test_restore_back_to_junk(self):
        self.run_sweep()
        sweep.restore(self.graph, self.hist, sweep.restorable(self.hist, sender="news@"),
                      say=self.said.append)
        self.assertIn("3", {m["id"] for m in self.graph.folders["junkemail"]})

    def test_restore_finds_by_message_id(self):
        self.run_sweep()
        entries = sweep.restorable(self.hist, sender="promo@")
        entries[0]["id"] = "stale"
        self.assertEqual(sweep.restore(self.graph, self.hist, entries, say=self.said.append), 1)
        self.assertIn("1", {m["id"] for m in self.graph.folders["inbox"]})

    def test_restore_gone(self):
        self.run_sweep()
        self.graph.folders["deleteditems"].clear()
        n = sweep.restore(self.graph, self.hist, sweep.restorable(self.hist),
                          say=self.said.append)
        self.assertEqual(n, 0)
        self.assertTrue(all(s.startswith("not found") for s in self.said[-2:]))

    def test_dry_run(self):
        self.run_sweep()
        n = sweep.restore(self.graph, self.hist, sweep.restorable(self.hist),
                          dry_run=True, say=self.said.append)
        self.assertEqual(n, 2)
        self.assertEqual(len(self.graph.trash), 2)


class CountTest(Base):
    def test_top_senders_with_unread(self):
        self.graph.folders["inbox"].append(message("5b", "PROMO@casacultural.com", read=True))
        count = sweep.top_senders(self.graph, ("inbox", "junkemail"))
        self.assertEqual(count["promo@casacultural.com"], [2, 1])

    def test_stats_and_summary(self):
        self.run_sweep(["casacultural.com", "spam.net", "never.com", "keep:jstor.org"])
        rows, gone = sweep.stats(self.hist, [rules.parse(x) for x in
                                             ("casacultural.com", "never.com", "keep:jstor.org")])
        self.assertEqual(rows[0][:2], ("domain:casacultural.com", 2))
        self.assertIn(("domain:never.com", 0, None), rows)
        self.assertEqual([g[0] for g in gone], ["domain:spam.net"])
        actions, by_rule = sweep.summary(self.hist, 7)
        self.assertEqual(actions[H.TRASH], 3)
        self.assertEqual(actions[H.RESCUE], 1)
        self.assertEqual(by_rule.most_common(1)[0], ("domain:casacultural.com", 2))


class LegacyTest(Base):
    def test_old_log_is_converted_once(self):
        self.hist.legacy.write_text(
            "2026-12-04 09:55  2026-12-02 20:56  inbox      CasaCultural@region.example.gov"
            "  [contains:casacultural]  Boletín de diciembre\n")
        entries = self.hist.entries()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["rule"], "contains:casacultural")
        self.assertFalse(self.hist.legacy.exists())
        self.assertEqual(len(self.hist.entries()), 1)
        # Sin id ni Message-ID no se puede devolver
        self.assertEqual(sweep.restorable(self.hist, every=True), [])


if __name__ == "__main__":
    unittest.main()
