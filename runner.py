"""Local Task Runner for Windows. Supervise one batch of commands per ID."""
import argparse
from collections import Counter
from concurrent.futures import Future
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
import threading
import time

if sys.platform != "win32" or sys.version_info < (3, 11) or sys.maxsize <= 2**32:
    sys.exit("Local Task Runner requires Windows and 64-bit Python 3.11+")

import winjob as win
import coordination
import display
import reporting
from history import age, check_encoding, history, meter_warning, record_usage, start_meter
from token_meter import ENCODINGS

HERE = Path(__file__).resolve().parent
INSTALLED = Path(__file__).name == "__main__.py"
ROOT = Path(os.getenv("LTR_HOME", HERE.parent / "state" if INSTALLED else HERE / ".ltr"))
ACTIVE = ("queued", "running", "checking")
VERSION = "1.3.0"
RESULT_KEY = re.compile(r"[a-zA-Z0-9_.-]{1,64}")
EVIDENCE = ("exit_code", "artifacts", "result", "business_checks")
CHECK_SLOTS = 2
MANAGED_ENV = {"TEMP", "TMP", "TMPDIR", "LTR_CANCEL_FILE", "LTR_CHECKPOINT"}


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


def input_digest(cwd, relative, stop=None):
    require(isinstance(relative, str) and relative and ":" not in relative
            and not Path(relative).anchor, "expected a relative input file")
    path = (cwd / relative).resolve()
    require(path.is_relative_to(cwd) and path.is_file(), f"missing or invalid input: {relative}")
    with path.open("rb") as source:
        digest = hashlib.sha256()
        while chunk := source.read(1024 * 1024):
            if stop is not None and stop.is_set():
                return None
            digest.update(chunk)
        return digest.hexdigest()


