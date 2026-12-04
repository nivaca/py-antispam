# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""El error común de los buzones (Graph e IMAP)."""


class MailboxError(Exception):
    """The mailbox refused a request."""
