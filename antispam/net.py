# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Peticiones HTTP que llevan un token: nunca siguen una redirección.

urllib copia todas las cabeceras de una petición a la dirección a la que
se la redirige, sea cual sea el sitio, y aun con http:// sin cifrar; la
de Authorization también. Por eso las peticiones con token se hacen con
open() de este módulo: una respuesta 3xx queda como error, y el token no
sale del servidor al que iba."""

import urllib.error
import urllib.parse
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect is not followed: urllib then raises HTTPError (3xx)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


# Un opener propio: el de urllib, sin redirecciones
_OPENER = urllib.request.build_opener(NoRedirect())


def open(req, timeout: float = 60):
    """urlopen, but a redirect is an error instead of a new request."""
    return _OPENER.open(req, timeout=timeout)


def same_origin(url: str, base: str) -> bool:
    """Whether URL has the scheme, host and port of BASE."""
    a, b = urllib.parse.urlsplit(url), urllib.parse.urlsplit(base)
    try:
        ports = (a.port, b.port)
    except ValueError:
        # Un puerto mal escrito no es el mismo sitio
        return False
    return (a.scheme.lower(), (a.hostname or "").lower(), ports[0]) == \
        (b.scheme.lower(), (b.hostname or "").lower(), ports[1])
