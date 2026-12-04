# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Pruebas de las reglas: su lectura, cuándo coinciden y qué deciden."""

import tempfile
import unittest
from pathlib import Path

from antispam import rules
from antispam.rules import Cond, Rule
from fakes import message


def block(kind, value):
    return Rule("block", (Cond(kind, value),))


def full(m):
    """The message as Graph gives it with headers."""
    m = dict(m)
    m["internetMessageHeaders"] = m.pop("_headers")
    return m


class ParseTest(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(rules.parse("from:a@b.com"), block("from", "a@b.com"))
        self.assertEqual(rules.parse(" domain : b.com "), block("domain", "b.com"))
        self.assertEqual(rules.parse("contains:casacultural"),
                         block("contains", "casacultural"))
        self.assertEqual(rules.parse("subject:oferta|descuento"),
                         block("subject", "oferta|descuento"))
        self.assertEqual(rules.parse("to:lista@b.com"), block("to", "lista@b.com"))
        self.assertEqual(rules.parse("header:List-Id = x.y"), block("header", "List-Id= x.y"))
        self.assertEqual(rules.parse("header:List-Unsubscribe"),
                         block("header", "List-Unsubscribe"))

    def test_bare_address_and_domain(self):
        self.assertEqual(rules.parse("a@b.com"), block("from", "a@b.com"))
        self.assertEqual(rules.parse("b.com"), block("domain", "b.com"))
        self.assertEqual(rules.parse("@mail.b.co"), block("domain", "mail.b.co"))

    def test_actions(self):
        r = rules.parse("allow:domain:example.edu")
        self.assertEqual(r, Rule("allow", (Cond("domain", "example.edu"),)))
        self.assertEqual(rules.parse("keep:jstor.org").action, "keep")
        self.assertEqual(rules.parse("block:x.com"), block("domain", "x.com"))
        self.assertEqual(str(r), "allow:domain:example.edu")
        # block no se escribe: es lo de siempre
        self.assertEqual(str(rules.parse("block:x.com")), "domain:x.com")

    def test_and(self):
        r = rules.parse("domain:region.example.gov & subject:invitación")
        self.assertEqual(len(r.conds), 2)
        self.assertEqual(str(r), "domain:region.example.gov & subject:invitación")

    def test_blank_and_comment(self):
        self.assertIsNone(rules.parse(""))
        self.assertIsNone(rules.parse("   # nada"))

    def test_errors(self):
        for bad in ("nonsense words", "from:", "subject:(unclosed",
                    "header:Bad Name=x", "header:List-Id=(", "x.com & "):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                rules.parse(bad)


class MatchTest(unittest.TestCase):
    def check(self, rule_text, msg):
        return rules.parse(rule_text).matches(rules.view(msg))

    def test_from_is_exact(self):
        self.assertTrue(self.check("from:Promo@B.com", message("1", "promo@b.com")))
        self.assertFalse(self.check("from:Promo@B.com", message("1", "other@b.com")))

    def test_domain_takes_subdomains(self):
        r = "domain:casacultural.com"
        self.assertTrue(self.check(r, message("1", "x@casacultural.com")))
        self.assertTrue(self.check(r, message("1", "x@news.casacultural.com")))
        # Un dominio que solo termina igual no cuenta
        self.assertFalse(self.check(r, message("1", "x@notcasacultural.com")))

    def test_contains_address_or_name(self):
        r = "contains:casacultural"
        self.assertTrue(self.check(r, message("1", "info@mailer.net", name="CasaCultural")))
        self.assertTrue(self.check(r, message("1", "promo@casacultural.co")))
        self.assertFalse(self.check(r, message("1", "a@b.com", name="Someone")))

    def test_subject(self):
        self.assertTrue(self.check("subject:descuento", message("1", "a@b.c", "¡50% de DESCUENTO!")))
        self.assertFalse(self.check("subject:descuento", message("1", "a@b.c", "Reunión")))

    def test_to(self):
        m = message("1", "a@b.com", to=["todos-profesores@example.edu"])
        self.assertTrue(self.check("to:todos-profesores", m))
        self.assertFalse(self.check("to:estudiantes", m))

    def test_header(self):
        m = full(message("1", "a@b.com", headers={"List-Id": "<boletin.casacultural.org>"}))
        self.assertTrue(self.check("header:list-id=casacultural", m))
        self.assertTrue(self.check("header:List-Id", m))
        self.assertFalse(self.check("header:List-Unsubscribe", m))
        # Sin cabeceras pedidas, una regla de cabecera no coincide
        self.assertFalse(self.check("header:List-Id", message("1", "a@b.com")))

    def test_and_needs_all(self):
        r = "domain:region.example.gov & subject:invitación"
        self.assertTrue(self.check(r, message("1", "x@region.example.gov", "Invitación: expo")))
        self.assertFalse(self.check(r, message("1", "x@region.example.gov", "Contrato")))

    def test_sender_field_counts_too(self):
        msg = message("1", "boss@example.edu")
        msg["sender"] = {"emailAddress": {"address": "bulk@spam.com", "name": ""}}
        self.assertTrue(self.check("spam.com", msg))


class DecideTest(unittest.TestCase):
    def test_allow_wins(self):
        found = [rules.parse(x) for x in
                 ("subject:oferta", "keep:example.edu", "allow:example.edu")]
        msg = message("1", "decano@example.edu", "Oferta de cursos")
        self.assertEqual(rules.decide(found, msg).action, "allow")

    def test_keep_over_block(self):
        found = [rules.parse(x) for x in ("subject:oferta", "keep:jstor.org")]
        msg = message("1", "news@jstor.org", "Oferta")
        self.assertEqual(rules.decide(found, msg).action, "keep")

    def test_none(self):
        self.assertIsNone(rules.decide([rules.parse("x.com")], message("1", "a@b.com")))

    def test_needs_headers(self):
        self.assertFalse(rules.needs_headers([rules.parse("x.com")]))
        self.assertTrue(rules.needs_headers([rules.parse("x.com & header:List-Id")]))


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
        self.assertEqual(again, [block("from", "a@b.com")])
        self.assertEqual(len(rules.load(self.path)), 3)

    def test_add_with_action(self):
        rules.add(self.path, ["example.edu"], action="allow")
        self.assertIn("allow:domain:example.edu\n", self.path.read_text())

    def test_add_checks_before_writing(self):
        with self.assertRaises(ValueError):
            rules.add(self.path, ["good.com", "subject:("])
        self.assertFalse(self.path.exists())

    def test_remove_keeps_the_rest(self):
        self.path.parent.mkdir()
        self.path.write_text("# mine\ndomain:a.com\nallow:b.com\nc.com\n")
        gone = rules.remove(self.path, ["a.com", "domain:c.com", "b.com"])
        # "b.com" es un bloqueo, no la regla allow
        self.assertEqual([str(r) for r in gone], ["domain:a.com", "domain:c.com"])
        self.assertEqual(self.path.read_text(), "# mine\nallow:b.com\n")
        self.assertEqual(rules.remove(self.path, ["nothere.com"]), [])

    def test_load_names_the_bad_line(self):
        self.path.parent.mkdir()
        self.path.write_text("good.com\n\nbad line here\n")
        with self.assertRaisesRegex(ValueError, r"rules.txt:3:"):
            rules.load(self.path)


if __name__ == "__main__":
    unittest.main()
