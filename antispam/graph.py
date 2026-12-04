# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Cliente mínimo de Microsoft Graph para el correo: listar los mensajes
de una bandeja, leer sus cabeceras, marcarlos como leídos, moverlos a
otra y encontrarlos por su Message-ID. Reintenta cuando Graph pide esperar
(429, 503) y renueva el token una vez si caduca a mitad de camino."""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from antispam import net
from antispam.errors import MailboxError

BASE = "https://graph.microsoft.com/v1.0"
# The token goes only there: a link elsewhere is refused
# Campos que hacen falta para decidir; así las respuestas son pequeñas
FIELDS = ("id,subject,from,sender,toRecipients,ccRecipients,receivedDateTime,"
          "isRead,internetMessageId")
RETRIES = 5
# Messages per page (fewer when the headers come too: they weigh more)
PAGE = 1000
PAGE_HEADERS = 100


class GraphError(MailboxError):
    """Graph refused a request."""

    def __init__(self, status: int, text: str):
        super().__init__(f"Graph error {status}: {text}")
        self.status = status


class Graph:
    def __init__(self, token, opener=net.open, sleep=time.sleep):
        # token(force=False) -> str, como Session.token
        self.token = token
        self.opener = opener
        self.sleep = sleep

    def request(self, method: str, url: str, body: dict | None = None) -> dict:
        """One call to Graph; URL may be a path under v1.0 or a full link."""
        if not url.startswith("https://"):
            url = BASE + url
        # Los enlaces de página vienen de la respuesta: el token solo va a Graph
        if not net.same_origin(url, BASE) or not url.startswith(BASE + "/"):
            host = urllib.parse.urlsplit(url).hostname or url
            raise GraphError(0, f"refusing to send the token to {host}")
        data = json.dumps(body).encode() if body is not None else None
        refreshed = False
        for attempt in range(RETRIES):
            req = urllib.request.Request(url, data=data, method=method)
            # Unredirected: si alguna vez se siguiera una redirección, sin token
            req.add_unredirected_header("Authorization",
                                        "Bearer " + self.token(force=refreshed))
            # Identificadores que no cambian al mover el mensaje: así se
            # puede devolver después
            req.add_header("Prefer", 'IdType="ImmutableId"')
            if data is not None:
                req.add_header("Content-Type", "application/json")
            try:
                with self.opener(req, timeout=60) as r:
                    raw = r.read()
                return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as e:
                # Token vencido o revocado: se renueva una sola vez
                if e.code == 401 and not refreshed:
                    refreshed = True
                    continue
                # Graph pide esperar: se respeta Retry-After
                if e.code in (429, 503, 504) and attempt < RETRIES - 1:
                    wait = e.headers.get("Retry-After") if e.headers else None
                    self.sleep(int(wait) if wait and wait.isdigit() else 2 ** attempt)
                    continue
                raise GraphError(e.code, error_text(e)) from None
        raise GraphError(0, "too many retries")

    def folder(self, name: str) -> dict:
        """Name and counts of a mail folder (inbox, junkemail...)."""
        return self.request("GET", f"/me/mailFolders/{name}"
                            "?$select=displayName,totalItemCount,unreadItemCount")

    def messages(self, folder: str, since: datetime | None = None,
                 headers: bool = False):
        """The messages of FOLDER (only those received since SINCE, if given),
        newest first; with HEADERS, also their internet headers."""
        params = {
            "$select": FIELDS + (",internetMessageHeaders" if headers else ""),
            "$orderby": "receivedDateTime desc",
            # 1000 es el máximo de Graph: menos peticiones al revisar todo
            "$top": str(PAGE_HEADERS if headers else PAGE),
        }
        if since is not None:
            stamp = since.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            params["$filter"] = f"receivedDateTime ge {stamp}"
        query = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
        url = f"/me/mailFolders/{folder}/messages?{query}"
        # Se siguen las páginas que indica @odata.nextLink
        while url:
            page = self.request("GET", url)
            yield from page.get("value", [])
            url = page.get("@odata.nextLink")

    def headers(self, message_id: str) -> list[dict]:
        """The internet headers of a message, as [{"name", "value"}]."""
        mid = urllib.parse.quote(message_id, safe="")
        answer = self.request("GET", f"/me/messages/{mid}"
                              "?$select=internetMessageHeaders")
        return answer.get("internetMessageHeaders") or []

    def find(self, folder: str, message_id: str) -> str | None:
        """The id of the message of FOLDER with that Message-ID, if any."""
        quoted = message_id.replace("'", "''")
        query = urllib.parse.urlencode({
            "$select": "id",
            "$filter": f"internetMessageId eq '{quoted}'",
        }, quote_via=urllib.parse.quote)
        found = self.request("GET", f"/me/mailFolders/{folder}/messages?{query}")
        value = found.get("value") or []
        return value[0]["id"] if value else None

    def mark_read(self, message_id: str) -> dict:
        """Mark a message as read."""
        mid = urllib.parse.quote(message_id, safe="")
        return self.request("PATCH", f"/me/messages/{mid}", {"isRead": True})

    def move(self, message_id: str, destination: str = "deleteditems") -> str:
        """Move a message to another folder (the Deleted Items, by default);
        its id there."""
        mid = urllib.parse.quote(message_id, safe="")
        answer = self.request("POST", f"/me/messages/{mid}/move",
                              {"destinationId": destination})
        return answer.get("id") or message_id


def error_text(e: urllib.error.HTTPError) -> str:
    """The message of a Graph error answer, or its HTTP reason."""
    try:
        body = json.load(e)
        return body["error"]["message"]
    except (ValueError, KeyError, TypeError):
        return str(e.reason)
