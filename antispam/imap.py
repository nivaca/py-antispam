# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Un buzón IMAP (Gmail, Fastmail, Proton Mail Bridge, Dovecot...) con
la misma cara que el cliente de Graph: los mensajes salen con la forma de
los de Graph, y las carpetas se llaman igual (inbox, junkemail,
deleteditems). Las carpetas de correo no deseado y de papelera se buscan
por su uso especial (RFC 6154) o, si el servidor no lo dice, por los
nombres de costumbre; config.toml puede fijarlas.

El identificador de un mensaje es "UIDVALIDITY:UID:CARPETA". Si la
carpeta cambió de UIDVALIDITY, el mensaje ya no se puede encontrar por
él, y se busca por su Message-ID.
"""

import email.policy
import email.utils
import imaplib
import os
import re
import shlex
import ssl
import subprocess
from datetime import datetime, timezone
from email.parser import BytesHeaderParser

from antispam.errors import MailboxError

# Uso especial de cada carpeta lógica
SPECIAL = {"junkemail": "\\junk", "deleteditems": "\\trash"}
# Nombres de costumbre, cuando el servidor no anuncia el uso especial
GUESSES = {
    "junkemail": ("Junk", "Spam", "[Gmail]/Spam", "Junk Email", "Junk E-mail",
                  "INBOX.Junk", "INBOX.Spam", "Bulk Mail"),
    "deleteditems": ("Trash", "Deleted Items", "Deleted Messages",
                     "[Gmail]/Trash", "[Gmail]/Bin", "INBOX.Trash", "Bin"),
}
# UIDs per FETCH
CHUNK = 200
# Una línea de LIST: (\HasNoChildren \Junk) "/" "Spam"
LIST_LINE = re.compile(rb'\((?P<flags>[^)]*)\) (?P<sep>"(?:[^"\\]|\\.)*"|NIL) (?P<name>.+)')
# Meses en inglés, como los pide IMAP (sin depender del locale)
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class ImapError(MailboxError):
    """The IMAP server refused a request."""


def quote(name: str) -> str:
    """A mailbox name as an IMAP quoted string."""
    return '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'


def parse_list(line: bytes) -> tuple[set[str], str] | None:
    """(flags, name) of a LIST answer line."""
    m = LIST_LINE.match(line)
    if not m:
        return None
    flags = {f.lower() for f in m["flags"].decode(errors="replace").split()}
    name = m["name"].decode(errors="replace").strip()
    if name.startswith('"') and name.endswith('"'):
        name = re.sub(r'\\(.)', r'\1', name[1:-1])
    return flags, name


def imap_date(when: datetime) -> str:
    """A date as IMAP's SEARCH SINCE wants it: 04-Dec-2026."""
    return f"{when.day:02d}-{MONTHS[when.month - 1]}-{when.year}"


def variables(account: str | None = None, main: bool = True) -> list[str]:
    """The environment variables that may hold the password of an account:
    ANTISPAM_IMAP_PASSWORD_NAME, and the bare one only for the main account."""
    found = []
    if account:
        # gmail -> GMAIL, my-mail.box -> MY_MAIL_BOX
        found.append("ANTISPAM_IMAP_PASSWORD_" + re.sub(r"[^A-Za-z0-9]", "_", account).upper())
    if main:
        found.append("ANTISPAM_IMAP_PASSWORD")
    return found


def password_from(settings: dict, account: str | None = None, main: bool = True) -> str:
    """The password: from password_command, from the account's environment
    variable, or as given."""
    if settings.get("password_command"):
        done = subprocess.run(shlex.split(settings["password_command"]),
                              capture_output=True, text=True, timeout=60)
        if done.returncode != 0:
            raise ImapError("password_command failed: " + done.stderr.strip())
        return done.stdout.splitlines()[0] if done.stdout else ""
    # Cada cuenta, su variable: la contraseña de una nunca va al servidor de otra
    for name in variables(account, main):
        if os.environ.get(name):
            return os.environ[name]
    if settings.get("password"):
        return settings["password"]
    raise ImapError("no IMAP password: set password_command in config.toml")


def parse_fetch(data) -> list[tuple[bytes, bytes]]:
    """(metadata, literal) of each message of a FETCH answer; the metadata
    after the literal (some servers send FLAGS there) is joined to it."""
    items: list[list[bytes]] = []
    for part in data:
        if isinstance(part, tuple):
            items.append([part[0], part[1]])
        elif isinstance(part, bytes) and items:
            items[-1][0] += part
    return [(m, lit) for m, lit in items]


