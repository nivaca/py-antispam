How py-antispam was made
========================

py-antispam moves unwanted mail to the trash, following rules written in
a plain text file. It works on a Microsoft 365 mailbox, through Microsoft
Graph, and on any IMAP mailbox. Nicolas Vaughan made
it in December 2026. It came from a plain annoyance: my university
mailbox received promotional mail every week from senders I had blocked
many times in Outlook, and the messages kept arriving, in the Inbox or in
Junk Email. Here I explain how it was made, in fifteen stages.

py-antispam is free software, under the GNU General Public License,
version 3 or later. It is written in Python, which is under the Python
Software Foundation License, and uses only its standard library. No code
was copied from other projects. It follows a few public standards, whose
texts are free to read: OAuth 2.0 with PKCE (RFC 6749, RFC 7636), IMAP
and its MOVE, UIDPLUS and SPECIAL-USE extensions (RFC 9051, RFC 6851,
RFC 4315, RFC 6154), and the unsubscribe headers of mailing lists (RFC
2369, RFC 8058). The scripts that build, sign and release it come from my
other projects, py-sync and py-abbr.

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

5. Exceptions and undo
----------------------

Using the first version showed the next problems. A wide rule, on
the subject for instance, catches messages of colleagues, and the only
remedy was to give up the rule. And a message moved by mistake had to be
looked for by hand in Deleted Items. So the rules got an action: `allow:`
protects what it matches, `keep:` takes it out of Junk Email, where
wanted mail also ends up at times, and the default, blocking, needs no word. When several rules match one
message, `allow` wins, then `keep`, then `block`, whatever their order in
the file; the order of a text file is too easy to break by hand.
Conditions can now be joined with ` & `, and two kinds were added: `to:`,
for mail sent to a list rather than to me, and `header:`, for a header
such as `List-Id`. Headers are asked of the server only when a rule needs
them, since they weigh more than everything else together. `unblock`
takes a rule out of the file, comparing rules and not text, and leaves
comments alone.

For undo, the text log became a history in JSON lines, with an entry for
every action and the id of each message. Graph changes a message's id
when it moves it, unless it is asked for immutable ids (the header
`Prefer: IdType="ImmutableId"`), and so it is now, in every request. The
Message-ID of each message is kept too, as a second way to find it.
`restore` brings back the last run, or what a rule or a sender caused,
and adds the messages to a list of spared ones: without it, the next run
of the timer would trash them again. The old text log is converted once.

A small bug came out with the tests: two runs in the same second shared
their name in the history, and `restore` took both for one. A run's name
now carries the microseconds.

6. Unsubscribing, and some numbers
----------------------------------

Most promotional mail carries a `List-Unsubscribe` header, and many
senders also offer the one-click unsubscribe of RFC 8058: a POST to a
link, with nothing to open. `unsubscribe` looks for the newest message of
each blocked sender (in the trash too, where they now are), reads its
headers and uses that when it can; otherwise it opens the link in the
browser, or prints it, or prints the address to write to. Sending mail
would need another permission, `Mail.Send`, which I did not want to ask
for. Only HTTPS links are used for the POST, as the RFC says, and a sender
is not asked twice. The sender that started it all, as it happened,
offers no unsubscribe header.

Three commands help to write and prune the rules. `senders` now counts
the unread messages of each sender, and `--never-read` keeps those I
never read. `stats` says how often each rule acted, and when it last did,
so that old rules can go. `summary` tells what was done in the last days,
and a second timer shows it every Monday on the desktop, only when there
is something to say.

7. Other mailboxes: IMAP
------------------------

Nothing in the rules is particular to Microsoft, so the program got a
second kind of mailbox, IMAP, for Gmail, Fastmail, Proton Mail (through
its Bridge) or a university's own server. The IMAP class gives the rest
of the program the same face as the Graph client: the same methods, the
messages in the shape of Graph's, and the same folder names (`inbox`,
`junkemail`, `deleteditems`). Junk and trash are found by the roles the
server gives them (RFC 6154), or else by their usual names, or by
`config.toml`. A message's id is its folder's UIDVALIDITY, its UID and
the folder; when the server renumbers a folder, the message is found again
by its Message-ID. Messages are moved with MOVE where the server has it,
and otherwise copied and deleted; the new UID, when the server gives it
(COPYUID), goes to the history. Only headers are read, with `BODY.PEEK`,
so nothing is marked as read by looking at it.

Python 3.15's `imaplib` quotes mailbox names by itself, unless they are
already quoted; the program quotes them, and the two agree. It also keeps
the response codes of the untagged answers, where MOVE puts its COPYUID,
but not those of the tagged ones, where COPY puts it: so after a COPY the
new UID is not known, and `restore` looks for the message by its
Message-ID. The password is never written in the rules: it comes from a
command, usually the desktop's keyring.

