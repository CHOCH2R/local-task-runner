"""Per-user Windows installation. Run with python -I -S -B install.py."""
import argparse
import ctypes
from functools import cache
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
# The documented -I invocation excludes the installer's own directory.
if sys.flags.isolated:
    sys.path.insert(0, str(SOURCE))
import guidance
from guidance import remove_empty, replace

SKILL = Path.home() / ".agents" / "skills" / "local-task-runner"
SYSTEM = Path(os.environ["SystemRoot"]) / "System32"
DEFAULT = Path(os.environ["LOCALAPPDATA"]) / "local-task-runner"
MARKER = ".local-task-runner.json"
# Only complete, published layouts are valid. A marker may never nominate
# arbitrary files to delete, or omit an executable that check will launch.
V1_FILES = {"app/__main__.py", "app/winjob.py", "app/README.md", "app/LICENSE",
            "bin/ltr.cmd", "skill/SKILL.md"}
V12_FILES = V1_FILES | {"app/example.json"}
V13_FILES = V12_FILES | {"app/history.py"}
METER_FILES = V13_FILES | {"app/token_meter.py"}
V130_FILES = METER_FILES | {"app/reporting.py", "app/coordination.py"}
R2_FILES = V130_FILES | {"app/guidance.py"}
DISPLAY_FILES = R2_FILES | {"app/display.py"}
V132_FILES = DISPLAY_FILES | {"app/evidence.py", "app/ltr.py"}
CMD_FILES = V132_FILES | {"app/plans.py"}
V140_FILES = (CMD_FILES - {"bin/ltr.cmd"}) | {"bin/ltr.exe"}
CURRENT_FILES = V140_FILES | {"app/experiments.py", "skill/workflows.md", "skill/recovery.md"}


def require(ok, error):
    if not ok:
        raise ValueError(error)


def say(message):
    try:
        print(message)
    except UnicodeEncodeError:
        print(message.encode("ascii", "backslashreplace").decode("ascii"))


def private_directory(path, rollback):
    guidance.mkdir(path, rollback)
    # Apply only to the empty directory we just created. Never change parent ACLs.
    account = subprocess.check_output([SYSTEM / "whoami.exe", "/user", "/fo", "csv", "/nh"])
    sid = re.search(rb"S-1-[0-9-]+", account)[0].decode("ascii")
    grants = [f"*{s}:(OI)(CI)F" for s in (sid, "S-1-5-18", "S-1-5-32-544")]
    subprocess.run([SYSTEM / "icacls.exe", path, "/inheritance:r", "/grant:r", *grants],
                   check=True, stdout=subprocess.DEVNULL)


