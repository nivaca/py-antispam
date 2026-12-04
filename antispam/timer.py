# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Los temporizadores de systemd (del usuario, sin sudo): uno corre
'antispam run' cada tantos minutos, o cada hora, día o semana; el otro,
si se quiere, muestra cada lunes un resumen de la semana en el
escritorio."""

import os
import subprocess
import sys
from pathlib import Path

NAME = "py-antispam"
SUMMARY = "py-antispam-summary"
# Carpeta del proyecto, para que python3 -m antispam encuentre el paquete
ROOT = Path(__file__).resolve().parent.parent
# Cuándo sale el resumen semanal
WHEN = "Mon *-*-* 09:00:00"
# Pasadas por calendario (la diaria, la de siempre, a las 8:00; la semanal,
# el lunes, una hora antes del resumen)
CALENDAR = {
    "hourly": "*-*-* *:00:00",
    "daily": "*-*-* 08:00:00",
    "weekly": "Mon *-*-* 08:00:00",
}


def parse_every(text: str) -> int | str:
    """Minutes (a number) or hourly, daily, weekly; ValueError if neither."""
    text = str(text).strip().lower()
    if text in CALENDAR:
        return text
    if text.isdigit() and int(text) > 0:
        return int(text)
    raise ValueError(f"--every takes minutes or hourly, daily, weekly, not {text!r}")


def describe(every: int | str) -> str:
    """How often, in words."""
    if isinstance(every, int):
        return f"every {every} minutes"
    return {"hourly": "every hour", "daily": "every day at 8:00",
            "weekly": "every Monday at 8:00"}[every]


def unit_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "systemd" / "user"


def service(description: str, args: str) -> str:
    return f"""\
[Unit]
Description={description}
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
WorkingDirectory={ROOT}
ExecStart={sys.executable} -m antispam {args}
"""


def units(every: int | str, summary: bool = True) -> dict[str, str]:
    """The text of the services and the timers; EVERY is minutes, or
    hourly, daily or weekly."""
    if isinstance(every, int):
        when = f"OnBootSec=2min\nOnUnitActiveSec={every}min"
    else:
        # Persistent: si el equipo estaba apagado, corre al encenderlo
        when = f"OnCalendar={CALENDAR[every]}\nPersistent=true"
    found = {
        f"{NAME}.service": service("py-antispam: move unwanted mail to Deleted Items",
                                   "run --quiet --notify"),
        f"{NAME}.timer": f"""\
[Unit]
Description=Run py-antispam {describe(every)}

[Timer]
{when}

[Install]
WantedBy=timers.target
""",
    }
    if summary:
        found[f"{SUMMARY}.service"] = service("py-antispam: summary of the week",
                                              "summary --days 7 --notify")
        # Persistent: si el equipo estaba apagado el lunes, sale al encenderlo
        found[f"{SUMMARY}.timer"] = f"""\
[Unit]
Description=Show the py-antispam summary every Monday

[Timer]
OnCalendar={WHEN}
Persistent=true

[Install]
WantedBy=timers.target
"""
    return found


def install(every: int | str, summary: bool = True, run=subprocess.run) -> list[Path]:
    """Write the units and start the timers; the files written."""
    folder = unit_dir()
    folder.mkdir(parents=True, exist_ok=True)
    # Sin resumen: se quita el que hubiera de antes
    if not summary:
        remove_units([SUMMARY], run)
    written = []
    for name, text in units(every, summary).items():
        path = folder / name
        path.write_text(text, encoding="utf-8")
        written.append(path)
    run(["systemctl", "--user", "daemon-reload"], check=True)
    timers = [f"{NAME}.timer"] + ([f"{SUMMARY}.timer"] if summary else [])
    run(["systemctl", "--user", "enable", *timers], check=True)
    # restart, no start: un temporizador que ya corría toma así el horario nuevo
    run(["systemctl", "--user", "restart", *timers], check=True)
    return written


def remove_units(names: list[str], run) -> list[Path]:
    gone = []
    for name in names:
        # check=False: puede que el temporizador ya no exista
        run(["systemctl", "--user", "disable", "--now", f"{name}.timer"], check=False)
        for suffix in (".service", ".timer"):
            path = unit_dir() / (name + suffix)
            if path.exists():
                path.unlink()
                gone.append(path)
    return gone


def remove(run=subprocess.run) -> list[Path]:
    """Stop the timers and delete the units; the files deleted."""
    gone = remove_units([NAME, SUMMARY], run)
    run(["systemctl", "--user", "daemon-reload"], check=False)
    return gone
