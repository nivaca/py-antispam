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


# --- encender y apagar una cuenta desde la línea de comandos ---

# Cabecera de una tabla: [accounts.gmail] (no [[...]], que es otra cosa)
TABLE = re.compile(r"^\s*\[(?!\[)\s*([^\]]+?)\s*\]\s*(#.*)?$")
# La línea de la clave enabled, con lo que tenga después
ENABLED = re.compile(r"^\s*enabled\s*=")


def table_name(header: str) -> str:
    """accounts . "gmail" -> accounts.gmail (spaces and quotes out)."""
    return ".".join(part.strip().strip("\"'") for part in header.split("."))


def switched(text: str, name: str | None, on: bool) -> str:
    """TEXT (a config.toml) with enabled set for one account: NAME, or the
    main account if None. Only that line changes, or is added."""
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    new = f"enabled = {'true' if on else 'false'}\n"
    heads = [i for i, line in enumerate(lines) if TABLE.match(line)]
    if name is None:
        # La cuenta principal: las líneas antes de la primera tabla
        start, end = 0, heads[0] if heads else len(lines)
    else:
        found = [i for i in heads if table_name(TABLE.match(lines[i])[1]) == f"accounts.{name}"]
        if not found:
            # Sin tabla propia: una nueva al final (sus subtablas pueden ir antes)
            sep = "\n" if lines and lines[-1].strip() else ""
            return "".join(lines) + f"{sep}[accounts.{name}]\n{new}"
        start = found[0] + 1
        end = next((i for i in heads if i > found[0]), len(lines))
    for i in range(start, end):
        if ENABLED.match(lines[i]):
            # La clave ya estaba: solo cambia su valor
            lines[i] = new
            return "".join(lines)
    if name is None:
        # Antes de la primera tabla, sin quedar detrás de sus líneas en blanco
        at = end
        while at > start and not lines[at - 1].strip():
            at -= 1
        lines.insert(at, new)
    else:
        # Justo bajo la cabecera de la tabla
        lines.insert(start, new)
    return "".join(lines)


def set_enabled(names: list[str], on: bool, path: Path | None = None) -> list[str]:
    """Switch accounts on or off in config.toml; what was done, one line
    each. The file is checked before it replaces the old one."""
    path = path or config_dir() / "config.toml"
    accounts = {s.name: s for s in load_all(path)}
    missing = [n for n in names if n not in accounts]
    if missing:
        raise ValueError(f"no account {missing[0]!r} in config.toml "
                         f"(there are: {', '.join(accounts)})")
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    said = []
    for n in dict.fromkeys(names):
        word = "enabled" if on else "disabled"
        if accounts[n].enabled == on:
            said.append(f"{n}: already {word}")
            continue
        text = switched(text, None if accounts[n].main else n, on)
        said.append(f"{n}: {word}")
    # Nada que cambiar: el archivo no se toca
    if not any(line.endswith((": enabled", ": disabled")) for line in said):
        return said
    # Se comprueba en un temporal que el archivo nuevo diga lo que debe
    tmp = path.with_name(f".{path.name}.new")
    private.write(tmp, text)
    try:
        after = {s.name: s.enabled for s in load_all(tmp)}
        wrong = [n for n in names if after.get(n) != on]
        if wrong or set(after) != set(accounts):
            raise ValueError(f"could not change {path} safely: edit it by hand "
                             "(enabled = true or false in the account's table)")
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    os.replace(tmp, path)
    return said
