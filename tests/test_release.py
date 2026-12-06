# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Pruebas de lo que la versión necesita: números iguales en todas
partes, notas en el registro de cambios y los archivos del paquete."""

import importlib.util
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path

import antispam

ROOT = Path(__file__).resolve().parent.parent


def load_tool(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReleaseTest(unittest.TestCase):
    def test_versions_agree(self):
        with open(ROOT / "pyproject.toml", "rb") as f:
            self.assertEqual(tomllib.load(f)["project"]["version"], antispam.__version__)
        page = (ROOT / "docs" / "antispam.1").read_text()
        self.assertIn(f'"py-antispam {antispam.__version__}"', page)

    def test_changelogs_have_the_version(self):
        release = load_tool("release")
        self.assertTrue(release.changelog_notes(antispam.__version__))
        es = (ROOT / "CHANGELOG_es.md").read_text()
        self.assertIn(f"\n{antispam.__version__} ", es)

    def test_changelog_notes(self):
        release = load_tool("release")
        text = "Changes\n=======\n\n0.2.0 (x)\n---------\n\n- two\n\n0.1.0 (y)\n---------\n\n- one\n"
        self.assertEqual(release.changelog_notes("0.2.0", text), "- two")
        self.assertEqual(release.changelog_notes("0.1.0", text), "- one")
        self.assertEqual(release.changelog_notes("0.3.0", text), "")

    def test_spec_installs_what_exists(self):
        spec = (ROOT / "packaging" / "py-antispam.spec.in").read_text()
        for path in ("packaging/antispam", "docs/antispam.1", "README_es.md",
                     "CHANGELOG_es.md", "LICENSE"):
            self.assertIn(path.split("/")[-1], spec)
            self.assertTrue((ROOT / path).exists(), path)
        self.assertTrue((ROOT / "packaging" / "RPM-GPG-KEY-py-antispam").exists())


    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_source_files_keep_names_that_are_not_ascii(self):
        """docs/DESCRIPCIÓN_es.md goes into the packages too (git quotes such
        names unless asked for -z)."""
        build_rpm = load_tool("build_rpm")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            (root / "docs").mkdir()
            for name in ("docs/DESCRIPCIÓN_es.md", "docs/DESCRIPTION.md", "README.md"):
                (root / name).write_text("x")
            # Lo compilado no entra
            (root / "build").mkdir()
            (root / "build" / "out.txt").write_text("x")
            self.assertEqual(build_rpm.source_files(root),
                             ["README.md", "docs/DESCRIPCIÓN_es.md", "docs/DESCRIPTION.md"])


if __name__ == "__main__":
    unittest.main()
