#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Hace una versión de py-antispam, firmada, y si se pide la publica.

    python3 tools/release.py [--publish] [--working-tree] [--no-tests]
                             [--notes-file ARCHIVO] [--no-zenodo]
                             [--zenodo-draft]

Sin --publish solo construye y firma, en este orden:

1. comprueba que estén git, gpg, gh, rpmbuild y la clave de firma
   (SIGNING_KEY), que la versión de pyproject.toml sea la de
   antispam/__init__.py y tenga su sección en CHANGELOG.md y, salvo con
   --working-tree, que el repositorio esté en main y sin nada por
   confirmar;
2. corre las pruebas, cada archivo en un proceso propio, a la vez
   (tools/test.py); salvo con --no-tests;
3. hace el RPM (tools/build_rpm.py: binario y de código, firmados y
   comprobados con solo la clave pública; su %check corre las pruebas
   otra vez, también en paralelo);
4. hace el ZIP y el .tar.gz (git archive de HEAD, o del árbol de trabajo
   con --working-tree) en build/release/, con la clave pública;
5. firma cada archivo que se publica (tools/sign_release.py: ARCHIVO.asc,
   SHA256SUMS y SHA256SUMS.asc) y comprueba cada firma solo con la clave
   pública que se publica;
6. deja en dist/ el RPM binario, el ZIP y el .tar.gz, en lugar de los
   anteriores.

Con --publish, después (nunca con --working-tree):

7. manda a Copr (COPR) el RPM de código y espera
   el resultado: si falla, no se publica nada más;
8. pone en HEAD la etiqueta vVERSIÓN firmada y la comprueba (git tag
   --verify); si la etiqueta ya está en otro commit, se detiene;
9. sube main y la etiqueta a origin (GitHub, la única forja);
10. hace la versión en GitHub, o reemplaza sus archivos si ya existe; las
    notas son la sección de la versión en CHANGELOG.md, o --notes-file;
11. reúne el depósito para Zenodo en build/zenodo/ (tools/zenodo.py
    collect --packages: el código de la etiqueta y los archivos
    publicados, firmados y comprobados) y lo sube con un DOI nuevo; con
    --zenodo-draft queda como borrador, y con --no-zenodo no se sube;
12. borra build/release/ y build/zenodo/: GitHub y Zenodo ya tienen esos
    archivos.

