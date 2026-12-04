# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Inicio de sesión en Microsoft 365 (Entra ID) con OAuth 2.0.

Hay dos maneras de entrar: en el navegador (código de autorización con
PKCE y una redirección a http://localhost) o con un código de dispositivo
que se escribe en https://microsoft.com/devicelogin. No se guarda ninguna
contraseña: solo el token de actualización, en un archivo que solo el
dueño puede leer. Todo usa la biblioteca estándar de Python.
"""

import base64
import hashlib
import http.server
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

# Permiso de leer y mover el correo propio; offline_access da el token
# de actualización
SCOPES = "https://graph.microsoft.com/Mail.ReadWrite offline_access"
# Margen antes de que venza el token de acceso
MARGIN = 120


class AuthError(Exception):
    """Sign-in failed, or there is no session."""


def post_form(url: str, data: dict) -> dict:
    """POST a form and return the JSON answer, also when it is an error."""
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=body, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        # Entra devuelve los errores (authorization_pending...) como JSON
        try:
            return json.load(e)
        except ValueError:
            return {"error": str(e.code), "error_description": str(e.reason)}


def describe(answer: dict) -> str:
    """A short text for an error answer of Entra."""
    text = answer.get("error_description") or answer.get("error") or "unknown error"
    # La descripción trae varias líneas de rastreo; basta la primera
    return text.splitlines()[0]


class Session:
    """The OAuth session: login, token cache and refresh."""

    def __init__(self, tenant: str, client_id: str, cache: Path,
                 post=post_form, sleep=time.sleep, now=time.time):
        self.tenant = tenant
        self.client_id = client_id
        self.cache = cache
        self.post = post
        self.sleep = sleep
        self.now = now

    def endpoint(self, kind: str) -> str:
        return (f"https://login.microsoftonline.com/{self.tenant}"
                f"/oauth2/v2.0/{kind}")

    # --- caché del token ---

    def load(self) -> dict | None:
        try:
            return json.loads(self.cache.read_text())
        except (OSError, ValueError):
            return None

    def save(self, answer: dict, old: dict | None = None) -> dict:
        """Keep a token answer, with its expiry time, readable only by the owner."""
        tok = {
            "access_token": answer["access_token"],
            # Entra suele mandar uno nuevo; si no, sirve el anterior
            "refresh_token": answer.get("refresh_token")
                             or (old or {}).get("refresh_token"),
            "expires_at": self.now() + int(answer.get("expires_in", 3600)),
            "tenant": self.tenant,
            "client_id": self.client_id,
        }
        self.cache.parent.mkdir(parents=True, exist_ok=True)
        # Se crea con permisos 0600 antes de escribir nada en él
        fd = os.open(self.cache, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(tok, f)
        os.chmod(self.cache, 0o600)
        return tok

    def logout(self) -> bool:
        """Forget the session. True if there was one."""
        try:
            self.cache.unlink()
            return True
        except FileNotFoundError:
            return False

    # --- token de acceso ---

    def token(self, force: bool = False) -> str:
        """A valid access token, refreshed when needed."""
        tok = self.load()
        if not tok or not tok.get("refresh_token"):
            raise AuthError("not signed in: run 'antispam login' first")
        if not force and tok.get("expires_at", 0) - MARGIN > self.now():
            return tok["access_token"]
        # Se renueva con el mismo inquilino y cliente con que se entró
        self.tenant = tok.get("tenant", self.tenant)
        self.client_id = tok.get("client_id", self.client_id)
        answer = self.post(self.endpoint("token"), {
            "grant_type": "refresh_token",
            "client_id": self.client_id,
            "refresh_token": tok["refresh_token"],
            "scope": SCOPES,
        })
        if "access_token" not in answer:
            raise AuthError("the session expired (" + describe(answer)
                            + "): run 'antispam login' again")
        return self.save(answer, tok)["access_token"]

    # --- entrada con código de dispositivo ---

    def login_device(self, say=print) -> dict:
        """Sign in with a device code typed in any browser."""
        start = self.post(self.endpoint("devicecode"),
                          {"client_id": self.client_id, "scope": SCOPES})
        if "device_code" not in start:
            raise AuthError("cannot start the sign-in: " + describe(start))
        say(start.get("message") or
            f"Open {start.get('verification_uri', 'https://microsoft.com/devicelogin')}"
            f" and type {start.get('user_code', '?')}")
        interval = int(start.get("interval", 5))
        deadline = self.now() + int(start.get("expires_in", 900))
        # Se pregunta cada tantos segundos hasta que la persona termine
        while self.now() < deadline:
            self.sleep(interval)
            answer = self.post(self.endpoint("token"), {
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "client_id": self.client_id,
                "device_code": start["device_code"],
            })
            if "access_token" in answer:
                return self.save(answer)
            err = answer.get("error")
            if err == "authorization_pending":
                continue
            if err == "slow_down":
                interval += 5
                continue
            raise AuthError("sign-in failed: " + describe(answer))
        raise AuthError("sign-in failed: the code expired")

    # --- entrada en el navegador ---

    def login_browser(self, say=print, open_url=webbrowser.open,
                      wait: int = 300) -> dict:
        """Sign in in the browser, with PKCE and a redirect to localhost."""
        verifier = secrets.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        state = secrets.token_urlsafe(16)
        got: dict = {}

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                query = urllib.parse.urlparse(self.path).query
                got.update(urllib.parse.parse_qsl(query))
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"<p>py-antispam: you can close this tab.</p>")

            def log_message(self, *args):
                # Nothing on the terminal for each request
                pass

        # Puerto libre cualquiera; Entra acepta cualquier puerto en localhost
        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        server.timeout = 1
        redirect = f"http://localhost:{server.server_address[1]}"
        url = self.endpoint("authorize") + "?" + urllib.parse.urlencode({
            "client_id": self.client_id,
            "response_type": "code",
            "redirect_uri": redirect,
            "response_mode": "query",
            "scope": SCOPES,
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "prompt": "select_account",
        })
        say("Opening the browser to sign in. If it does not open, visit:\n" + url)
        open_url(url)
        try:
            # Espera la redirección, con un límite
            deadline = self.now() + wait
            while not got and self.now() < deadline:
                server.handle_request()
        finally:
            server.server_close()
        if not got:
            raise AuthError("sign-in failed: no answer from the browser")
        if got.get("state") != state:
            raise AuthError("sign-in failed: the answer does not match the request")
        if "code" not in got:
            raise AuthError("sign-in failed: " + describe(got))
        answer = self.post(self.endpoint("token"), {
            "grant_type": "authorization_code",
            "client_id": self.client_id,
            "code": got["code"],
            "redirect_uri": redirect,
            "code_verifier": verifier,
            "scope": SCOPES,
        })
        if "access_token" not in answer:
            raise AuthError("sign-in failed: " + describe(answer))
        return self.save(answer)
