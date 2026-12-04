# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Las reglas que deciden qué hacer con cada mensaje.

El archivo de reglas tiene una regla por línea. Cada regla tiene una
acción (opcional) y una o más condiciones unidas con " & ":

    contains:casacultural                            a la papelera (block)
    allow:domain:example.edu                         nunca se toca
    keep:contains:jstor                              sale de Correo no deseado
    domain:region.example.gov & subject:invitación   las dos condiciones

Las condiciones son TIPO:VALOR:

    from:promo@casacultural.com   una dirección exacta
    domain:casacultural.com       un dominio y sus subdominios
    contains:casacultural         texto en la dirección o en el nombre
    subject:descuento|oferta      expresión regular sobre el asunto
    to:lista@example.edu          texto en los destinatarios (To, Cc)
    header:List-Id=casacultural   expresión regular sobre una cabecera
    header:List-Unsubscribe       que la cabecera exista

Una dirección sola vale como from:, y un dominio solo, como domain:. Las
líneas vacías y las que empiezan con # no cuentan. Nada distingue
mayúsculas.
"""

import re
from dataclasses import dataclass
from pathlib import Path

KINDS = ("from", "domain", "contains", "subject", "to", "header")
# block: a la papelera; allow: nunca se toca; keep: de Correo no deseado
# a la Bandeja de entrada (y nunca a la papelera)
ACTIONS = ("block", "allow", "keep")
# A domain name such as mail.example.com
DOMAIN = re.compile(r"[\w-]+(\.[\w-]+)*\.[a-z]{2,}", re.IGNORECASE)
# Nombre de una cabecera de correo (RFC 5322)
HEADER_NAME = re.compile(r"[!-9;-~]+")
# Separador de condiciones dentro de una regla
AND = " & "

TEMPLATE = """\
# py-antispam rules: one per line, [ACTION:]KIND:VALUE [& KIND:VALUE...]
#   from:promo@example.com     an exact sender address
#   domain:example.com         a domain and its subdomains
#   contains:example           text in the sender's address or name
#   subject:REGEX              a regular expression on the subject
#   to:text                    text in the recipients (To, Cc)
#   header:Name=REGEX          a regular expression on a header
# A bare address counts as from:, a bare domain as domain:.
# Actions: block (the default) moves to Deleted Items; allow:... never
# touches the message; keep:... moves it from Junk Email to the Inbox.
"""


@dataclass(frozen=True)
class View:
    """What the conditions look at in a message."""
    senders: tuple[tuple[str, str], ...]
    subject: str
    recipients: tuple[tuple[str, str], ...]
    # nombre en minúsculas -> valores; None si no se pidieron las cabeceras
    headers: dict | None


@dataclass(frozen=True)
class Cond:
    kind: str
    value: str

    def __str__(self) -> str:
        return f"{self.kind}:{self.value}"

    def matches(self, view: View) -> bool:
        k, v = self.kind, self.value.casefold()
        if k == "subject":
            return re.search(self.value, view.subject, re.IGNORECASE) is not None
        if k == "to":
            return any(v in a.casefold() or v in n.casefold()
                       for a, n in view.recipients)
        if k == "header":
            name, sep, pattern = self.value.partition("=")
            values = (view.headers or {}).get(name.casefold(), [])
            # Sin "=": basta que la cabecera exista
            if not sep:
                return bool(values)
            return any(re.search(pattern, x, re.IGNORECASE) for x in values)
        for address, name in view.senders:
            a = address.casefold()
            if k == "from" and a == v:
                return True
            if k == "domain":
                domain = a.rpartition("@")[2]
                # El dominio mismo o uno de sus subdominios
                if domain == v or domain.endswith("." + v):
                    return True
            if k == "contains" and (v in a or v in name.casefold()):
                return True
        return False


@dataclass(frozen=True)
class Rule:
    action: str
    conds: tuple[Cond, ...]

    def __str__(self) -> str:
        prefix = "" if self.action == "block" else self.action + ":"
        return prefix + AND.join(str(c) for c in self.conds)

    def matches(self, view: View) -> bool:
        # Todas las condiciones a la vez
        return all(c.matches(view) for c in self.conds)

    @property
    def needs_headers(self) -> bool:
        return any(c.kind == "header" for c in self.conds)


def parse_cond(text: str) -> Cond:
    """One condition; ValueError if wrong."""
    text = text.strip()
    kind, sep, value = text.partition(":")
    kind = kind.strip().lower()
    if sep and kind in KINDS:
        value = value.strip()
    elif DOMAIN.fullmatch(text.removeprefix("@")):
        # Dominio solo (o @dominio): equivale a domain:
        kind, value = "domain", text.removeprefix("@")
    elif "@" in text and " " not in text:
        # Dirección sola: equivale a from:
        kind, value = "from", text
    else:
        raise ValueError(f"not a rule: {text!r}")
    if not value:
        raise ValueError(f"empty rule: {text!r}")
    # Las expresiones regulares se comprueban ahora, no al aplicarlas
    pattern = None
    if kind == "subject":
        pattern = value
    elif kind == "header":
        name, _, pattern = value.partition("=")
        if not HEADER_NAME.fullmatch(name.strip()):
            raise ValueError(f"bad header name in {text!r}")
        value = name.strip() + ("=" + pattern if "=" in value else "")
    if pattern:
        try:
            re.compile(pattern)
        except re.error as e:
            raise ValueError(f"bad regular expression {pattern!r}: {e}") from None
    return Cond(kind, value)


def parse(line: str) -> Rule | None:
    """The rule of one line, None for blanks and comments; ValueError if wrong."""
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    action = "block"
    head, sep, rest = line.partition(":")
    if sep and head.strip().lower() in ACTIONS:
        action, line = head.strip().lower(), rest.strip()
    conds = tuple(parse_cond(part) for part in line.split(AND))
    return Rule(action, conds)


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


def add(path: Path, lines: list[str], action: str | None = None) -> list[Rule]:
    """Append rules to PATH (checked first, repeated ones skipped); the new ones.
    ACTION, if given, is put before each line (allow, keep)."""
    if action and action != "block":
        lines = [f"{action}:{x}" for x in lines]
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


def remove(path: Path, lines: list[str]) -> list[Rule]:
    """Take rules out of PATH, keeping comments and the rest; the ones removed."""
    gone = {r for r in (parse(x) for x in lines) if r}
    if not path.exists() or not gone:
        return []
    kept, removed = [], []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rule = parse(line)
        except ValueError:
            rule = None
        # Se compara la regla ya leída, no el texto: "b.com" = "domain:b.com"
        if rule in gone:
            removed.append(rule)
        else:
            kept.append(line)
    if removed:
        path.write_text("".join(x + "\n" for x in kept), encoding="utf-8")
    return removed


# --- lo que se mira de un mensaje de Graph ---

def _boxes(message: dict, *keys: str) -> tuple[tuple[str, str], ...]:
    """(address, name) of the given address fields, without repeats."""
    found = []
    for key in keys:
        value = message.get(key) or []
        for item in value if isinstance(value, list) else [value]:
            box = (item or {}).get("emailAddress") or {}
            pair = (box.get("address") or "", box.get("name") or "")
            if pair != ("", "") and pair not in found:
                found.append(pair)
    return tuple(found)


def senders(message: dict) -> list[tuple[str, str]]:
    """(address, name) of the From and Sender of a Graph message."""
    return list(_boxes(message, "from", "sender"))


def view(message: dict) -> View:
    """The View of a Graph message (the IMAP backend gives the same shape)."""
    headers = None
    if "internetMessageHeaders" in message:
        headers = {}
        for h in message["internetMessageHeaders"] or []:
            headers.setdefault(h["name"].casefold(), []).append(h.get("value") or "")
    return View(_boxes(message, "from", "sender"), message.get("subject") or "",
                _boxes(message, "toRecipients", "ccRecipients"), headers)


def decide(rules: list[Rule], message: dict) -> Rule | None:
    """The rule that decides about a message: allow wins over keep, and
    keep over block; None if no rule matches."""
    v = view(message)
    matched = [r for r in rules if r.matches(v)]
    for action in ("allow", "keep", "block"):
        for r in matched:
            if r.action == action:
                return r
    return None


def first_match(rules: list[Rule], message: dict) -> Rule | None:
    """The first rule that matches a message, whatever its action."""
    v = view(message)
    return next((r for r in rules if r.matches(v)), None)


def needs_headers(rules: list[Rule]) -> bool:
    return any(r.needs_headers for r in rules)
