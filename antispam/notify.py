# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Avisos en el escritorio: el resumen semanal y, sobre todo, cuando la
sesión caduca y hay que volver a entrar. Se avisa una sola vez por caducidad: una marca en la carpeta de
estado lo recuerda, y se borra al entrar de nuevo o cuando una pasada
funciona."""

import shutil
import subprocess
from pathlib import Path

from antispam import private

TITLE = "py-antispam: sign in again"
BODY = ("The Microsoft 365 session expired, so unwanted mail is not being "
        "moved. Run: python3 -m antispam login")


def send(title: str, body: str, urgency: str = "critical",
         run=subprocess.run, which=shutil.which) -> bool:
    """Show a desktop notification; False if no way to show it was found."""
    # notify-send (libnotify) es lo más común
    if which("notify-send"):
        cmd = ["notify-send", "--app-name=py-antispam", f"--urgency={urgency}",
               "--icon=mail-mark-junk", title, body]
    # Si no está, se habla directo con el servicio de notificaciones por D-Bus
    elif which("gdbus"):
        cmd = ["gdbus", "call", "--session",
               "--dest=org.freedesktop.Notifications",
               "--object-path=/org/freedesktop/Notifications",
               "--method=org.freedesktop.Notifications.Notify",
               "py-antispam", "0", "mail-mark-junk", title, body,
               "[]", "{}", "0"]
    else:
        return False
    try:
        done = run(cmd, check=False, capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


def expired(marker: Path, show=None) -> bool:
    """Notify that the session expired, once; True if a notification went out."""
    if marker.exists():
        return False
    # Se busca send al llamar, para que las pruebas puedan cambiarla
    if not (show or send)(TITLE, BODY):
        return False
    private.folder(marker.parent)
    marker.touch(mode=0o600)
    return True


def clear(marker: Path) -> None:
    """The session works again: the next expiry is notified anew."""
    marker.unlink(missing_ok=True)
