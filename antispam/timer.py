# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""El temporizador de systemd (del usuario, sin sudo) que corre
'antispam run' cada tantos minutos, mientras la sesión esté abierta."""

import os
import subprocess
import sys
from pathlib import Path

NAME = "py-antispam"
# Carpeta del proyecto, para que python3 -m antispam encuentre el paquete
ROOT = Path(__file__).resolve().parent.parent


def unit_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "systemd" / "user"


def units(minutes: int) -> dict[str, str]:
    """The text of the service and the timer."""
    service = f"""\
[Unit]
Description=py-antispam: move unwanted mail to Deleted Items
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
WorkingDirectory={ROOT}
ExecStart={sys.executable} -m antispam run --quiet --notify
"""
    timer = f"""\
[Unit]
Description=Run py-antispam every {minutes} minutes

[Timer]
OnBootSec=2min
OnUnitActiveSec={minutes}min
Persistent=true

[Install]
WantedBy=timers.target
"""
    return {f"{NAME}.service": service, f"{NAME}.timer": timer}


def install(minutes: int, run=subprocess.run) -> list[Path]:
    """Write the units and start the timer; the files written."""
    folder = unit_dir()
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for name, text in units(minutes).items():
        path = folder / name
        path.write_text(text, encoding="utf-8")
        written.append(path)
    run(["systemctl", "--user", "daemon-reload"], check=True)
    run(["systemctl", "--user", "enable", "--now", f"{NAME}.timer"], check=True)
    return written


def remove(run=subprocess.run) -> list[Path]:
    """Stop the timer and delete the units; the files deleted."""
    # check=False: puede que el temporizador ya no exista
    run(["systemctl", "--user", "disable", "--now", f"{NAME}.timer"], check=False)
    gone = []
    for name in units(1):
        path = unit_dir() / name
        if path.exists():
            path.unlink()
            gone.append(path)
    run(["systemctl", "--user", "daemon-reload"], check=False)
    return gone
