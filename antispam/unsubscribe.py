# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Darse de baja de los remitentes bloqueados, con sus propias cabeceras.

Casi todo el correo masivo trae List-Unsubscribe (RFC 2369): un enlace o
una dirección para darse de baja. Si además trae List-Unsubscribe-Post
(RFC 8058), basta un POST al enlace, sin abrir nada: es la baja «de un
clic». Para cada remitente que atrapa una regla de bloqueo se mira su
mensaje más reciente y se usa lo que ofrezca: el POST si puede; si no, el
enlace en el navegador (con --open) o la dirección, para escribir a mano.
"""

import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from antispam import history as H
from antispam.rules import decide, needs_headers, senders
from antispam.sweep import messages, since

# Carpetas donde buscar: la papelera también, porque ahí va lo bloqueado
FOLDERS = ("inbox", "junkemail", "deleteditems")
ONE_CLICK = "List-Unsubscribe=One-Click"


@dataclass
class Offer:
    sender: str
    message: dict
    rule: str
    one_click: str | None = None
    links: list[str] = field(default_factory=list)
    mailtos: list[str] = field(default_factory=list)

    @property
    def how(self) -> str:
        """How one can unsubscribe, in a word."""
        if self.one_click:
            return "one-click"
        if self.links:
            return "link"
        if self.mailtos:
            return "mail"
        return "none"


def targets(value: str) -> list[str]:
    """The URIs of a List-Unsubscribe header: '<https://...>, <mailto:...>'."""
    return [u.strip() for u in re.findall(r"<([^>]+)>", value or "")]


def methods(offer: Offer, headers: list[dict]) -> Offer:
    """Fill OFFER with what the headers allow."""
    found: dict[str, list[str]] = {}
    for h in headers:
        found.setdefault(h.get("name", "").casefold(), []).append(h.get("value") or "")
    uris = [u for v in found.get("list-unsubscribe", []) for u in targets(v)]
    offer.links = [u for u in uris if u.lower().startswith(("https://", "http://"))]
    offer.mailtos = [u for u in uris if u.lower().startswith("mailto:")]
    post = " ".join(found.get("list-unsubscribe-post", []))
    # RFC 8058: un clic solo con HTTPS y con la cabecera Post
    if ONE_CLICK.casefold() in post.casefold():
        offer.one_click = next((u for u in offer.links
                                if u.lower().startswith("https://")), None)
    return offer


def candidates(mailbox, rules, folders=FOLDERS, days=None) -> list[Offer]:
    """One Offer per blocked sender, from its newest message."""
    newest: dict[str, tuple[dict, str]] = {}
    want_headers = needs_headers(rules)
    for folder in folders:
        for message in messages(mailbox, folder, since(days), want_headers):
            rule = decide(rules, message)
            if not rule or rule.action != "block":
                continue
            who = senders(message)
            if not who:
                continue
            address = who[0][0].casefold()
            when = message.get("receivedDateTime") or ""
            if address not in newest or when > (newest[address][0].get("receivedDateTime") or ""):
                newest[address] = (message, str(rule))
    offers = []
    # Las cabeceras se piden solo para el mensaje más reciente de cada uno
    for address, (message, rule) in sorted(newest.items()):
        offers.append(methods(Offer(address, message, rule), mailbox.headers(message["id"])))
    return offers


def done_before(history: H.History) -> set[str]:
    """Senders already unsubscribed by a one-click request that worked."""
    return {(e.get("from") or "").casefold() for e in history.entries()
            if e.get("action") == H.UNSUBSCRIBE and e.get("result") == "ok"}


def one_click(url: str, opener=urllib.request.urlopen) -> tuple[bool, str]:
    """The RFC 8058 POST; (worked, what the server said)."""
    if not url.lower().startswith("https://"):
        return False, "not https"
    req = urllib.request.Request(url, data=ONE_CLICK.encode(), method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    req.add_header("User-Agent", "py-antispam")
    try:
        with opener(req, timeout=30) as r:
            status = getattr(r, "status", 200)
            return 200 <= status < 300, f"HTTP {status}"
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code}"
    except (urllib.error.URLError, OSError) as e:
        # Sin red, o el servidor no existe
        return False, str(getattr(e, "reason", e))
