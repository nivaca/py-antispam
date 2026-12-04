# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""La línea de comandos de py-antispam: login, run, senders, block,
rules, log, status, timer y logout."""

import argparse
import sys

from antispam import __version__, config, notify, rules, sweep, timer
from antispam.auth import AuthError, Session
from antispam.graph import Graph, GraphError

DESCRIPTION = ("Move unwanted mail of a Microsoft 365 mailbox (Inbox and "
               "Junk) to Deleted Items, by rules of your own.")

EPILOG = """\
first steps:
  antispam login --tenant example.edu   sign in (opens the browser)
  antispam senders                           who writes the most
  antispam block domain:casacultural.com  add a rule
  antispam run --dry-run                     what would be moved
  antispam run                               move it
  antispam timer install                     run every 10 minutes
"""


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="antispam", description=DESCRIPTION,
                                epilog=EPILOG,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=f"py-antispam {__version__}")
    sub = p.add_subparsers(dest="command", required=True, metavar="COMMAND")

    s = sub.add_parser("login", help="sign in to the mailbox")
    s.add_argument("--tenant", help="the organization's domain or tenant id "
                   "(default: from config.toml, or 'organizations')")
    s.add_argument("--client-id", help="the app (client) id to sign in with")
    s.add_argument("--device", action="store_true",
                   help="sign in with a code typed in any browser")

    sub.add_parser("logout", help="forget the session")
    sub.add_parser("status", help="show the session, the folders and the rules")

    s = sub.add_parser("run", help="move matching mail to Deleted Items")
    s.add_argument("--days", type=int,
                   help="only mail of the last DAYS days (default: all of it)")
    s.add_argument("-n", "--dry-run", action="store_true",
                   help="only show what would be moved")
    s.add_argument("-q", "--quiet", action="store_true",
                   help="say nothing when nothing is moved")
    s.add_argument("--notify", action="store_true",
                   help="show a desktop notification if the session expired")

    s = sub.add_parser("senders", help="list who sends the most mail")
    s.add_argument("--days", type=int,
                   help="only mail of the last DAYS days (default: all of it)")
    s.add_argument("--top", type=int, default=30, help="how many to show (default: 30)")
    s.add_argument("--folder", action="append",
                   help="folder to look at: inbox, junkemail... (default: both)")

    s = sub.add_parser("block", help="add rules (KIND:VALUE, an address or a domain)")
    s.add_argument("rules", nargs="+", metavar="RULE")

    sub.add_parser("rules", help="list the rules and where they are")

    s = sub.add_parser("log", help="show the last messages moved")
    s.add_argument("-n", type=int, default=20, help="how many lines (default: 20)")

    s = sub.add_parser("timer", help="run automatically with a systemd user timer")
    s.add_argument("action", choices=("install", "remove"))
    s.add_argument("--every", type=int, default=10, metavar="MINUTES",
                   help="minutes between runs (default: 10)")
    return p


def session(settings: config.Settings, args=None) -> Session:
    tenant = getattr(args, "tenant", None) or settings.tenant
    client = getattr(args, "client_id", None) or settings.client_id
    return Session(tenant, client, settings.token)


def main(argv=None, settings: config.Settings | None = None, graph=None) -> int:
    args = parser().parse_args(argv)
    try:
        settings = settings or config.load()
        return dispatch(args, settings, graph)
    except AuthError as e:
        print(f"antispam: {e}", file=sys.stderr)
        # Desde el temporizador nadie lee el error: se avisa en el escritorio
        if args.command == "run" and args.notify:
            notify.expired(settings.notified)
        return 1
    except (GraphError, ValueError, OSError) as e:
        print(f"antispam: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


def dispatch(args, s: config.Settings, graph) -> int:
    # Graph solo se crea cuando hace falta (y en las pruebas viene hecho)
    def g() -> Graph:
        return graph or Graph(session(s).token)

    match args.command:
        case "login":
            sess = session(s, args)
            if args.device:
                sess.login_device()
            else:
                sess.login_browser()
            inbox = Graph(sess.token).folder("inbox")
            notify.clear(s.notified)
            print(f"Signed in. {inbox['displayName']}: "
                  f"{inbox['totalItemCount']} messages.")
        case "logout":
            print("Signed out." if session(s).logout() else "There was no session.")
        case "status":
            for name in s.folders:
                f = g().folder(name)
                print(f"{f['displayName']}: {f['totalItemCount']} messages, "
                      f"{f['unreadItemCount']} unread")
            print(f"{len(rules.load(s.rules))} rules in {s.rules}")
        case "run":
            days = args.days or s.days
            moved = sweep.sweep(g(), rules.load(s.rules), s.folders, days,
                                dry_run=args.dry_run, log=s.log)
            # La sesión funcionó: la próxima caducidad se avisa otra vez
            notify.clear(s.notified)
            if moved or not args.quiet:
                verb = "would be moved" if args.dry_run else "moved to Deleted Items"
                span = f" (last {days} days)" if days else ""
                print(f"{moved} messages {verb}{span}.")
        case "senders":
            current = rules.load(s.rules)
            count = sweep.top_senders(g(), args.folder or s.folders, args.days)
            for address, n in count.most_common(args.top):
                # Se marca lo que ya cubre alguna regla
                rule = rules.first_match(current, {"from": {"emailAddress": {"address": address}}})
                mark = f"  [{rule}]" if rule else ""
                print(f"{n:5}  {address}{mark}")
        case "block":
            new = rules.add(s.rules, args.rules)
            for r in new:
                print(f"added {r}")
            if len(new) < len(args.rules):
                print("(the others were already there)")
        case "rules":
            print(f"# {s.rules}")
            for r in rules.load(s.rules):
                print(r)
        case "log":
            lines = s.log.read_text(encoding="utf-8").splitlines() if s.log.exists() else []
            print("\n".join(lines[-args.n:]) if lines else "Nothing moved yet.")
        case "timer":
            if args.action == "install":
                for p in timer.install(args.every):
                    print(f"wrote {p}")
                print(f"The timer runs 'antispam run' every {args.every} minutes.")
            else:
                for p in timer.remove():
                    print(f"removed {p}")
    return 0
