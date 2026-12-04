# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Los temporizadores de systemd (del usuario, sin sudo): uno corre
'antispam run' cada tantos minutos, o cada hora, día o semana; el otro,
si se quiere, muestra cada lunes un resumen de la semana en el
escritorio. Ambos viven con la sesión del escritorio: la pasada diaria
corre al primer inicio de sesión de cada día."""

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
# Pasadas por calendario. Los temporizadores solo existen durante la sesión
# del escritorio y son Persistent: la medianoche que se perdió se recupera
# al entrar, así que la diaria corre al primer inicio de sesión de cada día
CALENDAR = {
    "hourly": "*-*-* *:00:00",
    "daily": "*-*-* 00:00:00",
    "weekly": "Mon *-*-* 00:00:00",
}
# La sesión del escritorio: con ella empiezan y terminan los temporizadores
SESSION = "graphical-session.target"
# Espera tras el inicio de sesión, para que la red y el llavero estén listos
SETTLE = 60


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
    return {"hourly": "every hour",
            "daily": "once a day, at the first login (or at midnight)",
            "weekly": "once a week, at the first login on Monday"}[every]


# Un temporizador atado a la sesión: empieza al entrar y se detiene al
# salir (con el llavero cerrado, una pasada fallaría)
SESSION_UNIT = f"PartOf={SESSION}\nAfter={SESSION}\n"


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
ExecStartPre=/usr/bin/sleep {SETTLE}
ExecStart={sys.executable} -m antispam {args}
"""


def units(every: int | str, summary: bool = True) -> dict[str, str]:
    """The text of the services and the timers; EVERY is minutes, or
    hourly, daily or weekly."""
    if isinstance(every, int):
        # Desde que empieza la sesión, no desde que arrancó el equipo
        when = f"OnActiveSec=2min\nOnUnitActiveSec={every}min"
    else:
        # Persistent: lo que se perdió fuera de la sesión corre al entrar
        when = f"OnCalendar={CALENDAR[every]}\nPersistent=true"
    found = {
        f"{NAME}.service": service("py-antispam: move unwanted mail to Deleted Items",
                                   "run --quiet --notify"),
        f"{NAME}.timer": f"""\
[Unit]
Description=Run py-antispam {describe(every)}
{SESSION_UNIT}
[Timer]
{when}

[Install]
WantedBy={SESSION}
""",
    }
    if summary:
        found[f"{SUMMARY}.service"] = service("py-antispam: summary of the week",
                                              "summary --days 7 --notify")
        # Persistent: si el equipo estaba apagado el lunes, sale al encenderlo
        found[f"{SUMMARY}.timer"] = f"""\
[Unit]
Description=Show the py-antispam summary every Monday
{SESSION_UNIT}
[Timer]
OnCalendar={WHEN}
Persistent=true

[Install]
WantedBy={SESSION}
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
    # disable antes: así se quita el enlace de timers.target de versiones
    # anteriores, que arrancaba los temporizadores sin sesión
    run(["systemctl", "--user", "disable", *timers], check=False)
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