8. A package and signed releases
--------------------------------

Last came the packaging, as in my other projects: an RPM for Fedora
(`tools/build_rpm.py`), a ZIP and a `.tar.gz`, all signed with the
project's key and checked, before anything is published, with only the
public key that goes with them; `SHA256SUMS` and its signature; and a
signed tag. `tools/release.py` does it all in order, telling each step as
it runs. The RPM's `%check` runs the tests in parallel, as `tools/test.py`
does. The manual page went into the package, and the README became a full
reference, in English and Spanish.

9. Once a day
-------------

At first the timer ran every ten minutes. That was more than I wanted:
the promotional mail is no emergency. A weekly run, which I tried next,
left it too long in the Inbox. So the timer now runs every day at 8:00,
by the calendar (`OnCalendar`) and not by intervals; if the computer is
off then, it runs at the next start. `--every` also takes `weekly`
(Mondays at 8:00), `hourly` or a number of minutes. Installing the timer again
replaces its schedule: it is restarted, since systemd keeps the old one
in a timer that is already running.

10. Copr
--------

The first release went to GitHub only. Then I made a Copr project,
`nivaca/py-antispam`, for Fedora 44, 45 and rawhide, so that the program
installs and updates with `dnf` like the rest of my tools. Copr builds the
same source RPM and runs the tests again on each Fedora; that is why it
comes first in `tools/release.py`: if a build fails there, the tag is
not made and nothing reaches GitHub. Version 0.1.0 was sent by hand, a
few minutes after its release on GitHub.

11. Zenodo
----------

Then the program went to Zenodo too, which keeps each version with a DOI,
as my other public projects are kept. The tool for that,
`tools/zenodo.py`, is the one py-abbr uses, copied as it is, with its 20
tests: it gathers the source of the tag and the files of the release,
signs what is new and checks every signature with only the published key,
and then uploads the deposit with `.zenodo.json` as its metadata and the
README as its description. `tools/release.py` runs it last, after GitHub,
and checks before building that there is a token, so that a release
doesn't stop halfway. Version 0.1.0 was deposited by hand from the files
already on GitHub; its DOI is 10.5281/zenodo.24837270, and
10.5281/zenodo.24837269 leads always to the newest version.

12. Three mailboxes
-------------------

Spam does not come only to the university address. I wanted the same
rules on my Gmail and Fastmail mailboxes too, and the IMAP class was
already there; what was missing was more than one account at a time.
`config.toml` keeps its top-level keys for the main account, and each
other one goes in an `[accounts.NAME]` table with the same keys, an
`imap` table in it being enough to make it IMAP. The commands that read
the mailboxes go through all of them, each under a line with its name,
and `-a NAME` picks one; the summary adds them up, so the Monday notice
is still one. An account that fails is reported and the others go on,
which matters for the timer: a refused password in one mailbox must not
leave the others unswept. The rules are shared, since the same senders
write everywhere, but each account keeps its own history, because an
IMAP message's id means nothing on another server.

