# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""El historial de lo que hizo el programa, un objeto JSON por línea.

Cada entrada dice cuándo, en qué pasada, qué acción (trash, rescue,
restore, unsubscribe), de qué carpeta a cuál, el identificador del
mensaje, su remitente, su asunto y la regla. Con él se deshace lo hecho
(restore), se cuentan las reglas (stats) y se arma el resumen semanal.

También guarda la lista de mensajes «perdonados»: los que se devolvieron
de la papelera y que ninguna pasada debe volver a mover.
"""

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

# Acciones que sacan un mensaje de donde estaba
TRASH = "trash"
RESCUE = "rescue"
RESTORE = "restore"
UNSUBSCRIBE = "unsubscribe"
# Una línea del registro de texto de las primeras pruebas
LEGACY = re.compile(r"(\S+ \S+)  (\S+ \S+)  (\S+)\s+(\S+)  \[(.*?)\]  (.*)")


def now() -> str:
    """The local time, as the log writes it."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def run_id() -> str:
    """A name for one pass: two passes in the same second differ."""
    return datetime.now().astimezone().isoformat(timespec="microseconds")


class History:
    def __init__(self, path: Path, spared: Path, legacy: Path | None = None):
        self.path = path
        self.spared_path = spared
        # El registro de texto de las primeras versiones, si existe
        self.legacy = legacy

    # --- entradas ---

    def append(self, **entry) -> dict:
        entry = {"time": now(), **entry}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def entries(self) -> list[dict]:
        """Every entry, oldest first (the old text log is converted once)."""
        self.convert_legacy()
        if not self.path.exists():
            return []
        found = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                found.append(json.loads(line))
            except ValueError:
                # Una línea rota (un corte a mitad de escritura) se salta
                continue
        return found

    def since(self, days: int) -> list[dict]:
        """The entries of the last DAYS days."""
        start = (datetime.now().astimezone() - timedelta(days=days)).isoformat()
        return [e for e in self.entries() if e.get("time", "") >= start]

    def convert_legacy(self) -> None:
        """Turn the old moved.log (text) into entries, then rename it."""
        if not self.legacy or not self.legacy.exists():
            return
        lines = self.legacy.read_text(encoding="utf-8").splitlines()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            for line in lines:
                entry = parse_legacy(line)
                if entry:
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        # Se guarda aparte, por si acaso, y no se vuelve a leer
        self.legacy.rename(self.legacy.with_suffix(".log.old"))

    # --- mensajes perdonados ---

    def spared(self) -> set[str]:
        try:
            return set(json.loads(self.spared_path.read_text()))
        except (OSError, ValueError):
            return set()

    def spare(self, *keys: str) -> None:
        """Never move these messages again (by id or Message-ID)."""
        keys = {k for k in keys if k}
        if not keys:
            return
        found = self.spared() | keys
        self.spared_path.parent.mkdir(parents=True, exist_ok=True)
        self.spared_path.write_text(json.dumps(sorted(found)))


def parse_legacy(text: str) -> dict | None:
    """An entry from a line of the old log:
    'WHEN  RECEIVED  FOLDER  ADDRESS  [RULE]  SUBJECT'."""
    m = LEGACY.match(text)
    if not m:
        return None
    when, received, folder, address, rule, subject = m.groups()
    return {"time": when.replace(" ", "T"), "run": "legacy", "action": TRASH,
            "folder": folder, "to": "deleteditems", "id": None,
            "message_id": None, "from": address, "subject": subject,
            "rule": rule, "received": received}


def line(entry: dict) -> str:
    """One line of the log, for people."""
    when = entry.get("time", "")[:16].replace("T", " ")
    where = f"{entry.get('folder') or '?'}->{entry.get('to') or '?'}"
    rule = f"  [{entry['rule']}]" if entry.get("rule") else ""
    subject = entry.get("subject") or ""
    return (f"{when}  {entry.get('action', '?'):<11}  {where:<23}  "
            f"{entry.get('from') or '?'}{rule}  {subject}").rstrip()
