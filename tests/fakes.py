# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Un buzón falso que responde como Graph, para las pruebas."""


def message(mid, address, subject="Hi", name="", when="2026-12-01T10:00:00Z"):
    """A Graph message with only the fields py-antispam asks for."""
    box = {"emailAddress": {"address": address, "name": name}}
    return {"id": mid, "subject": subject, "from": box, "sender": box,
            "receivedDateTime": when}


class FakeGraph:
    """Folders of messages; move() takes them out and keeps them in 'trash'."""

    def __init__(self, folders: dict[str, list[dict]]):
        self.folders = folders
        self.trash: list[dict] = []

    def messages(self, folder, since):
        # Una copia, para poder mover mientras se recorre
        yield from list(self.folders.get(folder, []))

    def move(self, mid, destination="deleteditems"):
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
