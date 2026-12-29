"""Exercise the real installer with an isolated HKCU key and a private skill directory."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid
import winreg

import install


class Installer(unittest.TestCase):
    def setUp(self):
        space = tempfile.TemporaryDirectory()
        self.addCleanup(space.cleanup)
        # Windows TEMP can use an 8.3 alias. Pass the real directory to the installer.
        private = Path(space.name).resolve(strict=True)
        self.root = private / "程序 files"
        self.addCleanup(setattr, install, "SKILL", install.SKILL)
        install.SKILL = private / "skills/local-task-runner"
        self.home = private / "codex"
        self.enterContext(patch.dict(os.environ, CODEX_HOME=str(self.home), LTR_SKILLS_HOME="", PATH=str(install.SYSTEM)))
        key = "Software\\ltr-test-" + uuid.uuid4().hex
        self.key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, key)
        self.addCleanup(winreg.DeleteKey, winreg.HKEY_CURRENT_USER, key)
        self.addCleanup(self.key.Close)
        self.initial = r"%SystemRoot%\system32;D:\Other Tools"
        winreg.SetValueEx(self.key, "Path", 0, winreg.REG_EXPAND_SZ, self.initial)

    def test_upgrade_and_uninstall(self):
        self.home.mkdir()
        prompt = self.home / "AGENTS.md"
        custom = b"\xef\xbb\xbf# User\r\n<!-- CODEGRAPH_START -->\r\n<!-- CODEGRAPH_END -->"
        prompt.write_bytes(custom)
        install.run("install", self.root, self.key)
        marker = self.root / install.MARKER
        original = marker.read_bytes()
        incomplete = json.loads(original)
        del incomplete["files"]["bin/ltr.cmd"]
        marker.write_text(json.dumps(incomplete), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "manifest"):
            install.run("check", self.root, self.key)
        # Upgrade each previous manifest, from newest to oldest.
        for layout in (install.DISPLAY_FILES, install.R2_FILES, install.V130_FILES, install.METER_FILES,
                       install.V13_FILES, install.V12_FILES, install.V1_FILES):
            info = json.loads(original)
            for name in install.CURRENT_FILES - layout:
                del info["files"][name]
                (self.root / name).unlink()
            marker.write_text(json.dumps(info), encoding="utf8")
            install.run("install", self.root, self.key)
            self.assertTrue((self.root / "app/history.py").is_file())
            self.assertTrue((self.root / "app/token_meter.py").is_file())
        install.run("check", self.root, self.key)
        self.assertEqual(prompt.read_bytes().count(b"<!-- LTR_START -->"), 1)
        self.assertEqual((self.root / "app/example.json").read_bytes(),
                         (install.SOURCE / "example.json").read_bytes())
        self.assertNotIn(b"chcp", (self.root / "bin/ltr.cmd").read_bytes())
        self.assertEqual(install.read_path(self.key)[0].split(";").count(str(self.root / "bin")), 1)
        install.run("uninstall", self.root.with_name(self.root.name.upper()), self.key)
        self.assertEqual(prompt.read_bytes(), custom)
        self.assertEqual(install.read_path(self.key), (self.initial, winreg.REG_EXPAND_SZ))
        self.assertFalse(os.path.lexists(install.SKILL))
        # Empty PATH entries must not match an ltr.cmd in cwd, and non-dict markers fail cleanly.
        (self.home / "ltr.cmd").write_text("@echo fake", encoding="ascii")
        old_cwd = os.getcwd()
        try:
            os.chdir(self.home)
            with patch.dict(os.environ, PATH=";" + str(install.SYSTEM)):
                install.run("install", self.root, self.key)
        finally:
            os.chdir(old_cwd)
        reinstalled = marker.read_bytes()
        marker.write_text("[]", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "manifest"):
            install.run("check", self.root, self.key)
        marker.write_bytes(reinstalled)
        install.run("uninstall", self.root, self.key)

    def test_host_selection(self):
        gemini, claude = self.home.parent / "gemini", self.home.parent / "claude"
        self.enterContext(patch.dict(os.environ, LTR_GEMINI_HOME=str(gemini), CLAUDE_CONFIG_DIR=str(claude)))
        gemini.mkdir()
        prompt = gemini / "GEMINI.md"
        raw = b"---\r\ntitle: custom\r\n---\r\nrules"
        prompt.write_bytes(b"<!-- LTR_START -->\nlegacy\n<!-- LTR_END -->\n" + raw)
        self.home.mkdir()
        custom = self.home / "AGENTS.md"
        custom.write_bytes(b"<!-- LTR_START -->\nlegacy\n<!-- LTR_END -->\nUse ltr run selectively")
        install.run("install", self.root, self.key, "all")
        self.assertEqual(custom.read_bytes(), b"Use ltr run selectively")
        install.run("check", self.root, self.key)
        self.assertTrue(prompt.read_bytes().startswith(raw))
        self.assertIn("native background", prompt.read_text())
        self.assertIn("native shell", (claude / "CLAUDE.md").read_text())
        install.run("install", self.root, self.key, "cli")
        self.assertEqual(prompt.read_bytes(), raw)
        self.assertFalse(os.path.lexists(install.SKILL))
        install.run("uninstall", self.root, self.key)

    def test_failed_registration_rolls_back(self):
        with winreg.OpenKey(self.key, "", 0, winreg.KEY_READ) as readonly:
            with self.assertRaises(PermissionError):
                install.run("install", self.root, readonly)
        self.assertFalse(self.root.exists())
        self.assertFalse(self.home.exists())
        self.assertFalse(os.path.lexists(install.SKILL))
        self.assertEqual(install.read_path(self.key)[0], self.initial)


if __name__ == "__main__":
    unittest.main()
