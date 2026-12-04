# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Las reglas que deciden qué mensajes van a la papelera.

El archivo de reglas tiene una regla por línea, con la forma TIPO:VALOR:

    from:promo@casacultural.com   una dirección exacta
    domain:casacultural.com       un dominio y sus subdominios
    contains:casacultural         texto en la dirección o en el nombre
    subject:(?i)descuento|oferta     expresión regular sobre el asunto

Una línea con solo una dirección vale como from:, y una con solo un
dominio, como domain:. Las líneas vacías y las que empiezan con # no
cuentan. Las comparaciones no distinguen mayúsculas.
"""

import re
from dataclasses import dataclass
from pathlib import Path

KINDS = ("from", "domain", "contains", "subject")
# A domain name such as mail.example.com
DOMAIN = re.compile(r"[\w-]+(\.[\w-]+)*\.[a-z]{2,}", re.IGNORECASE)

TEMPLATE = """\
# py-antispam rules: one per line, KIND:VALUE
#   from:promo@example.com     an exact sender address
#   domain:example.com         a domain and its subdomains
#   contains:example           text in the sender's address or name
#   subject:REGEX              a regular expression on the subject
# A bare address counts as from:, a bare domain as domain:.
"""


@dataclass(frozen=True)
class Rule:
    kind: str
    value: str

    def __str__(self) -> str:
        return f"{self.kind}:{self.value}"

    def matches(self, senders: list[tuple[str, str]], subject: str) -> bool:
        """Whether a message with these (address, name) senders and subject matches."""
        if self.kind == "subject":
            return re.search(self.value, subject, re.IGNORECASE) is not None
        v = self.value.casefold()
        for address, name in senders:
            a = address.casefold()
            if self.kind == "from" and a == v:
                return True
            if self.kind == "domain":
                domain = a.rpartition("@")[2]
                # El dominio mismo o uno de sus subdominios
                if domain == v or domain.endswith("." + v):
                    return True
            if self.kind == "contains" and (v in a or v in name.casefold()):
                return True
        return False


def parse(line: str) -> Rule | None:
    """The rule of one line, None for blanks and comments; ValueError if wrong."""
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    kind, sep, value = line.partition(":")
    kind = kind.strip().lower()
    if sep and kind in KINDS:
        value = value.strip()
    elif DOMAIN.fullmatch(line.removeprefix("@")):
        # Dominio solo (o @dominio): equivale a domain:
        kind, value = "domain", line.removeprefix("@")
    elif "@" in line and " " not in line:
        # Dirección sola: equivale a from:
        kind, value = "from", line
    else:
        raise ValueError(f"not a rule: {line!r}")
    if not value:
        raise ValueError(f"empty rule: {line!r}")
    if kind == "subject":
        # Se comprueba la expresión ahora y no al aplicar la regla
        try:
            re.compile(value)
        except re.error as e:
            raise ValueError(f"bad regular expression {value!r}: {e}") from None
    return Rule(kind, value)


def load(path: Path) -> list[Rule]:
    """The rules of PATH (none if it does not exist); ValueError names the line."""
    if not path.exists():
        return []
    found = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        try:
            rule = parse(line)
        except ValueError as e:
            raise ValueError(f"{path}:{n}: {e}") from None
        if rule:
            found.append(rule)
    return found


def add(path: Path, lines: list[str]) -> list[Rule]:
    """Append rules to PATH (checked first, repeated ones skipped); the new ones."""
    new = [r for r in (parse(x) for x in lines) if r]
    old = set(load(path))
    new = [r for r in dict.fromkeys(new) if r not in old]
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(TEMPLATE, encoding="utf-8")
    if new:
        text = path.read_text(encoding="utf-8")
        # Que el archivo termine en salto de línea antes de añadir
        if text and not text.endswith("\n"):
            text += "\n"
        path.write_text(text + "".join(f"{r}\n" for r in new), encoding="utf-8")
    return new


def senders(message: dict) -> list[tuple[str, str]]:
    """(address, name) of the From and Sender of a Graph message."""
    found = []
    for key in ("from", "sender"):
        box = (message.get(key) or {}).get("emailAddress") or {}
        pair = (box.get("address") or "", box.get("name") or "")
        if pair != ("", "") and pair not in found:
            found.append(pair)
    return found


def first_match(rules: list[Rule], message: dict) -> Rule | None:
    """The first rule that matches a Graph message, if any."""
    who = senders(message)
    subject = message.get("subject") or ""
    return next((r for r in rules if r.matches(who, subject)), None)
