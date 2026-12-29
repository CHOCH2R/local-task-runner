"""Manage the LTR block in the current user's host instructions."""
from contextlib import ExitStack
import os
import re
from pathlib import Path
import stat
import tempfile

START = b"<!-- LTR_START -->"
END = b"<!-- LTR_END -->"
RULES = {
    "codex": b"""- Use the local-task-runner skill for authorized long Windows workflows.
  Prefer one blocking ltr run --brief when only the final decision matters.
  Use native notifications when available. Avoid model polling and skip quick commands.""",
    "antigravity": b"""- Prefer native background tasks and completion notifications for ordinary work.
  Use local-task-runner only for process cleanup, limits, DAG gates, evidence or recovery.
  Background ltr run --brief for a final decision. For earlier decisions background
  ltr submit --wait, collect handled IDs and background ltr wait_any. Never poll.""",
    "claude": b"""- Prefer native shell tasks for simple work. Use local-task-runner for durable
  Windows workflows, shared limits, process cleanup, dependency gates or receipts.
  Use background completion events if enabled, otherwise one blocking wait.
  Verify task outcomes before retrying or closing the session.""",
}
HOSTS = tuple(RULES)
FILES = dict(codex="AGENTS.md", antigravity="GEMINI.md", claude="CLAUDE.md")
SEPARATOR = b"<!-- LTR_JOIN -->"


def mkdir(path, rollback):
    if not path.exists():
        if path.parent == path:
            raise ValueError(f"missing volume: {path}")
        mkdir(path.parent, rollback)
        path.mkdir()
        rollback.callback(remove_empty, path)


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


def edit(path, raw, remove, host="codex"):
    body = raw.removeprefix(b"\xef\xbb\xbf")
    bom = raw[:len(raw) - len(body)]
    newline = b"\r\n" if b"\r\n" in body else b"\n"
    block = newline.join([START, *RULES[host].splitlines(), END]) + newline
    if START not in body and END not in body:
        if remove:
            return raw
        # Record an added separator so uninstall preserves an unterminated last line.
        join = newline + SEPARATOR + newline if body and not body.endswith(b"\n") else b""
        return raw + join + block
    lines = body.splitlines(keepends=True)
    markers = [(i, line.rstrip(b"\r\n")) for i, line in enumerate(lines)
               if START in line or END in line]
    if [line for _, line in markers] != [START, END]:
        raise ValueError(f"ambiguous LTR markers in {path}")
    first, last = (i for i, _ in markers)
    if any(b"<!--" in line or b"-->" in line for line in lines[first + 1:last]):
        raise ValueError(f"nested comments in LTR block in {path}")
    if remove and first >= 2 and lines[first - 1].rstrip(b"\r\n") == SEPARATOR:
        first -= 1
        if last == len(lines) - 1:
            lines[first - 1] = lines[first - 1].removesuffix(newline)
    lines[first:last + 1] = [] if remove else [block]
    return bom + b"".join(lines)


def home_for(host):
    env, default = {"codex": ("CODEX_HOME", ".codex"), "antigravity": ("LTR_GEMINI_HOME", ".gemini"),
                    "claude": ("CLAUDE_CONFIG_DIR", ".claude")}[host]
    home = Path(os.environ.get(env) or Path.home() / default)
    if not home.is_absolute():
        raise ValueError(f"use an absolute {env} directory")
    home = home.resolve()
    if any(os.path.lexists(parent / ".git") for parent in (home, *home.parents)):
        raise ValueError(f"{host} home must be outside Git working trees")
    return home


def update(action, rollback, host):
    home = home_for(host)
    base = home / FILES[host]
    paths = [base]
    changed, notes = [], []
    if host == "codex":
        paths.insert(0, home / "AGENTS.override.md")
    for path in paths:
        before = read(path)
        raw = before or b""
        remove = action == "uninstall" or path != base
        original = edit(path, raw, True, host)
        after = original
        if action != "uninstall":
            if path != base and original.decode("utf-8-sig").strip():
                notes.append(f"{path} takes precedence over {base}")
            if not remove:
                if re.search(rb"\blocal-task-runner\b|\bltr (run|submit)\b", original, re.I):
                    notes.append(f"Preserved existing user instructions in {path}")
                else:
                    after = edit(path, original, False, host)
        if after == raw:
            continue
        if action == "check":
            raise ValueError(f"outdated instructions in {path}, run ltr init --host {host}")
        mkdir(home, rollback)
        if read(path) != before:
            raise ValueError(f"instructions changed during update: {path}")
        replace(path, after)
        rollback.callback(replace, path, before)
        changed.append(str(path))
    return dict(path=str(base), changed=changed, notes=notes)


def init(action, host="codex"):
    with ExitStack() as rollback:
        items = [update(action, rollback, h) for h in (HOSTS if host == "all" else [host])]
        rollback.pop_all()
        return dict(host=host, path=", ".join(i["path"] for i in items), installed=action != "uninstall",
                    changed=[p for i in items for p in i["changed"]], notes=[n for i in items for n in i["notes"]])
