# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Un buzón falso que responde como Graph, para las pruebas."""

from datetime import datetime, timezone

from antispam.errors import MailboxError


def message(mid, address, subject="Hi", name="", when=None, to=(),
            headers=None, read=False):
    """A Graph message with only the fields py-antispam asks for."""
    box = {"emailAddress": {"address": address, "name": name}}
    # Por omisión, recibido ahora mismo
    when = when or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    m = {"id": mid, "subject": subject, "from": box, "sender": box,
         "toRecipients": [{"emailAddress": {"address": a, "name": ""}} for a in to],
         "ccRecipients": [], "receivedDateTime": when, "isRead": read,
         "internetMessageId": f"<{mid}@example>"}
    # Las cabeceras solo se dan si se piden (como Graph)
    m["_headers"] = [{"name": k, "value": v} for k, v in (headers or {}).items()]
    return m


class FakeGraph:
    """Folders of messages; move() takes them from one to another."""

    def __init__(self, folders: dict[str, list[dict]]):
        self.folders = {"deleteditems": [], **folders}
        self.since: list = []
        # Lo que pasó, en orden: ("read", id), ("move", id, destino)
        self.actions: list[tuple] = []
        self.asked_headers = False

    @property
    def trash(self) -> list[dict]:
        return self.folders["deleteditems"]

    def messages(self, folder, since=None, headers=False):
        self.since.append(since)
        self.asked_headers = self.asked_headers or headers
        stamp = since.strftime("%Y-%m-%dT%H:%M:%SZ") if since else ""
        out = []
        for m in self.folders.get(folder, []):
            if m["receivedDateTime"] < stamp:
                continue
            m = {k: v for k, v in m.items() if k != "_headers"}
            if headers:
                m["internetMessageHeaders"] = self.where(m["id"])[1]["_headers"]
            out.append(m)
        return out

    def where(self, mid):
        for name, msgs in self.folders.items():
            for m in msgs:
                if m["id"] == mid:
                    return name, m
        raise MailboxError(f"no message {mid}")

    def headers(self, mid):
        return self.where(mid)[1]["_headers"]

    def find(self, folder, message_id):
        return next((m["id"] for m in self.folders.get(folder, [])
                     if m["internetMessageId"] == message_id), None)

    def mark_read(self, mid):
        self.actions.append(("read", mid))
        self.where(mid)[1]["isRead"] = True

    def move(self, mid, destination="deleteditems"):
        self.actions.append(("move", mid, destination))
        name, m = self.where(mid)
        self.folders[name].remove(m)
        self.folders.setdefault(destination, []).append(m)
        return mid

    def folder(self, name):
        msgs = self.folders.get(name, [])
        return {"displayName": name, "totalItemCount": len(msgs),
                "unreadItemCount": sum(not m["isRead"] for m in msgs)}
