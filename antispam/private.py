# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Carpetas y archivos que solo puede leer su dueño.

El historial dice quién escribe y con qué asunto; el token abre el buzón.
Nada de eso debe quedar al alcance de otros usuarios del equipo, sea cual
sea la umask: las carpetas se crean con 0700 y los archivos con 0600, y
los que ya existían con permisos más abiertos se cierran al escribir."""

import os
import stat
from pathlib import Path

# Bits de grupo y de otros
OPEN = stat.S_IRWXG | stat.S_IRWXO


def tighten(path: Path, mode: int) -> None:
    """Give PATH this MODE if group or others can reach it (only if it is ours)."""
    try:
        st = path.stat()
    except FileNotFoundError:
        return
    if st.st_uid == os.getuid() and st.st_mode & OPEN:
        os.chmod(path, mode)


def folder(path: Path) -> Path:
    """Make PATH (and its missing parents); the new ones are 0700."""
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def own_folder(path: Path) -> Path:
    """A folder of the program itself: made 0700, or closed to 0700."""
    folder(path)
    tighten(path, 0o700)
    return path


def append(path: Path, text: str) -> None:
    """Add TEXT at the end of PATH, which is or becomes 0600."""
    folder(path.parent)
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        # Un archivo de antes, quizá con 0644: se cierra
        if os.fstat(f.fileno()).st_mode & OPEN:
            os.fchmod(f.fileno(), 0o600)
        f.write(text)


def write(path: Path, text: str) -> None:
    """Write PATH whole, with mode 0600 (through a temporary file, so a
    reader never sees it half written)."""
    folder(path.parent)
    tmp = path.with_name(f".{path.name}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        # (la umask no abre lo que os.open pidió cerrado, pero por si el
        # temporal ya existía)
        os.fchmod(f.fileno(), 0o600)
        f.write(text)
    os.replace(tmp, path)
