py-antispam
===========

py-antispam moves unwanted mail of a Microsoft 365 (Outlook) mailbox to
Deleted Items, following rules of your own. It looks at the Inbox and at
Junk Email, so it also catches what the server's spam filter already put
aside. Each message is marked as read before it is moved, and each one is
written in a log with the rule that caught it. A systemd timer can run it
every few minutes.

Requirements: Linux and Python 3.14 or later. It uses nothing but
Python's standard library. Español: [README_es.md](README_es.md).

The changes of each version are in [CHANGELOG.md](CHANGELOG.md). The
manual page is `docs/antispam.1` (`man docs/antispam.1`).


Why not the Outlook block list?
-------------------------------

In Microsoft 365, "Blocked senders" only sends a message to Junk Email,
never to Deleted Items, and inbox rules do not run on mail the spam filter
has already sent to Junk. A sender you block keeps arriving, in one folder
or the other. py-antispam works on the mailbox from outside, through
Microsoft Graph (the same interface Outlook on the web uses), so neither
limit applies.


Installing
----------

There is nothing to build. Get the source and run it from its folder:

    git clone git@github.com:nivaca/py-antispam.git
    cd py-antispam
    python3 -m antispam --help

or install the `antispam` command for your user:

    pip install --user .
    antispam --help

The examples below use `antispam`; from the source folder, write
`python3 -m antispam` instead.


First steps
-----------

    antispam login --tenant example.edu   # sign in (opens the browser)
    antispam senders                          # who sends the most mail
    antispam block contains:casacultural   # add a rule
    antispam run --dry-run                    # what would be moved
    antispam run                              # move it
    antispam timer install                    # run every 10 minutes

`--tenant` is your organization's mail domain (or its tenant id). It is
remembered with the session, so it is needed only at login.


Commands
--------

### login

    antispam login [--tenant TENANT] [--client-id ID] [--device]

Signs in to the mailbox. The browser opens on Microsoft's sign-in page;
there you type your password and pass the second factor (two-factor
authentication works as usual), and the program receives a token. With
`--device` it prints a short code instead, to be typed at
https://microsoft.com/devicelogin in any browser, even on a phone: useful
when the browser cannot come back to this computer.

`--tenant` defaults to `tenant` in `config.toml`, or to `organizations`
(any work or school account). `--client-id` signs in with another
application id (see "Sign-in and the organization" below). When the
sign-in is done, it prints the number of messages in the Inbox.

### logout

Forgets the session: deletes the token file. Nothing changes in the
mailbox or in your Microsoft account.

### status

Shows the folders that are looked at, with their numbers of messages and
unread messages, and how many rules there are. It is also a quick way to
check that the session still works.

### run

    antispam run [--dry-run] [--days N] [--quiet] [--notify]

Looks at every message in the folders (Inbox and Junk Email by default),
whatever its age, and moves those that match a rule to Deleted Items,
marking them as read first. Each one is printed and written in the log.

- `-n`, `--dry-run`: only shows what would be moved; nothing is marked or
  moved, and nothing is logged.
- `--days N`: only mail received in the last N days.
- `-q`, `--quiet`: prints nothing when nothing is moved.
- `--notify`: if the session has expired, shows a desktop notification
  (once, until the next successful login or run). The timer uses it.

### senders

    antispam senders [--days N] [--top N] [--folder FOLDER]

Counts the messages of each sender address and prints the ones that send
the most (30 by default), to help write rules. Senders already caught by
a rule are marked with it. `--folder` (which may be repeated) chooses the
folders: `inbox`, `junkemail`, or any other name Graph knows.

### block

    antispam block RULE [RULE ...]

Adds rules to the rules file. Each rule is checked first (a bad regular
expression is refused, and nothing is written); repeated rules are
skipped. The file is created, with a short explanation in comments, the
first time.

### rules

Prints where the rules file is and the rules in it.

### log

    antispam log [-n N]

Prints the last N lines (20 by default) of the log of moved messages.

### timer

    antispam timer install [--every MINUTES]
    antispam timer remove

`install` writes a systemd user timer (`py-antispam.timer` and
`py-antispam.service` in `~/.config/systemd/user/`) that runs
`antispam run --quiet --notify` every 10 minutes, or every MINUTES, and
starts it. No root is needed; it runs while you are logged in. The
service runs the copy of the program it was installed from: after moving
the folder, install it again. `remove` stops the timer and deletes both
files.

Its output goes to the system log:

    systemctl --user list-timers py-antispam.timer
    journalctl --user -u py-antispam.service


