"""Per-user Windows installation. Run with python -I -S -B install.py."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from contextlib import ExitStack

if sys.platform != "win32" or sys.version_info < (3, 11) or sys.maxsize <= 2**32:
    sys.exit("Use 64-bit Python 3.11+ on Windows 10/11.")

import winreg

SOURCE = Path(__file__).resolve().parent
SKILL = Path.home() / ".agents" / "skills" / "local-task-runner"
SYSTEM = Path(os.environ["SystemRoot"]) / "System32"
DEFAULT = Path(os.environ["LOCALAPPDATA"]) / "local-task-runner"
MARKER = ".local-task-runner.json"


def require(ok, error):
    if not ok:
        raise ValueError(error)


def remove_empty(path):
    try:
        path.rmdir()
    except OSError as exc:
        if exc.winerror != 145:  # Rollback must leave unexpected files alone.
            raise


def private_directory(path, rollback):
    path.mkdir(parents=True)
    rollback.callback(remove_empty, path)
    # Apply only to the empty directory we just created. Never change parent ACLs.
    account = subprocess.check_output([SYSTEM / "whoami.exe", "/user", "/fo", "csv", "/nh"])
    sid = re.search(rb"S-1-[0-9-]+", account)[0].decode("ascii")
    grants = [f"*{s}:(OI)(CI)F" for s in (sid, "S-1-5-18", "S-1-5-32-544")]
    subprocess.run([SYSTEM / "icacls.exe", path, "/inheritance:r", "/grant:r", *grants],
                   check=True, stdout=subprocess.DEVNULL)


def files(root):
    interpreter = sys._base_executable
    require(Path(interpreter).is_file(), "base CPython executable is missing")
    launcher = ('@setlocal DisableDelayedExpansion\r\n'
                f'@"{interpreter.replace("%", "%%")}" -X utf8 -I -S -B "%~dp0..\\app" %*\r\n')
    if not launcher.isascii():
        launcher = ('@setlocal DisableDelayedExpansion\r\n'
                    '@for /f "tokens=2 delims=:" %%c in (\'chcp\') do @set "_ltr_cp=%%c"\r\n'
                    '@chcp 65001 >nul\r\n' + launcher +
                    '@set "_ltr_code=%errorlevel%"\r\n@chcp %_ltr_cp% >nul\r\n'
                    '@exit /b %_ltr_code%\r\n')
    skill = (SOURCE / ".agents/skills/local-task-runner/SKILL.md").read_text(encoding="utf-8")

    def quote(value):
        return "'" + str(value).replace("'", "''") + "'"

    entry = f"& {quote(interpreter)} -X utf8 -I -S -B {quote(root / 'app')}"
    start = skill.index("Use `ltr` in the commands")
    end = skill.index("## Execution", start)
    skill = (skill[:start] + f"Replace `ltr` with this installed PowerShell command, including "
             f"when PATH is stale.\n\n```powershell\n{entry}\n```\n\n"
             f"Use the same state directory across calls. See `{root / 'app/README.md'}` for limits.\n\n"
             + skill[end:])
    skill = skill.replace('"ltr submit BATCH FILE --wait"', json.dumps(entry + " submit BATCH FILE --wait"))
    return {
        "app/__main__.py": (SOURCE / "runner.py").read_bytes(),
        "app/winjob.py": (SOURCE / "winjob.py").read_bytes(),
        "app/README.md": (SOURCE / "README.md").read_bytes(),
        "app/LICENSE": (SOURCE / "LICENSE").read_bytes(),
        "bin/ltr.cmd": launcher.encode("utf-8"),
        "skill/SKILL.md": skill.encode("utf-8"),
    }


def replace(path, content):
    if content is None:
        path.unlink(missing_ok=True)
        return
    stream = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            stream.write(content)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def link(target):
    SKILL.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(r'cmd.exe /d /v:off /c mklink /J "%LTR_LINK%" "%LTR_SKILL%"',
                   executable=SYSTEM / "cmd.exe",
                   env=dict(os.environ, LTR_LINK=str(SKILL), LTR_SKILL=str(target)),
                   check=True, stdout=subprocess.DEVNULL)


def check_link(target):
    if not os.path.lexists(SKILL):
        return False
    require(SKILL.lstat().st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT
            and SKILL.resolve() == target, f"refusing to change another skill at {SKILL}")
    return True


def unlink(target):
    if check_link(target):
        SKILL.rmdir()  # Remove just this junction, never traverse its contents.


def read_path(key):
    try:
        value, kind = winreg.QueryValueEx(key, "Path")
    except FileNotFoundError:
        return "", winreg.REG_EXPAND_SZ
    require(kind in (winreg.REG_SZ, winreg.REG_EXPAND_SZ), "unsupported user PATH type")
    return value, kind


def notify():
    send = ctypes.WinDLL("user32").SendMessageTimeoutW
    send(0xffff, 0x001a, 0, ctypes.c_wchar_p("Environment"), 2, 1000, None)


def run(action, root, key):
    target = root / "skill"
    marker = root / MARKER
    content = files(root)
    current = read_path(key)
    path, kind = current
    bin_dir = str(root / "bin")
    parts = path.split(";") if path else []
    matches = [i for i, p in enumerate(parts)
               if os.path.normcase(os.path.expandvars(p.strip('"')).rstrip("\\/"))
               == os.path.normcase(bin_dir)]
    linked = check_link(target)
    exists = os.path.lexists(root)
    require(root.is_absolute() and root == root.resolve() and not any(c in str(root) for c in ";%"),
            "use a dedicated absolute directory without links, ';' or '%'")
    for item in [marker, target, root / "app", root / "bin", *(root / f for f in content)]:
        if os.path.lexists(item):
            require(not item.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                    f"refusing linked install file: {item}")
    old = marker.read_bytes() if marker.is_file() else None
    if exists:
        require(old, f"unmanaged directory: {root}. Choose a new --root.")
    metadata = json.loads(old) if old else {"files": {}, "path_added": False}
    require(set(metadata["files"]) in (set(), set(content)), "unexpected install manifest")
    previous = {}
    for name in content:
        file = root / name
        data = file.read_bytes() if file.is_file() else None
        actual = hashlib.sha256(data).hexdigest() if data is not None else None
        require(actual == metadata["files"].get(name), f"missing or modified: {file}")
        previous[name] = data

    if action == "check":
        require(linked and matches and metadata["files"], "missing installation, skill or user PATH")
        subprocess.run([root / "bin/ltr.cmd", "--version"], check=True, cwd=root)
        print(f"Verified user PATH, app files and skill: {SKILL} -> {target}")
        return
    removing = action == "uninstall"
    if removing and not metadata["files"]:
        print("Already uninstalled.")
        return
    if not removing:
        for directory in os.get_exec_path():
            if Path(directory.strip('"')) != root / "bin" and any(
                    (Path(directory.strip('"')) / ("ltr" + ext)).is_file()
                    for ext in (".exe", ".com", ".cmd", ".bat", ".ps1")):
                raise ValueError(f"another ltr command exists in {directory}")
    added = metadata["path_added"]
    if removing and added and matches:
        require(len(matches) == 1 and parts[matches[0]] == bin_dir,
                "user PATH entry was changed or duplicated; restore the original entry first")
        del parts[matches[0]]
    if not removing and not matches:
        parts.append(bin_dir)
        added = True
    updated = ";".join(parts)
    require(len(updated) < 32767, "user PATH is too long")
    hashes = {} if removing else {k: hashlib.sha256(v).hexdigest() for k, v in content.items()}
    new = json.dumps({"files": hashes, "path_added": added and not removing}).encode()
    with ExitStack() as rollback:
        if not exists:
            require(not linked and not matches, "install path already referenced")
            private_directory(root, rollback)
        if not removing:
            for directory in (root / "app", root / "bin", target):
                if not directory.exists():
                    directory.mkdir()
                    rollback.callback(remove_empty, directory)
        if removing and linked:
            unlink(target)
            rollback.callback(link, target)
        for name, data in content.items():
            desired = None if removing else data
            if previous[name] != desired:
                replace(root / name, desired)
                rollback.callback(replace, root / name, previous[name])
        if not removing:
            subprocess.run([root / "bin/ltr.cmd", "--version"], check=True, cwd=root)
            if not linked:
                link(target)
                rollback.callback(unlink, target)
                require(check_link(target), "skill registration failed")
        replace(marker, new)
        rollback.callback(replace, marker, old)
        if updated != path:
            require(current == read_path(key), "user PATH changed during installation")
            winreg.SetValueEx(key, "Path", 0, kind, updated)
        rollback.pop_all()
    if updated != path:
        notify()
    print("Uninstalled. Retained state and install marker." if removing else
          f"Installed {root / 'bin/ltr.cmd'} and {SKILL}. Restart terminals and Codex.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "check", "uninstall"], nargs="?", default="install")
    parser.add_argument("--root", type=Path, default=DEFAULT)
    args = parser.parse_args()
    try:
        rights = winreg.KEY_READ | (winreg.KEY_SET_VALUE if args.action != "check" else 0)
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, rights) as registry:
            run(args.action, args.root, registry)
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as exc:
        sys.exit(f"ltr setup: {exc}")
