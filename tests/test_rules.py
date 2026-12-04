# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Pruebas de las reglas: su lectura y cuándo coinciden."""

import tempfile
import unittest
from pathlib import Path

from antispam import rules
from antispam.rules import Rule
from fakes import message


class ParseTest(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(rules.parse("from:a@b.com"), Rule("from", "a@b.com"))
        self.assertEqual(rules.parse(" domain : b.com "), Rule("domain", "b.com"))
        self.assertEqual(rules.parse("contains:casacultural"),
                         Rule("contains", "casacultural"))
        self.assertEqual(rules.parse("subject:oferta|descuento"),
                         Rule("subject", "oferta|descuento"))

    def test_bare_address_and_domain(self):
        self.assertEqual(rules.parse("a@b.com"), Rule("from", "a@b.com"))
        self.assertEqual(rules.parse("b.com"), Rule("domain", "b.com"))
        self.assertEqual(rules.parse("@mail.b.co"), Rule("domain", "mail.b.co"))

    def test_blank_and_comment(self):
        self.assertIsNone(rules.parse(""))
        self.assertIsNone(rules.parse("   # nada"))

    def test_errors(self):
        for bad in ("nonsense words", "from:", "subject:(unclosed"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                rules.parse(bad)


class MatchTest(unittest.TestCase):
    def test_from_is_exact(self):
        r = Rule("from", "Promo@B.com")
        self.assertTrue(r.matches([("promo@b.com", "")], ""))
        self.assertFalse(r.matches([("other@b.com", "")], ""))

    def test_domain_takes_subdomains(self):
        r = Rule("domain", "casacultural.com")
        self.assertTrue(r.matches([("x@casacultural.com", "")], ""))
        self.assertTrue(r.matches([("x@news.casacultural.com", "")], ""))
        # Un dominio que solo termina igual no cuenta
        self.assertFalse(r.matches([("x@notcasacultural.com", "")], ""))

    def test_contains_address_or_name(self):
        r = Rule("contains", "casacultural")
        self.assertTrue(r.matches([("info@mailer.net", "Casa Cultural | CasaCultural")], ""))
        self.assertTrue(r.matches([("promo@casacultural.co", "")], ""))
        self.assertFalse(r.matches([("a@b.com", "Someone")], ""))

    def test_subject(self):
        r = Rule("subject", "descuento")
        self.assertTrue(r.matches([], "¡50% de DESCUENTO hoy!"))
        self.assertFalse(r.matches([], "Reunión del comité"))

    def test_first_match_looks_at_sender_too(self):
        msg = message("1", "boss@example.edu")
        msg["sender"] = {"emailAddress": {"address": "bulk@spam.com", "name": ""}}
        rule = rules.first_match([Rule("domain", "spam.com")], msg)
        self.assertEqual(rule, Rule("domain", "spam.com"))

    def test_no_match(self):
        self.assertIsNone(rules.first_match([Rule("domain", "x.com")],
                                            message("1", "a@b.com")))


class FileTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "sub" / "rules.txt"

    def tearDown(self):
        self.dir.cleanup()

    def test_missing_file_has_no_rules(self):
        self.assertEqual(rules.load(self.path), [])

    def test_add_writes_template_and_skips_repeats(self):
        new = rules.add(self.path, ["casacultural.com", "contains:promo"])
        self.assertEqual(len(new), 2)
        self.assertIn("# py-antispam rules", self.path.read_text())
        again = rules.add(self.path, ["domain:casacultural.com", "a@b.com"])
        self.assertEqual(again, [Rule("from", "a@b.com")])
        self.assertEqual(len(rules.load(self.path)), 3)

    def test_add_checks_before_writing(self):
        with self.assertRaises(ValueError):
            rules.add(self.path, ["good.com", "subject:("])
        self.assertFalse(self.path.exists())

    def test_load_names_the_bad_line(self):
        self.path.parent.mkdir()
        self.path.write_text("good.com\n\nbad line here\n")
        with self.assertRaisesRegex(ValueError, r"rules.txt:3:"):
            rules.load(self.path)


if __name__ == "__main__":
    unittest.main()
