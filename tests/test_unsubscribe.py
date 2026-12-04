# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Pruebas de la baja: lectura de las cabeceras y el POST de un clic."""

import io
import unittest
import urllib.error

from antispam import rules, unsubscribe
from antispam.unsubscribe import Offer
from fakes import FakeGraph, message


def headers(**kw):
    return [{"name": k.replace("_", "-"), "value": v} for k, v in kw.items()]


class MethodsTest(unittest.TestCase):
    def offer(self, **kw):
        return unsubscribe.methods(Offer("a@b.com", {}, "b.com"), headers(**kw))

    def test_one_click(self):
        o = self.offer(List_Unsubscribe="<mailto:u@b.com>, <https://b.com/u?x=1>",
                       List_Unsubscribe_Post="List-Unsubscribe=One-Click")
        self.assertEqual(o.one_click, "https://b.com/u?x=1")
        self.assertEqual(o.mailtos, ["mailto:u@b.com"])
        self.assertEqual(o.how, "one-click")

    def test_link_without_post(self):
        o = self.offer(List_Unsubscribe="<https://b.com/u>")
        self.assertIsNone(o.one_click)
        self.assertEqual(o.how, "link")

    def test_one_click_needs_https(self):
        o = self.offer(List_Unsubscribe="<http://b.com/u>",
                       List_Unsubscribe_Post="List-Unsubscribe=One-Click")
        self.assertIsNone(o.one_click)
        self.assertEqual(o.how, "link")

    def test_mail_and_none(self):
        self.assertEqual(self.offer(List_Unsubscribe="<mailto:x@b.com>").how, "mail")
        self.assertEqual(self.offer(Subject="x").how, "none")


class CandidatesTest(unittest.TestCase):
    def test_newest_per_sender_blocked_only(self):
        g = FakeGraph({
            "inbox": [message("1", "promo@b.com", when="2026-11-01T00:00:00Z",
                              headers={"List-Unsubscribe": "<https://old>"}),
                      message("2", "promo@b.com", when="2026-12-01T00:00:00Z",
                              headers={"List-Unsubscribe": "<https://new>"}),
                      message("3", "friend@c.com")],
        })
        g.folders["deleteditems"].append(message("4", "x@b.com"))
        offers = unsubscribe.candidates(g, [rules.parse("b.com"), rules.parse("allow:x@b.com")])
        self.assertEqual([o.sender for o in offers], ["promo@b.com"])
        self.assertEqual(offers[0].links, ["https://new"])


class Answer(io.BytesIO):
    status = 200


class OneClickTest(unittest.TestCase):
    def test_post(self):
        sent = []

        def opener(req, timeout):
            sent.append(req)
            return Answer(b"")

        ok, said = unsubscribe.one_click("https://b.com/u", opener=opener)
        self.assertTrue(ok)
        self.assertEqual(sent[0].get_method(), "POST")
        self.assertEqual(sent[0].data, b"List-Unsubscribe=One-Click")
        self.assertEqual(sent[0].get_header("Content-type"),
                         "application/x-www-form-urlencoded")

    def test_refused_and_plain_http(self):
        def opener(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 410, "Gone", None, None)

        self.assertEqual(unsubscribe.one_click("https://b.com/u", opener=opener),
                         (False, "HTTP 410"))
        self.assertEqual(unsubscribe.one_click("http://b.com/u"), (False, "not https"))


if __name__ == "__main__":
    unittest.main()