The passwords stay out of the file. Each IMAP account names a command
that prints its password (`secret-tool`, from the desktop's keyring),
and with that the Microsoft token looked out of place in a file of its
own: `token_store = "keyring"` puts it in the keyring too, under another
service name, so that the search for a password never finds a token. The
old `token.json` moves there by itself the first time, with no need to
sign in again.

Trying it on the real mailboxes taught the rest. Gmail and Fastmail
refuse the account's own password over IMAP and want an app password,
and a pasted password can arrive cut; the README now says what an app
password looks like. Gmail gives its folders in the account's language,
which the special-use roles take care of. Microsoft 365 cannot be read
this way at all: it has turned off password sign-in for IMAP, so that
account stays on Graph. The timer reads the keyring from its systemd
service as well, which I checked by running `status` the same way.

13. At the first login
----------------------

The daily run at 8:00 was right only on the days I was at the computer
by then. My user manager starts at boot (lingering is on), so on a day I
logged in at ten the timer fired at eight, at the login screen, with the
keyring still locked: the sign-in failed, and the day's run was lost.
What I wanted was a run at the first login of each day. systemd gives
it with two settings together. The timers now belong to the desktop
session (`PartOf=` and `WantedBy=graphical-session.target`): they exist
only between login and logout. And the daily one is due at midnight and
kept (`Persistent=true`): the midnight that went by while I was logged
out is made up as soon as the timer starts, that is, at login. If the
session stays open overnight, it simply runs at midnight. Each run waits
a minute first, for the network and the keyring. `timer install`
disables the timers before enabling them again, so that the old links
to `timers.target` go away.

14. No secrets out
------------------

Then I went through the program looking for every way a secret could
get out, and found some. The worst was in urllib itself: when a request
is redirected, it copies every header to the new address, the
`Authorization` header too, whatever the site and even over plain
`http://`. Graph never redirects these calls, but the program would have
followed, and it also sent the token to any `https://` address that came
as the link of the next page. Now every request that carries a token
goes through `antispam/net.py`, which never follows a redirect, and
Graph refuses a link outside `graph.microsoft.com`; `tools/zenodo.py`
does the same with Zenodo's server. A test shows the old leak with two
small local servers, and that it no longer happens.

The second was the one variable for the IMAP password: with several
accounts, one without `password_command` would have sent another's
password to its server. Each account has its own variable now. The
history (who writes, and about what) was left with the umask's
permissions, readable by any user of the computer; `antispam/private.py`
makes folders 0700 and files 0600, and closes the old ones. A password
written in a `config.toml` that others can read is refused.

Last, the repository itself: `.gitignore` keeps local data out, and
`tests/test_secrets.py` fails if a real address, a home path, a written
password, or anything shaped like a token or a private key gets into a
tracked file. The addresses go by a white list (the project's own, the
example domains, and placeholders such as `me@` at the real providers),
so the test never has to name a real address to catch it.

15. An account switched off
---------------------------

With three mailboxes in the timer, I soon wanted to leave two of them
aside for a while without losing them. Commenting out their tables in
`config.toml` worked, but it was clumsy, and `status` said nothing of
them. So an account now takes `enabled = false`: the commands that go
through every account skip it, the timer and the weekly summary with
them, and `status` names it at the end. `-a NAME` still reaches it, to
try it by hand before switching it on again. The key must be a real
`true` or `false`: a quoted `"no"` would be true in Python, and is
refused.

Then I wanted to do it from the command line: `antispam disable gmail`
and `antispam enable gmail`. Python reads TOML but has no way to write
it, and rewriting the whole file would have lost my comments, so the
commands edit the text: they find the account's table (or the lines
before the first table, for the main account), change the `enabled` line
or add one under the header, and add a table at the end when the account
has only subtables. The result is written to a temporary file and read
back with the program's own loader; only if every account is still there,
with the state asked for, does it replace `config.toml`.

16. A file left out of the source RPM
-------------------------------------

In 0.2.4 the source RPM got back a file it had always missed. The build
listed the files with `git ls-files`, which writes the names that are not
ASCII between quotes and with escapes; the build took
`docs/DESCRIPCIÓN_es.md` for a file that did not exist and left it out.
The ZIP and the `.tar.gz` of each release, made by `git archive`, always
had it. The list is now read with `-z`, which gives the names as they
are, and a test checks that the source has that file. With this version
the signing key also shows nivaca@fastmail.com as its first address, and
the tags carry it as the tagger's.

Testing
-------

There are 191 tests in thirteen files, run in parallel by `tools/test.py`,
each file in a process of its own. They check the reading of the rules,
their actions, the `&` and every kind of condition, and what each rule
decides; a pass against a fake mailbox (what is trashed, rescued or left
alone, the read mark, the history, the dry run, the limit of age); undo
(by run, rule, sender or everything, by id or by Message-ID, the spared
messages); the counts of senders, the statistics and the summary; the
conversion of the old log; the Graph client with a fake connection
(paging, headers, immutable ids, the search by Message-ID, the waits, the
renewal of the token, the error messages); the IMAP class with a fake
connection that answers as `imaplib` does (special-use and guessed
folders, the shape of the messages, MOVE and COPY, COPYUID, a renumbered
folder, a whole pass and its undo); the unsubscribe headers and the
one-click request; the two ways of signing in against a fake Entra (the
browser way with a real server on localhost); the desktop notices; the
command line and the timers; that versions, changelogs and the
package agree; the deposit for Zenodo, against a fake Zenodo; the
accounts of `config.toml`, which ones a command goes through, the headers,
an account that fails, the summary of all of them, an account switched
off and the commands that switch it; the token in a
fake keyring, its move from the old file, and that it is never taken for
an IMAP password; that no token follows a redirect or a foreign link,
that each IMAP account takes only its own password, and the permissions
of what is kept; and that nothing private is in the repository.

Besides the tests, every change that reads the mailbox was tried on my
own Microsoft 365 mailbox with `--dry-run` before it was allowed to move
anything. The IMAP class was then tried on a Gmail and a Fastmail
mailbox: signing in, the folders found, `status`, `senders` and a dry run
of all three accounts, also from a systemd service. The program has 36
files of Python and about 7,000 lines, tests and tools included.
