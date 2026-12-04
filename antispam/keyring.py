# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Dónde se guarda el token de Microsoft: en un archivo (0600) o en el
llavero del escritorio (Secret Service, mediante secret-tool).

En el llavero, el token de la cuenta NOMBRE lleva los atributos
service=py-antispam-token y account=NOMBRE: un servicio distinto del de
las contraseñas IMAP (service=py-antispam), para que la búsqueda de una
contraseña nunca dé con un token.
"""

import os
import subprocess
from pathlib import Path

# Atributo service de los tokens en el llavero
SERVICE = "py-antispam-token"


class KeyringError(OSError):
    """secret-tool is missing or the keyring refused."""


class FileStore:
    """The token in a file only the owner can read."""

    def __init__(self, path: Path):
        self.path = path

    def __str__(self) -> str:
        return str(self.path)

    def read(self) -> str | None:
        try:
            return self.path.read_text()
        except OSError:
            return None

    def write(self, text: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Se crea con permisos 0600 antes de escribir nada en él
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.chmod(self.path, 0o600)

    def delete(self) -> bool:
        try:
            self.path.unlink()
            return True
        except FileNotFoundError:
            return False


class KeyringStore:
    """The token in the desktop keyring. OLD, if given, is a token file of
    before: the first read moves it into the keyring and deletes it."""

    def __init__(self, account: str, old: Path | None = None, run=subprocess.run):
        self.account = account
        self.old = old
        self.run = run

    def __str__(self) -> str:
        return f"the keyring (service {SERVICE}, account {self.account})"

    def call(self, *args: str, secret: str | None = None):
        try:
            return self.run(["secret-tool", *args], input=secret, capture_output=True,
                            text=True, timeout=60)
        except FileNotFoundError:
            raise KeyringError("secret-tool is missing (sudo dnf install libsecret)") from None
        except subprocess.TimeoutExpired:
            raise KeyringError("the keyring did not answer (is it locked?)") from None

    def attributes(self) -> list[str]:
        return ["service", SERVICE, "account", self.account]

    def read(self) -> str | None:
        done = self.call("lookup", *self.attributes())
        # lookup sale con 1 y sin nada cuando no está
        if done.returncode == 0 and done.stdout:
            return done.stdout
        if self.old and self.old.is_file():
            text = self.old.read_text()
            self.write(text)
            self.old.unlink()
            return text
        return None

    def write(self, text: str) -> None:
        done = self.call("store", f"--label=py-antispam token ({self.account})",
                         *self.attributes(), secret=text)
        if done.returncode != 0:
            raise KeyringError("the keyring refused the token: " + done.stderr.strip())

    def delete(self) -> bool:
        had = self.read() is not None
        self.call("clear", *self.attributes())
        return had