def native_launcher(interpreter):
    """Prefer an existing x64 MSVC toolchain. Installation never downloads one."""
    programs = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
    locator = programs / "Microsoft Visual Studio/Installer/vswhere.exe"
    kits = programs / "Windows Kits/10"
    if not locator.is_file() or not kits.is_dir():
        return None
    compilers = subprocess.check_output([locator, "-latest", "-products", "*", "-utf8",
                                         "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-find",
                                         r"VC\Tools\MSVC\**\bin\Hostx64\x64\cl.exe"]).decode("utf-8-sig").splitlines()
    sdks = [p.name for p in (kits / "Include").glob("10.*") if re.fullmatch(r"10(?:\.\d+)+", p.name)
            and (p / "um/windows.h").is_file() and (p / "ucrt/stdio.h").is_file()
            and (kits / "Lib" / p.name / "um/x64/kernel32.lib").is_file()
            and (kits / "Lib" / p.name / "ucrt/x64/libucrt.lib").is_file()]
    if not compilers or not sdks:
        return None
    compiler = Path(sorted(compilers)[-1])
    msvc = compiler.parents[3]
    sdk = max(sdks, key=lambda s: tuple(map(int, s.split("."))))
    version, = re.findall(r'^VERSION = "([0-9.]+)"$', (SOURCE / "runner.py").read_text(encoding="utf8"), re.M)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        config = f'#define PYTHON L{json.dumps(interpreter, ensure_ascii=False)}\n#define VERSION "{version}"\n'
        (path / "config.h").write_text(config, encoding="utf8")
        include = [msvc / "include", *(kits / "Include" / sdk / k for k in ("um", "shared", "ucrt"))]
        libs = [msvc / "lib/x64", *(kits / "Lib" / sdk / k / "x64" for k in ("um", "ucrt"))]
        env = dict(os.environ, INCLUDE=os.pathsep.join(map(str, include)), LIB=os.pathsep.join(map(str, libs)),
                   PATH=os.pathsep.join((str(compiler.parent), str(SYSTEM))))
        for key in ("CL", "_CL_", "LINK", "_LINK_"):
            env.pop(key, None)
        build = subprocess.run([compiler, "/nologo", "/utf-8", "/O1", "/MT", "/W4", "/WX", "/I.", "/Feltr.exe",
                                SOURCE / "launcher.c", "/link", "/Brepro"], cwd=path, env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        require(build.returncode == 0, build.stdout.decode(errors="replace"))
        return (path / "ltr.exe").read_bytes()


@cache
def launcher(interpreter):
    """Build a console entry point using the available Windows compiler."""
    native = native_launcher(interpreter)
    if native is not None:
        return native
    compiler = SYSTEM.parent / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    require(compiler.is_file(), "Windows .NET Framework compiler missing. Run runner.py directly.")
    # Preserve the original argument tail. Parsing and joining argv here would
    # apply an extra set of quoting rules to Python's command line.
    source = r"""
using System;
using System.Diagnostics;
using System.IO;

class Launcher {
    static int Main() {
        string line = Environment.CommandLine;
        bool quoted = false;
        int i = 0;
        for (; i < line.Length; i++) {
            if (line[i] == '"') quoted = !quoted;
            if (!quoted && (line[i] == ' ' || line[i] == '\t')) break;
        }
        string app = Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, @"..\app\__main__.py"));
        var info = new ProcessStartInfo(PYTHON, "-X utf8 -I -S -B \"" + app + "\"" + line.Substring(i));
        info.UseShellExecute = false;
        // Python receives the same console interrupt and owns CLI cleanup.
        Console.CancelKeyPress += delegate(object sender, ConsoleCancelEventArgs e) { e.Cancel = true; };
        try {
            using (var child = Process.Start(info)) {
                child.WaitForExit();
                return child.ExitCode;
            }
        } catch (System.ComponentModel.Win32Exception e) {
            Console.Error.WriteLine("{\"error\":\"launcher_error\",\"message\":\"Cannot start Python. Run install.cmd to refresh the interpreter.\",\"winerror\":" + e.NativeErrorCode + "}");
            return 1;
        }
    }
}
"""
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        (path / "launcher.cs").write_text(source.replace("PYTHON", json.dumps(interpreter)), encoding="ascii")
        subprocess.run([compiler, "/nologo", "/noconfig", "/r:System.dll", "/optimize+",
                        "/out:ltr.exe", "launcher.cs"], check=True, cwd=path)
        return (path / "ltr.exe").read_bytes()


def files(root):
    interpreter = sys._base_executable
    require(Path(interpreter).is_file(), "base CPython executable is missing")
    skill = (SOURCE / ".agents/skills/local-task-runner/SKILL.md").read_text(encoding="utf-8")

    def quote(value):
        return "'" + str(value).replace("'", "''") + "'"

    entry = f"& {quote(interpreter)} -X utf8 -I -S -B {quote(root / 'app')}"
    start = skill.index("<!-- ltr-entry -->")
    end = skill.index("<!-- /ltr-entry -->", start) + len("<!-- /ltr-entry -->")
    skill = (skill[:start] + "Use `ltr` on PATH. If unavailable, replace `ltr` in PowerShell with "
             f"`{entry}`.\n" + skill[end:])
    return {
        "app/__main__.py": (SOURCE / "runner.py").read_bytes(),
        "app/guidance.py": (SOURCE / "guidance.py").read_bytes(),
        "app/display.py": (SOURCE / "display.py").read_bytes(),
        "app/evidence.py": (SOURCE / "evidence.py").read_bytes(),
        "app/plans.py": (SOURCE / "plans.py").read_bytes(),
        "app/ltr.py": (SOURCE / "ltr.py").read_bytes(),
        "app/history.py": (SOURCE / "history.py").read_bytes(),
        "app/experiments.py": (SOURCE / "experiments.py").read_bytes(),
        "skill/workflows.md": (SOURCE / ".agents/skills/local-task-runner/workflows.md").read_bytes(),
        "skill/recovery.md": (SOURCE / ".agents/skills/local-task-runner/recovery.md").read_bytes(),
        "app/reporting.py": (SOURCE / "reporting.py").read_bytes(),
        "app/coordination.py": (SOURCE / "coordination.py").read_bytes(),
        "app/token_meter.py": (SOURCE / "token_meter.py").read_bytes(),
        "app/winjob.py": (SOURCE / "winjob.py").read_bytes(),
        "app/README.md": (SOURCE / "README.md").read_bytes(),
        "app/LICENSE": (SOURCE / "LICENSE").read_bytes(),
        "app/example.json": (SOURCE / "example.json").read_bytes(),
        "bin/ltr.exe": launcher(interpreter),
        "skill/SKILL.md": skill.encode("utf-8"),
    }


def skill_path(host):
    if host == "codex":
        override = os.environ.get("LTR_SKILLS_HOME")
        if override and not Path(override).is_absolute():
            raise ValueError("LTR_SKILLS_HOME must be absolute")
        folder = Path(override) if override else SKILL.parent
    else:
        folder = guidance.home_for(host) / ("config/skills" if host == "antigravity" else "skills")
    return folder.resolve() / "local-task-runner"


def link(path, target):
    subprocess.run(r'cmd.exe /d /v:off /c mklink /J "%LTR_LINK%" "%LTR_SKILL%"',
                   executable=SYSTEM / "cmd.exe",
                   env=dict(os.environ, LTR_LINK=str(path), LTR_SKILL=str(target)),
                   check=True, stdout=subprocess.DEVNULL)


def check_link(path, target):
    if not os.path.lexists(path):
        return False
    require(path.lstat().st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT
            and path.resolve() == target, f"refusing to change another skill at {path}")
    return True


def unlink(path, target):
    if check_link(path, target):
        path.rmdir()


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


def check_launchers(bin_dir, path, kind, managed):
    """A stale shell may not include the last installer’s user PATH update."""
    registry = winreg.ExpandEnvironmentStrings(path) if kind == winreg.REG_EXPAND_SZ else path
    seen = set()
    for directory in (*os.get_exec_path(), *registry.split(";")):
        entry = directory.strip().strip('"')
        if not entry:
            continue
        candidate = Path(entry)
        try:
            candidate = candidate.resolve()
        except OSError:
            pass
        if candidate in seen:
            continue
        seen.add(candidate)
        for ext in (".exe", ".com", ".cmd", ".bat", ".ps1"):
            launcher = candidate / ("ltr" + ext)
            if not launcher.is_file():
                continue
            if "bin/" + launcher.name not in managed or not os.path.samefile(candidate, bin_dir):
                raise ValueError(f"another ltr command exists at {launcher}")


def session_hook(path, launcher_path, prior, enable, rollback=None):
    """Manage one native Antigravity definition. Refuse to adopt hand-written hooks."""
    from ltr import unique_fields
    key = "local-task-runner"
    command = f'"{launcher_path.parent.resolve() / launcher_path.name}" ps --session-start'
    entry = {"SessionStart": [dict(type="command", command=command, timeout=5)]}
    before = guidance.read(path)
    raw = before if before is not None else b"{}"
    hooks = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields)
    require(isinstance(hooks, dict), "expected a JSON hook object")
    if prior:
        require(hooks.get(key) == entry, f"missing or modified LTR hook in {path}")
    else:
        require(key not in hooks, f"unmanaged LTR hook in {path}")
    if bool(prior) == enable:
        return prior
    added = json.dumps({key: entry}, separators=(",", ":")).encode()[1:-1]
    index = raw.rindex(b"}")
    if enable:
        after = raw[:index] + (b"," if hooks else b"") + added + raw[index:]
    else:
        del hooks[key]
        suffix = (b"," if hooks else b"") + added
        if not hooks and prior == "created":
            after = None
        elif raw[:index].endswith(suffix):
            after = raw[:index - len(suffix)] + raw[index:]
        else:
            after = json.dumps(hooks, indent=2).encode() + b"\n"
    guidance.mkdir(path.parent, rollback)
    require(guidance.read(path) == before, "hooks changed during installation")
    replace(path, after)
    rollback.callback(replace, path, before)
    return ("created" if before is None else "added") if enable else None


