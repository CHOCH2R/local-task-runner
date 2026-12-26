"""Exercise the real installer with an isolated HKCU key and a private skill directory."""
import json
import os
from pathlib import Path
import tempfile
import unittest
import uuid
import winreg

import install


class Installer(unittest.TestCase):
    def setUp(self):
        space = tempfile.TemporaryDirectory(dir=install.SOURCE)
        self.addCleanup(space.cleanup)
        self.root = Path(space.name) / "程序 files"
        self.addCleanup(setattr, install, "SKILL", install.SKILL)
        install.SKILL = Path(space.name) / "skills/local-task-runner"
        self.addCleanup(os.environ.__setitem__, "PATH", os.environ["PATH"])
        os.environ["PATH"] = str(install.SYSTEM)
        key = "Software\\ltr-test-" + uuid.uuid4().hex
        self.key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, key)
        self.addCleanup(winreg.DeleteKey, winreg.HKEY_CURRENT_USER, key)
        self.addCleanup(self.key.Close)
        self.initial = r"%SystemRoot%\system32;D:\Other Tools"
        winreg.SetValueEx(self.key, "Path", 0, winreg.REG_EXPAND_SZ, self.initial)

    def test_upgrade_and_uninstall(self):
        install.run("install", self.root, self.key)
        marker = self.root / install.MARKER
        original = marker.read_bytes()
        incomplete = json.loads(original)
        del incomplete["files"]["bin/ltr.cmd"]
        marker.write_text(json.dumps(incomplete), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "manifest"):
            install.run("check", self.root, self.key)
        # Upgrade each previous manifest, from newest to oldest.
        for layout in (install.METER_FILES, install.V13_FILES, install.V12_FILES, install.V1_FILES):
            info = json.loads(original)
            for name in install.CURRENT_FILES - layout:
                del info["files"][name]
                (self.root / name).unlink()
            marker.write_text(json.dumps(info), encoding="utf8")
            install.run("install", self.root, self.key)
            self.assertTrue((self.root / "app/history.py").is_file())
            self.assertTrue((self.root / "app/token_meter.py").is_file())
        install.run("check", self.root, self.key)
        self.assertEqual((self.root / "app/example.json").read_bytes(),
                         (install.SOURCE / "example.json").read_bytes())
        self.assertNotIn(b"chcp", (self.root / "bin/ltr.cmd").read_bytes())
        self.assertEqual(install.read_path(self.key)[0].split(";").count(str(self.root / "bin")), 1)
        install.run("uninstall", self.root.with_name(self.root.name.upper()), self.key)
        self.assertEqual(install.read_path(self.key), (self.initial, winreg.REG_EXPAND_SZ))
        self.assertFalse(os.path.lexists(install.SKILL))

    def test_failed_registration_rolls_back(self):
        with winreg.OpenKey(self.key, "", 0, winreg.KEY_READ) as readonly:
            with self.assertRaises(PermissionError):
                install.run("install", self.root, readonly)
        self.assertFalse(self.root.exists())
        self.assertFalse(os.path.lexists(install.SKILL))
        self.assertEqual(install.read_path(self.key)[0], self.initial)


if __name__ == "__main__":
    unittest.main()
