"""Manage the LTR block in the current user's host instructions."""
from contextlib import ExitStack
import os
import re
from pathlib import Path
import stat
import tempfile

START = b"<!-- LTR_START -->"
END = b"<!-- LTR_END -->"
RECOVERY = b"""
  In terminals add --format json after the command, before -- PROGRAM.
  If delivery is uncertain, use ltr recover BATCH first. Resume event waits with wait_any.
  Rejoin whole batches with ltr run BATCH --brief only when ready to acknowledge all results."""
RULES = {
    "codex": b"""- Keep simple Windows jobs in one shell call. Continue the same session ID without model polling.
  Use the local-task-runner skill for recovery, quotas, process trees or gates.
  Use ltr exec BATCH -- PROGRAM or ltr run BATCH PLAN --brief. Keep the call alive.
  LTR cannot resume an ended turn. Use a new ID for retests.""" + RECOVERY,
    "antigravity": b"""- Prefer native background tasks with completion notifications for ordinary work.
  Use local-task-runner for DAGs, quotas, process cleanup, evidence or recovery.
  Background the entire ltr exec BATCH -- PROGRAM or ltr run BATCH PLAN --brief.
  Use a short initial wait and await notification. Avoid submit and client --timeout on ephemeral hosts.""" + RECOVERY,
    "claude": b"""- Prefer native shell tasks for simple work. Use local-task-runner for Windows
  dependencies, quotas, receipts or recovery. Use background completion events
  when available, otherwise one blocking ltr run BATCH PLAN --brief. Confirm outcomes.""" + RECOVERY,
}
HOSTS = tuple(RULES)
FILES = dict(codex="AGENTS.md", antigravity="GEMINI.md", claude="CLAUDE.md")
CREATED = b"<!-- LTR_CREATED -->\n"
SEPARATOR = b"<!-- LTR_JOIN -->"
MANUAL = re.compile(
    rb"(?<![/\\])\blocal-task-runner\b(?![/\\])|\b(?:ltr\.(?:cmd|exe)|(?-i:ltr)|ltr(?=[ \t]+(?:--|exec|run|submit|wait_any|cancel|recover|collect)\b))[ \t]+(?:--[\w-]+|exec|run|submit|wait_any|collect|"
    rb"cancel|summary|recover|validate(?:-result)?|logs|list|stats|gain|usage|prune|audit|export|"
    rb"handoff|reconcile|schema|explain|normalize|host|query|init)\b", re.I)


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
    if not remove and first == 0 and lines[last + 1:last + 2] and lines[last + 1].strip() == b"---":
        # Repair a legacy block prepended before YAML front matter.
        return edit(path, edit(path, raw, True, host), False, host)
    lines[first:last + 1] = [] if remove else [block]
    return bom + b"".join(lines)


def home_for(host):
    env, default = {"codex": ("CODEX_HOME", ".codex"), "antigravity": ("LTR_GEMINI_HOME", ".gemini"),
                    "claude": ("CLAUDE_CONFIG_DIR", ".claude")}[host]
    home = Path(os.environ.get(env) or Path.home() / default)
    if not home.is_absolute():
        raise ValueError(f"use an absolute {env} directory")
    home = home.resolve()
    return home


def update(action, rollback, host):
    home = home_for(host)
    base = home / FILES[host]
    changed, notes = [], []
    shadowed = manual = False
    paths = [base]
    if host == "codex":
        override = home / "AGENTS.override.md"
        contents = read(override) or b""
        if action == "uninstall":
            paths.append(override)
        elif START in contents or END in contents:
            # Refresh a legacy block where it is. Never create a new override.
            base = override
            paths = [base]
        elif contents.decode("utf-8-sig").strip():
            shadowed = True
            notes.append(f"{override} takes precedence over {base}")
    for path in paths:
        before = read(path)
        raw = before or b""
        # A profile may live inside a dotfiles tree. Never adopt an unrelated
        # repository root as a new global profile, or prevent managed removal.
        if (action == "install" and START not in raw and os.path.lexists(home / ".git")
                and home.name.lower() not in (".codex", ".claude", ".gemini")):
            raise ValueError(f"refusing a project root as {host} home")
        if (action != "uninstall" and START not in raw and END not in raw and
                any(MANUAL.search(line) and line.strip(b" #*-").lower() != b"local-task-runner"
                    for line in raw.splitlines())):
            notes.append(f"Manual rules preserved in {path}. Managed checks require moving those rules before running ltr init")
            manual = True
            continue
        after = edit(path, raw, action == "uninstall", host)
        if before is None and action == "install":
            after = CREATED + after
        if action == "uninstall":
            created = re.match(rb"(\xef\xbb\xbf)?(<!-- LTR_CREATED -->\r?\n)" + START, raw)
            if created:
                bom = created[1] or b""
                rest = after.removeprefix(bom + created[2])
                after = bom + rest if rest else None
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
    state = ("removed" if action == "uninstall" else "shadowed" if shadowed
             else "manual" if manual else "managed")
    return dict(path=str(base), changed=changed, notes=notes, state=state)


def init(action, host="codex"):
    with ExitStack() as rollback:
        selected = HOSTS if host == "all" else [host]
        items = [update(action, rollback, h) for h in selected]
        rollback.pop_all()
        return dict(host=host, path=", ".join(i["path"] for i in items),
                    installed=all(i["state"] == "managed" for i in items),
                    instructions={h: i["state"] for h, i in zip(selected, items)},
                    changed=[p for i in items for p in i["changed"]], notes=[n for i in items for n in i["notes"]])
