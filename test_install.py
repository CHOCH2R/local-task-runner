"""Exercise the real installer with an isolated HKCU key and a private skill directory."""
import hashlib
import json
import subprocess
import sys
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
        self.root = private / "程序 files $TEMP"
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
        with self.assertRaisesRegex(ValueError, "state directory"):
            install.run("install", self.root, self.key, state_dir=prompt / "state")
        install.run("install", self.root, self.key)
        marker = self.root / install.MARKER
        original = marker.read_bytes()
        incomplete = json.loads(original)
        del incomplete["files"]["bin/ltr.exe"]
        marker.write_text(json.dumps(incomplete), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "manifest"):
            install.run("check", self.root, self.key)
        # Upgrade each previous manifest, from newest to oldest.
        modern = (install.V140_FILES, install.CMD_FILES, install.V132_FILES)
        # v1.3.1 and v1.3.2 shipped the same payload with different profile metadata.
        older = (install.V132_FILES, install.DISPLAY_FILES, install.R2_FILES, install.V130_FILES,
                 install.METER_FILES, install.V13_FILES, install.V12_FILES, install.V1_FILES)
        for index, layout in enumerate(modern + older):
            info = json.loads(original)
            if index >= len(modern):
                del info["hosts"], info["profiles"]
                info["codex_home"] = str(self.home)
            for name in install.CURRENT_FILES - layout:
                del info["files"][name]
                (self.root / name).unlink()
            legacy = self.root / "bin/ltr.cmd"
            if "bin/ltr.cmd" in layout:
                legacy.write_bytes(b"@exit /b 1")
                info["files"]["bin/ltr.cmd"] = hashlib.sha256(legacy.read_bytes()).hexdigest()
            marker.write_text(json.dumps(info), encoding="utf8")
            install.run("install", self.root, self.key)
            self.assertTrue((self.root / "app/history.py").is_file())
            self.assertTrue((self.root / "app/token_meter.py").is_file())
        install.run("check", self.root, self.key)
        self.assertEqual(prompt.read_bytes().count(b"<!-- LTR_START -->"), 1)
        self.assertEqual((self.root / "app/example.json").read_bytes(),
                         (install.SOURCE / "example.json").read_bytes())
        self.assertFalse(legacy.exists())
        args = ['a "quote" & | b', '^', '%TEMP%', '中文', '', 'trailing space ']
        env = dict(os.environ, LTR_HOME=str(self.home / "state"))
        code = "import json,sys;open('args','w').write(json.dumps(sys.argv[1:]))"
        subprocess.run([self.root / "bin/ltr.exe", "exec", "args", "--", sys.executable, "-S",
                        "-c", code, *args], cwd=self.home, env=env, check=True, capture_output=True)
        self.assertEqual(json.loads((self.home / "args").read_bytes()), args)
        lines = b'["summary","args","--brief"]\n["audit","args","--strict"]\n'
        out = subprocess.check_output([self.root / "bin/ltr.exe", "query"], cwd=self.home,
                                      env=env, input=lines, timeout=15)
        summary, audit = map(json.loads, out.splitlines())
        self.assertEqual(summary["succeeded"], 1)
        self.assertTrue(audit["batches"][0]["complete"])
        import ltr
        settings = dict(home=self.home / "sdk", cli=self.root / "bin/ltr.exe")
        command = [sys.executable, "-S", "-c", "pass"]
        job = ltr.submit("sdk", command, memory="1GiB", audit=True, **settings).wait()
        self.assertEqual(job.result["cli_exit_code"], 0)
        self.assertEqual(job.verify()["cli_exit_code"], 0)
        self.assertEqual(ltr.recover("sdk", **settings).wait().result["execution"], "replayed")
        self.assertEqual(ltr.run_many("checks", {"a": command, "b": command}, **settings)["succeeded"], 2)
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

    def test_stale_shell_path(self):
        state = self.root.with_name("state")
        install.run("install", self.root, self.key, "cli", state_dir=state)
        env = dict(os.environ)
        env.pop("LTR_HOME", None)
        home = subprocess.check_output([self.root / "bin/ltr.exe", "--home"], env=env)
        self.assertEqual(Path(home.decode("utf8").strip()), state)
        broken = self.root.parent / "missing-python.exe"
        broken.write_bytes(install.launcher(str(self.root / "missing.exe")))
        p = subprocess.run([broken, "--version"], capture_output=True, timeout=10)
        self.assertEqual((p.returncode, json.loads(p.stderr)["error"]), (1, "launcher_error"))
        other = self.root.with_name("other")
        with self.assertRaisesRegex(ValueError, "another ltr command"):
            install.run("install", other, self.key, "cli")
        self.assertFalse(other.exists())
        other.mkdir()
        (other / "ltr.exe").touch()
        with patch.dict(os.environ, OTHER_BIN=str(other)):
            path = "%OTHER_BIN%;" + install.read_path(self.key)[0]
            winreg.SetValueEx(self.key, "Path", 0, winreg.REG_EXPAND_SZ, path)
            with self.assertRaisesRegex(ValueError, "ltr.exe"):
                install.run("check", self.root, self.key)
            install.run("uninstall", self.root, self.key)

    def test_host_selection(self):
        self.assertTrue(install.guidance.MANUAL.search(b"Use LTR go demo -- python train.py"))
        gemini, claude = self.home.parent / "gemini", self.home.parent / "claude"
        self.enterContext(patch.dict(os.environ, LTR_GEMINI_HOME=str(gemini), CLAUDE_CONFIG_DIR=str(claude)))
        gemini.mkdir()
        prompt = gemini / "GEMINI.md"
        raw = b"---\r\ntitle: custom\r\n---\r\nrules"
        prompt.write_bytes(b"<!-- LTR_START -->\nlegacy\n<!-- LTR_END -->\n" + raw)
        self.home.mkdir()
        custom = self.home / "AGENTS.md"
        custom.write_bytes(b"<!-- LTR_START -->\nlegacy\n<!-- LTR_END -->\nUse ltr run selectively")
        hooks = gemini / "config/hooks.json"
        hooks.parent.mkdir()
        existing = b'{\r\n  "other": {"Stop": []}\r\n}\r\n'
        hooks.write_bytes(existing)
        install.run("install", self.root, self.key, "all", session_start=True)
        self.assertIn("--session-start", json.loads(hooks.read_bytes())["local-task-runner"]["SessionStart"][0]["command"])
        install.run("check", self.root.with_name(self.root.name.upper()), self.key)
        self.assertTrue(custom.read_bytes().endswith(b"Use ltr run selectively"))
        self.assertIn(install.guidance.RULES["codex"], custom.read_bytes())
        before = custom.read_bytes() + b"\n\n"
        custom.write_bytes(before)
        install.run("check", self.root, self.key)
        self.assertEqual(custom.read_bytes(), before)
        override = self.home / "AGENTS.override.md"
        override.write_text("personal")
        with self.assertRaisesRegex(ValueError, "shadowed"):
            install.run("check", self.root, self.key)
        override.unlink()
        install.run("check", self.root, self.key)
        self.assertTrue(prompt.read_bytes().startswith(raw))
        self.assertIn("native background", prompt.read_text())
        self.assertIn("native shell", (claude / "CLAUDE.md").read_text())
        for cmd in ("run", "wait_any", "cancel", "audit", "host", "recover"):
            rule = f"Use ltr {cmd} selectively\n\n".encode()
            custom.write_bytes(rule)
            self.assertEqual(install.guidance.init("install")["instructions"]["codex"], "manual")
            self.assertEqual(custom.read_bytes(), rule)
        self.assertFalse(install.guidance.init("check")["installed"])
        with self.assertRaisesRegex(ValueError, "manual"):
            install.run("check", self.root, self.key)
        custom.write_bytes(b"# Tools\n- E:\\Tools\\local-task-runner\n")
        self.assertTrue(install.guidance.init("install")["installed"])
        custom.write_text("Run LTR.EXE run nightly plan.json --brief")
        self.assertEqual(install.guidance.init("install")["instructions"]["codex"], "manual")
        custom.write_text("In LTR list views, align icons left.")
        self.assertTrue(install.guidance.init("install")["installed"])
        custom.write_bytes(before)
        created = claude / "CLAUDE.md"
        created.write_bytes(created.read_bytes().replace(b"\n", b"\r\n"))
        install.run("install", self.root, self.key, "cli")
        self.assertEqual(hooks.read_bytes(), existing)
        self.assertFalse((claude / "CLAUDE.md").exists())
        self.assertEqual(prompt.read_bytes(), raw)
        self.assertEqual(custom.read_bytes(), b"Use ltr run selectively\n\n")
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
