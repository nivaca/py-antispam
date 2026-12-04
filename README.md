py-antispam
===========

py-antispam moves unwanted mail of a Microsoft 365 (Outlook) mailbox to
Deleted Items, following rules of your own. It looks at the Inbox and at
Junk Email, so it also catches what the server's spam filter already put
aside.

Why not the Outlook block list? In Microsoft 365, "Blocked senders" only
sends a message to Junk Email, never to Deleted Items, and inbox rules
do not run on mail the spam filter has already sent to Junk. A sender you
block keeps arriving, in one folder or the other. py-antispam works on the
mailbox from outside, through Microsoft Graph, so neither limit applies.

It needs Python 3.14 or later and nothing else: only the standard library.
It does not store your password. You sign in once in the browser, and it
keeps a refresh token in `~/.local/state/py-antispam/token.json`, which
only you can read.

Running it
----------

From the source folder:

    cd py-antispam
    python3 -m antispam login --tenant example.edu

(or install it with `pip install --user .` and type `antispam` instead of
`python3 -m antispam`). The browser opens on the Microsoft sign-in page.
If it does not work, `login --device` gives a code to type at
https://microsoft.com/devicelogin.

Then:

    python3 -m antispam senders                # who sends the most mail
    python3 -m antispam block casacultural.com
    python3 -m antispam run --dry-run          # what would be moved
    python3 -m antispam run                    # move it
    python3 -m antispam log                       # what was moved
    python3 -m antispam timer install --every 10  # every 10 minutes

`run` and `senders` look at every message in the folders, whatever its
age; `--days N` limits them to the last N days.

The timer is a systemd user timer (no root needed). It runs while you are
logged in. `timer remove` takes it away.

Sign-in with two-factor authentication works as usual: the program only
sends you to Microsoft's own sign-in page, and never sees the password or
the second factor. The session then renews itself on each run. If it
expires anyway (an organization may ask everyone to sign in again every
so many days, or after a password change), the timer shows a desktop
notification, once, saying to run `login` again.

Rules
-----

The rules live in `~/.config/py-antispam/rules.txt`, one per line:

    from:promo@example.com     an exact sender address
    domain:example.com         a domain and all its subdomains
    contains:example           text in the sender's address or name
    subject:REGEX              a regular expression on the subject

A bare address counts as `from:`, a bare domain as `domain:`. Case does
not matter. Lines starting with `#` are comments. `contains:` is useful
for senders that use a mailing service: `contains:casacultural`
catches "Casa Cultural <news@some-mailer.com>" too.

Messages are marked as read and go to Deleted Items, not further, so a mistake can be undone
from there. Every message moved is written in
`~/.local/state/py-antispam/moved.log`.

Settings
--------

`~/.config/py-antispam/config.toml` is optional:

    tenant = "example.edu"          # the organization
    folders = ["inbox", "junkemail"]    # folders to look at
    # days = 30                         # only the last 30 days (default: all)
    # client_id = "..."                 # another app id to sign in with

Sign-in and the organization
----------------------------

By default py-antispam signs in as "Microsoft Graph Command Line Tools",
a public application of Microsoft for scripts, asking only for the right
to read and move your own mail (`Mail.ReadWrite`). Some organizations do
not let their users give that consent; then the sign-in page says that an
administrator must approve it. In that case you can register an
application of your own in Microsoft Entra, if the organization allows it,
and give its id with `--client-id` or `client_id` in `config.toml`; or ask
the IT office to approve it.

Tests
-----

    python3 tools/test.py

runs each test file in a process of its own, at the same time.

License
-------

GNU General Public License, version 3 or later (see `LICENSE`).
Nicolas Vaughan, nicolasvaughan@proton.me.
