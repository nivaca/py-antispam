Changes
=======

0.1.0 (not yet released)
------------------------

The first version.

- Sign-in to Microsoft 365 with OAuth 2.0, in the browser (PKCE) or with
  a device code; two-factor authentication works as usual. Only a refresh
  token is kept, readable only by its owner.
- Rules in `~/.config/py-antispam/rules.txt`: `from:`, `domain:`,
  `contains:` and `subject:`.
- `run` marks the matching messages of the Inbox and Junk Email as read
  and moves them to Deleted Items, whatever their age (`--days` limits
  it); `--dry-run` only shows them. Every message moved goes to a log.
- `senders`, `block`, `rules`, `log`, `status` and `logout`.
- `timer install` runs the program every few minutes with a systemd user
  timer, and shows a desktop notification, once, when the session
  expires.
- Only Python's standard library; Python 3.14 or later.
