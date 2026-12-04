Changes
=======

0.2.1 (not yet released)
------------------------

- The timers belong to the desktop session: they start at login and stop
  at logout, instead of starting at boot. Before, with lingering on, a
  run could come at the login screen, with the keyring still locked, and
  fail.
- `daily` is due at midnight and kept, so it runs at the first login of
  each day (or at midnight, if the session stays open); `weekly`, at the
  first login on Monday. Each run waits a minute for the network and the
  keyring. `timer install` replaces the timers of before.

0.2.0 (2026-12-04)
------------------

- Several accounts: `config.toml` may add `[accounts.NAME]` tables to its
  main account, each a Microsoft 365 or an IMAP mailbox, with the same
  keys. `-a NAME` chooses one; without it `run`, `status`, `senders`,
  `log`, `restore`, `unsubscribe` and `stats` go through all of them, and
  `summary` adds them up in one notice. One failing account does not stop
  the others. The rules file is shared; each extra account keeps its own
  history and state.
- `token_store = "keyring"` keeps the Microsoft 365 token in the desktop's
  keyring instead of `token.json`, which moves there by itself.
- An `imap` table makes an account IMAP without `backend = "imap"`.
- The README tells how to make the app passwords of Gmail and Fastmail,
  and why Microsoft 365 cannot be used by IMAP.

0.1.0 (2026-12-04)
------------------

The first version.

- Two kinds of mailbox: Microsoft 365, through Microsoft Graph, and any
  IMAP server (Gmail, Fastmail, Proton Mail Bridge...), with the same
  rules and commands.
- Sign-in to Microsoft 365 with OAuth 2.0, in the browser (PKCE) or with
  a device code; two-factor authentication works as usual. Only a refresh
  token is kept, readable only by its owner. The IMAP password comes from
  a command (the desktop's keyring), never from the rules.
- Rules in `~/.config/py-antispam/rules.txt`: `from:`, `domain:`,
  `contains:`, `subject:`, `to:` and `header:`, joined with `&`; `block`
  (the default) sends mail to the trash, `allow:` protects it, and
  `keep:` takes it out of the junk folder. `block`, `allow`, `keep` and
  `unblock` change the file from the command line.
- `run` marks the messages that a rule blocks as read and moves them to
  the trash, whatever their age (`--days` limits it); `--dry-run` only
  shows them.
- A history of every action, with each message's id. `restore` undoes a
  run, a rule's work, or what came from a sender, and later runs leave the
  restored messages alone.
- `unsubscribe` uses the one-click unsubscribe of the blocked senders
  that offer it (RFC 8058), or opens or shows their link.
- `senders` counts each sender's messages and unread ones (`--never-read`
  keeps those never read), `stats` how often each rule acted, and
  `summary` what was done in the last days.
- `timer install` runs the program once a day (or weekly, hourly, every
  few minutes) with a systemd user timer, shows a desktop notification, once, when the session expires,
  and a summary of the week every Monday.
- A signed RPM for Fedora, a ZIP and a `.tar.gz`, with `SHA256SUMS` and a
  signature of each; a man page.
- Only Python's standard library; Python 3.14 or later.
