# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Una pasada por las bandejas, y lo que se hace con el historial.

En cada pasada, lo que coincide con una regla de bloqueo se marca como
leído y va a Elementos eliminados; lo que una regla keep: encuentra en
Correo no deseado vuelve a la Bandeja de entrada; lo que una regla allow:
protege, o lo que se devolvió antes de la papelera, no se toca. Todo
queda en el historial, de donde salen restore, stats y el resumen.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from antispam import history as H
from antispam.errors import MailboxError
from antispam.rules import Rule, decide, needs_headers, senders

TRASH_FOLDER = "deleteditems"
JUNK_FOLDER = "junkemail"
INBOX = "inbox"


@dataclass
class Hit:
    folder: str
    message: dict
    rule: Rule

    @property
    def action(self) -> str:
        return H.TRASH if self.rule.action == "block" else H.RESCUE

    @property
    def destination(self) -> str:
        return TRASH_FOLDER if self.action == H.TRASH else INBOX

    def line(self) -> str:
        """One line for the terminal."""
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


def messages(mailbox, folder: str, start, headers: bool = False):
    """The messages of a folder, asking for headers only when needed."""
    if headers:
        return mailbox.messages(folder, start, headers=True)
    return mailbox.messages(folder, start)


def keys(message: dict) -> set[str]:
    """What identifies a message for the spared list."""
    return {k for k in (message.get("id"), message.get("internetMessageId")) if k}


def find(mailbox, rules: list[Rule], folders, days: int | None = None,
         spared: set[str] = frozenset()) -> list[Hit]:
    """What a pass would do: the messages to trash, and those to rescue."""
    hits = []
    start = since(days)
    want_headers = needs_headers(rules)
    for folder in folders:
        for message in messages(mailbox, folder, start, want_headers):
            # Lo que se devolvió de la papelera no se vuelve a mover
            if keys(message) & spared:
                continue
            rule = decide(rules, message)
            if rule is None or rule.action == "allow":
                continue
            # keep: solo saca del correo no deseado
            if rule.action == "keep" and folder != JUNK_FOLDER:
                continue
            hits.append(Hit(folder, message, rule))
    return hits


def sweep(mailbox, rules: list[Rule], folders, days: int | None = None,
          dry_run: bool = False, history: H.History | None = None,
          say=print) -> Counter:
    """One pass; how many messages were (or would be) trashed and rescued."""
    done = Counter()
    if not rules:
        say("No rules yet: add some with 'antispam block'.")
        return done
    spared = history.spared() if history else set()
    run = H.run_id()
    for hit in find(mailbox, rules, folders, days, spared):
        if dry_run:
            label = "would trash" if hit.action == H.TRASH else "would rescue"
        else:
            label = "trashed" if hit.action == H.TRASH else "rescued"
            mid = hit.message["id"]
            # Leído antes de ir a la papelera, para que no cuente como nuevo
            if hit.action == H.TRASH and not hit.message.get("isRead"):
                mailbox.mark_read(mid)
            new_id = mailbox.move(mid, hit.destination)
            # El historial se escribe mensaje por mensaje, por si algo falla
            if history:
                record(history, run, hit, new_id)
        done[hit.action] += 1
        say(f"{label:<13}{hit.line()}")
    return done


def record(history: H.History, run: str, hit: Hit, new_id: str | None) -> None:
    who = senders(hit.message)
    history.append(run=run, action=hit.action, folder=hit.folder,
                   to=hit.destination, id=new_id,
                   message_id=hit.message.get("internetMessageId"),
                   **{"from": who[0][0] if who else None},
                   subject=hit.message.get("subject") or "",
                   rule=str(hit.rule),
                   received=hit.message.get("receivedDateTime"))


# --- deshacer ---

def key(entry: dict) -> str | None:
    """What identifies the message of a log entry."""
    return entry.get("message_id") or entry.get("id")