def to_graph(uid: int, validity: str, name: str, flags: str, date: datetime | None,
             raw: bytes, headers: bool) -> dict:
    """A message in the shape of a Graph message."""
    msg = BytesHeaderParser(policy=email.policy.default).parsebytes(raw)

    def boxes(field: str) -> list[dict]:
        try:
            h = msg[field]
            if h is None:
                return []
            return [{"emailAddress": {"address": a.addr_spec, "name": a.display_name}}
                    for a in h.addresses]
        except Exception:
            # Malformed header: the old, tolerant parser
            raw_value = str(msg.get(field, "") or "")
            return [{"emailAddress": {"address": a, "name": n}}
                    for n, a in email.utils.getaddresses([raw_value]) if a]

    def text(field: str) -> str:
        try:
            return str(msg.get(field, "") or "")
        except Exception:
            return ""

    sender_from = boxes("From")
    sender = boxes("Sender") or sender_from
    when = (date or datetime.now(timezone.utc)).astimezone(timezone.utc)
    out = {
        "id": f"{validity}:{uid}:{name}",
        "subject": text("Subject"),
        "from": sender_from[0] if sender_from else {},
        "sender": sender[0] if sender else {},
        "toRecipients": boxes("To"),
        "ccRecipients": boxes("Cc"),
        "receivedDateTime": when.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "isRead": "\\seen" in flags.lower(),
        "internetMessageId": text("Message-ID").strip() or None,
    }
    if headers:
        out["internetMessageHeaders"] = header_list(msg)
    return out


def header_list(msg) -> list[dict]:
    found = []
    for k in msg.keys():
        try:
            values = msg.get_all(k) or []
        except Exception:
            values = []
        for v in values:
            try:
                found.append({"name": k, "value": str(v)})
            except Exception:
                continue
    return found


