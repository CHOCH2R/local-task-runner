"""Local Task Runner for Windows. Supervise one batch of commands per ID."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
import json
import math
import msvcrt
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import time

if sys.platform != "win32" or sys.version_info < (3, 11) or sys.maxsize <= 2**32:
    sys.exit("Local Task Runner requires Windows and 64-bit Python 3.11+")

import winjob as win

HERE = Path(__file__).resolve().parent
INSTALLED = Path(__file__).name == "__main__.py"
ROOT = Path(os.getenv("LTR_HOME", HERE.parent / "state" if INSTALLED else HERE / ".ltr"))
ACTIVE = ("queued", "running", "checking")
VERSION = "1.1.0"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def name(value):
    require(isinstance(value, str) and re.fullmatch("[a-z0-9][a-z0-9_-]{0,63}", value),
            "use lowercase letters, digits, _ and - for IDs")
    return value


def executable(program, cwd, env):
    # Explicit paths belong to the task. Bare names use absolute PATH entries
    # only, never an implicit search in the directory that submitted the batch.
    require(program and not program.endswith(("/", "\\")), "missing executable")
    if os.path.dirname(program):
        require(not Path(program).anchor or Path(program).is_absolute(),
                "use a fully qualified or relative executable path")
        candidates = [cwd / program]
    else:
        dirs = (Path(p.strip('"')) for p in os.get_exec_path(env if "PATH" in env else None))
        candidates = (d / program for d in dirs if d.is_absolute())
    for path in candidates:
        if path.suffix.lower() != ".exe":
            path = path.with_name(path.name + ".exe")
        if path.is_file():
            return str(path.absolute())
    raise ValueError(f"executable not found: {program!r} (use an .exe or explicit interpreter)")


def positive(value, maximum):
    require(type(value) is int and 0 < value <= maximum, f"expected integer 1..{maximum}")
    return value


def plan(data):
    require(isinstance(data, dict) and set(data) <= {
        "tasks", "parallel", "memory_mb", "log_mb", "log_overflow", "reserve_mb"}, "invalid plan keys")
    require(data.get("log_overflow", "truncate") in ("truncate", "terminate"), "invalid log_overflow")
    positive(data.setdefault("parallel", 2), 32)
    budget = positive(data.setdefault("memory_mb", 4096), 1048576)
    positive(data.setdefault("log_mb", 16), 1024)
    positive(data.setdefault("reserve_mb", 256), 1048576)
    tasks = data["tasks"]
    require(isinstance(tasks, list) and 1 <= len(tasks) <= 256, "expected 1..256 tasks")
    ids = set()
    for t in tasks:
        require(isinstance(t, dict) and set(t) <= {
            "id", "argv", "cwd", "after", "timeout", "memory_mb", "artifacts", "decision_exit", "env"
        }, "invalid task keys")
        key = name(t["id"])
        deps = t.setdefault("after", [])
        require(isinstance(deps, list) and set(deps) <= ids and key not in ids,
                "use unique task IDs and list prerequisites first")
        ids.add(key)
        argv = t["argv"]
        require(isinstance(argv, list) and argv and all(
            isinstance(s, str) and "\0" not in s for s in argv), "expected argv array")
        cwd = Path(t.get("cwd", ".")).resolve()
        require(cwd.is_dir(), "invalid working directory")
        env = t.get("env", {})
        require(isinstance(env, dict), "env must be a JSON object")
        for k, v in env.items():
            require(k and "=" not in k and "\0" not in k and isinstance(v, str) and "\0" not in v,
                    "invalid environment key or value")
            require(k.upper() not in ("TEMP", "TMP", "TMPDIR"), "temporary directories are managed")
        if env:
            t["env"] = {k.upper(): v for k, v in env.items()}
            require(len(t["env"]) == len(env), "duplicate case-insensitive environment names")
        argv[0] = executable(argv[0], cwd, t.get("env", {}))
        require(len(subprocess.list2cmdline(argv).encode("utf-16-le")) < 65534,
                "command exceeds the Windows command line limit")
        t["cwd"] = str(cwd)
        positive(t.setdefault("memory_mb", min(2048, budget)), budget)
        positive(t.setdefault("timeout", 86400), 31536000)
        if "decision_exit" in t:
            positive(t["decision_exit"], 255)
        outputs = t.setdefault("artifacts", {})
        require(isinstance(outputs, dict), "artifacts maps relative paths to SHA256 or null")
        for path, digest in outputs.items():
            require(path and not Path(path).anchor and (cwd / path).resolve().is_relative_to(cwd),
                    "output outside working directory")
            require(digest is None or re.fullmatch("[0-9a-f]{64}", digest), "invalid SHA256")
    return data


def connect(folder):
    db = sqlite3.connect(folder / "state.db", timeout=15, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA synchronous=FULL")
    db.execute("PRAGMA temp_store=MEMORY")
    return db


def event(folder, kind):
    key = hashlib.sha256(str(folder).lower().encode()).hexdigest()
    return win.check(win.create_event(None, False, False, "Local\\ltr-" + key + kind))


def submit(folder, spec):
    raw = json.dumps(spec, sort_keys=True).encode()
    fingerprint = hashlib.sha256(raw).hexdigest()
    folder.mkdir(parents=True, exist_ok=True)
    with closing(connect(folder)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS owner (fingerprint TEXT, pid INTEGER, born INTEGER)")
        old = db.execute("SELECT * FROM owner").fetchone()
        if old:
            require(old["fingerprint"] == fingerprint, "batch ID already bound to another plan")
            return {"duplicate": True, "pid": old["pid"]}
        db.execute("""CREATE TABLE task (
            id TEXT PRIMARY KEY, state TEXT, detail TEXT DEFAULT '{}',
            cancelled INTEGER DEFAULT 0, ended REAL, received REAL, consumed REAL)""")
        db.executemany("INSERT INTO task(id,state) VALUES (?,'queued')",
                       [(t["id"],) for t in spec["tasks"]])
        temp = folder / "tmp"
        temp.mkdir(exist_ok=True)
        env = dict(os.environ, LTR_HOME=str(ROOT), TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp))
        with (folder / "supervisor.log").open("ab") as log:
            entry = ["-I", str(HERE)] if INSTALLED else ["-E", "-s", str(Path(__file__).resolve())]
            # Windows venv launchers can proxy a different PID. Start the
            # stdlib-only supervisor directly, preserving task argv and PATH.
            child = subprocess.Popen(
                [sys._base_executable, "-B", "-S", *entry, "_run", folder.name[2:]],
                stdin=subprocess.PIPE, stdout=log, stderr=log, env=env,
                cwd=HERE,
                creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
        with child.stdin:
            child.stdin.write(raw)
        born = win.identity(child.pid)
        require(born, "supervisor failed during startup")
        db.execute("INSERT INTO owner VALUES (?,?,?)", (fingerprint, child.pid, born))
    return {"duplicate": False, "pid": child.pid}


def artifacts_ok(task):
    cwd = Path(task["cwd"])
    for path, expected in task["artifacts"].items():
        file = (cwd / path).resolve()
        if not file.is_relative_to(cwd) or not file.is_file():
            return False
        if expected is None:
            if not file.stat().st_size:
                return False
        else:
            with file.open("rb") as data:
                if hashlib.file_digest(data, "sha256").hexdigest() != expected:
                    return False
    return True


def finalize(task, tmp, result):
    """Keep directory removal and hashing off the process wait loop."""
    try:
        if tmp.resolve() != tmp or tmp.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            retained = True
        else:
            shutil.rmtree(tmp)
            retained = False
    except FileNotFoundError:
        retained = tmp.exists()
    except (OSError, RuntimeError, RecursionError):
        retained = True
    if result == "succeeded":
        try:
            if not artifacts_ok(task):
                result = "invalid_artifact"
        except (OSError, RuntimeError):
            result = "invalid_artifact"
    return result, retained


def supervise(folder, lease):
    raw = sys.stdin.buffer.read()
    spec = json.loads(raw)
    db = connect(folder)
    # Serialize against the submitter's commit. Never run an uncommitted plan.
    with db:
        db.execute("BEGIN IMMEDIATE")
        owner = db.execute("SELECT * FROM owner").fetchone()
        require(owner and owner["pid"] == os.getpid()
                and owner["born"] == win.identity(os.getpid())
                and owner["fingerprint"] == hashlib.sha256(raw).hexdigest(), "invalid owner")
        msvcrt.locking(lease.fileno(), msvcrt.LK_NBLCK, 1)
        db.execute("PRAGMA user_version=1")
    wake = event(folder, "result")
    control = event(folder, "control")
    tasks = {t["id"]: t for t in spec["tasks"]}
    state = dict.fromkeys(tasks, "queued")
    jobs = {}
    checks = {}
    pool = ThreadPoolExecutor(max_workers=2)

    def finish(key, result, **detail):
        state[key] = result
        db.execute("UPDATE task SET state=?,detail=?,ended=? WHERE id=?",
                   (result, json.dumps(detail), time.time(), key))
        win.check(win.signal(wake))

    volumes = {key: Path(t["cwd"]).anchor for key, t in tasks.items()}
    reserve = spec["reserve_mb"] * win.MIB
    try:
        while any(s in ACTIVE for s in state.values()):
            cancelled = {r[0] for r in db.execute("SELECT id FROM task WHERE cancelled")}
            low = shutil.disk_usage(folder).free < reserve
            full = set()
            for volume in {volumes[k] for k, s in state.items() if s in ("queued", "running")}:
                try:
                    if shutil.disk_usage(volume).free < reserve:
                        full.add(volume)
                except OSError:
                    full.add(volume)
            for key, (future, stats) in list(checks.items()):
                if not future.done():
                    continue
                result, retained = future.result()
                if retained:
                    stats["temp_retained"] = True
                finish(key, result, **stats)
                del checks[key]
            for key, job in list(jobs.items()):
                t = tasks[key]
                try:
                    if job.deadline is None:
                        reason = None
                        if not win.wait([job.process], 0):
                            if key in cancelled:
                                reason = "cancelled"
                            elif low or volumes[key] in full:
                                reason = "disk_limit"
                            elif job.problem:
                                reason = job.problem
                            elif time.monotonic() - job.start >= t["timeout"]:
                                reason = "timeout"
                            else:
                                continue
                        job.begin_finish(reason)
                    stats = job.finish()
                    if stats is None:
                        continue
                except OSError as exc:
                    job.close()
                    del jobs[key]
                    finish(key, "cleanup_error", pid=job.pid, born=job.created,
                           error="timeout" if isinstance(exc, TimeoutError)
                           else getattr(exc, "winerror", None) or exc.errno)
                    continue
                job.close()
                del jobs[key]
                code = stats["exit_code"]
                stats.update(pid=job.pid, born=job.created)
                result = job.reason or job.problem
                if not result:
                    if code == t.get("decision_exit"):
                        result = "needs_input"
                    elif code:
                        result = "failed"
                    else:
                        result = "succeeded"
                state[key] = "checking"
                db.execute("UPDATE task SET state='checking',detail=? WHERE id=?",
                           (json.dumps(stats), key))
                future = pool.submit(finalize, t, job.tmp, result)
                checks[key] = future, stats
                future.add_done_callback(lambda _: win.signal(control))

            for key, t in tasks.items():
                if state[key] != "queued":
                    continue
                if key in cancelled or low or volumes[key] in full:
                    finish(key, "cancelled" if key in cancelled else "disk_limit")
                    continue
                deps = [state[d] for d in t["after"]]
                if any(s not in (*ACTIVE, "succeeded") for s in deps):
                    finish(key, "blocked")
                    continue
                used = sum(tasks[k]["memory_mb"] for k in jobs)
                if (any(s in ACTIVE for s in deps) or len(jobs) >= spec["parallel"]
                        or used + t["memory_mb"] > spec["memory_mb"]):
                    continue
                # A cancellation committed before this claim prevents launch.
                if not db.execute("UPDATE task SET state='running' WHERE id=? AND cancelled=0",
                                  (key,)).rowcount:
                    finish(key, "cancelled")
                    continue
                try:
                    dest = folder / ("t-" + key)
                    dest.mkdir()
                    job = win.Job(t, dest, spec["log_mb"] * win.MIB,
                                  spec.get("log_overflow", "truncate"))
                except OSError as exc:
                    finish(key, "launch_error", error=getattr(exc, "winerror", None) or exc.errno)
                    continue
                jobs[key] = job
                state[key] = "running"
                db.execute("UPDATE task SET detail=? WHERE id=?",
                           (json.dumps(dict(pid=job.pid, born=job.created)), key))
            if jobs or checks:
                running = {k: j for k, j in jobs.items() if j.deadline is None}
                remaining = min((j.start + tasks[k]["timeout"] for k, j in running.items()),
                                default=time.monotonic() + 1)
                ms = max(0, min(1000, math.ceil((remaining - time.monotonic()) * 1000)))
                if len(running) != len(jobs):
                    ms = min(ms, 20)
                win.wait([control, *(j.process for j in running.values())], ms)
    finally:
        for job in jobs.values():
            job.close()
        pool.shutdown()
        win.close(wake)
        win.close(control)
        db.close()


def owner_alive(db, folder):
    owner = db.execute("SELECT * FROM owner").fetchone()
    require(owner, "batch never committed")
    try:
        return win.identity(owner["pid"]) == owner["born"]
    except PermissionError:
        # Access denial alone says nothing about PID reuse. Only a released
        # lock from a supervisor known to have acquired it proves its death.
        if not db.execute("PRAGMA user_version").fetchone()[0]:
            return None
        try:
            lease = (folder / "owner.lock").open("r+b")
        except (FileNotFoundError, PermissionError):
            return None
        with lease:
            try:
                msvcrt.locking(lease.fileno(), msvcrt.LK_NBLCK, 1)
            except PermissionError:
                return True
            return False


def snapshot(db, folder, command, ids):
    query = "SELECT * FROM task ORDER BY ended IS NULL, ended, rowid"
    rows = list(db.execute(query))
    require(ids <= {r["id"] for r in rows}, "unknown task")
    alive = owner_alive(db, folder) if any(r["ended"] is None for r in rows) else True
    write = command in ("collect", "cancel") or alive is False or (
        command == "wait_any" and any(r["ended"] and not r["consumed"] and not r["received"]
                                      and (not ids or r["id"] in ids) for r in rows))
    with db:
        if write:
            db.execute("BEGIN IMMEDIATE")
        if alive is False:
            db.execute("""UPDATE task SET state='interrupted',ended=?
                          WHERE ended IS NULL""", (time.time(),))
        if write:
            rows = list(db.execute(query))
        result = []
        for r in rows:
            key = r["id"]
            if ids and key not in ids:
                continue
            item = dict(r)
            item.update(json.loads(item.pop("detail")))
            if "pid" in item:
                for stream in ("stdout", "stderr"):
                    item[stream + "_log"] = str(folder / ("t-" + key) / (stream + ".log"))
            if alive is None and r["ended"] is None:
                item["owner_unverified"] = True
            if command == "wait_any" and (not r["ended"] or r["consumed"]):
                continue
            if command == "cancel" and r["state"] in ("queued", "running"):
                db.execute("UPDATE task SET cancelled=1 WHERE id=?", (key,))
                item["cancelled"] = 1
            if command == "wait_any" and not r["received"]:
                item["received"] = time.time()
                db.execute("UPDATE task SET received=? WHERE id=?", (item["received"], key))
            if command == "collect":
                require(r["ended"], "cannot collect active task")
                item["new"] = not r["consumed"]
                if item["new"]:
                    item["consumed"] = time.time()
                    db.execute("UPDATE task SET consumed=? WHERE id=?", (item["consumed"], key))
            result.append(item)
        active = any(not r["ended"] and (not ids or r["id"] in ids) for r in rows)
        if command == "wait_any" and active and not result:
            require(alive is not None, "supervisor not verifiable; use recover with the submitting account")
        return result, active


def operate(folder, args):
    require((folder / "state.db").is_file(), "unknown batch")
    db = connect(folder)
    cmd = args.command
    handle = event(folder, "control" if cmd == "cancel" else "result")
    try:
        if cmd != "wait_any":
            rows, _ = snapshot(db, folder, cmd, set(args.ids))
            if cmd == "cancel":
                win.check(win.signal(handle))
            return {"tasks": rows}
        deadline = time.monotonic() + args.timeout if args.timeout is not None else math.inf
        while True:
            rows, active = snapshot(db, folder, cmd, set(args.ids))
            if rows:
                if active and args.merge_ms:
                    time.sleep(min(args.merge_ms / 1000, max(0, deadline - time.monotonic())))
                    rows, active = snapshot(db, folder, cmd, set(args.ids))
                if rows:
                    return {"tasks": rows, "active": active}
            if not active:
                return {"drained": True}
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return {"timed_out": True}
            # The event is only a hint. Reconcile lost signals and supervisor death locally.
            win.wait([handle], math.ceil(min(remaining, 2) * 1000))
    finally:
        win.close(handle)
        db.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version="ltr " + VERSION)
    parser.add_argument("--home", action="store_true", help="print the absolute state directory")
    commands = parser.add_subparsers(dest="command")
    for cmd in ("submit", "wait_any", "collect", "cancel", "recover", "_run"):
        p = commands.add_parser(cmd)
        p.add_argument("batch")
        if cmd == "submit":
            p.add_argument("file", help="UTF-8 JSON plan or - for stdin")
            p.add_argument("--wait", action="store_true", help="also wait for the first event")
            p.set_defaults(ids=[])
        elif cmd != "_run":
            p.add_argument("ids", nargs="+" if cmd in ("cancel", "collect") else "*")
        if cmd in ("wait_any", "submit"):
            p.add_argument("--timeout", type=int)
            p.add_argument("--merge-ms", type=int, default=200)
    args = parser.parse_args()
    require(ROOT.is_absolute(), "LTR_HOME must be an absolute path")
    if args.home:
        require(not args.command, "use --home on its own")
        print(ROOT.resolve())
        return
    if not args.command:
        parser.error("specify a command, or use --help")
    if args.command in ("submit", "wait_any"):
        require(args.timeout is None or 0 <= args.timeout <= 31536000, "invalid wait timeout")
        require(0 <= args.merge_ms <= 60000, "invalid merge window")
    folder = ROOT.resolve() / ("b-" + name(args.batch))
    require(folder.resolve() == folder, "batch directory cannot be a link")
    if args.command == "_run":
        with (folder / "owner.lock").open("w+b") as lease:
            supervise(folder, lease)
        return
    if args.command == "submit":
        raw = sys.stdin.buffer.read() if args.file == "-" else Path(args.file).read_bytes()
        data = submit(folder, plan(json.loads(raw.decode("utf-8-sig"))))
        if args.wait:
            args.command = "wait_any"
            data.update(operate(folder, args))
    else:
        data = operate(folder, args)
    print(json.dumps(dict(batch=args.batch, **data), separators=(",", ":")))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error, RecursionError) as exc:
        sys.exit(f"runner: {exc}")