def restorable(history: H.History, rule: str | None = None,
               sender: str | None = None, days: int | None = None,
               every: bool = False) -> list[dict]:
    """Trashed messages not restored yet. With no choice (rule, sender,
    days, every), those of the last pass that trashed something."""
    entries = history.entries()
    back = {key(e) for e in entries if e.get("action") == H.RESTORE}
    found = [e for e in entries if e.get("action") == H.TRASH
             and key(e) and key(e) not in back]
    if rule:
        found = [e for e in found if e.get("rule") == rule]
    if sender:
        s = sender.casefold()
        found = [e for e in found if s in (e.get("from") or "").casefold()]
    if days:
        start = (datetime.now().astimezone() - timedelta(days=days)).isoformat()
        found = [e for e in found if e.get("time", "") >= start]
    if not (rule or sender or days or every) and found:
        newest = found[-1].get("run")
        found = [e for e in found if e.get("run") == newest]
    return found


def restore(mailbox, history: H.History, entries: list[dict],
            dry_run: bool = False, say=print) -> int:
    """Move trashed messages back where they came from; how many."""
    n = 0
    for e in entries:
        label = f"{e.get('from')}  {e.get('subject')}"
        if dry_run:
            say(f"would restore  {label}")
            n += 1
            continue
        home = e.get("folder") or INBOX
        new_id = None
        # Primero por su id; si ya no sirve, se busca por el Message-ID
        for mid in (e.get("id"), "find"):
            if mid == "find":
                mid = e.get("message_id") and mailbox.find(TRASH_FOLDER, e["message_id"])
            if not mid:
                continue
            try:
                new_id = mailbox.move(mid, home)
                break
            except MailboxError:
                continue
        if not new_id:
            say(f"not found      {label}")
            continue
        history.spare(new_id, e.get("message_id"))
        history.append(run=H.run_id(), action=H.RESTORE, folder=TRASH_FOLDER,
                       to=home, id=new_id, message_id=e.get("message_id"),
                       **{"from": e.get("from")}, subject=e.get("subject"),
                       rule=e.get("rule"))
        say(f"restored       {label}")
        n += 1
    return n


# --- remitentes y estadísticas ---

def top_senders(mailbox, folders, days: int | None = None) -> dict[str, list[int]]:
    """{address: [messages, unread]} of the senders to FOLDERS."""
    count: dict[str, list[int]] = {}
    start = since(days)
    for folder in folders:
        for message in mailbox.messages(folder, start):
            who = senders(message)
            if who:
                # La dirección de From, en minúsculas
                c = count.setdefault(who[0][0].casefold(), [0, 0])
                c[0] += 1
                c[1] += 0 if message.get("isRead") else 1
    return count


def stats(history: H.History, rules: list[Rule], days: int | None = None):
    """([(rule, hits, last time)] of the rules of the file, the busiest
    first; and the same for rules of the log no longer in the file)."""
    entries = history.since(days) if days else history.entries()
    hits: Counter = Counter()
    last: dict[str, str] = {}
    for e in entries:
        if e.get("action") in (H.TRASH, H.RESCUE) and e.get("rule"):
            hits[e["rule"]] += 1
            last[e["rule"]] = max(last.get(e["rule"], ""), e.get("time", ""))
    names = [str(r) for r in rules]
    rows = sorted(((n, hits[n], last.get(n)) for n in names), key=lambda r: -r[1])
    # Reglas que actuaron pero ya no están en el archivo
    gone = [(n, hits[n], last[n]) for n in hits if n not in names]
    return rows, gone


def summary(history: H.History, days: int = 7) -> tuple[Counter, Counter]:
    """(actions, rules) of the last DAYS days: how many of each."""
    actions: Counter = Counter()
    by_rule: Counter = Counter()
    for e in history.since(days):
        if e.get("action") in (H.TRASH, H.RESCUE, H.RESTORE, H.UNSUBSCRIBE):
            actions[e["action"]] += 1
        if e.get("action") == H.TRASH and e.get("rule"):
            by_rule[e["rule"]] += 1
    return actions, by_rule