class Imap:
    def __init__(self, host: str = "", user: str = "", password: str = "",
                 port: int = 993, security: str = "ssl", cafile: str | None = None,
                 folders: dict | None = None, factory=None):
        self.host, self.user, self.password = host, user, password
        self.port, self.security, self.cafile = port, security, cafile
        self.override = folders or {}
        # Para las pruebas: una función que da la conexión ya abierta
        self.factory = factory
        self._conn = None
        self._names: dict[str, str] | None = None
        self.caps: set[str] = set()

    @classmethod
    def from_settings(cls, settings: dict, account: str | None = None,
                      main: bool = True) -> "Imap":
        if not settings.get("host") or not settings.get("user"):
            raise ImapError("set host and user in the [imap] table of config.toml")
        # El certificado puede escribirse con ~
        cafile = settings.get("cafile")
        cafile = os.path.expanduser(cafile) if cafile else None
        return cls(settings["host"], settings["user"],
                   password_from(settings, account, main),
                   int(settings.get("port", 993)), settings.get("security", "ssl"),
                   cafile, settings.get("folders"))

    # --- conexión ---

    def conn(self):
        if self._conn is not None:
            return self._conn
        if self.factory:
            c = self.factory()
        else:
            ctx = ssl.create_default_context(cafile=self.cafile)
            try:
                if self.security == "ssl":
                    c = imaplib.IMAP4_SSL(self.host, self.port, ssl_context=ctx, timeout=60)
                elif self.security == "starttls":
                    c = imaplib.IMAP4(self.host, self.port, timeout=60)
                    c.starttls(ssl_context=ctx)
                else:
                    raise ImapError(f"security must be 'ssl' or 'starttls', not {self.security!r}")
                c.login(self.user, self.password)
            except (OSError, imaplib.IMAP4.error) as e:
                raise ImapError(f"cannot sign in to {self.host}: {e}") from None
        typ, data = c.capability()
        self.caps = set(data[0].decode().upper().split()) if typ == "OK" and data else set()
        self._conn = c
        return c

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.logout()
            except Exception:
                pass
            self._conn = None

    def call(self, what: str, *args):
        """An imaplib call that must answer OK; its data."""
        try:
            typ, data = getattr(self.conn(), what)(*args)
        except imaplib.IMAP4.error as e:
            raise ImapError(f"{what} failed: {e}") from None
        if typ != "OK":
            raise ImapError(f"{what} failed: {data!r}")
        return data

    # --- carpetas ---

    def names(self) -> dict[str, str]:
        """Logical folder name -> name on the server."""
        if self._names is not None:
            return self._names
        listed = [x for x in (parse_list(line) for line in self.call("list")
                              if isinstance(line, bytes)) if x]
        names = {"inbox": "INBOX"}
        for logical, flag in SPECIAL.items():
            hit = next((n for f, n in listed if flag in f), None)
            if not hit:
                # Sin uso especial: el primer nombre de costumbre que exista
                lower = {n.lower(): n for _, n in listed}
                hit = next((lower[g.lower()] for g in GUESSES[logical]
                            if g.lower() in lower), None)
            if hit:
                names[logical] = hit
        names.update(self.override)
        self._names = names
        return names

    def real(self, folder: str) -> str:
        names = self.names()
        if folder in names:
            return names[folder]
        if folder in SPECIAL:
            raise ImapError(f"no {folder} folder found: name it in [imap.folders] "
                            "of config.toml")
        # Cualquier otro nombre se toma tal cual
        return folder

    def select(self, name: str, readonly: bool = False) -> str:
        """Select a folder; its UIDVALIDITY."""
        self.call("select", quote(name), readonly)
        _, v = self.conn().response("UIDVALIDITY")
        return v[0].decode() if v and v[0] else "0"

    def select_id(self, message_id: str, readonly: bool = False) -> tuple[str, str]:
        """Select the folder of a message id; (uid, folder)."""
        validity, uid, name = message_id.split(":", 2)
        if self.select(name, readonly) != validity:
            raise ImapError("the folder changed since; the message is not found by id")
        return uid, name

    def folder(self, folder: str) -> dict:
        name = self.real(folder)
        data = self.call("status", quote(name), "(MESSAGES UNSEEN)")
        text = data[0].decode() if data and data[0] else ""
        total = re.search(r"MESSAGES (\d+)", text)
        unseen = re.search(r"UNSEEN (\d+)", text)
        return {"displayName": name,
                "totalItemCount": int(total[1]) if total else 0,
                "unreadItemCount": int(unseen[1]) if unseen else 0}

    # --- mensajes ---

    def messages(self, folder: str, since: datetime | None = None,
                 headers: bool = False) -> list[dict]:
        """The messages of a folder, newest first, in Graph's shape."""
        name = self.real(folder)
        validity = self.select(name, readonly=True)
        crit = ("SINCE", imap_date(since)) if since else ("ALL",)
        data = self.call("uid", "SEARCH", *crit)
        uids = sorted((int(x) for x in (data[0] or b"").split()), reverse=True)
        out = []
        for i in range(0, len(uids), CHUNK):
            chunk = ",".join(str(u) for u in uids[i:i + CHUNK])
            data = self.call("uid", "FETCH", chunk,
                             "(UID FLAGS INTERNALDATE BODY.PEEK[HEADER])")
            for meta, raw in parse_fetch(data):
                uid = re.search(rb"UID (\d+)", meta)
                if not uid:
                    continue
                flags = re.search(rb"FLAGS \(([^)]*)\)", meta)
                date = re.search(rb'INTERNALDATE "([^"]+)"', meta)
                when = None
                if date:
                    try:
                        when = datetime.strptime(date[1].decode(), "%d-%b-%Y %H:%M:%S %z")
                    except ValueError:
                        when = None
                out.append(to_graph(int(uid[1]), validity, name,
                                    flags[1].decode() if flags else "", when, raw, headers))
        out.sort(key=lambda m: m["receivedDateTime"], reverse=True)
        return out

    def headers(self, message_id: str) -> list[dict]:
        uid, _ = self.select_id(message_id, readonly=True)
        data = self.call("uid", "FETCH", uid, "(BODY.PEEK[HEADER])")
        for _, raw in parse_fetch(data):
            return header_list(BytesHeaderParser(policy=email.policy.default).parsebytes(raw))
        return []

    def find(self, folder: str, message_id: str) -> str | None:
        name = self.real(folder)
        validity = self.select(name, readonly=True)
        data = self.call("uid", "SEARCH", "HEADER", "Message-ID", quote(message_id))
        uids = (data[0] or b"").split()
        return f"{validity}:{int(uids[0])}:{name}" if uids else None

    def mark_read(self, message_id: str) -> None:
        uid, _ = self.select_id(message_id)
        self.call("uid", "STORE", uid, "+FLAGS", "(\\Seen)")

    def move(self, message_id: str, destination: str = "deleteditems") -> str | None:
        """Move a message; its id in the destination, if the server says it."""
        uid, _ = self.select_id(message_id)
        dest = self.real(destination)
        if "MOVE" in self.caps:
            self.call("uid", "MOVE", uid, quote(dest))
        else:
            # Sin MOVE: copiar, marcar como borrado y purgar
            self.call("uid", "COPY", uid, quote(dest))
            self.call("uid", "STORE", uid, "+FLAGS", "(\\Deleted)")
            if "UIDPLUS" in self.caps:
                self.call("uid", "EXPUNGE", uid)
            else:
                self.call("expunge")
        # El UID nuevo llega en un COPYUID aparte (RFC 4315, RFC 6851):
        # "VALIDITY VIEJOS NUEVOS"; si no llega, se buscará por Message-ID
        _, extra = self.conn().response("COPYUID")
        for item in extra or []:
            parts = item.split() if isinstance(item, bytes) else []
            if len(parts) == 3 and parts[2].isdigit():
                return f"{parts[0].decode()}:{int(parts[2])}:{dest}"
        return None
