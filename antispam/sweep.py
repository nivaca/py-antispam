# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Una pasada: revisa las bandejas, aplica las reglas, y marca como
leído y mueve a la papelera (Elementos eliminados) lo que coincida. Cada mensaje movido
queda anotado en el registro, para poder ver después qué se fue y por qué.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from antispam.rules import Rule, first_match, senders


@dataclass
class Hit:
    folder: str
    message: dict
    rule: Rule

    def line(self) -> str:
        """One line for the terminal and the log."""
        who = senders(self.message)
        address = who[0][0] if who else "?"
        when = (self.message.get("receivedDateTime") or "")[:16].replace("T", " ")
        subject = self.message.get("subject") or "(no subject)"
        return f"{when}  {self.folder:<9}  {address}  [{self.rule}]  {subject}"


def since(days: int | None, now: datetime | None = None) -> datetime | None:
    """The moment DAYS days ago; None (no limit) if DAYS is None or 0."""
    if not days:
        return None
    return (now or datetime.now(timezone.utc)) - timedelta(days=days)


def find(graph, rules: list[Rule], folders, days: int | None = None) -> list[Hit]:
    """The messages of FOLDERS that match a rule (of the last DAYS days, if given)."""
    hits = []
    start = since(days)
    for folder in folders:
        for message in graph.messages(folder, start):
            rule = first_match(rules, message)
            if rule:
                hits.append(Hit(folder, message, rule))
    return hits


def sweep(graph, rules: list[Rule], folders, days: int | None = None,
          dry_run: bool = False, log: Path | None = None, say=print) -> int:
    """Mark what matches as read and move it to Deleted Items; how many were
    (or would be) moved."""
    if not rules:
        say("No rules yet: add some with 'antispam block'.")
        return 0
    hits = find(graph, rules, folders, days)
    for hit in hits:
        if not dry_run:
            # Leído antes de ir a la papelera, para que no cuente como nuevo
            if not hit.message.get("isRead"):
                graph.mark_read(hit.message["id"])
            graph.move(hit.message["id"])
            # El registro se escribe mensaje por mensaje, por si algo falla
            if log:
                write_log(log, hit)
        say(("would move  " if dry_run else "moved  ") + hit.line())
    return len(hits)


def write_log(log: Path, hit: Hit) -> None:
    log.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
    with log.open("a", encoding="utf-8") as f:
        f.write(f"{stamp}  {hit.line()}\n")


def top_senders(graph, folders, days: int | None = None) -> Counter:
    """How many messages each sender address sent to FOLDERS (in the last DAYS, if given)."""
    count = Counter()
    start = since(days)
    for folder in folders:
        for message in graph.messages(folder, start):
            who = senders(message)
            if who:
                # La dirección de From, en minúsculas
                count[who[0][0].casefold()] += 1
    return count
