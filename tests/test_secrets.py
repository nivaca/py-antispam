# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Que nada privado llegue al repositorio: ni contraseñas ni tokens ni
claves privadas, ni direcciones de correo reales, ni rutas de una casa.

Las direcciones se aceptan por lista blanca: la del proyecto, y las de
dominios de ejemplo o, en los proveedores reales, con un nombre de
ejemplo (me@, yo@...). Cualquier otra hace fallar las pruebas, y con ellas
la versión, sin que la prueba tenga que nombrar la dirección real."""

import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# La dirección pública del proyecto, y la de los remotos de git
OWN = {"nicolasvaughan@proton.me", "nivaca@fastmail.com", "git@github.com"}
# Dominios inventados que usan los ejemplos y las pruebas
FAKE_DOMAINS = re.compile(
    r"(.+\.)?(example\.(org|com|net|edu|gov)|b\.com|c\.com|spam\.(net|com)"
    r"|(not)?casacultural\.(com|co|org)|mailer\.net|news\.org|jstor\.org)$")
# Proveedores reales: solo con un nombre de ejemplo delante
PROVIDERS = re.compile(r"(gmail|googlemail|fastmail|outlook|hotmail|proton|yahoo)\.\w+$")
PLACEHOLDERS = {"me", "yo", "someone", "test", "user", "name"}

ADDRESS = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# Formas de secretos conocidas
SECRETS = {
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY"),
    "JSON web token": re.compile(r"\beyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}"),
    "GitHub token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    "AWS key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "Google key": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    "Slack token": re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}"),
    "bearer token": re.compile(r"Bearer [A-Za-z0-9._~+/-]{30,}"),
    "token value": re.compile(r"\"(access|refresh|id)_token\"\s*:\s*\"[A-Za-z0-9._-]{20,}"),
    # A Google app password: four groups of four letters, in quotes
    "app password": re.compile(r"[\"'][a-z]{4} [a-z]{4} [a-z]{4} [a-z]{4}[\"']"),
}
# Una contraseña escrita en un ejemplo: solo valen las de mentira
PASSWORD_LINE = re.compile(r"\bpassword\s*=\s*[\"']([^\"']*)[\"']", re.IGNORECASE)
FAKE_PASSWORDS = {"", "...", "secret", "xxxx", "PASSWORD", "app-password"}
# Rutas de la casa de alguien (las de las pruebas usan ~ o temporales)
HOME = re.compile(r"/home/[a-z][\w-]*/|/Users/[A-Za-z][\w-]*/|/mydata/")


def tracked() -> list[Path]:
    """The files of the repository (or every file, outside git: a tarball)."""
    if shutil.which("git") and (ROOT / ".git").exists():
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True,
                             check=True).stdout
        return [ROOT / p for p in out.decode().split("\0") if p]
    skip = {".git", "build", "dist", "__pycache__"}
    return [p for p in ROOT.rglob("*")
            if p.is_file() and not skip & set(p.relative_to(ROOT).parts)]


def texts():
    """(relative path, text) of each text file."""
    for path in tracked():
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            # Binarios: no hay texto que revisar
            continue
        yield path.relative_to(ROOT).as_posix(), text


def allowed(address: str) -> bool:
    local, _, domain = address.lower().rpartition("@")
    if address.lower() in OWN or FAKE_DOMAINS.match(domain):
        return True
    return bool(PROVIDERS.match(domain)) and local in PLACEHOLDERS


class SecretsTest(unittest.TestCase):
    # Este archivo nombra las formas de los secretos: no se revisa a sí mismo
    SELF = "tests/test_secrets.py"

    def test_no_real_addresses(self):
        found = [f"{name}: {a}" for name, text in texts() if name != self.SELF
                 for a in ADDRESS.findall(text) if not allowed(a)]
        self.assertEqual(found, [], "real-looking addresses: use example.org, me@... "
                         "or add a fake domain to FAKE_DOMAINS")

    def test_no_secrets(self):
        found = [f"{name}: {kind}" for name, text in texts() if name != self.SELF
                 for kind, pattern in SECRETS.items() if pattern.search(text)]
        self.assertEqual(found, [])

    def test_no_written_passwords(self):
        found = [f"{name}: {m[0]}" for name, text in texts() if name != self.SELF
                 for m in PASSWORD_LINE.finditer(text) if m[1] not in FAKE_PASSWORDS]
        self.assertEqual(found, [])

    def test_no_home_paths(self):
        found = [f"{name}: {m[0]}" for name, text in texts() if name != self.SELF
                 for m in HOME.finditer(text)]
        self.assertEqual(found, [])

    def test_no_local_data_tracked(self):
        # Lo que el programa guarda en ~/.config y ~/.local/state
        local = re.compile(r"(^|/)(config\.toml|rules\.txt|token\.json|[^/]*\.jsonl|spared\.json"
                           r"|moved\.log[^/]*|[^/]*\.gpg|\.env[^/]*)$")
        found = [p.relative_to(ROOT).as_posix() for p in tracked()
                 if local.search(p.relative_to(ROOT).as_posix())]
        self.assertEqual(found, [])

    def test_public_key_has_only_the_own_addresses(self):
        if not shutil.which("gpg"):
            self.skipTest("gpg is not installed")
        key = ROOT / "packaging" / "RPM-GPG-KEY-py-antispam"
        out = subprocess.run(["gpg", "--batch", "--with-colons", "--show-keys", str(key)],
                             capture_output=True, text=True, check=True).stdout
        uids = [line.split(":")[9] for line in out.splitlines() if line.startswith("uid:")]
        # La principal, la de fastmail; la de proton puede seguir como segunda
        self.assertIn("<nivaca@fastmail.com>", uids[0])
        for uid in uids:
            self.assertTrue(any(f"<{a}>" in uid for a in ("nivaca@fastmail.com", "nicolasvaughan@proton.me")),
                            uid)

    def test_allowed(self):
        # La lista blanca misma
        for good in ("me@gmail.com", "yo@fastmail.com", "promo@casacultural.com",
                     "x@news.example.org", "nicolasvaughan@proton.me"):
            self.assertTrue(allowed(good), good)
        for bad in ("first.last@gmail.com", "someone@university.edu.co",
                    "me@company.com", "nicolas@proton.me"):
            self.assertFalse(allowed(bad), bad)


if __name__ == "__main__":
    unittest.main()
