# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""La línea de comandos de py-antispam.

Comandos: login, logout, status, enable, disable, run, senders, block,
allow, keep, unblock, rules, log, restore, unsubscribe, stats, summary y
timer. Cada cuenta es un buzón de Microsoft 365 (Graph) o uno IMAP; los
comandos que miran los buzones pasan por todas, o por las que diga -a.
"""

import argparse
import contextlib
import sys
import webbrowser
from collections import Counter

from antispam import (__version__, config, history as H, keyring, notify,
                      private, rules, sweep, timer, unsubscribe)
from antispam.auth import AuthError, Session
from antispam.errors import MailboxError
from antispam.graph import Graph

DESCRIPTION = ("Move unwanted mail of a mailbox (Microsoft 365, or any IMAP "
               "server) to the trash, by rules of your own.")

EPILOG = """\
first steps:
  antispam login --tenant example.edu    sign in (opens the browser)
  antispam senders                       who writes the most
  antispam block contains:casacultural   add a rule
  antispam allow domain:example.edu      never touch these
  antispam run --dry-run                 what would be moved
  antispam run                           move it
  antispam restore                       undo the last run
  antispam timer install                 run once a day, at the first login
  antispam disable gmail                 leave an account aside (enable: back)
"""


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="antispam", description=DESCRIPTION,
                                epilog=EPILOG,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=f"py-antispam {__version__}")
    sub = p.add_subparsers(dest="command", required=True, metavar="COMMAND")
    # -a NAME vale en cada comando, después de su nombre
    acct = argparse.ArgumentParser(add_help=False)
    acct.add_argument("-a", "--account", action="append", metavar="NAME",
                      help="only this account of config.toml (may be repeated; "
                           "default: all of them, or the main one for login, "
                           "logout and the rules)")

    def add(*a, **k):
        return sub.add_parser(*a, parents=[acct], **k)

    s = add("login", help="sign in to the mailbox")
    s.add_argument("--tenant", help="the organization's domain or tenant id "
                   "(default: from config.toml, or 'organizations')")
    s.add_argument("--client-id", help="the app (client) id to sign in with")
    s.add_argument("--device", action="store_true",
                   help="sign in with a code typed in any browser")

    add("logout", help="forget the session")
    add("status", help="show the folders and the rules")
    # Sin -a: los nombres son los argumentos mismos
    for verb, what in (("enable", "switch accounts on again"),
                       ("disable", "switch accounts off (enabled = false in config.toml)")):
        s = sub.add_parser(verb, help=what)
        s.add_argument("names", nargs="+", metavar="NAME", help="an account of config.toml")

    s = add("run", help="trash what the rules block, rescue what they keep")
    s.add_argument("--days", type=int,
                   help="only mail of the last DAYS days (default: all of it)")
    s.add_argument("-n", "--dry-run", action="store_true",
                   help="only show what would be done")
    s.add_argument("-q", "--quiet", action="store_true",
                   help="say nothing when nothing is done")
    s.add_argument("--notify", action="store_true",
                   help="show a desktop notification if the session expired")

    s = add("senders", help="list who sends the most mail")
    s.add_argument("--days", type=int,
                   help="only mail of the last DAYS days (default: all of it)")
    s.add_argument("--top", type=int, default=30, help="how many to show (default: 30)")
    s.add_argument("--folder", action="append",
                   help="folder to look at: inbox, junkemail... (default: both)")
    s.add_argument("--never-read", action="store_true",
                   help="only senders none of whose messages were read")

    for name, what in (("block", "add rules that send mail to the trash"),
                       ("allow", "add rules for mail that is never touched"),
                       ("keep", "add rules for mail to take out of Junk Email")):
        s = add(name, help=what)
        s.add_argument("rules", nargs="+", metavar="RULE")

    s = add("unblock", help="remove rules (as written by 'rules')")
    s.add_argument("rules", nargs="+", metavar="RULE")

    add("rules", help="list the rules and where they are")

    s = add("log", help="show what was done lately")
    s.add_argument("-n", type=int, default=20, help="how many lines (default: 20)")

    s = add("restore", help="move trashed mail back (default: the last run)")
    s.add_argument("--rule", help="only what this rule trashed")
    s.add_argument("--from", dest="sender", metavar="TEXT",
                   help="only mail whose sender contains TEXT")
    s.add_argument("--days", type=int, help="only what was trashed in the last DAYS days")
    s.add_argument("--all", action="store_true", help="everything ever trashed")
    s.add_argument("-n", "--dry-run", action="store_true",
                   help="only show what would be restored")

    s = add("unsubscribe", help="unsubscribe from the blocked senders")
    s.add_argument("senders", nargs="*", metavar="SENDER",
                   help="only senders whose address contains this (default: all)")
    s.add_argument("-n", "--dry-run", action="store_true",
                   help="only show how each one can be unsubscribed")
    s.add_argument("--open", action="store_true",
                   help="open in the browser the links that need a click")
    s.add_argument("--again", action="store_true",
                   help="also senders already unsubscribed")
    s.add_argument("--days", type=int, help="only mail of the last DAYS days")

    s = add("stats", help="how often each rule acted")
    s.add_argument("--days", type=int, help="only the last DAYS days")

    s = add("summary", help="what was done in the last days")
    s.add_argument("--days", type=int, default=7, help="how many days (default: 7)")
    s.add_argument("--notify", action="store_true",
                   help="show it as a desktop notification (if anything was done)")

    s = add("timer", help="run automatically with systemd user timers")
    s.add_argument("action", choices=("install", "remove"))
    s.add_argument("--every", type=timer.parse_every, default="daily", metavar="WHEN",
                   help="daily (the first login of each day, the default), weekly "
                        "(the first login on Monday), hourly, "
                        "or minutes between runs")
    s.add_argument("--no-summary", action="store_true",
                   help="without the weekly summary notification")
    return p


def session(settings: config.Settings, args=None) -> Session:
    tenant = getattr(args, "tenant", None) or settings.tenant
    client = getattr(args, "client_id", None) or settings.client_id
    if settings.token_store == "keyring":
        # El archivo de antes, si lo hay, pasa al llavero la primera vez
        store = keyring.KeyringStore(settings.name, old=settings.token)
    else:
        store = settings.token
    return Session(tenant, client, store)


def open_mailbox(s: config.Settings):
    """The mailbox of the settings: Graph or IMAP."""
    if s.backend == "imap":
        from antispam.imap import Imap
        return Imap.from_settings(s.imap, s.name, s.main)
    return Graph(session(s).token)


# Comandos que sin -a van por todas las cuentas; los demás, solo por una
EVERY = {"status", "run", "senders", "log", "restore", "unsubscribe", "stats"}


class Headed:
    """Standard output that writes a header line before the first thing
    an account says (and nothing if it says nothing, as run --quiet)."""

    def __init__(self, out, header: str):
        self.out, self.header = out, header

    def write(self, text: str) -> int:
        if text and self.header:
            self.out.write(self.header)
            self.header = ""
        return self.out.write(text)

    def flush(self) -> None:
        self.out.flush()


def choose(accounts: list[config.Settings], wanted, command: str) -> list[config.Settings]:
    """The accounts a command goes through."""
    if wanted:
        names = {s.name: s for s in accounts}
        missing = [w for w in wanted if w not in names]
        if missing:
            raise ValueError(f"no account {missing[0]!r} in config.toml "
                             f"(there are: {', '.join(names)})")
        # Nombrada con -a, una cuenta apagada se usa igual (para probarla)
        return [names[w] for w in dict.fromkeys(wanted)]
    if command in EVERY or command == "summary":
        return [s for s in accounts if s.enabled]
    # login, logout, las reglas y el temporizador: la cuenta principal
    return accounts[:1]


def main(argv=None, settings: config.Settings | None = None, mailbox=None,
         post=None) -> int:
    args = parser().parse_args(argv)
    # enable y disable solo cambian config.toml: no abren ningún buzón
    if args.command in ("enable", "disable"):
        try:
            for line in config.set_enabled(args.names, args.command == "enable"):
                print(line)
        except (ValueError, OSError) as e:
            print(f"antispam: {e}", file=sys.stderr)
            return 1
        return 0
    try:
        # (las pruebas dan una cuenta hecha)
        accounts = [settings] if settings else config.load_all()
        if not settings:
            close_up(accounts)
        chosen = choose(accounts, args.account, args.command)
    except (ValueError, OSError) as e:
        print(f"antispam: {e}", file=sys.stderr)
        return 1
    off = [s.name for s in accounts if not s.enabled]
    if not chosen:
        print("All accounts are disabled (enabled = false in config.toml).")
        return 0
    # El resumen suma todas las cuentas: un solo aviso
    if args.command == "summary":
        return cmd_summary(args, [history_of(s) for s in chosen])
    code = 0
    for s in chosen:
        name = f"{s.name}: " if len(chosen) > 1 else ""
        out = Headed(sys.stdout, f"== {s.name}\n") if len(chosen) > 1 else sys.stdout
        try:
            with contextlib.redirect_stdout(out):
                code = max(code, dispatch(args, s, mailbox, post))
        except AuthError as e:
            print(f"antispam: {name}{e}", file=sys.stderr)
            # Desde el temporizador nadie lee el error: se avisa en el escritorio
            if args.command == "run" and args.notify:
                notify.expired(s.notified)
            code = 1
        except (MailboxError, ValueError, OSError) as e:
            # Una cuenta que falla no detiene las demás
            print(f"antispam: {name}{e}", file=sys.stderr)
            code = 1
        except KeyboardInterrupt:
            return 130
    # status dice también cuáles están apagadas
    if args.command == "status" and off and not args.account:
        print(f"disabled: {', '.join(off)}")
    return code


def close_up(accounts: list[config.Settings]) -> None:
    """Close to their owner the folders and files the program keeps (those
    made by versions before 0.2.2 have the umask's permissions)."""
    for folder in (config.config_dir(), config.state_dir(), config.state_dir() / "accounts"):
        private.tighten(folder, 0o700)
    for s in accounts:
        private.tighten(s.history.parent, 0o700)
        for path in (s.history, s.spared, s.token, s.log.with_suffix(".log.old")):
            private.tighten(path, 0o600)
    # config.toml puede tener una contraseña (password)
    private.tighten(config.config_dir() / "config.toml", 0o600)


def history_of(s: config.Settings) -> H.History:
    return H.History(s.history, s.spared, legacy=s.log)


def dispatch(args, s: config.Settings, mailbox, post) -> int:
    # El buzón solo se abre cuando hace falta (y en las pruebas viene hecho)
    box = None

    def mb():
        nonlocal box
        if box is None:
            box = mailbox or open_mailbox(s)
        return box

    hist = history_of(s)
    try:
        return COMMANDS[args.command](args, s, mb, hist, post)
    finally:
        # IMAP: cerrar la conexión
        if box is not None and mailbox is None and hasattr(box, "close"):
            box.close()


# --- cada comando ---

def cmd_login(args, s, mb, hist, post) -> int:
    if s.backend == "imap":
        names = mb().names()
        print(f"Signed in to {s.imap.get('host')} as {s.imap.get('user')}.")
        for logical in ("inbox", "junkemail", "deleteditems"):
            print(f"  {logical:<13} {names.get(logical, '(not found)')}")
        return 0
    sess = session(s, args)
    if args.device:
        sess.login_device()
    else:
        sess.login_browser()
    inbox = Graph(sess.token).folder("inbox")
    notify.clear(s.notified)
    print(f"Signed in. {inbox['displayName']}: {inbox['totalItemCount']} messages.")
    return 0


def cmd_logout(args, s, mb, hist, post) -> int:
    if s.backend == "imap":
        print("Nothing to forget: the IMAP password comes from config.toml "
              "(or from the command it names).")
        return 0
    print("Signed out." if session(s).logout() else "There was no session.")
    return 0


def cmd_status(args, s, mb, hist, post) -> int:
    for name in s.folders:
        f = mb().folder(name)
        print(f"{f['displayName']}: {f['totalItemCount']} messages, "
              f"{f['unreadItemCount']} unread")
    found = rules.load(s.rules)
    count = {a: sum(r.action == a for r in found) for a in rules.ACTIONS}
    print(f"{len(found)} rules in {s.rules} ({count['block']} block, "
          f"{count['allow']} allow, {count['keep']} keep)")
    return 0


def cmd_run(args, s, mb, hist, post) -> int:
    days = args.days or s.days
    done = sweep.sweep(mb(), rules.load(s.rules), s.folders, days,
                       dry_run=args.dry_run, history=hist)
    # La sesión funcionó: la próxima caducidad se avisa otra vez
    notify.clear(s.notified)
    trashed, rescued = done[H.TRASH], done[H.RESCUE]
    if trashed or rescued or not args.quiet:
        would = "would be " if args.dry_run else ""
        span = f" (last {days} days)" if days else ""
        text = f"{trashed} messages {would}moved to the trash"
        if rescued:
            text += f", {rescued} {would}taken out of Junk Email"
        print(text + span + ".")
    return 0


def cmd_senders(args, s, mb, hist, post) -> int:
    current = rules.load(s.rules)
    count = sweep.top_senders(mb(), args.folder or s.folders, args.days)
    rows = sorted(count.items(), key=lambda kv: (-kv[1][0], kv[0]))
    if args.never_read:
        # Los que nunca se leen son buenos candidatos para una regla
        rows = [r for r in rows if r[1][0] == r[1][1]]
    print(f"{'msgs':>5} {'unread':>6}  sender")
    for address, (n, unread) in rows[:args.top]:
        rule = rules.first_match(current, {"from": {"emailAddress": {"address": address}}})
        mark = f"  [{rule}]" if rule else ""
        print(f"{n:5} {unread:6}  {address}{mark}")
    return 0


def cmd_add(args, s, mb, hist, post) -> int:
    new = rules.add(s.rules, args.rules, action=args.command)
    for r in new:
        print(f"added {r}")
    if len(new) < len(args.rules):
        print("(the others were already there)")
    return 0


def cmd_unblock(args, s, mb, hist, post) -> int:
    gone = rules.remove(s.rules, args.rules)
    for r in gone:
        print(f"removed {r}")
    if not gone:
        print("No such rule. 'antispam rules' lists them as they are written.")
        return 1
    return 0


def cmd_rules(args, s, mb, hist, post) -> int:
    print(f"# {s.rules}")
    for r in rules.load(s.rules):
        print(r)
    return 0


def cmd_log(args, s, mb, hist, post) -> int:
    entries = hist.entries()
    if not entries:
        print("Nothing done yet.")
    for e in entries[-args.n:]:
        print(H.line(e))
    return 0


def cmd_restore(args, s, mb, hist, post) -> int:
    rule = str(rules.parse(args.rule)) if args.rule else None
    chosen = sweep.restorable(hist, rule=rule, sender=args.sender,
                              days=args.days, every=args.all)
    if not chosen:
        print("Nothing to restore.")
        return 0
    n = sweep.restore(mb(), hist, chosen, dry_run=args.dry_run)
    would = "would be " if args.dry_run else ""
    print(f"{n} messages {would}restored; later runs will leave them alone.")
    return 0


def cmd_unsubscribe(args, s, mb, hist, post) -> int:
    offers = unsubscribe.candidates(mb(), rules.load(s.rules), days=args.days)
    if args.senders:
        wanted = [x.casefold() for x in args.senders]
        offers = [o for o in offers if any(w in o.sender for w in wanted)]
    done = set() if args.again else unsubscribe.done_before(hist)
    offers = [o for o in offers if o.sender not in done]
    if not offers:
        print("No blocked sender to unsubscribe from.")
        return 0
    for o in offers:
        if args.dry_run:
            target = o.one_click or (o.links[:1] or o.mailtos[:1] or ["-"])[0]
            print(f"{o.how:<10} {o.sender}  {target}")
            continue
        if o.one_click:
            ok, said = (post or unsubscribe.one_click)(o.one_click)
            print(f"{'unsubscribed' if ok else 'FAILED':<13}{o.sender}  ({said})")
            hist.append(run=H.run_id(), action=H.UNSUBSCRIBE, folder=None, to=None,
                        id=None, message_id=None, **{"from": o.sender},
                        subject=o.message.get("subject"), rule=o.rule,
                        method="one-click", result="ok" if ok else said)
        elif o.links and args.open:
            webbrowser.open(o.links[0])
            print(f"{'opened':<13}{o.sender}  {o.links[0]}")
            hist.append(run=H.run_id(), action=H.UNSUBSCRIBE, folder=None, to=None,
                        id=None, message_id=None, **{"from": o.sender},
                        subject=o.message.get("subject"), rule=o.rule,
                        method="link", result="opened")
        elif o.links:
            print(f"{'by hand':<13}{o.sender}  open {o.links[0]}")
        elif o.mailtos:
            print(f"{'by hand':<13}{o.sender}  write to {o.mailtos[0]}")
        else:
            print(f"{'no way':<13}{o.sender}  (no List-Unsubscribe header)")
    return 0


def cmd_stats(args, s, mb, hist, post) -> int:
    rows, gone = sweep.stats(hist, rules.load(s.rules), args.days)
    print(f"{'hits':>5}  {'last':<16}  rule")
    for name, n, last in rows:
        when = (last or "never")[:16].replace("T", " ")
        print(f"{n:5}  {when:<16}  {name}")
    if gone:
        print("\nno longer in the rules file:")
        for name, n, last in gone:
            print(f"{n:5}  {last[:16].replace('T', ' '):<16}  {name}")
    return 0


def cmd_summary(args, hists: list[H.History]) -> int:
    # Los recuentos de todas las cuentas, sumados
    actions, by_rule = Counter(), Counter()
    for hist in hists:
        a, r = sweep.summary(hist, args.days)
        actions.update(a)
        by_rule.update(r)
    parts = [f"{actions[H.TRASH]} trashed"]
    for key, word in ((H.RESCUE, "rescued from Junk"), (H.RESTORE, "restored"),
                      (H.UNSUBSCRIBE, "unsubscribed")):
        if actions[key]:
            parts.append(f"{actions[key]} {word}")
    text = ", ".join(parts) + f" in the last {args.days} days."
    top = "\n".join(f"{n}  {r}" for r, n in by_rule.most_common(5))
    print(text + ("\n" + top if top else ""))
    # Sin nada que contar, no se molesta con un aviso
    if args.notify and sum(actions.values()):
        notify.send("py-antispam: the week", text + ("\n" + top if top else ""),
                    urgency="normal")
    return 0


def cmd_timer(args, s, mb, hist, post) -> int:
    if args.action == "install":
        for p in timer.install(args.every, summary=not args.no_summary):
            print(f"wrote {p}")
        print(f"The timer runs 'antispam run' {timer.describe(args.every)}"
              + ("" if args.no_summary else ", and the summary every Monday") + ".")
    else:
        for p in timer.remove():
            print(f"removed {p}")
    return 0


COMMANDS = {
    "login": cmd_login, "logout": cmd_logout, "status": cmd_status,
    "run": cmd_run, "senders": cmd_senders, "block": cmd_add,
    "allow": cmd_add, "keep": cmd_add, "unblock": cmd_unblock,
    "rules": cmd_rules, "log": cmd_log, "restore": cmd_restore,
    "unsubscribe": cmd_unsubscribe, "stats": cmd_stats,
    "timer": cmd_timer,
}
