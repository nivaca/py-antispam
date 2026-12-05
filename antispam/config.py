# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Rutas y ajustes de py-antispam.

Los ajustes viven en ~/.config/py-antispam/config.toml (opcional) y las
reglas en ~/.config/py-antispam/rules.txt. El token de la sesión, el
historial de lo que se movió y la lista de mensajes perdonados van en
~/.local/state/py-antispam/.

config.toml describe una cuenta principal (sus claves de primer nivel) y,
si se quiere, otras en tablas [accounts.NOMBRE], con las mismas claves.
Cada cuenta de más guarda su estado en ~/.local/state/py-antispam/
accounts/NOMBRE/; las reglas son las mismas para todas, salvo que una
diga otro archivo.
"""

import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from antispam import private

# Microsoft Graph Command Line Tools: public client of Microsoft itself,
# meant for scripts that use Graph with the user's own rights
DEFAULT_CLIENT_ID = "14d82eec-204b-4c2f-b7e8-296a70dab67e"
# "organizations" sirve para cualquier cuenta de trabajo o de universidad
DEFAULT_TENANT = "organizations"
# Bandejas que se revisan (nombres fijos de Graph)
DEFAULT_FOLDERS = ("inbox", "junkemail")
# Nombre de la cuenta principal, si config.toml no da otro
DEFAULT_NAME = "main"
# Nombres de cuenta: los que sirven también de carpeta
ACCOUNT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")


def config_dir() -> Path:
    """Folder of the settings and the rules."""
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "py-antispam"


def state_dir() -> Path:
    """Folder of the token and the log."""
    base = os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state"
    return Path(base) / "py-antispam"


@dataclass
class Settings:
    # El nombre de la cuenta (-a NOMBRE en la línea de comandos)
    name: str = DEFAULT_NAME
    # La cuenta principal (las claves de primer nivel de config.toml)
    main: bool = True
    # enabled = false: los comandos que van por todas las cuentas la saltan
    enabled: bool = True
    # "graph" (Microsoft 365) o "imap" (cualquier otro servidor)
    backend: str = "graph"
    # La tabla [imap] de config.toml: host, port, user, security, cafile,
    # password_command y [imap.folders]
    imap: dict = field(default_factory=dict)
    tenant: str = DEFAULT_TENANT
    client_id: str = DEFAULT_CLIENT_ID
    folders: tuple[str, ...] = DEFAULT_FOLDERS
    # Días hacia atrás que mira cada pasada; None o 0: todos los mensajes
    days: int | None = None
    rules: Path = field(default_factory=lambda: config_dir() / "rules.txt")
    token: Path = field(default_factory=lambda: state_dir() / "token.json")
    # Dónde va el token de Microsoft: "file" (token, arriba) o "keyring"
    token_store: str = "file"
    # El registro de texto de las primeras pruebas (se convierte al historial)
    log: Path = field(default_factory=lambda: state_dir() / "moved.log")
    history: Path = field(default_factory=lambda: state_dir() / "history.jsonl")
    # Mensajes devueltos de la papelera, que no se vuelven a mover
    spared: Path = field(default_factory=lambda: state_dir() / "spared.json")
    # Marca de que ya se avisó que la sesión caducó
    notified: Path = field(default_factory=lambda: state_dir() / "expired-notified")


def read(path: Path | None = None) -> tuple[Path, dict]:
    path = path or config_dir() / "config.toml"
    if not path.exists():
        return path, {}
    with path.open("rb") as f:
        return path, tomllib.load(f)


def load(path: Path | None = None) -> Settings:
    """The settings of the main account: config.toml, or the defaults where
    it says nothing."""
    path, data = read(path)
    s = Settings()
    if "name" in data:
        s.name = check_name(path, str(data["name"]))
    return apply(path, s, data)


def load_all(path: Path | None = None) -> list[Settings]:
    """Every account: the main one first, then those of [accounts.NAME]."""
    path, data = read(path)
    found = [load(path)]
    accounts = data.get("accounts") or {}
    if not isinstance(accounts, dict):
        raise ValueError(f"{path}: accounts must be a table of [accounts.NAME]")
    for name, table in accounts.items():
        check_name(path, name)
        if any(name == s.name for s in found):
            raise ValueError(f"{path}: two accounts are called {name!r}")
        if not isinstance(table, dict):
            raise ValueError(f"{path}: [accounts.{name}] must be a table")
        found.append(apply(path, account(name), table))
    return found


def account(name: str) -> Settings:
    """An extra account, with its state in a folder of its own and the
    shared rules."""
    home = state_dir() / "accounts" / name
    return Settings(name=name, main=False, token=home / "token.json", log=home / "moved.log",
                    history=home / "history.jsonl", spared=home / "spared.json",
                    notified=home / "expired-notified")


def check_name(path: Path, name: str) -> str:
    if not ACCOUNT_NAME.fullmatch(name):
        raise ValueError(f"{path}: {name!r} is not a good account name "
                         "(letters, digits, '.', '_', '-')")
    return name


def apply(path: Path, s: Settings, data: dict) -> Settings:
    """S with the known keys of DATA (a table of config.toml)."""
    # Solo se toman las claves conocidas; las demás se ignoran
    if isinstance(data.get("imap"), dict):
        s.imap = dict(data["imap"])
        # Una contraseña escrita en el archivo: solo si nadie más lo puede leer
        if s.imap.get("password") and path.exists() and path.stat().st_mode & private.OPEN:
            raise ValueError(f"{path} has an IMAP password and other users can read it: "
                             f"chmod 600 {path} (or use password_command)")
        # Con una tabla imap, el buzón es IMAP salvo que se diga otra cosa
        s.backend = "imap"
    if "backend" in data:
        s.backend = str(data["backend"]).lower()
        if s.backend not in ("graph", "imap"):
            raise ValueError(f"{path}: backend must be 'graph' or 'imap'")
    if "token_store" in data:
        s.token_store = str(data["token_store"]).lower()
        if s.token_store not in ("file", "keyring"):
            raise ValueError(f"{path}: token_store must be 'file' or 'keyring'")
    if "enabled" in data:
        # Solo true o false: un "no" entre comillas sería verdadero
        if not isinstance(data["enabled"], bool):
            raise ValueError(f"{path}: enabled must be true or false")
        s.enabled = data["enabled"]
    if "tenant" in data:
        s.tenant = str(data["tenant"])
    if "client_id" in data:
        s.client_id = str(data["client_id"])
    if "folders" in data:
        s.folders = tuple(str(x) for x in data["folders"])
    if "days" in data:
        s.days = int(data["days"]) or None
    if "rules" in data:
        s.rules = Path(data["rules"]).expanduser()
    return s