Rules
-----

The rules live in `~/.config/py-antispam/rules.txt`, one per line, as
`KIND:VALUE`. A message is moved if any rule matches it.

| Rule | Matches |
|------|---------|
| `from:promo@example.com` | that exact sender address |
| `domain:example.com` | that domain and all its subdomains (`news.example.com`), but not `notexample.com` |
| `contains:example` | that text anywhere in the sender's address or in the sender's name |
| `subject:REGEX` | a regular expression (Python's syntax) found anywhere in the subject |

A bare address counts as `from:`, and a bare domain (or `@domain`) as
`domain:`. Case never matters. Blank lines and lines starting with `#`
are ignored. Both the From and the Sender of a message are looked at.

Some advice:

- Look at the real address first (`antispam senders`). Casa Cultural,
  for instance, writes from `CasaCultural@region.example.gov`: the rule
  `contains:casacultural` catches it, while `domain:region.example.gov`
  would also catch everything else the regional government sends.
- `contains:` suits senders that use a mailing service, whose address
  changes but whose name does not.
- Try new rules with `antispam run --dry-run` before the timer acts on
  them.
- `subject:` rules are easy to make too wide: `subject:oferta` also
  matches "Ofertas de cursos de la Facultad".

The file can be edited by hand. A wrong line stops the program with its
line number, and nothing is moved until it is fixed.


Settings
--------

`~/.config/py-antispam/config.toml` is optional:

    tenant = "example.edu"          # the organization
    folders = ["inbox", "junkemail"]    # folders to look at
    # days = 30                         # only the last 30 days (default: all)
    # client_id = "..."                 # another app id to sign in with
    # rules = "~/other/rules.txt"       # another rules file

Unknown keys are ignored. `XDG_CONFIG_HOME` and `XDG_STATE_HOME` move the
folders, as usual.


Files
-----

| File | What |
|------|------|
| `~/.config/py-antispam/config.toml` | settings (optional) |
| `~/.config/py-antispam/rules.txt` | the rules |
| `~/.local/state/py-antispam/token.json` | the session (readable only by you) |
| `~/.local/state/py-antispam/moved.log` | every message moved: when, from, rule, subject |
| `~/.local/state/py-antispam/expired-notified` | mark that the expiry notice was shown |
| `~/.config/systemd/user/py-antispam.{service,timer}` | the timer, if installed |


Sign-in and the organization
----------------------------

The program never sees your password or your second factor: both are
typed in Microsoft's page. It keeps only a refresh token, in a file that
only you can read, and asks for one permission: to read and change your
own mail (`Mail.ReadWrite`). It cannot send mail, nor see anyone else's.

By default it signs in as "Microsoft Graph Command Line Tools", a public
application of Microsoft for scripts. Some organizations do not let their
users give consent to it; then the sign-in page says that an administrator
must approve it. The ways out are to ask the IT office to approve it, or
to register an application of your own in Microsoft Entra (if the
organization allows it), as a public client with the redirect URI
`http://localhost` and the delegated permission `Mail.ReadWrite`, and
give its id with `--client-id` or `client_id`.

The session renews itself on each run. It ends when the organization
asks everyone to sign in again after some days, when the password
changes, or after 90 days without use. Then `run` says "the session
expired", the timer shows a desktop notification once, and
`antispam login` starts a new one.


Troubleshooting
---------------

- **"not signed in"**: run `antispam login`.
- **"Need admin approval" on the sign-in page**: see the previous section.
- **A message about a compliant or managed device**: the organization
  only lets its own computers in; the program cannot help there.
- **The browser does not come back after the sign-in**: use
  `antispam login --device`.
- **"Graph error 429"**: Microsoft asks to slow down; the program waits
  and tries again by itself, up to five times, before it gives up.
- **A message was moved by mistake**: it is in Deleted Items; move it back
  in Outlook, and look at `antispam log` to see which rule caught it.


Privacy
-------

Everything runs on your computer. The program talks only with Microsoft
(`login.microsoftonline.com` and `graph.microsoft.com`), asks only for the
sender, the subject, the date and the read mark of each message (never
its body), and keeps nothing but the token and the log.


Tests
-----

    python3 tools/test.py

runs each test file in a process of its own, at the same time. They use a
fake mailbox and a fake sign-in service, and never touch the network.


License
-------

GNU General Public License, version 3 or later (see `LICENSE`).
Nicolas Vaughan, nicolasvaughan@proton.me.
