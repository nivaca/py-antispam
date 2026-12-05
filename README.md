py-antispam
===========

py-antispam moves unwanted mail to the trash, following rules of your
own. It works on a Microsoft 365 (Outlook) mailbox, through Microsoft
Graph, or on any IMAP mailbox (Gmail, Fastmail, Proton Mail Bridge, a
university's own server...). It looks at the Inbox and at the junk folder,
so it also catches what the server's spam filter already put aside.

- Each message is marked as read before it goes to the trash, and every
  action is logged with the rule that caused it; any of it can be undone.
- Rules can also protect mail (`allow:`) or take it out of the junk folder
  (`keep:`), and conditions can be combined.
- It can unsubscribe from the blocked senders that offer one-click
  unsubscribe, show which senders you never read and how often each rule
  acts, and send a weekly summary to the desktop.
- A systemd timer runs it once a day (or as often as wanted).

Requirements: Linux and Python 3.14 or later. It uses nothing but
Python's standard library. Español: [README_es.md](README_es.md).

The changes of each version are in [CHANGELOG.md](CHANGELOG.md). The
manual page is `docs/antispam.1` (`man docs/antispam.1`, or `man antispam`
once the RPM is installed).


Why not the Outlook block list?
-------------------------------

In Microsoft 365, "Blocked senders" only sends a message to Junk Email,
never to Deleted Items, and inbox rules do not run on mail the spam filter
has already sent to Junk. A sender you block keeps arriving, in one folder
or the other. py-antispam works on the mailbox from outside, so neither
limit applies.


Installing
----------

On Fedora (44, 45 and rawhide), from Copr:

    sudo dnf copr enable nivaca/py-antispam
    sudo dnf install py-antispam

Copr builds each version from the same source RPM, runs the tests again,
and signs the packages with its own key; `dnf` updates them with the
rest of the system.

Each release on GitHub (https://github.com/nivaca/py-antispam/releases)
has an RPM for Fedora, a ZIP and a `.tar.gz` of the source, `SHA256SUMS`,
a signature (`.asc`) of each, and the public key that made them,
`RPM-GPG-KEY-py-antispam`. To check a download and install the RPM:

    gpg --import RPM-GPG-KEY-py-antispam
    gpg --verify SHA256SUMS.asc SHA256SUMS
    sha256sum -c --ignore-missing SHA256SUMS
    sudo rpm --import RPM-GPG-KEY-py-antispam
    sudo dnf install ./py-antispam-0.1.0-1.fc45.noarch.rpm
    antispam --help

Every release is also kept on Zenodo, with the source and the same signed
files: [10.5281/zenodo.24837269](https://doi.org/10.5281/zenodo.24837269)
(this DOI always leads to the newest version).

Without the RPM there is nothing to build: unpack the source (or clone
it) and run it from its folder,

    git clone git@github.com:nivaca/py-antispam.git
    cd py-antispam
    python3 -m antispam --help

or install the `antispam` command for your user with `pip install --user .`.
The examples below use `antispam`; from the source folder, write
`python3 -m antispam` instead.


First steps
-----------

    antispam login --tenant example.edu    # sign in (opens the browser)
    antispam senders                       # who sends the most mail
    antispam block contains:casacultural   # mail to send to the trash
    antispam allow domain:example.edu      # mail never to touch
    antispam run --dry-run                 # what would be done
    antispam run                           # do it
    antispam restore                       # undo the last run
    antispam timer install                 # run once a day, at the first login

`--tenant` is your organization's mail domain (or its tenant id). It is
remembered with the session, so it is needed only at login. For an IMAP
mailbox, see "IMAP mailboxes" below.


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

With an IMAP mailbox, `login` only connects, and shows which folders it
found for the inbox, the junk mail and the trash.

### logout

Forgets the session: deletes the token (from its file, or from the
keyring). Nothing changes in the mailbox or in your Microsoft account.
(With IMAP there is nothing to forget.)

### status

Shows the folders that are looked at, with their numbers of messages and
unread messages, and how many rules there are of each kind. It is also a
quick way to check that the session still works. Accounts switched off
are named on a last line, `disabled: ...`.

### enable, disable

    antispam disable NAME...
    antispam enable NAME...

Switch accounts of `config.toml` off and on again (see "Several
accounts"). They write `enabled = false` or `true` in the account's table,
or change the line if it is there, and leave the rest of the file as it
was, comments included; for the main account, the line goes at the top.
The new file is read back before it replaces the old one, and stays
readable only by you.

### run

    antispam run [--dry-run] [--days N] [--quiet] [--notify]

Looks at every message in the folders (the Inbox and the junk folder by
default), whatever its age, and does what the rules say: a message that a
blocking rule matches is marked as read and moved to the trash; one that
a `keep:` rule matches in the junk folder is moved to the Inbox; one that
an `allow:` rule matches, or that was restored before, is left alone.
Each one is printed and written in the history.

- `-n`, `--dry-run`: only shows what would be done; nothing is marked or
  moved, and nothing is logged.
- `--days N`: only mail received in the last N days.
- `-q`, `--quiet`: prints nothing when nothing is done.
- `--notify`: if the session has expired, shows a desktop notification
  (once, until the next successful login or run). The timer uses it.

### senders

    antispam senders [--days N] [--top N] [--folder FOLDER] [--never-read]

Counts the messages of each sender address, and how many are unread, and
prints the senders that send the most (30 by default), to help write
rules. Senders already matched by a rule are marked with it.
`--never-read` keeps only the senders none of whose messages were ever
read: good candidates for a rule. `--folder` (which may be repeated)
chooses the folders: `inbox`, `junkemail`, `deleteditems`, or any other
name the mailbox knows.

### block, allow, keep

    antispam block RULE [RULE ...]
    antispam allow RULE [RULE ...]
    antispam keep RULE [RULE ...]

Add rules to the rules file: `block` for mail to send to the trash,
`allow` for mail never to touch, `keep` for mail to take out of the junk
folder. Each rule is checked first (a bad regular expression is refused,
and nothing is written); repeated rules are skipped. The file is created,
with a short explanation in comments, the first time. A rule with spaces
(`a.com & subject:x`) goes in quotes.

### unblock

    antispam unblock RULE [RULE ...]

Removes rules from the file, keeping its comments and the other rules.
Rules are compared as rules, not as text, so `antispam unblock b.com`
removes `domain:b.com`; to remove an `allow:` or `keep:` rule, give it
with its prefix, as `antispam rules` shows it.

### rules

Prints where the rules file is and the rules in it.

### log

    antispam log [-n N]

Prints the last N actions (20 by default): when, which action (`trash`,
`rescue`, `restore`, `unsubscribe`), from which folder to which, the
sender, the rule and the subject.

### restore

    antispam restore [--rule RULE] [--from TEXT] [--days N] [--all] [--dry-run]

Moves trashed messages back to the folder they came from. Without
options, those of the last run that trashed something; `--rule` takes
those of one rule, `--from` those whose sender contains a text, `--days`
those trashed in the last N days, and `--all` everything ever trashed
(the options can be combined). A restored message is remembered, and
later runs leave it alone even if a rule still matches it. Messages
already emptied from the trash cannot come back, and are reported as not
found.

### unsubscribe

    antispam unsubscribe [SENDER ...] [--dry-run] [--open] [--again] [--days N]

Unsubscribes from the senders that a blocking rule matches (in the Inbox,
the junk folder or the trash), using the `List-Unsubscribe` header of
each sender's newest message. When the sender offers one-click
unsubscribe (RFC 8058), the program sends that request itself. When it
only offers a link, `--open` opens it in the browser, and otherwise the
link (or the address to write to) is printed. Without SENDER, every
blocked sender; with SENDER, only those whose address contains it.
`--dry-run` only shows how each one could be unsubscribed. Senders
already unsubscribed are skipped, unless `--again`.

Unsubscribing tells the sender that the address is read. Reputable
senders (newsletters, institutions) stop sending; for real spam, a block
rule is the better answer.

### stats

    antispam stats [--days N]

Shows, for each rule, how many messages it acted on and when it last did,
the busiest first. Rules that never acted are marked "never": perhaps they
are no longer needed. Rules that acted but are no longer in the file are
listed apart.

### summary

    antispam summary [--days N] [--notify]

Says what was done in the last N days (7 by default): how many messages
were trashed, rescued, restored and unsubscribed, and the rules that
trashed the most. With `--notify` it also shows it as a desktop
notification, if anything was done. The weekly timer uses it.

### timer

    antispam timer install [--every WHEN] [--no-summary]
    antispam timer remove

`install` writes systemd user timers in `~/.config/systemd/user/` and
starts them: `py-antispam.timer` runs `antispam run --quiet --notify`
once a day, and `py-antispam-summary.timer` runs
`antispam summary --notify` every Monday at 9:00.

The timers belong to the desktop session: they start when you log in and
stop when you log out, so nothing runs at the login screen, where the
keyring is still locked and the sign-in would fail. The daily run is due
at midnight and kept (`Persistent`), so the midnight missed while you
were away runs as soon as you log in: in practice, at the first login of
each day, or at midnight if the session stays open. Each run waits a
minute after it starts, so that the network and the keyring are ready.
The summary works in the same way on Mondays.

`--every` changes the first timer: `weekly` (the first login on Monday),
`hourly`, or a number of minutes between runs (`--every 30`); installing
again replaces the schedule. `--no-summary` leaves the summary out. No
root is needed. The service runs
the copy of the program it was installed from: after moving the source
folder, install it again. `remove` stops the timers and deletes their
files.

Their output goes to the system log:

    systemctl --user list-timers 'py-antispam*'
    journalctl --user -u py-antispam.service


Rules
-----

The rules live in `~/.config/py-antispam/rules.txt`, one per line:

    [ACTION:]KIND:VALUE [& KIND:VALUE ...]

The action is `block` (the default, never written), `allow` or `keep`.
The conditions are:

| Condition | Matches |
|-----------|---------|
| `from:promo@example.com` | that exact sender address |
| `domain:example.com` | that domain and all its subdomains (`news.example.com`), but not `notexample.com` |
| `contains:example` | that text anywhere in the sender's address or in the sender's name |
| `subject:REGEX` | a regular expression (Python's syntax) found anywhere in the subject |
| `to:text` | that text in the address or name of a recipient (To or Cc) |
| `header:Name=REGEX` | a regular expression found in a header, e.g. `header:List-Id=casacultural` |
| `header:Name` | that the header is there at all, e.g. `header:List-Unsubscribe` |

A bare address counts as `from:`, and a bare domain (or `@domain`) as
`domain:`. Case never matters. Both the From and the Sender of a message
are looked at. Conditions joined with ` & ` must all match:

    domain:region.example.gov & subject:invitación

When several rules match one message, `allow` wins over `keep`, and
`keep` over `block`, whatever their order in the file. So a wide blocking
rule can live with narrow exceptions:

    subject:oferta|descuento
    allow:domain:example.edu
    keep:domain:jstor.org

Blank lines and lines starting with `#` are ignored. The file can be
edited by hand; a wrong line stops the program with its line number, and
nothing is done until it is fixed.

Some advice:

- Look at the real address first (`antispam senders`). Casa Cultural,
  for instance, writes from `CasaCultural@region.example.gov`: the rule
  `contains:casacultural` catches it, while `domain:region.example.gov`
  would also catch everything else the regional government sends.
- `contains:` suits senders that use a mailing service, whose address
  changes but whose name does not; `header:List-Id=...` catches a
  mailing list whatever address it is sent from.
- `to:` catches mail sent to a list you are on (`to:todos-profesores`)
  rather than to you.
- Try new rules with `antispam run --dry-run` before the timer acts on
  them.
- `subject:` rules are easy to make too wide: `subject:oferta` also
  matches "Ofertas de cursos de la Facultad". Pair them with `allow:`
  rules, or with another condition.
- `header:` rules make each run ask for the headers of every message, a
  little more work for the server; use them where the other kinds do not
  serve.


Settings
--------

`~/.config/py-antispam/config.toml` is optional:

    # name = "work"                     # the account's name (default: main)
    tenant = "example.edu"              # the organization (Microsoft 365)
    # token_store = "keyring"           # the sign-in token in the keyring
    folders = ["inbox", "junkemail"]    # folders to look at
    # days = 30                         # only the last 30 days (default: all)
    # client_id = "..."                 # another app id to sign in with
    # rules = "~/other/rules.txt"       # another rules file
    # backend = "imap"                  # an IMAP mailbox (see below)

Unknown keys are ignored. `XDG_CONFIG_HOME` and `XDG_STATE_HOME` move the
folders, as usual.

With `token_store = "keyring"`, the Microsoft 365 token is kept in the
desktop's keyring (through `secret-tool`, service `py-antispam-token`,
account the account's name) instead of `token.json`; a `token.json` of
before moves there by itself the first time, and is deleted.


Several accounts
----------------

`config.toml` describes one account with its top-level keys (the main
one), and may add others, each in a table `[accounts.NAME]` with the same
keys. A table `imap` in it makes the account an IMAP one:

    name = "work"                       # Microsoft 365, the main account
    tenant = "example.edu"
    token_store = "keyring"

    [accounts.gmail.imap]
    host = "imap.gmail.com"
    user = "me@gmail.com"
    password_command = "secret-tool lookup service py-antispam account gmail"

    [accounts.fastmail]
    days = 90                           # any key of the top level
    [accounts.fastmail.imap]
    host = "imap.fastmail.com"
    user = "me@fastmail.com"
    password_command = "secret-tool lookup service py-antispam account fastmail"

Every command takes `-a NAME` (`--account`, after the command's name, and
may be repeated) to act on that account only. Without it, `run`,
`status`, `senders`, `log`, `restore`, `unsubscribe` and `stats` go
through every account, each under a line `== NAME` (with `--quiet`, an
account that did nothing says nothing); `summary` adds them all up in one
notice; `login`, `logout`, the rule commands and `timer` take the main
account. So the timer cleans every mailbox, and an account that fails
(a password refused, a server down) is reported without stopping the
others.

The accounts share the rules file, since the same senders tend to write
to every address; `rules = "..."` in an account gives it a file of its
own. Each extra account keeps its history, its restored messages and its
token in `~/.local/state/py-antispam/accounts/NAME/`; the main account
keeps them where they always were.

An account is switched off with `antispam disable NAME`, which writes
`enabled = false` in its table (for the main account, at the top of the
file); the line can also be written by hand:

    [accounts.gmail]
    enabled = false

The commands that go through every account skip it, and so do the timer
and the weekly summary; `status` ends with a line `disabled: gmail`.
`-a gmail` still reaches it, to try it by hand. Nothing of it is lost:
its password stays in the keyring and its history in its folder, and
`antispam enable NAME` (or `enabled = true`, or no line) turns it on
again.


IMAP mailboxes
--------------

With `backend = "imap"`, py-antispam works on any IMAP server instead of
Microsoft 365. The rules, the history, `restore`, `unsubscribe` and the
timers work in the same way. The `[imap]` table of `config.toml` says
where and how:

    backend = "imap"

    [imap]
    host = "imap.fastmail.com"
    user = "me@fastmail.com"
    # port = 993                         # the default
    # security = "ssl"                   # or "starttls"
    # cafile = "~/bridge.pem"            # a certificate to trust
    password_command = "secret-tool lookup service py-antispam account fastmail"

    # [imap.folders]                     # only if not found by themselves
    # junkemail = "Spam"
    # deleteditems = "Trash"

The password is not written in the file: `password_command` is a command
that prints it (here, from the desktop's keyring; store it once with
`secret-tool store --label="py-antispam fastmail" service py-antispam
account fastmail`, which asks for it without showing it). An environment
variable works too: `ANTISPAM_IMAP_PASSWORD_NAME` for the account NAME
(`ANTISPAM_IMAP_PASSWORD_GMAIL`), and the bare `ANTISPAM_IMAP_PASSWORD`
only for the main account, so that no account ever gets the password of
another. A `password` key is accepted only while nobody else can read
the file (`chmod 600`); otherwise the program refuses it.

The junk folder and the trash are found by the roles the server gives
them (RFC 6154) or, failing that, by their usual names (Junk, Spam,
Trash, Deleted Items, `[Gmail]/Spam`...); `antispam login` shows what it
found, and `[imap.folders]` can name them. Folder names with letters
outside ASCII are not supported.

For some providers:

- **Gmail**: `host = "imap.gmail.com"`. Gmail refuses the account's own
  password over IMAP: turn on two-step verification, make an app
  password at https://myaccount.google.com/apppasswords (16 letters,
  shown in groups of four; the spaces don't matter) and store that one.
  The folders are found by themselves, in the account's language
  (`[Gmail]/Spam`, `[Gmail]/Trash` or `[Gmail]/Papelera`...).
- **Fastmail**: `host = "imap.fastmail.com"`, with an app password
  (Settings, Privacy & Security, Manage app passwords and access) with
  access to Mail (IMAP/POP/SMTP); the main password is refused.
- **Microsoft 365**: not by IMAP. Microsoft has turned off password
  sign-in for IMAP, app passwords included; use the Graph account (the
  default), which signs in through the browser.
- **Proton Mail**: through Proton Mail Bridge, which runs on the
  computer: `host = "127.0.0.1"`, `port = 1143`, `security = "starttls"`,
  the user and password that Bridge shows, and `cafile` = the certificate
  exported from Bridge (Settings, Export TLS certificates).

Only the headers of each message are read, never its body. Messages are
moved with the server's MOVE command where there is one; otherwise they
are copied and then deleted from where they were.


Files
-----

| File | What |
|------|------|
| `~/.config/py-antispam/config.toml` | settings (optional) |
| `~/.config/py-antispam/rules.txt` | the rules |
| `~/.local/state/py-antispam/token.json` | the Microsoft 365 session (readable only by you), unless it is in the keyring |
| `~/.local/state/py-antispam/accounts/NAME/` | the same files for each extra account |
| `~/.local/state/py-antispam/history.jsonl` | every action: when, which, from which folder to which, the message's id, sender, rule and subject |
| `~/.local/state/py-antispam/spared.json` | the restored messages, which runs leave alone |
| `~/.local/state/py-antispam/expired-notified` | mark that the expiry notice was shown |
| `~/.local/state/py-antispam/moved.log.old` | the plain-text log of the first test builds, once converted to the history |
| `~/.config/systemd/user/py-antispam*.{service,timer}` | the timers, if installed |


Sign-in and the organization
----------------------------

The program never sees your Microsoft password or your second factor:
both are typed in Microsoft's page. It keeps only a refresh token, in a
file that only you can read, and asks for one permission: to read and
change your own mail (`Mail.ReadWrite`). It cannot send mail, nor see
anyone else's.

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
- **"no junkemail folder found"** (IMAP): name the folder in
  `[imap.folders]`.
- **"the folder changed since"** (IMAP): the server renumbered the folder;
  `restore` then looks for the message by its Message-ID.
- **A message was moved by mistake**: `antispam restore` (or
  `antispam restore --from SENDER`), and look at `antispam log` to see
  which rule caught it; an `allow:` rule keeps it from happening again.


Privacy
-------

Everything runs on your computer. The program talks only with your mail
server (for Microsoft 365, `login.microsoftonline.com` and
`graph.microsoft.com`), asks only for the sender, the recipients, the
subject, the date, the read mark and the Message-ID of each message (and
its headers when a rule or `unsubscribe` needs them), never its body, and
keeps nothing but the token, the history and the list of restored
messages. `unsubscribe` is the one exception: it contacts the sender's
own server, and only when you run it.

What it keeps is readable only by you: its folders are 0700 and its
files 0600, whatever your umask (those of versions before 0.2.2 are
closed when it starts). The Microsoft token is sent only to
`graph.microsoft.com` and the sign-in service, and no request that
carries a token or a password follows a redirect, so neither can be
taken to another site. The IMAP connections always use TLS, with the
server's certificate checked.


Building and releasing
----------------------

    python3 tools/test.py           # the tests, each file in a process of its own
    python3 tools/build_rpm.py      # the RPM, signed and checked, in build/rpm/
    python3 tools/release.py        # RPM, ZIP and .tar.gz, all signed and checked
    python3 tools/release.py --publish

The tests use a fake mailbox, a fake IMAP server connection and a fake
sign-in service, and never touch the network. `tools/build_rpm.py` and
`tools/release.py` sign with the project's key and check every signature
with only the published public key before anything else. `--publish` then
publishes, always in this order: the build on Copr first (if it fails,
nothing else is published), then the signed tag and the release on
GitHub, and last the deposit on Zenodo (`--no-zenodo` leaves it out). The
docstring at the top of `tools/release.py` lists every step.


License
-------

GNU General Public License, version 3 or later (see `LICENSE`).
Nicolas Vaughan, nicolasvaughan@proton.me.
