# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Pruebas del buzón IMAP con una conexión falsa que responde como
imaplib, y una pasada completa sobre ella."""

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from antispam import history as H, imap, rules, sweep
from antispam.imap import Imap, ImapError


def raw(sender, subject, mid, extra=""):
    return (f"From: {sender}\r\nTo: Nicolas <n@example.org>\r\nSubject: {subject}\r\n"
            f"Message-ID: {mid}\r\n{extra}\r\n").encode()


class FakeConn:
    """Enough of imaplib.IMAP4 for py-antispam, with folders in memory."""

    def __init__(self, caps="IMAP4rev1 MOVE UIDPLUS SPECIAL-USE", special=True):
        self.caps = caps
        self.special = special
        # carpeta -> {uid: [flags, cabeceras, fecha]}
        self.boxes = {"INBOX": {}, "Spam": {}, "Trash": {}}
        self.validity = {"INBOX": "11", "Spam": "22", "Trash": "33"}
        self.next_uid = 100
        self.current = None
        self.resp: dict = {}
        self.log: list = []

    def add(self, box, uid, sender, subject, mid, flags="", date="02-Dec-2026 20:56:00 -0500",
            extra=""):
        self.boxes[box][uid] = [flags, raw(sender, subject, mid, extra), date]

    def capability(self):
        return "OK", [self.caps.encode()]

    def list(self):
        if self.special:
            return "OK", [b'(\\HasNoChildren) "/" "INBOX"',
                          b'(\\HasNoChildren \\Junk) "/" "Spam"',
                          b'(\\HasNoChildren \\Trash) "/" Trash']
        return "OK", [b'() "/" INBOX', b'() "/" "Junk E-mail"', b'() "/" "Deleted Items"']

    @staticmethod
    def name(arg):
        return arg[1:-1] if arg.startswith('"') else arg

    def select(self, mailbox, readonly=False):
        name = self.name(mailbox)
        if name not in self.boxes:
            return "NO", [b"no such mailbox"]
        self.current = name
        self.resp = {"UIDVALIDITY": [self.validity[name].encode()]}
        return "OK", [str(len(self.boxes[name])).encode()]

    def response(self, code):
        return code, self.resp.pop(code, [None])

    def status(self, mailbox, items):
        msgs = self.boxes[self.name(mailbox)]
        unseen = sum("\\Seen" not in f for f, _, _ in msgs.values())
        return "OK", [f'"{self.name(mailbox)}" (MESSAGES {len(msgs)} UNSEEN {unseen})'.encode()]

    def uid(self, command, *args):
        self.log.append((command, args))
        box = self.boxes[self.current]
        if command == "SEARCH":
            if args[0] == "HEADER":
                want = self.name(args[2])
                found = [u for u, (_, r, _) in box.items() if want.encode() in r]
            else:
                found = list(box)
            return "OK", [" ".join(str(u) for u in sorted(found)).encode()]
        if command == "FETCH":
            out = []
            for u in (int(x) for x in args[0].split(",")):
                flags, r, date = box[u]
                if "INTERNALDATE" in args[1]:
                    # Algunos servidores mandan FLAGS después del literal
                    out.append((f'1 (UID {u} INTERNALDATE "{date}" BODY[HEADER] {{{len(r)}}}'.encode(), r))
                    out.append(f" FLAGS ({flags}))".encode())
                else:
                    out.append((f"1 (UID {u} BODY[HEADER] {{{len(r)}}}".encode(), r))
                    out.append(b")")
            return "OK", out
        if command == "STORE":
            u = int(args[0])
            box[u][0] = (box[u][0] + " " + args[2].strip("()")).strip()
            return "OK", [None]
        if command in ("MOVE", "COPY"):
            u, dest = int(args[0]), self.name(args[1])
            self.next_uid += 1
            self.boxes[dest][self.next_uid] = list(box[u])
            if command == "MOVE":
                del box[u]
                self.resp["COPYUID"] = [f"{self.validity[dest]} {u} {self.next_uid}".encode()]
            return "OK", [None]
        if command == "EXPUNGE":
            u = int(args[0])
            del box[u]
            return "OK", [None]
        raise AssertionError(command)

    def expunge(self):
        self.log.append(("expunge", ()))
        for u in [u for u, (f, _, _) in self.boxes[self.current].items() if "\\Deleted" in f]:
            del self.boxes[self.current][u]
        return "OK", [None]

    def logout(self):
        return "BYE", [None]


class ImapTest(unittest.TestCase):
    def setUp(self):
        self.conn = FakeConn()
        self.conn.add("INBOX", 5, "Casa Cultural <CasaCultural@region.example.gov>",
                      "=?utf-8?q?Invitaci=C3=B3n?=", "<a@x>")
        self.conn.add("INBOX", 6, "colega@example.edu", "Clase", "<b@x>", flags="\\Seen")
        self.conn.add("Spam", 7, "news@jstor.org", "New issue", "<c@x>",
                      extra="List-Id: <alerts.jstor.org>\r\n")
        self.box = Imap(factory=lambda: self.conn)

    def test_folder_names_by_special_use(self):
        self.assertEqual(self.box.names(), {"inbox": "INBOX", "junkemail": "Spam",
                                            "deleteditems": "Trash"})

    def test_folder_names_by_guess_and_override(self):
        conn = FakeConn(special=False)
        box = Imap(factory=lambda: conn)
        self.assertEqual(box.names()["junkemail"], "Junk E-mail")
        self.assertEqual(box.names()["deleteditems"], "Deleted Items")
        box = Imap(factory=lambda: conn, folders={"junkemail": "Other"})
        self.assertEqual(box.names()["junkemail"], "Other")

    def test_missing_trash(self):
        conn = FakeConn()
        conn.list = lambda: ("OK", [b'() "/" INBOX'])
        with self.assertRaisesRegex(ImapError, "no deleteditems folder"):
            Imap(factory=lambda: conn).real("deleteditems")

    def test_messages_in_graph_shape(self):
        msgs = self.box.messages("inbox")
        # Misma fecha: primero el UID más alto, el más nuevo
        self.assertEqual([m["id"] for m in msgs], ["11:6:INBOX", "11:5:INBOX"])
        msgs.reverse()
        m = msgs[0]
        self.assertEqual(m["from"]["emailAddress"],
                         {"address": "CasaCultural@region.example.gov", "name": "Casa Cultural"})
        self.assertEqual(m["subject"], "Invitación")
        self.assertEqual(m["receivedDateTime"], "2026-12-03T01:56:00Z")
        self.assertEqual(m["internetMessageId"], "<a@x>")
        self.assertFalse(m["isRead"])
        self.assertTrue(msgs[1]["isRead"])
        self.assertNotIn("internetMessageHeaders", m)
        self.assertEqual(m["toRecipients"][0]["emailAddress"]["address"], "n@example.org")

    def test_since_and_headers(self):
        self.box.messages("junkemail", datetime(2026, 11, 4, tzinfo=timezone.utc), headers=True)
        self.assertEqual(self.conn.log[0], ("SEARCH", ("SINCE", "04-Nov-2026")))
        m = self.box.messages("junkemail", headers=True)[0]
        names = [h["name"] for h in m["internetMessageHeaders"]]
        self.assertIn("List-Id", names)

    def test_status(self):
        self.assertEqual(self.box.folder("inbox"),
                         {"displayName": "INBOX", "totalItemCount": 2, "unreadItemCount": 1})

    def test_mark_read_and_move(self):
        self.box.mark_read("11:5:INBOX")
        new = self.box.move("11:5:INBOX", "deleteditems")
        self.assertEqual(new, "33:101:Trash")
        self.assertIn("\\Seen", self.conn.boxes["Trash"][101][0])
        self.assertNotIn(5, self.conn.boxes["INBOX"])
        # Y de vuelta, con el id nuevo
        back = self.box.move(new, "inbox")
        self.assertEqual(back, "11:102:INBOX")

    def test_move_without_move_command(self):
        self.conn.caps = "IMAP4rev1 UIDPLUS"
        box = Imap(factory=lambda: self.conn)
        self.assertIsNone(box.move("11:5:INBOX", "deleteditems"))
        self.assertNotIn(5, self.conn.boxes["INBOX"])
        self.assertIn(("EXPUNGE", ("5",)), self.conn.log)
        # Sin COPYUID se busca por Message-ID
        self.assertEqual(box.find("deleteditems", "<a@x>"), "33:101:Trash")

    def test_stale_validity(self):
        self.conn.validity["INBOX"] = "99"
        with self.assertRaisesRegex(ImapError, "folder changed"):
            self.box.mark_read("11:5:INBOX")

    def test_headers(self):
        names = [h["name"] for h in self.box.headers("22:7:Spam")]
        self.assertIn("List-Id", names)

    def test_full_pass_and_restore(self):
        with tempfile.TemporaryDirectory() as d:
            hist = H.History(Path(d) / "h.jsonl", Path(d) / "s.json")
            found = [rules.parse("contains:casacultural"), rules.parse("keep:jstor.org")]
            done = sweep.sweep(self.box, found, ("inbox", "junkemail"), history=hist,
                               say=lambda s: None)
            self.assertEqual((done[H.TRASH], done[H.RESCUE]), (1, 1))
            self.assertEqual(len(self.conn.boxes["Trash"]), 1)
            self.assertEqual(len(self.conn.boxes["INBOX"]), 2)
            n = sweep.restore(self.box, hist, sweep.restorable(hist), say=lambda s: None)
            self.assertEqual(n, 1)
            self.assertEqual(len(self.conn.boxes["Trash"]), 0)

    def test_password(self):
        self.assertEqual(imap.password_from({"password_command": "echo secreto"}), "secreto")
        with self.assertRaisesRegex(ImapError, "failed"):
            imap.password_from({"password_command": "false"})
        self.assertEqual(imap.password_from({"password": "x"}), "x")

    def test_settings(self):
        box = Imap.from_settings({"host": "h", "user": "u", "password": "p",
                                  "cafile": "~/bridge.pem", "port": 1143})
        self.assertEqual(box.cafile, str(Path.home() / "bridge.pem"))
        self.assertEqual(box.port, 1143)

    def test_settings_need_host(self):
        with self.assertRaisesRegex(ImapError, "host and user"):
            Imap.from_settings({"user": "me"})

    def test_parse_list(self):
        self.assertEqual(imap.parse_list(b'(\\Junk) "." "Bulk \\"Mail\\""'), ({"\\junk"}, 'Bulk "Mail"'))
        self.assertEqual(imap.quote('a "b"'), '"a \\"b\\""')


if __name__ == "__main__":
    unittest.main()
