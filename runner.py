"""Local Task Runner for Windows. Supervise one batch of commands per ID."""
import argparse
from collections import Counter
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
VERSION = "1.2.1"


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
    reports = set()
    for t in tasks:
        require(isinstance(t, dict) and set(t) <= {
            "id", "argv", "cwd", "after", "timeout", "memory_mb", "artifacts", "decision_exit", "env",
            "result"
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
        if "result" in t:
            file = report_path(t)
            require(file not in reports, "tasks must have distinct result files")
            reports.add(file)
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
        db.execute("CREATE TABLE IF NOT EXISTS owner (fingerprint TEXT, pid INTEGER, born INTEGER, started REAL)")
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
        db.execute("INSERT INTO owner VALUES (?,?,?,?)", (fingerprint, child.pid, born, time.time()))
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


def report_path(task):
    cwd = Path(task["cwd"])
    rel = task["result"]
    require(isinstance(rel, str) and rel and ":" not in rel and not Path(rel).anchor,
            "result must be a relative path")
    path = cwd / rel
    require(path.resolve() == path and path != cwd and path.is_relative_to(cwd),
            "use a result path inside cwd without links or ..")
    return path


def unique_fields(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate result field")
    return obj


def read_result(task):
    path = report_path(task)
    entry = path.lstat()
    require(stat.S_ISREG(entry.st_mode) and not entry.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT,
            "expected a regular result file")
    with path.open("rb") as stream:
        require(os.fstat(stream.fileno()).st_nlink == 1, "result file has multiple hard links")
        raw = stream.read(65537)
    require(len(raw) <= 65536, "result exceeds 64 KiB")
    doc = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields)
    require(isinstance(doc, dict) and doc.keys() <= {"status", "metrics", "checks", "artifacts"}
            and doc.get("status") == "success", "invalid result status or fields")
    for key in ("metrics", "checks"):
        data = doc.get(key, {})
        require(isinstance(data, dict) and len(data) <= 128 and all(
            re.fullmatch(r"[\w.-]{1,64}", k) for k in data), "invalid result fields")
        if key == "metrics":
            require(all(type(v) in (int, float) and math.isfinite(v) for v in data.values()),
                    "expected finite numeric metrics")
        else:
            require(all(v is True for v in data.values()), "result check failed")
    outputs = doc.get("artifacts", [])
    require(isinstance(outputs, list) and all(isinstance(p, str) and p in task["artifacts"]
            for p in outputs) and len(outputs) == len(set(outputs)), "undeclared result artifact")
    return doc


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
    report = None
    if result == "succeeded" and "result" in task:
        try:
            report = read_result(task)
        except (ValueError, OSError, RuntimeError, OverflowError):
            result = "invalid_result"
    return result, retained, report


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

    def finish(key, outcome, **detail):
        state[key] = outcome
        db.execute("UPDATE task SET state=?,detail=?,ended=? WHERE id=?",
                   (outcome, json.dumps(detail), time.time(), key))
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
                result, retained, report = future.result()
                if report is not None:
                    stats["result"] = report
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
                if "result" in t:
                    try:
                        report_path(t).lstat()
                    except FileNotFoundError:
                        pass
                    except (OSError, RuntimeError, ValueError):
                        finish(key, "invalid_result", error="unsafe_result_path")
                        continue
                    else:
                        finish(key, "invalid_result", error="result_already_exists")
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


def snapshot(db, folder, command, ids, *, include_results=False):
    query = "SELECT * FROM task ORDER BY ended IS NULL, ended, rowid"
    rows = list(db.execute(query))
    require(ids <= {r["id"] for r in rows}, "unknown task")
    alive = owner_alive(db, folder) if any(r["ended"] is None for r in rows) else True
    write = command in ("run", "collect", "cancel") or alive is False or (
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
            if not include_results:
                item.pop("result", None)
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
            if command in ("wait_any", "run") and not r["received"] and not r["consumed"]:
                item["received"] = time.time()
                db.execute("UPDATE task SET received=? WHERE id=?", (item["received"], key))
            if command in ("run", "collect"):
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


def summarize(db, rows, active):
    counts = Counter(r["state"] for r in rows)
    pending = [r["id"] for r in rows if r["ended"] is None]
    failed = [r for r in rows if r["ended"] and r["state"] != "succeeded"]
    if any(r.get("owner_unverified") for r in rows):
        state = "owner_unverified"
    elif active:
        state = "running"
    elif any(k in counts for k in ("cleanup_error", "interrupted")):
        state = "interrupted"
    elif "needs_input" in counts:
        state = "needs_input"
    else:
        state = "failed" if failed else "succeeded"
    started = dict(db.execute("SELECT * FROM owner").fetchone()).get("started")
    end = time.time() if active else max(r["ended"] for r in rows)
    resources = dict(wall_seconds=round(end - started, 3) if started else None,
                     cpu_ms=round(sum(r.get("cpu_ms", 0) for r in rows), 2),
                     max_task_peak_bytes=max(r.get("peak_bytes", 0) for r in rows),
                     measured_tasks=sum("cpu_ms" in r for r in rows))
    fields = ("id", "state", "exit_code", "error", "stdout_log", "stderr_log")
    failures = sorted(failed, key=lambda r: r["state"] == "blocked")
    summary = dict(state=state, total=len(rows), counts=dict(counts), active=active,
                   pending=pending[:8], resources=resources,
                   uncollected=sum(bool(r["ended"] and not r["consumed"]) for r in rows),
                   truncated=sum(bool(r.get("stdout_truncated") or r.get("stderr_truncated"))
                                 for r in rows),
                   temp_retained=sum(bool(r.get("temp_retained")) for r in rows),
                   failures=[{k: r[k] for k in fields if k in r} for r in failures[:8]],
                   failures_omitted=max(0, len(failures) - 8))
    return summary


def workflow(db, folder, args, handle):
    timeout = args.timeout if args.command == "run" else 0
    deadline = time.monotonic() + timeout if timeout is not None else math.inf
    while True:
        remaining = deadline - time.monotonic()
        if (remaining <= 0 or not db.execute("SELECT 1 FROM task WHERE ended IS NULL LIMIT 1").fetchone()
                or not owner_alive(db, folder)):
            rows, active = snapshot(db, folder, "summary", set(), include_results=args.results)
            if remaining <= 0 or not active or any(r.get("owner_unverified") for r in rows):
                break
        # Recheck even if a concurrent client consumed the notification.
        win.wait([handle], math.ceil(min(remaining, 2) * 1000))

    data = summarize(db, rows, active)
    if args.results:
        data["results"] = {r["id"]: r["result"] for r in rows
                           if r["state"] == "succeeded" and "result" in r}
    if args.command == "run":
        if not active:
            # All rows are terminal. Use the same atomic acknowledgement as collect.
            ack, _ = snapshot(db, folder, "run", set())
            data.update(collected_now=sum(r["new"] for r in ack), uncollected=0)
        elif data["state"] != "owner_unverified":
            data["timed_out"] = True
    return data


def operate(folder, args):
    require((folder / "state.db").is_file(), "unknown batch")
    db = connect(folder)
    cmd = args.command
    handle = event(folder, "control" if cmd == "cancel" else "result")
    try:
        if cmd in ("run", "summary"):
            return workflow(db, folder, args, handle)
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
    for cmd in ("run", "summary", "submit", "wait_any", "collect", "cancel", "recover", "_run"):
        p = commands.add_parser(cmd)
        p.add_argument("batch")
        if cmd in ("run", "summary"):
            p.add_argument("--results", action="store_true", help="include validated task results")
            if cmd == "run":
                p.add_argument("file", nargs="?", help="plan or - for stdin; omit to join an existing batch")
                p.add_argument("--timeout", type=int, help="limit client wait in seconds; jobs continue")
        elif cmd == "submit":
            p.add_argument("file", help="UTF-8 JSON plan or - for stdin")
            p.add_argument("--wait", action="store_true", help="also wait for the first event")
            p.set_defaults(ids=[])
        elif cmd == "cancel":
            p.add_argument("--all", action="store_true", help="cancel all queued or running tasks")
            p.add_argument("ids", nargs="*")
        elif cmd != "_run":
            p.add_argument("ids", nargs="+" if cmd == "collect" else "*")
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
    if args.command == "cancel":
        require(bool(args.all) != bool(args.ids), "specify task IDs or --all")
    if args.command in ("run", "submit", "wait_any"):
        require(args.timeout is None or 0 <= args.timeout <= 31536000, "invalid wait timeout")
    if args.command in ("submit", "wait_any"):
        require(0 <= args.merge_ms <= 60000, "invalid merge window")
    folder = ROOT.resolve() / ("b-" + name(args.batch))
    require(folder.resolve() == folder, "batch directory cannot be a link")
    if args.command == "_run":
        with (folder / "owner.lock").open("w+b") as lease:
            supervise(folder, lease)
        return
    data = {}
    if args.command == "submit" or (args.command == "run" and args.file is not None):
        raw = sys.stdin.buffer.read() if args.file == "-" else Path(args.file).read_bytes()
        data = submit(folder, plan(json.loads(raw.decode("utf-8-sig"))))
    if args.command == "submit" and args.wait:
        args.command = "wait_any"
    if args.command != "submit":
        data.update(operate(folder, args))
    print(json.dumps(dict(batch=args.batch, **data), separators=(",", ":")))
    if args.command == "run" and data["state"] != "succeeded":
        sys.exit(3 if data["active"] else 1)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error, RecursionError) as exc:
        sys.exit(f"runner: {exc}")
