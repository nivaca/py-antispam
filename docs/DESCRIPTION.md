How py-antispam was made
========================

py-antispam moves unwanted mail of a Microsoft 365 mailbox to Deleted
Items, following rules written in a plain text file. Nicolas Vaughan made
it in December 2026. It came from a plain annoyance: my university
mailbox received promotional mail every week from senders I had blocked
many times in Outlook, and the messages kept arriving, in the Inbox or in
Junk Email. Here I explain how it was made, in four stages.

py-antispam is free software, under the GNU General Public License,
version 3 or later. It is written in Python, which is under the Python
Software Foundation License, and uses only its standard library. No code
was copied from other projects.

Nicolas Vaughan is Associate Professor of Literature at the School of Arts
and Humanities of the Universidad de los Andes, Bogotá, Colombia.

1. A first version
------------------

The first question was why Outlook's own tools did not work. The block
list of Microsoft 365 only sends a message to Junk Email; it never deletes
it. Inbox rules, on the other hand, do not run on mail that the spam
filter has already put in Junk. Between both, a blocked sender stays in
the mailbox. A program that works from outside, at intervals, does not
depend on either.

For the access I chose Microsoft Graph and not IMAP. IMAP in Microsoft
365 needs OAuth as well, and many organizations turn it off; Graph is
what Outlook on the web itself uses. The sign-in is OAuth 2.0 with two
ways in: in the browser, with an authorization code, PKCE and a
redirection to a small server on localhost, and with a device code for
when the browser way fails. The program signs in by default as the public
application of Microsoft for Graph scripts, and asks only for
`Mail.ReadWrite` and a refresh token. The token is kept in a file with
permissions 0600. No password is stored.

I wanted no dependencies, so the OAuth requests, the calls to Graph, the
paging and the waits when Graph says to slow down (429 and 503, with
Retry-After) are written with `urllib`. An expired access token is
renewed once and the request repeated.

The rules are a text file, one per line, because it is easy to edit by
hand and easy to add to from the command line (`antispam block`). There
are four kinds: an exact address, a domain with its subdomains, a text
contained in the address or in the name, and a regular expression on the
subject. The "contains" kind came from the promotional senders that use
a mailing service, whose address changes but whose name does not. Each
rule is checked when it is added, so a wrong regular expression never
reaches the file.

The program moves messages to Deleted Items, not further. A mistake can
then be undone in Outlook, and every message moved is written in a log
with the rule that caught it. `run --dry-run` shows what would be moved,
and `senders` counts who writes the most, to help write the rules. At
last, `timer install` writes a systemd user timer that runs the program
every few minutes.

2. A notice when the session expires
------------------------------------

My university asks for a second factor at sign-in. That needs nothing of
the program, since the password and the second factor are typed in
Microsoft's own page, but it raised another question: what happens when
the session ends. The refresh token renews itself on every run, yet an
organization can ask everyone to sign in again every so many days, and a
password change ends it too. Run by the timer, the program then only wrote
an error in the system log, and the mail would pile up again without my
knowing why.

So `run --notify`, which the timer uses, shows a desktop notification
when the session has expired. It goes through `notify-send`, or, where
that is missing, directly through the notification service on D-Bus; the
user services of systemd can reach the desktop session, so it works from
the timer. To avoid one notice every ten minutes, a small mark in the
state folder remembers that it was shown. A new sign-in, or any run that
works, removes the mark, so the next expiry is told again. A notice that
could not be shown leaves no mark, and is tried on the next run.

3. Mail of any age
------------------

At first each run looked only at the mail of the last seven days, and
`senders` at the last thirty. It was a cautious limit, but a wrong one for
this use: older promotional messages, some from before the program
existed, stayed in the folders, and a new rule did not reach them unless
one remembered to give `--days`. So now `run` and `senders` look at every
message in the folders, and `--days` (or `days` in `config.toml`) is only a
way to limit a pass. To keep a full scan light, each request asks for a
thousand messages, Graph's maximum, instead of a hundred; the answers stay
small, since only the sender, the subject and the date are asked for.

4. Read before the trash
------------------------

A message moved to Deleted Items keeps its unread mark, and Outlook then
shows the folder in bold with a count of new messages, as if something
there needed attention. So every message is now marked as read just
before it is moved, with one more request to Graph. The listing asks also
for the read mark, so messages already read are moved without it. A dry
run does neither.

Testing
-------

There are 57 tests in six files, run in parallel by `tools/test.py`.
They check the reading of the rules and when they match, the sweep of the
folders against a fake mailbox (what moves, what stays, the read mark, the log, the dry
run, the limit of age when one is given), the Graph client with a fake connection (paging, the move request,
the waits, the renewal of the token, the error messages), the two ways of
signing in against a fake Entra (the browser way with a real server on
localhost), the desktop notice (shown once, then again after a new
sign-in), and the command line. The program has 17 Python files and
about 1,700 lines.