Siempre en este orden: Copr, GitHub, Zenodo. El token de Zenodo (de
$ZENODO_TOKEN o del llavero) se revisa al empezar, antes de construir.
"""

import argparse
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

if sys.version_info < (3, 14):
    sys.exit("py-antispam needs Python 3.14 or later.")

NAME = "py-antispam"
ROOT = Path(__file__).resolve().parent.parent
RELEASE = ROOT / "build" / "release"
RPMS = ROOT / "build" / "rpm"
DIST = ROOT / "dist"
# the project's signing key, and the public key published with each release
SIGNING_KEY = "81870643CA221AF90C30554EBE6832CD35994948"
PUBLIC_KEY = ROOT / "packaging" / "RPM-GPG-KEY-py-antispam"
REPO = "nivaca/py-antispam"
# Proyecto de Copr: va primero, y si falla no se publica nada más
COPR = "nivaca/py-antispam"


#  Quien firma la etiqueta lleva el correo de la clave, para que
#  GitHub la muestre como verificada (no cambia el de los commits)
TAGGER = ("-c", "user.email=nicolasvaughan@proton.me")


class Failed(Exception):
    """A step that did not work: the release stops there."""


def sh(*cmd: str, check: bool = True, capture: bool = False,
       cwd: Path = ROOT) -> subprocess.CompletedProcess:
    """CMD run in the repository; a failure stops the release."""
    done = subprocess.run(cmd, cwd=cwd, text=True, capture_output=capture)
    if check and done.returncode:
        out = (done.stderr or done.stdout or "").strip() if capture else ""
        raise Failed(f"{' '.join(cmd)} failed (status {done.returncode})"
                     + (f":\n{out}" if out else ""))
    return done


def read(*cmd: str) -> str:
    return sh(*cmd, capture=True).stdout.strip()


def version() -> str:
    """The version in pyproject.toml (a test checks it is __version__'s)."""
    with open(ROOT / "pyproject.toml", "rb") as fh:
        return tomllib.load(fh)["project"]["version"]


def changelog_notes(ver: str, text: str | None = None) -> str:
    """The section of VER in CHANGELOG.md, without its heading (a setext
    heading: 'VER (date)' underlined with '-')."""
    if text is None:
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m = re.search(rf"^{re.escape(ver)}\b[^\n]*\n-+\n(.*?)(?=^\S[^\n]*\n-+\n|\Z)",
                  text, re.M | re.S)
    return m[1].strip() if m else ""


class Release:
    def __init__(self, args):
        self.args = args
        self.version = version()
        self.tag = f"v{self.version}"
        stem = f"{NAME}-{self.version}"
        self.zip = RELEASE / f"{stem}.zip"
        self.tar = RELEASE / f"{stem}.tar.gz"

    def step(self, what: str, action) -> None:
        # cada paso, en una línea, mientras ocurre
        print(f"==> {what}", flush=True)
        action()

    def check(self) -> None:
        for tool in ("git", "gpg", "gh", "rpmbuild", "rpmsign", "rpmkeys"):
            if shutil.which(tool) is None:
                raise Failed(f"{tool} is not installed")
        if COPR and self.args.publish and shutil.which("copr-cli") is None:
            raise Failed("copr-cli is not installed")
        # Sin token, Zenodo fallaría al final, con todo lo demás ya publicado
        if self.args.publish and not self.args.no_zenodo and sh(
                sys.executable, "tools/zenodo.py", "check-token",
                check=False, capture=True).returncode:
            raise Failed("Zenodo needs a token (see tools/zenodo.py check-token); "
                         "--no-zenodo leaves it out")
        if sh("gpg", "--batch", "--list-secret-keys", SIGNING_KEY,
              check=False, capture=True).returncode:
            raise Failed(f"the signing key {SIGNING_KEY} is not in the keyring")
        init = (ROOT / "antispam" / "__init__.py").read_text(encoding="utf-8")
        if f'__version__ = "{self.version}"' not in init:
            raise Failed(f"pyproject.toml says {self.version}, __init__.py does not")
        if not self.args.notes_file and not changelog_notes(self.version):
            raise Failed(f"CHANGELOG.md has no section for {self.version}")
        if not PUBLIC_KEY.is_file():
            raise Failed(f"{PUBLIC_KEY} is missing")
        if self.args.working_tree:
            return
        if read("git", "branch", "--show-current") != "main":
            raise Failed("not on main")
        if read("git", "status", "--porcelain"):
            raise Failed("there are changes not committed (or --working-tree)")
        print(f"    {NAME} {self.version}, at {read('git', 'rev-parse', '--short', 'HEAD')}")

    def tests(self) -> None:
        sh(sys.executable, "tools/test.py")

    def rpm(self) -> None:
        # Firma y comprueba los RPM, y deja el binario y el .tar.gz en dist/
        sh(sys.executable, "tools/build_rpm.py")
        for rpm in sorted(RPMS.glob("*.rpm")):
            print(f"    build/rpm/{rpm.name}")

    def build(self) -> None:
        if RELEASE.exists():
            shutil.rmtree(RELEASE)
        RELEASE.mkdir(parents=True)
        tree = "HEAD"
        if self.args.working_tree:
            # lo que está sin confirmar también (sin tocar el índice)
            tree = read("git", "stash", "create") or "HEAD"
        for fmt, out in (("zip", self.zip), ("tar.gz", self.tar)):
            sh("git", "archive", f"--format={fmt}", f"--prefix={NAME}-{self.version}/",
               f"--output={out}", tree)
            print(f"    {out.relative_to(ROOT)} ({out.stat().st_size // 1024} kB)")
        # El RPM binario se publica con los demás (se firma otra vez aparte)
        for rpm in self.binary_rpms():
            shutil.copy2(rpm, RELEASE)
        shutil.copy2(PUBLIC_KEY, RELEASE)

    def binary_rpms(self) -> list[Path]:
        return sorted(r for r in RPMS.glob("*.rpm") if not r.name.endswith(".src.rpm"))

    def signed_files(self) -> list[Path]:
        return [self.zip, self.tar] + [RELEASE / r.name for r in self.binary_rpms()]

    def sign(self) -> None:
        sh(sys.executable, str(ROOT / "tools" / "sign_release.py"), "--key", SIGNING_KEY,
           "--public", str(PUBLIC_KEY), "--sums", str(RELEASE / "SHA256SUMS"),
           *map(str, self.signed_files()))

    def keep(self) -> None:
        # en dist/, solo lo más nuevo de cada clase (build_rpm.py ya dejó el
        # RPM y el .tar.gz)
        DIST.mkdir(exist_ok=True)
        for made, pattern in ((self.zip, f"{NAME}-*.zip"), (self.tar, f"{NAME}-*.tar.gz")):
            for old in DIST.glob(pattern):
                if old.name != made.name:
                    old.unlink()
            shutil.copy2(made, DIST / made.name)
            print(f"    dist/{made.name}")

    def published(self) -> list[Path]:
        """Every file of the release: the packages, their signatures, the
        sums and their signature, and the public key."""
        files = []
        for f in self.signed_files():
            files += [f, Path(f"{f}.asc")]
        return files + [RELEASE / "SHA256SUMS", RELEASE / "SHA256SUMS.asc",
                        RELEASE / PUBLIC_KEY.name]

    def copr(self) -> None:
        srpm = next(RPMS.glob("*.src.rpm"), None)
        if srpm is None:
            raise Failed("no source RPM in build/rpm/")
        # copr-cli espera el resultado y falla si una compilación falla
        sh("copr-cli", "build", COPR, str(srpm))

    def make_tag(self) -> None:
        head = read("git", "rev-parse", "HEAD")
        there = sh("git", "rev-parse", "--verify", "--quiet", f"{self.tag}^{{commit}}",
                   check=False, capture=True).stdout.strip()
        if there and there != head:
            raise Failed(f"{self.tag} is already on another commit ({there[:7]})")
        if not there:
            sh("git", *TAGGER, "tag", "--sign", "--local-user", SIGNING_KEY,
               "--message", f"{NAME} {self.version}", self.tag)
        # comprobada antes de subirla
        sh("git", "tag", "--verify", self.tag, capture=True)
        print(f"    {self.tag} signed and verified, at {head[:7]}")

    def push(self) -> None:
        sh("git", "push", "origin", "main", self.tag)

    def github(self) -> None:
        files = [str(p) for p in self.published()]
        if sh("gh", "release", "view", self.tag, "--repo", REPO,
              check=False, capture=True).returncode == 0:
            sh("gh", "release", "upload", self.tag, *files, "--clobber", "--repo", REPO)
        else:
            notes = (["--notes-file", self.args.notes_file] if self.args.notes_file
                     else ["--notes", changelog_notes(self.version)])
            sh("gh", "release", "create", self.tag, *files, "--repo", REPO,
               "--title", f"{NAME} {self.version}", "--verify-tag", *notes)
        url = read("gh", "release", "view", self.tag, "--repo", REPO, "--json", "url",
                   "--jq", ".url")
        print(f"    {len(files)} files attached: {url}")

    def zenodo_collect(self) -> None:
        sh(sys.executable, "tools/zenodo.py", "collect", "--tag", self.tag, "--packages")

    def zenodo_upload(self) -> None:
        # Publicar no se deshace: el DOI queda; con --zenodo-draft, solo borrador
        sh(sys.executable, "tools/zenodo.py", "upload",
           *([] if self.args.zenodo_draft else ["--publish"]))

    def clean(self) -> None:
        shutil.rmtree(RELEASE, ignore_errors=True)
        shutil.rmtree(ROOT / "build" / "zenodo", ignore_errors=True)

    def run(self) -> int:
        try:
            self.step("Check the tools, the key and the repository", self.check)
            if not self.args.no_tests:
                self.step("Run the tests (in parallel)", self.tests)
            self.step("Make the RPM, signed and checked", self.rpm)
            self.step("Make the ZIP and the .tar.gz", self.build)
            self.step("Sign them, and check the signatures with only the public key",
                      self.sign)
            self.step("Keep the newest packages in dist/", self.keep)
            if not self.args.publish:
                print(f"Built and signed in {RELEASE.relative_to(ROOT)}; nothing published.")
                return 0
            if COPR:
                self.step(f"Build on Copr ({COPR}) and wait", self.copr)
            self.step(f"Sign the tag {self.tag}", self.make_tag)
            self.step("Push main and the tag to GitHub", self.push)
            self.step("Make the release on GitHub", self.github)
            if not self.args.no_zenodo:
                self.step("Zenodo: collect the deposit in build/zenodo/, signed and checked",
                          self.zenodo_collect)
                self.step("Zenodo: upload the deposit" + (" as a draft (not published)"
                                                           if self.args.zenodo_draft
                                                           else " and publish it"),
                          self.zenodo_upload)
            self.step("Remove build/release/ and build/zenodo/", self.clean)
        except Failed as err:
            print(f"release.py: {err}", file=sys.stderr)
            return 1
        print(f"{NAME} {self.version} released.")
        return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="tools/release.py",
        description="Build, sign and (with --publish) release py-antispam.")
    parser.add_argument("--publish", action="store_true",
                        help="Copr, then tag, push and make the release on GitHub, "
                             "then Zenodo")
    parser.add_argument("--working-tree", action="store_true",
                        help="build from the working tree, changes not committed included "
                             "(never with --publish)")
    parser.add_argument("--no-tests", action="store_true", help="do not run the tests")
    parser.add_argument("--notes-file", metavar="FILE",
                        help="the release notes (default: the version's section of CHANGELOG.md)")
    parser.add_argument("--no-zenodo", action="store_true",
                        help="with --publish: don't upload the deposit to Zenodo")
    parser.add_argument("--zenodo-draft", action="store_true",
                        help="with --publish: leave the Zenodo deposit as a draft, to "
                             "publish later with tools/zenodo.py publish")
    args = parser.parse_args(argv)
    if args.publish and args.working_tree:
        parser.error("--publish cannot go with --working-tree")
    return Release(args).run()


if __name__ == "__main__":
    sys.exit(main())