def plan(data):
    require(isinstance(data, dict) and set(data) <= {
        "tasks", "parallel", "memory_mb", "log_mb", "log_overflow", "reserve_mb",
        "project", "resource_group"}, "invalid plan keys")
    require(data.get("log_overflow", "truncate") in ("truncate", "terminate"), "invalid log_overflow")
    positive(data.setdefault("parallel", 2), 32)
    budget = positive(data.setdefault("memory_mb", 4096), 1048576)
    positive(data.setdefault("log_mb", 16), 1024)
    positive(data.setdefault("reserve_mb", 256), 1048576)
    if "project" in data:
        name(data["project"])
    if "resource_group" in data:
        name(data["resource_group"])
    limits = coordination.policy(ROOT, unique_fields)
    if limits:
        data["_limits"] = limits
    tasks = data["tasks"]
    require(isinstance(tasks, list) and 1 <= len(tasks) <= 256, "expected 1..256 tasks")
    ids = set()
    fresh = {}
    for t in tasks:
        require(isinstance(t, dict) and set(t) <= {
            "id", "argv", "cwd", "after", "timeout", "memory_mb", "artifacts", "decision_exit", "env",
            "result", "required_checks", "queue_timeout", "check_timeout", "fresh_artifacts",
            "inputs", "requires_env", "resources", "cpu_slots", "exclusive", "exclusive_cwd", "checkpoint"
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
            require(k.upper() not in MANAGED_ENV,
                    "temporary directories are managed; checkpoint variables are reserved")
        if env:
            t["env"] = {k.upper(): v for k, v in env.items()}
            require(len(t["env"]) == len(env), "duplicate case-insensitive environment names")
        required = t.get("requires_env", [])
        require(isinstance(required, list), "requires_env must be a list")
        for variable in required:
            require(isinstance(variable, str) and variable and "=" not in variable
                    and variable.upper() not in MANAGED_ENV
                    and t.get("env", {}).get(variable.upper(), os.environ.get(variable)),
                    f"missing required environment variable: {variable}")
        if "inputs" in t:
            inputs = t["inputs"]
            require(isinstance(inputs, (list, dict)) and inputs, "inputs must be a nonempty list or map")
            hashes = {}
            for relative in inputs:
                digest = input_digest(cwd, relative)
                require(relative not in hashes, "duplicate input")
                if isinstance(inputs, dict):
                    require(digest == inputs[relative], f"input digest mismatch: {relative}")
                hashes[relative] = digest
            t["inputs"] = hashes
        argv[0] = executable(argv[0], cwd, t.get("env", {}))
        require(len(subprocess.list2cmdline(argv).encode("utf-16-le")) < 65534,
                "command exceeds the Windows command line limit")
        t["cwd"] = str(cwd)
        positive(t.setdefault("memory_mb", min(2048, budget)), budget)
        coordination.demand(t, data.get("resource_group"), limits)
        positive(t.setdefault("timeout", 86400), 31536000)
        for field in ("queue_timeout", "check_timeout"):
            if field in t:
                positive(t[field], 31536000)
        require(type(t.get("fresh_artifacts", False)) is bool, "fresh_artifacts must be boolean")
        if "decision_exit" in t:
            positive(t["decision_exit"], 255)
        outputs = t.setdefault("artifacts", {})
        require(isinstance(outputs, dict), "artifacts maps relative paths to SHA256 or null")
        for path, digest in outputs.items():
            require(path and not Path(path).anchor and (cwd / path).resolve().is_relative_to(cwd),
                    "output outside working directory")
            require(digest is None or re.fullmatch("[0-9a-f]{64}", digest), "invalid SHA256")
            if t.get("fresh_artifacts"):
                output = (cwd / path).resolve()
                require(output not in fresh, "tasks must have distinct fresh outputs")
                fresh[output] = key
        if "checkpoint" in t:
            checkpoint = report_path(t, "checkpoint")
            require(checkpoint not in fresh, "checkpoint path is already reserved")
            fresh[checkpoint] = key
        if "required_checks" in t:
            keys = t["required_checks"]
            require("result" in t and isinstance(keys, list) and 1 <= len(keys) <= 128
                    and all(isinstance(k, str) and RESULT_KEY.fullmatch(k) for k in keys)
                    and len(set(keys)) == len(keys),
                    "required_checks needs result and 1..128 distinct check names")
        if "result" in t:
            file = report_path(t)
            require(file not in fresh or (fresh[file] == key and
                    ("checkpoint" not in t or file != report_path(t, "checkpoint"))),
                    "tasks must have distinct result files")
            fresh[file] = key
    return data


def preflight(task, stop=None):
    """Check mutable launch conditions, separately from the idempotent plan hash."""
    for path, expected in task.get("inputs", {}).items():
        try:
            if input_digest(Path(task["cwd"]), path, stop) != expected:
                return "input_changed", dict(error="input_digest_mismatch", input=path)
        except (ValueError, OSError, RuntimeError):
            return "input_changed", dict(error="input_unavailable", input=path)
    if "checkpoint" in task:
        try:
            report_path(task, "checkpoint").lstat()
        except FileNotFoundError:
            pass
        except (OSError, RuntimeError, ValueError):
            return "invalid_checkpoint", dict(error="unsafe_checkpoint")
        else:
            return "invalid_checkpoint", dict(error="checkpoint_already_exists")
    if "result" in task:
        try:
            report_path(task).lstat()
        except FileNotFoundError:
            pass
        except (OSError, RuntimeError, ValueError):
            return "invalid_result", dict(error="unsafe_result_path")
        else:
            return "invalid_result", dict(error="result_already_exists")
    if task.get("fresh_artifacts"):
        for path in task["artifacts"]:
            if stop is not None and stop.is_set():
                return "cancelled", {}
            try:
                (Path(task["cwd"]) / path).lstat()
            except FileNotFoundError:
                continue
            except OSError:
                return "invalid_artifact", dict(error="artifact_io_error", artifact=path)
            return "invalid_artifact", dict(error="artifact_already_exists", artifact=path)


def connect(folder, *, readonly=False):
    path = folder / "state.db"
    db = sqlite3.connect(path.as_uri() + "?mode=ro" if readonly else path, uri=readonly,
                         timeout=0 if readonly else 15, isolation_level=None)
    db.row_factory = sqlite3.Row
    if not readonly:
        db.execute("PRAGMA synchronous=FULL")
    db.execute("PRAGMA temp_store=MEMORY")
    return db


def event(folder, kind):
    key = hashlib.sha256(str(folder).lower().encode()).hexdigest()
    return win.check(win.create_event(None, False, False, "Local\\ltr-" + key + kind))


def submit(folder, spec, encoding=None):
    raw = json.dumps(spec, sort_keys=True).encode()
    fingerprint = hashlib.sha256(raw).hexdigest()
    folder.mkdir(parents=True, exist_ok=True)
    with closing(connect(folder)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS owner (
            fingerprint TEXT, pid INTEGER, born INTEGER, started REAL,
            start_tick REAL, wall_seconds REAL, project TEXT)""")
        old = db.execute("SELECT * FROM owner").fetchone()
        if old:
            if old["fingerprint"] != fingerprint and any("inputs" in t for t in spec["tasks"]):
                for row in db.execute("SELECT * FROM task"):
                    prior = dict(row).get("input_hashes")
                    current = next((t.get("inputs") for t in spec["tasks"] if t["id"] == row["id"]), None)
                    if prior and json.loads(prior) != current:
                        raise ValueError(f"{row['id']}: inputs changed; use a fresh batch ID")
            require(old["fingerprint"] == fingerprint, "batch ID already bound to another plan")
            if encoding:
                check_encoding(folder, encoding)
            return {"duplicate": True, "pid": old["pid"]}
        db.execute("""CREATE TABLE task (
            id TEXT PRIMARY KEY, state TEXT, detail TEXT DEFAULT '{}',
            cancelled INTEGER DEFAULT 0, ended REAL, received REAL, consumed REAL,
            input_hashes TEXT, grace INTEGER DEFAULT 0)""")
        db.executemany("INSERT INTO task(id,state,input_hashes) VALUES (?,'queued',?)",
                       [(t["id"], json.dumps(t["inputs"]) if "inputs" in t else None)
                        for t in spec["tasks"]])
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
        start_meter(folder, spec["tasks"], encoding)
        db.execute("INSERT INTO owner VALUES (?,?,?,?,?,NULL,?)",
                   (fingerprint, child.pid, born, time.time(), time.monotonic(), spec.get("project")))
    return {"duplicate": False, "pid": child.pid}


def artifact_error(task, stop):
    cwd = Path(task["cwd"])
    for path, expected in task["artifacts"].items():
        try:
            file = (cwd / path).resolve()
            if not file.is_relative_to(cwd) or not file.is_file():
                return dict(error="missing_or_invalid_file", artifact=path)
            if expected is None:
                if not file.stat().st_size:
                    return dict(error="empty_file", artifact=path)
            else:
                digest = hashlib.sha256()
                with file.open("rb") as data:
                    while chunk := data.read(1024 * 1024):
                        if stop.is_set():
                            return
                        digest.update(chunk)
                if digest.hexdigest() != expected:
                    return dict(error="digest_mismatch", artifact=path)
        except (OSError, RuntimeError):
            return dict(error="artifact_io_error", artifact=path)


def report_path(task, field="result"):
    cwd = Path(task["cwd"])
    rel = task[field]
    require(isinstance(rel, str) and rel and ":" not in rel and not Path(rel).anchor,
            "result must be a relative path")
    path = cwd / rel
    require(path.resolve() == path and path != cwd and path.is_relative_to(cwd),
            "use a result path inside cwd without links or ..")
    return path


def unique_fields(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON field")
    return obj


class CheckFailure(ValueError):
    """A required check was absent or a reported check did not pass."""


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
            RESULT_KEY.fullmatch(k) for k in data), "invalid result fields")
        if key == "metrics":
            require(all(type(v) in (int, float) and math.isfinite(v) for v in data.values()),
                    "expected finite numeric metrics")
        else:
            if not all(v is True for v in data.values()):
                raise CheckFailure("result check failed")
            if not data.keys() >= set(task.get("required_checks", ())):
                raise CheckFailure("missing required check")
    outputs = doc.get("artifacts", [])
    require(isinstance(outputs, list) and all(isinstance(p, str) and p in task["artifacts"]
            for p in outputs) and len(outputs) == len(set(outputs)), "undeclared result artifact")
    return doc


def retained_temp(folder, key):
    tmp = folder / ("t-" + key) / "tmp"
    try:
        tmp.lstat()
    except FileNotFoundError:
        return False
    except OSError:
        pass
    return True


def finalize(task, tmp, result, stop):
    """Only the supervisor commits results. A late worker cannot change a terminal state."""
    detail = {}
    try:
        if tmp.resolve() != tmp or tmp.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            detail["temp_retained"] = True
        else:
            shutil.rmtree(tmp)
    except FileNotFoundError:
        if tmp.exists():
            detail["temp_retained"] = True
    except (OSError, RuntimeError):
        detail["temp_retained"] = True
    if result == "cancelled" and "checkpoint" in task and not stop.is_set():
        try:
            path = report_path(task, "checkpoint")
            entry = path.lstat()
            if (not stat.S_ISREG(entry.st_mode) or entry.st_nlink != 1 or not entry.st_size
                    or entry.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                raise ValueError("invalid checkpoint")
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            detail["checkpoint"] = dict(path=str(path), bytes=entry.st_size, sha256=digest)
        except (OSError, ValueError, RuntimeError):
            detail["checkpoint_error"] = "missing_or_invalid"
    if result == "succeeded" and not stop.is_set():
        error = artifact_error(task, stop)
        if error:
            return "invalid_artifact", {**detail, **error}
        if "result" in task and not stop.is_set():
            try:
                detail["result"] = read_result(task)
            except (ValueError, OSError, RuntimeError, OverflowError) as exc:
                if isinstance(exc, CheckFailure):
                    detail["checks_failed"] = True
                detail["error"] = (str(exc) if type(exc) in (ValueError, CheckFailure)
                                   else "unreadable_or_invalid_json")
                return "invalid_result", detail
    return result, detail


class Check(threading.Thread):
    """Bound the supervisor's wait even if a filesystem call never returns."""
    def __init__(self, folder, task, tmp, outcome):
        super().__init__(daemon=True)
        self.folder = folder
        self.task = task
        self.tmp = tmp
        self.outcome = outcome
        self.stop = threading.Event()
        self.result = Future()
        self.deadline = time.monotonic() + task.get("check_timeout", 3600)

    def unavailable(self, reason):
        if self.outcome is None:
            return "check_unavailable", dict(error=reason)
        outcome = "check_unavailable" if self.outcome == "succeeded" else self.outcome
        return outcome, dict(temp_unverified=True, error=reason)

    def run(self):
        try:
            if self.outcome is None:
                result, detail = preflight(self.task, self.stop) or (None, {})
            else:
                result, detail = finalize(self.task, self.tmp, self.outcome, self.stop)
            if time.monotonic() >= self.deadline:
                result, detail = "check_timeout", {"temp_unverified": self.tmp is not None}
        except Exception as exc:
            # Isolate a failed worker. The task cannot be certified as successful.
            print(f"check {self.task['id']}: {exc!r}", file=sys.stderr, flush=True)
            result, detail = self.unavailable("check_error:" + type(exc).__name__)
        self.result.set_result((result, detail))
        # This is only a hint. The periodic control check sees the completed
        # future even if the event cannot be opened or signalled.
        try:
            handle = event(self.folder, "control")
            try:
                win.check(win.signal(handle))
            finally:
                win.close(handle)
        except OSError as exc:
            print(f"check notification: {exc!r}", file=sys.stderr, flush=True)


def outcome(task, job, code):
    if job.reason or job.problem:
        return job.reason or job.problem
    if code == task.get("decision_exit"):
        return "needs_input"
    return "failed" if code else "succeeded"


def verification(task, state, detail):
    """Describe only evidence that survived finalization and cancellation."""
    code = detail.get("exit_code")
    artifacts = "unverified" if task["artifacts"] else "not_declared"
    report = checks = "unverified" if "result" in task else "not_declared"
    if state == "invalid_artifact":
        artifacts = "failed"
    elif task["artifacts"] and code == 0 and state in ("succeeded", "invalid_result"):
        artifacts = "passed"
    if state == "invalid_result":
        report = "failed"
        if detail.get("checks_failed"):
            checks = "failed"
    elif state == "succeeded" and "result" in detail:
        report = "passed"
        checks = "not_declared"
        if detail["result"].get("checks"):
            checks = "passed" if "required_checks" in task else "reported_only"
    return dict(exit_code="unverified" if code is None else "passed" if code == 0 else "failed",
                artifacts=artifacts, result=report, business_checks=checks)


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
    pool = coordination.Pool(folder, spec.get("_limits", {}))
    demands = {k: coordination.demand(t, spec.get("resource_group"), pool.limits)
               for k, t in tasks.items()}
    state = dict.fromkeys(tasks, "queued")
    jobs = {}
    checks = {}
    workers = []
    probes = {}
    probe_workers = []
    started = owner["start_tick"]
    stalled_since = None
    probe_stalled_since = None
    queue_deadlines = {k: started + t["queue_timeout"] for k, t in tasks.items()
                       if "queue_timeout" in t}
    volumes = {key: Path(t["cwd"]).anchor for key, t in tasks.items()}
    reserve = spec["reserve_mb"] * win.MIB

    def finish(key, outcome, **detail):
        if key in probes:
            probes.pop(key).stop.set()
        if outcome in ("launch_error", "cleanup_error") and retained_temp(folder, key):
            detail["temp_retained"] = True
        with db:
            db.execute("BEGIN IMMEDIATE")
            # A guard failure can leave the ledger queued even though the process
            # already ran. A later cancel must never hide uncertain cleanup.
            if outcome != "cleanup_error" and state[key] in ("queued", "checking"):
                # Serialize terminal writes with cancel, including a preflight failure.
                request = db.execute("SELECT cancelled FROM task WHERE id=?", (key,)).fetchone()[0]
                if request == 2 or (request and state[key] == "queued"):
                    outcome = "cancelled"
                    detail.pop("result", None)
            detail["verification"] = verification(tasks[key], outcome, detail)
            detail.pop("checks_failed", None)
            db.execute("UPDATE task SET state=?,detail=?,ended=? WHERE id=?",
                       (outcome, json.dumps(detail), time.time(), key))
            if all(k == key or s not in ACTIVE for k, s in state.items()):
                db.execute("UPDATE owner SET wall_seconds=?", (time.monotonic() - started,))
        state[key] = outcome
        pool.release(key)
        win.check(win.signal(wake))

    def reconcile_checks():
        nonlocal stalled_since
        workers[:] = [w for w in workers if not w.result.done()]
        for key, (check, stats) in list(checks.items()):
            if check.result.done():
                result, detail = check.result.result()
                stats.update(detail)
            elif cancelled.get(key) == 2 or time.monotonic() >= check.deadline:
                check.stop.set()
                result = "cancelled" if cancelled.get(key) == 2 else "check_timeout"
                stats["temp_unverified"] = True
            else:
                if check.ident is not None or len(workers) >= CHECK_SLOTS:
                    continue
                try:
                    check.start()
                except (RuntimeError, OSError) as exc:
                    result, detail = check.unavailable("check_start_error:" + type(exc).__name__)
                    stats.update(detail)
                else:
                    workers.append(check)
                    continue
            finish(key, result, **stats)
            del checks[key]

        # A timed-out thread may still be inside a filesystem call. Give cooperative
        # cancellation one control interval to drain without creating extra threads.
        if len(workers) < CHECK_SLOTS or not all(w.stop.is_set() for w in workers):
            stalled_since = None
            return
        if stalled_since is None:
            stalled_since = time.monotonic()
        if time.monotonic() - stalled_since < 1:
            return
        for key, (check, stats) in list(checks.items()):
            # Both worker slots are abandoned. These checks have never started.
            result, detail = check.unavailable("check_workers_unavailable")
            finish(key, result, **stats, **detail)
            del checks[key]

    def supervise_running():
        for key, job in list(jobs.items()):
            try:
                if job.deadline is None:
                    reason = None
                    if not win.wait([job.process], 0):
                        if key in cancelled and grace[key] <= time.monotonic():
                            reason = "cancelled"
                        elif low or volumes[key] in full:
                            reason = "disk_limit"
                        elif job.problem:
                            reason = job.problem
                        elif key in cancelled and (job.grace_until is None or grace[key] < job.grace_until):
                            try:
                                job.request_stop(grace[key])
                            except OSError:
                                reason = "cancelled"
                            else:
                                continue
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
            stats.update(pid=job.pid, born=job.created, queue_seconds=job.queue_seconds)
            result = outcome(tasks[key], job, stats["exit_code"])
            state[key] = "checking"
            db.execute("UPDATE task SET state='checking',detail=? WHERE id=?",
                       (json.dumps(stats), key))
            checks[key] = Check(folder, tasks[key], job.tmp, result), stats

    def launch_ready(key, task, deadline):
        # Serialize cancellation with process creation. Publish running and PID together.
        with db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT cancelled FROM task WHERE id=?", (key,)).fetchone()[0]:
                return "cancelled", {}
            now = time.monotonic()
            if now >= deadline:
                return "queue_timeout", dict(queue_seconds=round(now - started, 3))
            try:
                dest = folder / ("t-" + key)
                dest.mkdir()
                job = win.Job(task, dest, spec["log_mb"] * win.MIB,
                              spec.get("log_overflow", "truncate"), deadline)
            except win.JobStartError as exc:
                if exc.pid is None:
                    return "launch_error", dict(error=str(exc))
                return "cleanup_error", dict(error=str(exc), pid=exc.pid, born=exc.born,
                                             temp_unverified=True)
            except win.QueueExpired:
                detail = dict(queue_seconds=round(time.monotonic() - started, 3))
                try:
                    (dest / "tmp").rmdir()
                except OSError:
                    detail["temp_retained"] = True
                return "queue_timeout", detail
            except OSError as exc:
                return "launch_error", dict(error=getattr(exc, "winerror", None) or exc.errno)
            queued = round(job.started - started, 3)
            job.queue_seconds = queued
            jobs[key] = job
            detail = dict(pid=job.pid, born=job.created, queue_seconds=queued)
            db.execute("UPDATE task SET state='running',detail=? WHERE id=?",
                       (json.dumps(detail), key))

    def dispatch_ready():
        nonlocal probe_stalled_since
        probe_workers[:] = [w for w in probe_workers if not w.result.done()]
        if len(probe_workers) < CHECK_SLOTS or not all(w.stop.is_set() for w in probe_workers):
            probe_stalled_since = None
        elif probe_stalled_since is None:
            probe_stalled_since = time.monotonic()
        for key, task in tasks.items():
            if state[key] != "queued":
                continue
            if key in cancelled or low or volumes[key] in full:
                finish(key, "cancelled" if key in cancelled else "disk_limit")
                continue
            deadline = queue_deadlines.get(key, math.inf)
            if time.monotonic() >= deadline:
                finish(key, "queue_timeout", queue_seconds=round(time.monotonic() - started, 3))
                continue
            deps = [state[d] for d in task["after"]]
            if any(s not in (*ACTIVE, "succeeded") for s in deps):
                finish(key, "blocked")
                continue
            if any(s in ACTIVE for s in deps):
                continue
            if key not in probes:
                if len(jobs) + len(probes) >= spec["parallel"]:
                    continue
                used = sum(tasks[k]["memory_mb"] for k in (*jobs, *probes))
                if used + task["memory_mb"] > spec["memory_mb"]:
                    continue
            if stalled_since is not None:
                if time.monotonic() - stalled_since >= 1:
                    finish(key, "check_unavailable", error="check_workers_unavailable")
                continue
            # File probes run outside both the launch transaction and the scheduler.
            # Keep reservations until checking ends, including any preflight wait.
            if key in probes:
                probe = probes[key]
                if time.monotonic() >= probe.deadline:
                    finish(key, "check_timeout", error="preflight_timeout")
                    continue
                if not probe.result.done():
                    continue
                result, detail = probes.pop(key).result.result()
                if result:
                    finish(key, result, **detail)
                    continue
            else:
                needed = any(task.get(k) for k in ("result", "fresh_artifacts", "inputs", "checkpoint"))
                if needed and len(probe_workers) >= CHECK_SLOTS:
                    if probe_stalled_since is not None and time.monotonic() - probe_stalled_since >= 1:
                        finish(key, "check_unavailable", error="preflight_workers_unavailable")
                    continue
                if not pool.acquire(key, demands[key]):
                    continue
                if needed:
                    probe = Check(folder, task, None, None)
                    try:
                        probe.start()
                    except (RuntimeError, OSError):
                        finish(key, "check_unavailable", error="preflight_start_error")
                        continue
                    probes[key] = probe
                    probe_workers.append(probe)
                    continue
            error = launch_ready(key, task, deadline)
            if error:
                finish(key, error[0], **error[1])
                continue
            state[key] = "running"

    def wait_for_event():
        running = [j.process for j in jobs.values() if j.deadline is None]
        deadlines = [c.deadline for c, _ in checks.values()]
        deadlines.extend(c.deadline for c in probes.values() if not c.result.done())
        deadlines.extend(d for k, d in queue_deadlines.items() if state[k] == "queued")
        delay = 0.02 if len(running) != len(jobs) else 1
        if deadlines:
            delay = min(delay, max(0, min(deadlines) - time.monotonic()))
        win.wait([control, *running], math.ceil(delay * 1000))

    try:
        while any(s in ACTIVE for s in state.values()):
            pool.retry_releases()
            requests = list(db.execute("SELECT id,cancelled,grace FROM task WHERE cancelled"))
            cancelled = {k: n for k, n, _ in requests}
            grace = {k: until for k, _, until in requests}
            low = shutil.disk_usage(folder).free < reserve
            full = set()
            for volume in {volumes[k] for k, s in state.items() if s in ("queued", "running")}:
                try:
                    if shutil.disk_usage(volume).free < reserve:
                        full.add(volume)
                except OSError:
                    full.add(volume)
            supervise_running()
            reconcile_checks()
            dispatch_ready()
            if jobs or checks or "queued" in state.values():
                wait_for_event()
    finally:
        for job in jobs.values():
            job.close()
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


def task_info(r, folder, alive, include_results=False):
    key = r["id"]
    item = dict(r)
    detail = json.loads(item.pop("detail"))
    require(isinstance(detail, dict) and item.keys().isdisjoint(detail), "invalid task detail")
    item.update(detail)
    hashes = item.pop("input_hashes", None)
    if hashes:
        item["inputs"] = json.loads(hashes)
    if "verification" not in item:
        # Old batches and interrupted jobs do not retain the original plan.
        status = "pending" if item["ended"] is None else "unknown"
        item["verification"] = dict.fromkeys(EVIDENCE, status)
        if "exit_code" in item:
            item["verification"]["exit_code"] = "passed" if item["exit_code"] == 0 else "failed"
    if not include_results:
        item.pop("result", None)
    if "pid" in item:
        for stream in ("stdout", "stderr"):
            item[stream + "_log"] = str(folder / ("t-" + key) / (stream + ".log"))
    if alive is None and r["ended"] is None:
        item["owner_unverified"] = True
    item["cancelled"] = int(bool(r["cancelled"]))
    return item


def record_delivery(db, command, item, grace=0):
    key = item["id"]
    if command == "cancel" and item["state"] in ACTIVE:
        # Preserve an on-time exit even if a late process cancel arrived.
        value = 2 if item["state"] == "checking" else 1
        if "grace" in item:
            until = time.monotonic() + grace if grace and item["state"] == "running" else 0
            if item["cancelled"]:
                until = min(item["grace"], until)
            db.execute("UPDATE task SET cancelled=?,grace=? WHERE id=?", (value, until, key))
            item["grace"] = until
        else:
            require(not grace, "this batch predates graceful cancellation")
            db.execute("UPDATE task SET cancelled=? WHERE id=?", (value, key))
        item["cancelled"] = 1
    if command in ("wait_any", "run", "collect") and not item["received"] and not item["consumed"]:
        item["received"] = time.time()
        db.execute("UPDATE task SET received=? WHERE id=?", (item["received"], key))
    if command in ("run", "collect"):
        require(item["ended"], "cannot collect active task")
        item["new"] = not item["consumed"]
        if item["new"]:
            item["consumed"] = time.time()
            db.execute("UPDATE task SET consumed=? WHERE id=?", (item["consumed"], key))


def interrupt_unfinished(db, folder):
    for row in list(db.execute("SELECT id,detail FROM task WHERE ended IS NULL")):
        detail = json.loads(row["detail"])
        if retained_temp(folder, row["id"]):
            detail["temp_retained"] = True
        db.execute("UPDATE task SET state='interrupted',detail=?,ended=? WHERE id=?",
                   (json.dumps(detail), time.time(), row["id"]))


def snapshot(db, folder, command, ids, *, include_results=False, grace=0):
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
            interrupt_unfinished(db, folder)
        if write:
            rows = list(db.execute(query))
        result = []
        for r in rows:
            key = r["id"]
            if ids and key not in ids:
                continue
            if command == "wait_any" and (not r["ended"] or r["consumed"]):
                continue
            item = task_info(r, folder, alive, include_results)
            record_delivery(db, command, item, grace)
            item.pop("grace", None)
            result.append(item)
        active = any(not r["ended"] and (not ids or r["id"] in ids) for r in rows)
        if command == "wait_any" and active and not result:
            require(alive is not None, "supervisor not verifiable; use recover with the submitting account")
        return result, active


def batch_status(rows, active):
    counts = Counter(r["state"] for r in rows)
    if any(r.get("owner_unverified") for r in rows):
        state = "owner_unverified"
    elif active:
        state = "running"
    elif any(k in counts for k in ("cleanup_error", "interrupted")):
        state = "interrupted"
    elif "needs_input" in counts:
        state = "needs_input"
    else:
        state = "succeeded" if counts["succeeded"] == len(rows) else "failed"
    return dict(state=state, total=len(rows), counts=dict(counts), active=active,
                uncollected=sum(bool(r["ended"] and not r["consumed"]) for r in rows),
                truncated=sum(bool(r.get("stdout_truncated") or r.get("stderr_truncated"))
                              for r in rows),
                temp_retained=sum(bool(r.get("temp_retained")) for r in rows),
                temp_unverified=sum(bool(r.get("temp_unverified")) for r in rows))


def batch_elapsed(owner, active, ended):
    if "start_tick" in owner:
        # Monotonic ticks are comparable only during the lifetime of this supervisor.
        if active:
            elapsed = time.monotonic() - owner["start_tick"]
            return elapsed if elapsed >= 0 else None
        return owner["wall_seconds"]
    started = owner.get("started")
    end = time.time() if active else ended
    return end - started if started and end >= started else None


def summarize(db, rows, active):
    pending = [r["id"] for r in rows if r["ended"] is None]
    failed = [r for r in rows if r["ended"] and r["state"] != "succeeded"]
    owner = dict(db.execute("SELECT * FROM owner").fetchone())
    elapsed = batch_elapsed(owner, active, None if active else max(r["ended"] for r in rows))
    resources = dict(wall_seconds=round(elapsed, 3) if elapsed is not None else None,
                     cpu_ms=round(sum(r.get("cpu_ms", 0) for r in rows), 2),
                     max_task_peak_bytes=max(r.get("peak_bytes", 0) for r in rows),
                     measured_tasks=sum("cpu_ms" in r for r in rows))
    fields = ("id", "state", "exit_code", "error", "artifact", "input", "stdout_log", "stderr_log")
    failures = sorted(failed, key=lambda r: r["state"] == "blocked")
    summary = batch_status(rows, active)
    summary["verification"] = {key: dict(Counter(r["verification"][key] for r in rows))
                               for key in EVIDENCE}
    summary.update(pending=pending[:8], resources=resources,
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
            rows, _ = snapshot(db, folder, cmd, set(args.ids), grace=getattr(args, "grace", 0))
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


def read_batch(folder, cutoff=None):
    with closing(connect(folder, readonly=True)) as db:
        db.execute("BEGIN")
        owner = db.execute("SELECT * FROM owner").fetchone()
        require(owner, "missing owner")
        owner = dict(owner)
        started = owner.get("started")
        require(started is None or (type(started) in (int, float) and math.isfinite(started)
                                    and started > 0), "invalid registration time")
        if cutoff is not None and (started is None or started < cutoff):
            return None
        rows = list(db.execute("SELECT * FROM task"))
        require(rows, "incomplete batch")
        active = any(r["ended"] is None for r in rows)
        alive = owner_alive(db, folder) if active else True
        tasks = [task_info(r, folder, alive) for r in rows]
        for task in tasks:
            name(task["id"])
            require(isinstance(task["state"], str) and
                    (task["state"] in ACTIVE) == (task["ended"] is None), "invalid state")
            for key in ("ended", "received", "consumed", "seconds", "cpu_ms", "queue_seconds",
                        "stdout_bytes", "stderr_bytes", "peak_bytes"):
                if key in task and (key not in ("ended", "received", "consumed") or task[key] is not None):
                    value = task[key]
                    require(type(value) in (int, float) and math.isfinite(value)
                            and value >= 0, "invalid task measurement")
        summary = batch_status(tasks, active)
        if alive is False:
            summary["state"] = "unrecovered"
        summary.update(batch=folder.name[2:], started=started,
                       project=name(owner["project"]) if owner.get("project") else None,
                       ended=None if active else max(t["ended"] for t in tasks))
        summary["wall_seconds"] = (batch_elapsed(owner, active, summary["ended"])
                                   if alive else None)
        elapsed = summary["wall_seconds"]
        require(elapsed is None or (type(elapsed) in (int, float) and math.isfinite(elapsed)
                                    and elapsed >= 0), "invalid batch duration")
        return summary, tasks


def load_plan(file):
    raw = sys.stdin.buffer.read() if file == "-" else Path(file).read_bytes()
    return plan(json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields))


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def main():
    parser = Parser(prog="ltr" if INSTALLED else None, description=__doc__, allow_abbrev=False,
                    epilog="Use COMMAND --help for details. Reports use text in a terminal and "
                           "JSON in pipes. Override with COMMAND --format text or --format json.")
    parser.add_argument("--version", action="version", version="ltr " + VERSION)
    parser.add_argument("--home", action="store_true", help="print the absolute state directory")
    commands = parser.add_subparsers(dest="command", title="commands", metavar="COMMAND")

    def add_command(name, description):
        # Preserve the original option abbreviations on reporting commands.
        abbreviate = name in ("validate", "list", "stats", "usage", "logs", "gain")
        p = commands.add_parser(name, allow_abbrev=abbreviate, help=description, description=description)
        display.add_format(p)
        return p

    init = add_command("init", "Install or refresh global Codex instructions")
    init.add_argument("--global", action="store_true", help="user scope (always global)")
    mode = init.add_mutually_exclusive_group()
    mode.add_argument("--check", dest="action", action="store_const", const="check", help="verify without writing")
    mode.add_argument("--remove", dest="action", action="store_const", const="uninstall", help="remove the LTR block")
    init.set_defaults(action="install")
    add_command("validate", "Check a plan without launching tasks").add_argument("file", help="plan or - for stdin")
    listing = add_command("list", "List batches, most recent first")
    listing.add_argument("--active", action="store_true", help="show only unfinished batches")
    listing.add_argument("--limit", type=int, default=20, help="maximum rows (default 20)")
    stats = add_command("stats", "Summarize task outcomes, timings and resource use")
    stats.add_argument("--since", type=age, metavar="AGE", help="registration window, e.g. 12h or 7d")
    add_command("usage", "Compare exported baseline and LTR token counts").add_argument("file", type=Path, help="response JSONL")
    logs = add_command("logs", "Read a bounded excerpt of untrusted task output")
    logs.add_argument("batch")
    logs.add_argument("task", type=name)
    side = logs.add_mutually_exclusive_group()
    side.add_argument("--head", type=int, metavar="N", help="first N matching lines")
    side.add_argument("--tail", type=int, metavar="N", help="last N matching lines (default 50)")
    logs.add_argument("--match", help="literal substring")
    logs.add_argument("--stderr", action="store_true", help="read stderr instead of stdout")
    logs.add_argument("--max-tokens", type=int, default=4096, help="excerpt budget (512..65536, default 4096)")
    gain = add_command("gain", "Estimate token savings from captured output and CLI replies")
    listing.add_argument("--project", type=name, help="filter by project ID")
    for report in (stats, gain):
        report.add_argument("--project", type=name, help="filter by project ID")
        report.add_argument("--daily", action="store_true", help="group by UTC registration date")
        report.add_argument("--by-project", action="store_true", help="group by project")
    scope = gain.add_mutually_exclusive_group()
    scope.add_argument("--since", type=age, metavar="AGE", help="registration window, e.g. 12h or 7d")
    scope.add_argument("--batch", type=name, help="show one batch with task details")
    gain.add_argument("--encoding", choices=ENCODINGS, help="only batches metered with this encoding")
    gain.add_argument("--poll-seconds", type=int, help="hypothetical polling interval, requires --tokens-per-poll")
    gain.add_argument("--tokens-per-poll", type=int, help="cost of each hypothetical poll, requires --poll-seconds")
    prune = add_command("prune", "Preview log retention or delete eligible logs")
    prune.add_argument("--older-than", type=age, required=True, metavar="AGE", help="time since completion, e.g. 30d")
    prune.add_argument("--dry-run", action="store_true", help="preview only, even with --logs-only")
    prune.add_argument("--logs-only", action="store_true", help="delete eligible stdout and stderr logs")
    workflows = {
        "run": "Submit or rejoin a batch, wait and collect all results",
        "summary": "Show batch progress and checks without collecting",
        "submit": "Start a batch in the background",
        "wait_any": "Wait for uncollected results from any selected task",
        "collect": "Acknowledge completed tasks by ID",
        "cancel": "Request cancellation, then use recover to confirm",
        "recover": "Inspect task state and evidence without collecting",
    }
    for cmd, description in workflows.items():
        p = add_command(cmd, description)
        p.add_argument("batch")
        if cmd in ("run", "submit"):
            p.add_argument("--encoding", choices=ENCODINGS, help="opt into token counting for a new batch")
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
            p.add_argument("--all", action="store_true", help="cancel the entire batch")
            p.add_argument("--grace", type=int, default=0, help="seconds to allow a cooperative checkpoint")
            p.add_argument("ids", nargs="*", metavar="ID", help="task IDs unless using --all")
        else:
            p.add_argument("ids", nargs="+" if cmd == "collect" else "*", metavar="ID",
                           help="task IDs" if cmd == "collect" else "task IDs (default all)")
        if cmd in ("wait_any", "submit"):
            p.add_argument("--timeout", type=int, help="limit client wait in seconds")
            p.add_argument("--merge-ms", type=int, default=200, help="group completions within N ms (default 200)")
    commands.add_parser("_run", allow_abbrev=False).add_argument("batch")
    args = parser.parse_args()
    require(ROOT.is_absolute(), "LTR_HOME must be an absolute path")
    if args.home:
        require(not args.command, "use --home on its own")
        print(ROOT.resolve())
        return
    if not args.command:
        parser.error("specify a command, or use --help")
    if args.command == "init":
        import guidance
        print(display.render(args, guidance.init(args.action)))
        return
    if args.command == "usage":
        print(display.render(args, reporting.usage(args.file, unique_fields)))
        return
    if args.command == "validate":
        spec = load_plan(args.file)
        for task in spec["tasks"]:
            error = preflight(task)
            if error:
                raise ValueError(f"{task['id']}: {error[1]['error']}")
        inputs = {t["id"]: t["inputs"] for t in spec["tasks"] if "inputs" in t}
        print(display.render(args, dict(valid=True, tasks=len(spec["tasks"]), parallel=spec["parallel"], inputs=inputs)))
        return
    if args.command == "gain":
        if args.poll_seconds is not None or args.tokens_per_poll is not None:
            positive(args.poll_seconds, 31536000)
            positive(args.tokens_per_poll, 100000000)
        if args.batch:
            require((ROOT / ("b-" + args.batch) / "state.db").is_file(), "unknown batch")
    if args.command in ("list", "prune", "stats", "gain"):
        if args.command == "list":
            positive(args.limit, 10000)
        print(display.render(args, history(ROOT.resolve(), args, read_batch)))
        return
    if args.command == "cancel":
        require(bool(args.all) != bool(args.ids), "specify task IDs or --all")
        require(0 <= args.grace <= 3600, "grace must be between 0 and 3600 seconds")
    if args.command == "run" and args.encoding is not None:
        require(args.file is not None, "select --encoding at submission, not when rejoining")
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
        data = submit(folder, load_plan(args.file), args.encoding)
    command = args.command
    if command == "submit" and args.wait:
        command = "submit --wait"
        args.command = "wait_any"
    wait_ms = 0
    if command == "logs":
        require((folder / "state.db").is_file(), "unknown batch")
        with closing(connect(folder, readonly=True)) as db:
            require(db.execute("SELECT 1 FROM task WHERE id=?", (args.task,)).fetchone(), "unknown task")
        data.update(reporting.logs(folder, args))
    elif args.command != "submit":
        start = time.monotonic()
        data.update(operate(folder, args))
        if args.command in ("run", "wait_any"):
            wait_ms = round((time.monotonic() - start) * 1000)
    line = display.render(args, dict(batch=args.batch, **data))
    try:
        # Count the selected payload, excluding shell framing.
        record_usage(folder, command, line, wait_ms)
    except (OSError, sqlite3.Error):
        meter_warning(folder)
    print(line)
    if args.command == "run" and data["state"] != "succeeded":
        sys.exit(3 if data["active"] else 1)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error, RuntimeError) as exc:
        sys.exit(json.dumps(dict(error=type(exc).__name__, message=str(exc)), separators=(",", ":")))