def run(action, root, key, host=None, state_dir=None, session_start=None):
    target = root / "skill"
    marker = root / MARKER
    content = files(root) if action == "install" else {}
    if action == "install":
        require(content.keys() == CURRENT_FILES, "incomplete release layout")
    current = read_path(key)
    path, kind = current
    bin_dir = str(root / "bin")
    parts = path.split(";") if path else []

    def matches_bin(entry):
        entry = entry.strip('"')
        if Path(entry) == Path(bin_dir):
            return True
        return (kind == winreg.REG_EXPAND_SZ and "%" in entry
                and Path(winreg.ExpandEnvironmentStrings(entry)) == Path(bin_dir))

    matches = [i for i, p in enumerate(parts) if matches_bin(p)]
    require(root.is_absolute() and root == root.resolve() and not any(c in str(root) for c in ";%"),
            "use a dedicated absolute directory without links, ';' or '%'")
    exists = os.path.lexists(root)
    for item in [marker, target, root / "app", root / "bin", *(root / f for f in CURRENT_FILES | CMD_FILES)]:
        if os.path.lexists(item):
            require(not item.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                    f"refusing linked install file: {item}")
    old = marker.read_bytes() if marker.is_file() else None
    if exists:
        require(old, f"unmanaged directory: {root}. Choose a new --root.")
    metadata = json.loads(old) if old else {"files": {}, "path_added": False}
    require(isinstance(metadata, dict) and isinstance(metadata.get("files"), dict)
            and isinstance(metadata.get("path_added"), bool)
            and (metadata.get("codex_home") is None or isinstance(metadata.get("codex_home"), str)),
            "unexpected install manifest")
    managed = metadata["files"]
    require(set(managed) in (
        set(), V1_FILES, V12_FILES, V13_FILES, METER_FILES, V130_FILES, R2_FILES, DISPLAY_FILES, V132_FILES, CMD_FILES, V140_FILES, CURRENT_FILES),
            "unexpected install manifest")
    # Install imported modules before publishing an entry point that needs them.
    names = sorted(managed.keys() | content.keys(), key=lambda k: (k == "app/__main__.py", k))
    previous = {}
    for name in names:
        file = root / name
        data = file.read_bytes() if file.is_file() else None
        if name in managed:
            require(data is not None and hashlib.sha256(data).hexdigest() == managed[name],
                    f"missing or modified: {file}")
        elif action == "install":
            require(not file.exists(), f"unmanaged file: {file}")
        previous[name] = data

    removing = action == "uninstall"
    if removing and not metadata["files"]:
        print("Already uninstalled.")
        return
    prior = metadata.get("hosts", ["codex"] if managed else [])
    require(isinstance(prior, list) and all(h in guidance.HOSTS for h in prior), "invalid host manifest")
    if action != "install":
        require(host is None, "check and uninstall use the hosts recorded during installation")
    if host is None:
        hosts = prior if managed else ["codex"]
    else:
        hosts = list(guidance.HOSTS) if host == "all" else ([] if host == "cli" else [host])
    if removing:
        hosts = []
    selected = sorted(set(hosts + prior))
    paths = {h: skill_path(h) for h in selected}
    homes = {h: guidance.home_for(h) for h in selected}
    if metadata.get("codex_home"):
        require(Path(metadata["codex_home"]) == homes["codex"], "use the original CODEX_HOME")
    if "codex" in prior and "profiles" not in metadata:
        require(paths["codex"] == SKILL.parent.resolve() / SKILL.name,
                "unset LTR_SKILLS_HOME for legacy installation maintenance")
    for h in prior:
        if "profiles" in metadata:
            require(metadata["profiles"][h] == [str(homes[h]), str(paths[h])],
                    f"use original profile and skill directory for {h}")
    linked = {h: check_link(paths[h], target) for h in selected}
    require(len(set(paths.values())) == len(paths), "choose separate host skill directories")
    if not removing:
        check_launchers(bin_dir, path, kind, managed)
    if state_dir is not None:
        require(action == "install" and state_dir.is_absolute(), "install --state-dir requires an absolute path")
        metadata["state_dir"] = str(state_dir.resolve())
    if action != "uninstall" and metadata.get("state_dir"):
        state = Path(metadata["state_dir"])
        require(state.is_absolute(), "expected an absolute state directory")
        parent = next((p for p in (state, *state.parents) if os.path.lexists(p)), None)
        require(parent and parent.is_dir(), "state directory or its existing ancestor is not a directory")
    prior_hook = metadata.get("session_start")
    require(prior_hook in (None, "created", "added") and (not prior_hook or "antigravity" in prior),
            "unexpected session hook metadata")
    require(session_start is None or action == "install", "set session hook preferences at install time")
    enabled = bool(prior_hook and "antigravity" in hosts) if session_start is None else session_start
    require(not enabled or "antigravity" in hosts, "--session-start requires the Antigravity host")
    if prior_hook or enabled:
        hook_path = homes["antigravity"] / "config/hooks.json"
    if action == "check":
        if enabled:
            session_hook(hook_path, root / "bin/ltr.exe", prior_hook, True)
        require("bin/ltr.exe" in managed, "legacy launcher. Run install to upgrade")
        require(all(linked.values()) and matches and managed, "missing installation, skill or user PATH")
        for h in hosts:
            result = guidance.init("check", h)
            for note in result["notes"]:
                say(note)
            require(result["installed"], f"{h} instructions are {result['instructions'][h]}. Check the selected profile.")
            say(f"{h} profile ({result['instructions'][h]}): {result['path']}")
        subprocess.run([root / "bin/ltr.exe", "--help"], check=True, cwd=root, stdout=subprocess.DEVNULL)
        say(f"Verified launcher {root / 'bin/ltr.exe'}, user PATH, app files and selected skills.")
        return
    added = metadata["path_added"]
    if removing and added and matches:
        require(len(matches) == 1 and parts[matches[0]].casefold() == bin_dir.casefold(),
                "user PATH entry was changed or duplicated; restore the original entry first")
        del parts[matches[0]]
    if not removing and not matches:
        parts.append(bin_dir)
        added = True
    updated = ";".join(parts)
    require(len(updated) < 32767, "user PATH is too long")
    hashes = {} if removing else {k: hashlib.sha256(v).hexdigest() for k, v in content.items()}
    profiles = {h: [str(homes[h]), str(paths[h])] for h in hosts}
    new = dict(files=hashes, path_added=added and not removing, hosts=hosts, profiles=profiles,
               state_dir=metadata.get("state_dir"))
    with ExitStack() as rollback:
        if not exists:
            require(not any(linked.values()) and not matches, "install path already referenced")
            private_directory(root, rollback)
        if not removing:
            for directory in (root / "app", root / "bin", target):
                if not directory.exists():
                    directory.mkdir()
                    rollback.callback(remove_empty, directory)
        for h in prior:
            if h not in hosts and linked[h]:
                unlink(paths[h], target)
                rollback.callback(link, paths[h], target)
        for name in names:
            desired = None if removing else content.get(name)
            if previous[name] != desired:
                replace(root / name, desired)
                rollback.callback(replace, root / name, previous[name])
        if not removing:
            subprocess.run([root / "bin/ltr.exe", "--help"], check=True, cwd=root, stdout=subprocess.DEVNULL)
            for h in hosts:
                if not linked[h]:
                    guidance.mkdir(paths[h].parent, rollback)
                    link(paths[h], target)
                    rollback.callback(unlink, paths[h], target)
                    require(check_link(paths[h], target), f"{h} skill registration failed")
        instructions = []
        for h in selected:
            if h in hosts or "app/guidance.py" in managed:
                instructions.append(guidance.update("install" if h in hosts else "uninstall", rollback, h))
        if enabled or prior_hook:
            new["session_start"] = session_hook(hook_path, root / "bin/ltr.exe", prior_hook, enabled, rollback)
        replace(marker, json.dumps(new).encode())
        rollback.callback(replace, marker, old)
        if updated != path:
            require(current == read_path(key), "user PATH changed during installation")
            winreg.SetValueEx(key, "Path", 0, kind, updated)
        rollback.pop_all()
    if updated != path:
        notify()
    for item in instructions:
        for file in item["changed"]:
            say(f"Updated global instructions in {file}")
        for note in item["notes"]:
            say(note)
    say("Uninstalled. Retained state and install marker." if removing else
        f"Installed {root / 'bin/ltr.exe'} ({', '.join(hosts) or 'CLI only'}). Restart selected hosts.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "check", "uninstall"], nargs="?", default="install")
    parser.add_argument("--session-start", action=argparse.BooleanOptionalAction,
                        help="enable or remove the Antigravity current-directory status hook")
    parser.add_argument("--state-dir", type=Path, help="persistent default state directory (does not move batches)")
    parser.add_argument("--root", type=Path, default=DEFAULT)
    parser.add_argument("--host", choices=(*guidance.HOSTS, "all", "cli"),
                        help="set the installed host selection (default: existing selection, otherwise codex)")
    args = parser.parse_args()
    try:
        say(f"Python {sys.version.split()[0]} x64 at {sys.executable}")
        rights = winreg.KEY_READ | (winreg.KEY_SET_VALUE if args.action != "check" else 0)
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, rights) as registry:
            run(args.action, args.root, registry, args.host, args.state_dir, args.session_start)
    except (ValueError, TypeError, OSError, KeyError, subprocess.CalledProcessError) as exc:
        sys.exit(f"ltr setup: {exc}")
