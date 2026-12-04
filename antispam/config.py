# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Rutas y ajustes de py-antispam.

Los ajustes viven en ~/.config/py-antispam/config.toml (opcional) y las
reglas en ~/.config/py-antispam/rules.txt. El token de la sesión, el
historial de lo que se movió y la lista de mensajes perdonados van en
~/.local/state/py-antispam/.
"""

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

# Microsoft Graph Command Line Tools: public client of Microsoft itself,
# meant for scripts that use Graph with the user's own rights
DEFAULT_CLIENT_ID = "14d82eec-204b-4c2f-b7e8-296a70dab67e"
# "organizations" sirve para cualquier cuenta de trabajo o de universidad
DEFAULT_TENANT = "organizations"
# Bandejas que se revisan (nombres fijos de Graph)
DEFAULT_FOLDERS = ("inbox", "junkemail")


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
    # El registro de texto de las primeras pruebas (se convierte al historial)
    log: Path = field(default_factory=lambda: state_dir() / "moved.log")
    history: Path = field(default_factory=lambda: state_dir() / "history.jsonl")
    # Mensajes devueltos de la papelera, que no se vuelven a mover
    spared: Path = field(default_factory=lambda: state_dir() / "spared.json")
    # Marca de que ya se avisó que la sesión caducó
    notified: Path = field(default_factory=lambda: state_dir() / "expired-notified")


def load(path: Path | None = None) -> Settings:
    """The settings of config.toml, or the defaults where it says nothing."""
    path = path or config_dir() / "config.toml"
    s = Settings()
    if not path.exists():
        return s
    with path.open("rb") as f:
        data = tomllib.load(f)
    # Solo se toman las claves conocidas; las demás se ignoran
    if "backend" in data:
        s.backend = str(data["backend"]).lower()
        if s.backend not in ("graph", "imap"):
            raise ValueError(f"{path}: backend must be 'graph' or 'imap'")
    if isinstance(data.get("imap"), dict):
        s.imap = dict(data["imap"])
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
