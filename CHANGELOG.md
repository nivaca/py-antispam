Changes
=======

Unreleased
----------

- The Zenodo deposit holds the source of the tag as a `.zip`
  (`py-antispam-VERSION-source.zip`, made by `git archive`), with its
  signature, a signed `SHA256SUMS` and the public key; before, it was a
  `.tar.gz`, with the packages of the release beside it, which now stay on
  GitHub only. `tools/zenodo.py` still takes a deposit with a `.tar.gz`, as
  older drafts have.

0.2.4 (2026-12-09)
------------------

- The signing key has nivaca@fastmail.com as its primary identity, with
  nicolasvaughan@proton.me kept as a second one, so that the older tags
  still verify. The release script (`tools/release.py`) makes the tag
  with the fastmail address as the tagger's, so that GitHub shows it as
  verified; the commits keep their own address.
- The source RPM leaves no file out. `docs/DESCRIPCIÓN_es.md` was missing
  from the sources it carries (the ZIP and the `.tar.gz` of each release,
  made by `git archive`, always had it): `git ls-files` writes names that
  are not ASCII quoted, and the build took them for files that did not
  exist. It now reads the list with `-z`.

0.2.3 (2026-12-05)
------------------

- An account can be switched off with `enabled = false`, at the top of
  `config.toml` for the main account or in its `[accounts.NAME]` table
  for another. The commands that go through every account (and so the
  timer and the weekly summary) skip it; `status` names it; `-a NAME`
  still reaches it, to try it by hand. Its passwords, history and token
  are kept, and `enabled = true` (or no key) turns it on again.
- `antispam disable NAME...` and `antispam enable NAME...` write that
  line, changing nothing else in `config.toml` (comments stay); the new
  file is read back before it replaces the old one.

0.2.2 (2026-12-04)
------------------

- Tokens go only where they belong. The Microsoft token is sent only to
  `graph.microsoft.com` (a link of the next page that points elsewhere is
  refused), and no request that carries a token follows a redirect:
  urllib copies the token to wherever a redirect points, even another
  site. The same in `tools/zenodo.py`, which also refused nothing but
  the scheme before.
- Each IMAP account has its own password variable,
  `ANTISPAM_IMAP_PASSWORD_NAME` (`ANTISPAM_IMAP_PASSWORD_GMAIL`); the bare
  `ANTISPAM_IMAP_PASSWORD` is only the main account's. Before, an account
  without `password_command` took it, and so could send another
  account's password to its server.
- A `password` written in `config.toml` is refused while other users can
  read the file.
- The history, the restored messages, the token file and their folders
  are readable only by their owner (0600 and 0700), whatever the umask;
  those of earlier versions are closed when the program starts.
- `.gitignore` keeps local settings, tokens and histories out of the
  repository, and new tests fail (and so stop a release) if a real
  address, a home path, a written password or anything shaped like a
  token or a private key gets into it.

0.2.1 (2026-12-04)
------------------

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
