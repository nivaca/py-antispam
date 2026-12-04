# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Un buzón falso que responde como Graph, para las pruebas."""

from datetime import datetime, timezone


def message(mid, address, subject="Hi", name="", when=None):
    """A Graph message with only the fields py-antispam asks for."""
    box = {"emailAddress": {"address": address, "name": name}}
    # Por omisión, recibido ahora mismo
    when = when or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"id": mid, "subject": subject, "from": box, "sender": box,
            "receivedDateTime": when, "isRead": False}


class FakeGraph:
    """Folders of messages; move() takes them out and keeps them in 'trash'."""

    def __init__(self, folders: dict[str, list[dict]]):
        self.folders = folders
        self.trash: list[dict] = []
        self.since: list = []
        # Lo que pasó, en orden: ("read", id) o ("move", id)
        self.actions: list[tuple[str, str]] = []

    def messages(self, folder, since=None):
        self.since.append(since)
        # Una copia, para poder mover mientras se recorre; la fecha se respeta
        stamp = since.strftime("%Y-%m-%dT%H:%M:%SZ") if since else ""
        yield from [m for m in self.folders.get(folder, [])
                    if m["receivedDateTime"] >= stamp]

    def mark_read(self, mid):
        self.actions.append(("read", mid))
        for msgs in self.folders.values():
            for m in msgs:
                if m["id"] == mid:
                    m["isRead"] = True
                    return {"id": mid}
        raise KeyError(mid)

    def move(self, mid, destination="deleteditems"):
        self.actions.append(("move", mid))
        for msgs in self.folders.values():
            for m in msgs:
                if m["id"] == mid:
                    msgs.remove(m)
                    self.trash.append(m)
                    return {"id": mid}
        raise KeyError(mid)

    def folder(self, name):
        msgs = self.folders.get(name, [])
        return {"displayName": name, "totalItemCount": len(msgs), "unreadItemCount": 0}
