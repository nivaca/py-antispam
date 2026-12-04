# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Nicolas Vaughan
"""Pruebas de lo que la versión necesita: números iguales en todas
partes, notas en el registro de cambios y los archivos del paquete."""

import importlib.util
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


if __name__ == "__main__":
    unittest.main()
