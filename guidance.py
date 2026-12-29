"""Manage the LTR block in the current user's Codex instructions."""
from contextlib import ExitStack
import os
from pathlib import Path
import stat
import tempfile

START = b"<!-- LTR_START -->"
END = b"<!-- LTR_END -->"
RULES = b"""- Use the `local-task-runner` skill for authorized long-running local commands,
  parallel workloads and dependent workflows. Skip isolated quick commands.
  Prefer one blocking `ltr run` over model-driven polling. Wait for intermediate
  results only when a decision requires them. Follow the skill's verification
  and recovery rules."""


def remove_empty(path):
    try:
        path.rmdir()
    except OSError as exc:
        if exc.winerror != 145:  # Rollback must leave unexpected files alone.
            raise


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


def read(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError(f"expected an unlinked regular instruction file: {path}")
    raw = path.read_bytes()
    raw.decode("utf-8-sig")
    if b"\0" in raw:
        raise ValueError(f"expected UTF-8 instructions: {path}")
    return raw


def edit(path, raw, remove):
    body = raw.removeprefix(b"\xef\xbb\xbf")
    bom = raw[:len(raw) - len(body)]
    newline = b"\r\n" if b"\r\n" in body else b"\n"
    block = newline.join([START, *RULES.splitlines(), END]) + newline
    if START not in body and END not in body:
        if remove:
            return raw
        # Preserve the last line exactly, even if the file lacks a final newline.
        return raw + block if body.endswith(b"\n") else bom + block + body
    lines = body.splitlines(keepends=True)
    markers = [(i, line.rstrip(b"\r\n")) for i, line in enumerate(lines)
               if START in line or END in line]
    if [line for _, line in markers] != [START, END]:
        raise ValueError(f"ambiguous LTR markers in {path}")
    first, last = (i for i, _ in markers)
    if any(b"<!--" in line or b"-->" in line for line in lines[first + 1:last]):
        raise ValueError(f"nested comments in LTR block in {path}")
    lines[first:last + 1] = [] if remove else [block]
    return bom + b"".join(lines)


def codex_home():
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    if not home.is_absolute() or home.resolve() != home:
        raise ValueError("use an absolute Codex home without links")
    if any(os.path.lexists(parent / ".git") for parent in (home, *home.parents)):
        raise ValueError("Codex home must be outside Git working trees")
    return home


def update(action, rollback):
    home = codex_home()
    base, override = home / "AGENTS.md", home / "AGENTS.override.md"
    custom = read(override)
    active = override if (custom or b"").decode("utf-8-sig").strip() else base
    changed = []
    paths = (override, base) if action == "uninstall" else (active,)
    for path in paths:
        before = custom if path == override else read(base)
        after = edit(path, before or b"", action == "uninstall")
        if after == (before or b""):
            continue
        if action == "check":
            raise ValueError(f"missing or outdated global instructions in {path}, run ltr init")
        if not home.exists():
            home.mkdir(parents=True)
            rollback.callback(remove_empty, home)
        if read(path) != before:
            raise ValueError(f"instructions changed during update: {path}")
        replace(path, after)
        rollback.callback(replace, path, before)
        changed.append(str(path))
    return dict(path=str(active), changed=changed, installed=action != "uninstall")


def init(action):
    with ExitStack() as rollback:
        result = update(action, rollback)
        rollback.pop_all()
        return result
