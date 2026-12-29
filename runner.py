"""Local Task Runner for Windows. Supervise one batch of commands per ID."""
import sys

VERSION = "1.3.2"

if sys.platform != "win32" or sys.version_info < (3, 11) or sys.maxsize <= 2**32:
    sys.exit("Local Task Runner requires Windows and 64-bit Python 3.11+")
if __name__ == "__main__" and sys.argv[1:] == ["--version"]:
    print("ltr " + VERSION)
    sys.exit(0)

import argparse
from collections import Counter
from concurrent.futures import Future
from contextlib import closing, contextmanager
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
import threading
import time

if sys.flags.isolated and Path(__file__).name == "runner.py":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import winjob as win
import coordination
import display
import reporting
import evidence
from ltr import (RESULT_KEY, RESULT_FIELDS, CheckFailure, artifact_path, read_result,
                 read_result_evidence, require, unique_fields)
from history import age, check_encoding, history, meter_warning, record_usage, start_meter
from token_meter import ENCODINGS

HERE = Path(__file__).resolve().parent
INSTALLED = Path(__file__).name == "__main__.py"
ROOT = Path(os.getenv("LTR_HOME", HERE.parent / "state" if INSTALLED else HERE / ".ltr"))
ACTIVE = ("queued", "running", "checking")
EVIDENCE = ("exit_code", "artifacts", "result", "business_checks")
CHECK_SLOTS = 2
MANAGED_ENV = {"TEMP", "TMP", "TMPDIR", "LTR_CANCEL_FILE", "LTR_CHECKPOINT", "LTR_RESULT_FILE"}


def name(value):
    require(isinstance(value, str) and re.fullmatch("[a-z0-9][a-z0-9_-]{0,63}", value),
            "use lowercase letters, digits, _ and - for IDs")
    return value


def executable(program, cwd, env, generated):
    # Explicit paths belong to the task. Bare names use absolute PATH entries
    # only, never an implicit search in the directory that submitted the batch.
    require(program and re.split(r"[/\\]", program)[-1] not in ("", ".", ".."), "missing executable")
    require(Path(program).suffix.lower() not in (".bat", ".cmd"),
            f"{program}: batch scripts require an explicit command interpreter")
    if os.path.dirname(program):
        require(not Path(program).anchor or Path(program).is_absolute(),
                "use a fully qualified or relative executable path")
        candidates = [cwd / program]
    else:
        dirs = (Path(p.strip('"')) for p in os.get_exec_path(env if "PATH" in env else None))
        candidates = (d / program for d in dirs if d.is_absolute())
    for path in candidates:
        if path.suffix.lower() not in (".exe", ".com"):
            path = path.with_name(path.name + ".exe")
        if path.is_file() or (os.path.dirname(program) and path.resolve() in generated):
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


PLAN_KEYS = "tasks parallel memory_mb log_mb reserve_mb log_overflow project resource_group".split()
TASK_KEYS = ("id argv cwd after timeout memory_mb artifacts decision_exit env result required_checks "
             "queue_timeout check_timeout fresh_artifacts inputs requires_env resources cpu_slots "
             "exclusive exclusive_cwd checkpoint").split()


def ordered_tasks(data):
    tasks = data.get("tasks")
    require(isinstance(tasks, list) and 1 <= len(tasks) <= 256, "tasks must contain 1..256 tasks")
    by_id = {}
    graph = {}
    for i, task in enumerate(tasks):
        require(isinstance(task, dict) and "id" in task, f"tasks[{i}]: missing id")
        key = name(task["id"])
        require(key not in by_id, f"duplicate task ID: {key}")
        unknown = set(task) - set(TASK_KEYS)
        require(not unknown, f"{key}: unknown task fields: {', '.join(sorted(unknown))}")
        require("argv" in task, f"{key}: missing argv")
        deps = task.setdefault("after", [])
        require(isinstance(deps, list) and all(isinstance(d, str) for d in deps),
                f"{key}.after: list prerequisites as an array of task IDs")
        graph[key] = deps
        by_id[key] = task
    seen = set()
    ordered = True
    for key, deps in graph.items():
        for dep in deps:
            require(dep in graph, f"{key}.after: unknown prerequisite {dep}")
            ordered &= dep in seen
        seen.add(key)
    if ordered:
        return tasks  # Preserve existing order and fingerprints.
    from graphlib import TopologicalSorter, CycleError
    try:
        return [by_id[k] for k in TopologicalSorter(graph).static_order()]
    except CycleError as exc:
        raise ValueError("dependency cycle: " + " -> ".join(exc.args[1])) from None


def result_contract(task):
    key = task["id"]
    if "required_checks" in task:
        keys = task["required_checks"]
        require("result" in task and isinstance(keys, list) and 1 <= len(keys) <= 128
                and all(isinstance(k, str) and RESULT_KEY.fullmatch(k) for k in keys)
                and len(set(keys)) == len(keys),
                f"{key}: required_checks needs result and 1..128 distinct check names")
    outputs = task.get("artifacts", {})
    require(isinstance(outputs, dict), f"{key}: artifacts maps relative paths to SHA256 or null")
    require(len({artifact_path(k) for k in outputs}) == len(outputs), f"{key}: duplicate artifact path")
    for digest in outputs.values():
        require(digest is None or (isinstance(digest, str) and re.fullmatch("[0-9a-f]{64}", digest)),
                f"{key}: invalid SHA256")


def plan(data):
    require(isinstance(data, dict), "expected a plan object")
    unknown = set(data) - set(PLAN_KEYS)
    require(not unknown, "unknown plan fields: " + ", ".join(sorted(unknown)))
    require(data.get("log_overflow", "truncate") in ("truncate", "terminate"), "invalid log_overflow")
    positive(data.setdefault("parallel", 2), 32)
    budget = positive(data.setdefault("memory_mb", 4096), 1048576)
    positive(data.setdefault("log_mb", 16), 1024)
    positive(data.setdefault("reserve_mb", 256), 1048576)
    if "project" in data:
        name(data["project"])
    if "resource_group" in data:
        name(data["resource_group"])
    home = ROOT.resolve()
    resource_root = coordination.resource_root(home)
    limits = coordination.policy(resource_root, unique_fields)
    if resource_root != home:
        data["_resource_root"] = str(resource_root)
    if limits:
        data["_limits"] = limits
    tasks = data["tasks"] = ordered_tasks(data)
    fresh, artifacts, parents = {}, {}, {}
    output_names = {}
    input_snapshot, directories, paths = {}, {}, {}
    for t in tasks:
        key = t["id"]
        ancestors = parents[key] = set(t["after"])
        for dep in t["after"]:
            ancestors.update(parents[dep])
        generated = {path: ref for path, ref in artifacts.items()
                     if ref[0] in ancestors and fresh.get(path) == ref[0]}
        argv = t["argv"]
        require(isinstance(argv, list) and argv and all(
            isinstance(s, str) and "\0" not in s for s in argv), "expected argv array")
        directory = t.get("cwd", ".")
        require(isinstance(directory, str) and directory, f"{key}: invalid working directory")
        if directory not in directories:
            cwd = Path(directory).resolve()
            directories[directory] = (cwd, cwd.is_dir())
        cwd, exists = directories[directory]
        # Windows resolve() changes spelling when a previously missing directory
        # appears. Keep the producer's spelling for generated directories and files.
        generated_dir = next((p for p in generated if cwd in p.parents), None)
        require(exists or generated_dir is not None, f"{key}: invalid working directory")
        if generated_dir is not None:
            declared = output_names[generated[generated_dir]]
            cwd = next(parent for parent in declared.parents if parent == cwd)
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
            require(isinstance(variable, str) and variable and "=" not in variable and "\0" not in variable,
                    f"invalid required environment variable: {variable}")
            require(variable.upper() not in MANAGED_ENV,
                    f"managed or reserved environment variable cannot be required: {variable}")
            require(t.get("env", {}).get(variable.upper(), os.environ.get(variable)),
                    f"missing required environment variable: {variable}")
        bound = {}
        if "inputs" in t:
            inputs = t["inputs"]
            require(isinstance(inputs, (list, dict)) and inputs, "inputs must be a nonempty list or map")
            hashes, seen = {}, set()
            for relative in inputs:
                rel = artifact_path(relative)
                full = str(cwd / rel)
                if full not in paths:
                    paths[full] = Path(full).resolve()
                path = paths[full]
                require(path not in seen, f"{key}: duplicate input {relative}")
                seen.add(path)
                expected = inputs.get(relative) if isinstance(inputs, dict) else None
                if isinstance(inputs, dict):
                    require(isinstance(expected, str) and re.fullmatch("[0-9a-f]{64}", expected),
                            f"{key}: invalid input digest")
                if path in generated:
                    require(path.is_relative_to(cwd), "generated input outside working directory")
                    require((cwd / rel) == path, f"{key}: generated input must not use links")
                    ref = generated[path]
                    bound[str(output_names[ref])] = (*ref, expected)
                    continue
                # One submission snapshot per shared input. Each launch rehashes independently.
                require(path.is_relative_to(cwd), f"{key}: input outside working directory")
                if str(path) not in input_snapshot:
                    input_snapshot[str(path)] = input_digest(cwd, relative)
                digest = input_snapshot[str(path)]
                if expected is not None:
                    require(digest == expected, f"input digest mismatch: {relative}")
                normalized = path.relative_to(cwd) if path == cwd / rel else rel
                hashes[normalized.as_posix()] = digest
            t["inputs"] = hashes
        argv[0] = executable(argv[0], cwd, t.get("env", {}), generated)
        if generated and (program := Path(argv[0]).resolve()) in generated:
            ref = generated[program]
            argv[0] = str(output_names[ref])
            bound.setdefault(argv[0], (*ref, None))
        if bound:
            t["_generated"] = bound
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
        result_contract(t)
        outputs = t.setdefault("artifacts", {})
        for path in outputs:
            output = (cwd / path).resolve()
            require(output != cwd and output.is_relative_to(cwd), "output outside working directory")
            require(output not in fresh, f"{key}: artifact conflicts with reserved output {path}")
            if t.get("fresh_artifacts"):
                require(output not in artifacts, f"{key}: duplicate output {path}")
                fresh[output] = key
            artifacts[output] = (key, path)
            output_names[key, path] = cwd / path if cwd / path == output else output
        if "checkpoint" in t:
            checkpoint = report_path(t, "checkpoint")
            require(checkpoint not in fresh and checkpoint not in artifacts, "checkpoint path is already reserved")
            fresh[checkpoint] = key
        if "result" in t:
            file = report_path(t)
            require(file not in artifacts or artifacts[file][0] == key, f"{key}: result conflicts with artifact")
            require(file not in fresh or (fresh[file] == key and
                    ("checkpoint" not in t or file != report_path(t, "checkpoint"))),
                    "tasks must have distinct result files")
            fresh[file] = key
    return data


def preflight(task, stop=None):
    """Check mutable launch conditions, separately from the idempotent plan hash."""
    for path, digest in task.get("_bound", {}).items():
        file = Path(path)
        try:
            if file.resolve() != file or input_digest(file.parent, file.name, stop) != digest:
                return "input_changed", dict(error="generated_input_changed", input=path)
        except (ValueError, OSError, RuntimeError):
            return "input_changed", dict(error="generated_input_unavailable", input=path)
    for path, expected in task.get("inputs", {}).items():
        try:
            if input_digest(Path(task["cwd"]), path, stop) != expected:
                return "input_changed", dict(error="input_digest_mismatch", input=path)
        except (ValueError, OSError, RuntimeError):
            return "input_changed", dict(error="input_unavailable", input=path)
    return check_fresh_outputs(task, stop)


def check_fresh_outputs(task, stop=None):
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


def regular_file(path, *, must_exist=True, message="expected a regular file"):
    if not os.path.lexists(path):
        require(not must_exist, message)
        return
    info = path.lstat()
    require(path.resolve() == path and stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and not info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT, message)


def connect(folder, *, readonly=False):
    path = folder / "state.db"
    db = sqlite3.connect(path.as_uri() + "?mode=ro" if readonly else path, uri=readonly,
                         timeout=1 if readonly else 15, isolation_level=None)
    db.row_factory = sqlite3.Row
    if not readonly:
        db.execute("PRAGMA synchronous=FULL")
    db.execute("PRAGMA temp_store=MEMORY")
    return db


def event(folder, kind):
    key = hashlib.sha256(str(folder).lower().encode()).hexdigest()
    return win.check(win.create_event(None, False, False, "Local\\ltr-" + key + kind))


@contextmanager
def closing_event(folder):
    handle = event(folder, "result")
    try:
        yield handle
    finally:
        win.close(handle)


def submit(folder, spec, source_sha256, encoding=None):
    raw = json.dumps(spec, sort_keys=True).encode()
    fingerprint = hashlib.sha256(raw).hexdigest()
    folder.mkdir(parents=True, exist_ok=True)
    regular_file(folder / "state.db", must_exist=False, message="invalid batch state")
    with closing(connect(folder)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS owner (
            fingerprint TEXT, pid INTEGER, born INTEGER, started REAL,
            start_tick REAL, wall_seconds REAL, project TEXT, clock TEXT)""")
        old = db.execute("SELECT * FROM owner").fetchone()
        if old:
            matches = old["fingerprint"] == fingerprint
            if not matches and "_resource_root" not in spec:
                # Earlier clients sometimes encoded the local resource root explicitly.
                legacy = dict(spec, _resource_root=str(folder.parent))
                matches = old["fingerprint"] == evidence.fingerprint(legacy)
            if not matches and any("inputs" in t for t in spec["tasks"]):
                legacy = dict(spec, tasks=[dict(t) for t in spec["tasks"]])
                for row in db.execute("SELECT * FROM task"):
                    prior = dict(row).get("input_hashes")
                    task = next((t for t in legacy["tasks"] if t["id"] == row["id"]), None)
                    if prior:
                        original = json.loads(prior)
                        normalized = {artifact_path(k): v for k, v in original.items()}
                        current = {Path(k): v for k, v in (task or {}).get("inputs", {}).items()}
                        if task is None or len(normalized) != len(original) or normalized != current:
                            raise ValueError(f"{row['id']}: inputs changed; use a fresh batch ID")
                        task["inputs"] = original
                matches = old["fingerprint"] == evidence.fingerprint(legacy)
                if not matches and "_resource_root" not in legacy:
                    matches = old["fingerprint"] == evidence.fingerprint(dict(legacy, _resource_root=str(folder.parent)))
            require(matches, "batch ID already bound to another plan or limits policy; omit FILE to rejoin")
            if encoding:
                check_encoding(folder, encoding)
            active = db.execute("SELECT 1 FROM task WHERE ended IS NULL LIMIT 1").fetchone()
            return dict(duplicate=True, pid=old["pid"], execution="rejoined" if active else "replayed")
        db.execute("""CREATE TABLE task (
            id TEXT PRIMARY KEY, state TEXT, detail TEXT DEFAULT '{}',
            cancelled INTEGER DEFAULT 0, ended REAL, received REAL, consumed REAL,
            input_hashes TEXT, grace INTEGER DEFAULT 0)""")
        db.executemany("INSERT INTO task(id,state,input_hashes) VALUES (?,'queued',?)",
                       [(t["id"], json.dumps(t["inputs"]) if "inputs" in t else None)
                        for t in spec["tasks"]])
        evidence.register(db, spec, source_sha256)
        temp = folder / "tmp"
        temp.mkdir(exist_ok=True)
        env = dict(os.environ, LTR_HOME=str(ROOT.resolve()), TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp))
        regular_file(folder / "supervisor.log", must_exist=False, message="invalid supervisor log")
        with (folder / "supervisor.log").open("ab") as log:
            entry = ["-I", str(HERE)] if INSTALLED else ["-E", "-s", str(Path(__file__).resolve())]
            # Windows venv launchers can proxy a different PID. Start the
            # stdlib-only supervisor directly, preserving task argv and PATH.
            child = subprocess.Popen(
                [sys._base_executable, "-B", "-S", "-X", "utf8", *entry, "_run", folder.name[2:]],
                stdin=subprocess.PIPE, stdout=log, stderr=log, env=env,
                cwd=HERE,
                creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
        with child.stdin:
            child.stdin.write(raw)
        born = win.identity(child.pid)
        require(born, "supervisor failed during startup")
        start_meter(folder, spec["tasks"], encoding)
        db.execute("INSERT INTO owner VALUES (?,?,?,?,?,NULL,?,'tick64')",
                   (fingerprint, child.pid, born, time.time(), win.ticks() / 1000, spec.get("project")))
    return {"duplicate": False, "pid": child.pid}


def artifact_error(task, stop, hashes):
    cwd = Path(task["cwd"])
    for path, expected in task["artifacts"].items():
        try:
            file = (cwd / path).resolve()
            if not file.is_relative_to(cwd) or not file.is_file():
                return dict(error="missing_or_invalid_file", artifact=path)
            if expected is None and not file.stat().st_size:
                return dict(error="empty_file", artifact=path)
            digest = hashlib.sha256()
            with file.open("rb") as data:
                while chunk := data.read(1024 * 1024):
                    if stop.is_set():
                        return
                    digest.update(chunk)
            hashes[path] = digest.hexdigest()
            if expected is not None and hashes[path] != expected:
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
                finfo = os.fstat(stream.fileno())
                if not stat.S_ISREG(finfo.st_mode) or finfo.st_nlink != 1 or not os.path.samestat(entry, finfo):
                    raise ValueError("invalid checkpoint")
                digest = hashlib.sha256()
                total = 0
                while chunk := stream.read(1024 * 1024):
                    if stop.is_set():
                        return result, detail
                    digest.update(chunk)
                    total += len(chunk)
                if not total:
                    raise ValueError("invalid checkpoint")
            detail["checkpoint"] = dict(path=str(path), bytes=total, sha256=digest.hexdigest())
        except (OSError, ValueError, RuntimeError):
            detail["checkpoint_error"] = "missing_or_invalid"
    if result == "succeeded" and not stop.is_set():
        hashes = {}
        error = artifact_error(task, stop, hashes)
        if hashes:
            detail["artifact_sha256"] = hashes
        if error:
            return "invalid_artifact", {**detail, **error}
        if "result" in task and not stop.is_set():
            try:
                detail["result"], detail["result_sha256"] = read_result_evidence(report_path(task), task)
            except (ValueError, OSError, RuntimeError, OverflowError) as exc:
                if isinstance(exc, CheckFailure):
                    detail.update(checks_failed=True, result=exc.report, result_sha256=exc.digest)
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
                result = "check_timeout"
                detail = {"error": "preflight_timeout"} if self.outcome is None else {"temp_unverified": True}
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
        lease.seek(0)
        msvcrt.locking(lease.fileno(), msvcrt.LK_NBLCK, 1)
        db.execute("PRAGMA user_version=2")  # Successful reports bind their exact source bytes.
    wake = event(folder, "result")
    control = event(folder, "control")
    tasks = {t["id"]: t for t in spec["tasks"]}
    pool = coordination.Pool(folder, spec.get("_limits", {}), Path(spec.get("_resource_root", folder.parent)))
    demands = {k: coordination.demand(t, spec.get("resource_group"), pool.limits)
               for k, t in tasks.items()}
    produced = {}
    state = dict.fromkeys(tasks, "queued")
    jobs = {}
    checks = {}
    workers = []
    probes = {}
    probe_workers = []
    started = time.monotonic() - (win.ticks() / 1000 - owner["start_tick"])
    stalled_since = None
    probe_stalled_since = None
    queue_deadlines = {k: started + t["queue_timeout"] for k, t in tasks.items()
                       if "queue_timeout" in t}
    volumes = {key: Path(t["cwd"]).anchor for key, t in tasks.items()}
    reserve = spec["reserve_mb"] * win.MIB
    low_since = {}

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
                    if outcome != "cancelled":
                        if detail.get("temp_unverified") and "error" in detail:
                            detail["check_error"] = detail["error"]
                        for field in ("result", "result_sha256", "error", "input", "artifact", "artifact_sha256"):
                            detail.pop(field, None)
                    outcome = "cancelled"
            if tasks[key].get("_bound"):
                detail["generated_inputs"] = tasks[key]["_bound"]
            detail["verification"] = verification(tasks[key], outcome, detail)
            detail.pop("checks_failed", None)
            db.execute("UPDATE task SET state=?,detail=?,ended=? WHERE id=?",
                       (outcome, json.dumps(detail), time.time(), key))
            if all(k == key or s not in ACTIVE for k, s in state.items()):
                db.execute("UPDATE owner SET wall_seconds=?", (time.monotonic() - started,))
        if outcome == "succeeded":
            produced[key] = detail.get("artifact_sha256", {})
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
            dest = folder / ("t-" + key)
            try:
                dest.mkdir()
            except OSError as exc:
                return "launch_error", dict(error=getattr(exc, "winerror", None) or exc.errno)
            try:
                job = win.Job(task, dest, spec["log_mb"] * win.MIB,
                              spec.get("log_overflow", "truncate"), deadline)
            except win.JobStartError as exc:
                if exc.pid is not None:
                    return "cleanup_error", dict(error=str(exc), pid=exc.pid, born=exc.born,
                                                 temp_unverified=True)
                failure, detail = "launch_error", dict(error=str(exc))
            except win.QueueExpired:
                failure = "queue_timeout"
                detail = dict(queue_seconds=round(time.monotonic() - started, 3))
                if retained_temp(folder, key):
                    detail["temp_retained"] = True
            except OSError as exc:
                failure, detail = "launch_error", dict(error=getattr(exc, "winerror", None) or exc.errno)
            else:
                job.queue_seconds = round(job.started - started, 3)
                jobs[key] = job
                detail = dict(pid=job.pid, born=job.created, queue_seconds=job.queue_seconds)
                db.execute("UPDATE task SET state='running',detail=? WHERE id=?",
                           (json.dumps(detail), key))
                return
            try:
                dest.rmdir()
            except OSError:
                detail["temp_unverified"] = True
            return failure, detail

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
            if key in cancelled:
                finish(key, "cancelled")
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
            if low or volumes[key] in full:
                # Allow active temp cleanup and one fresh sample before failing a ready task.
                if checks or any(volumes[k] == volumes[key] or low for k in jobs) or time.monotonic() - low_since[volumes[key]] < 1:
                    continue
                finish(key, "disk_limit")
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
                if "_generated" in task:
                    bound = {}
                    for path, (parent, output, expected) in task["_generated"].items():
                        digest = produced[parent].get(output)
                        if not digest or (expected and expected != digest):
                            finish(key, "input_changed", error="generated_input_mismatch", input=path)
                            break
                        bound[path] = digest
                    if state[key] != "queued":
                        continue
                    task["_bound"] = bound
                needed = any(task.get(k) for k in ("result", "fresh_artifacts", "inputs", "checkpoint", "_bound"))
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
        if pool.contended:
            delay = min(delay, 0.05)
        if deadlines:
            delay = min(delay, max(0, min(deadlines) - time.monotonic()))
        win.wait([control, *running], math.ceil(delay * 1000))

    try:
        while any(s in ACTIVE for s in state.values()):
            pool.contended = False
            pool.retry_releases()
            requests = list(db.execute("SELECT id,cancelled,grace FROM task WHERE cancelled"))
            cancelled = {k: n for k, n, _ in requests}
            offset = time.monotonic() - win.ticks() / 1000
            grace = {k: until + offset if until else 0 for k, _, until in requests}
            low = shutil.disk_usage(folder).free < reserve
            full = set()
            for volume in {volumes[k] for k, s in state.items() if s in ("queued", "running")}:
                try:
                    if shutil.disk_usage(volume).free < reserve:
                        full.add(volume)
                except OSError:
                    full.add(volume)
            for volume in set(volumes.values()):
                if low or volume in full:
                    low_since.setdefault(volume, time.monotonic())
                else:
                    low_since.pop(volume, None)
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
        try:
            pool.retry_releases()
        finally:
            pool.close()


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
            lock_path = folder / "owner.lock"
            regular_file(lock_path, message="invalid owner lock")
            lease = lock_path.open("r+b")
        except (FileNotFoundError, PermissionError, ValueError):
            return None
        with lease:
            try:
                msvcrt.locking(lease.fileno(), msvcrt.LK_NBLCK, 1)
            except PermissionError:
                return True
            return False


def task_info(r, folder, alive, include_results=False, full=False):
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
    if not full:
        for field in ("stdout_sha256", "stderr_sha256", "artifact_sha256", "result_sha256"):
            item.pop(field, None)
    if not include_results:
        item.pop("result", None)
    if "pid" in item:
        for stream in ("stdout", "stderr"):
            item[stream + "_log"] = str(folder / ("t-" + key) / (stream + ".log"))
    if alive is None and r["ended"] is None:
        item["owner_unverified"] = True
    item.pop("grace", None)
    item["cancelled"] = int(bool(r["cancelled"]))
    return item


def record_delivery(db, command, item, grace=0, prior_grace=None):
    key = item["id"]
    if command == "cancel" and item["state"] in ACTIVE:
        # Preserve an on-time exit even if a late process cancel arrived.
        value = 2 if item["state"] == "checking" else 1
        if prior_grace is not None:
            until = 0
            if grace and item["state"] == "running":
                owner = db.execute("SELECT * FROM owner").fetchone()
                now = win.ticks() / 1000 if "clock" in owner.keys() else time.monotonic()
                until = now + grace
            if item["cancelled"]:
                until = min(prior_grace, until)
            db.execute("UPDATE task SET cancelled=?,grace=? WHERE id=?", (value, until, key))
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
            prior_grace = r["grace"] if "grace" in r.keys() else None
            record_delivery(db, command, item, grace, prior_grace)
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
            now = win.ticks() / 1000 if owner.get("clock") == "tick64" else time.monotonic()
            elapsed = now - owner["start_tick"]
            return elapsed if elapsed >= 0 else None
        return owner["wall_seconds"]
    started = owner.get("started")
    end = time.time() if active else ended
    return end - started if started and end >= started else None


def summarize(db, rows, active):
    pending = [r["id"] for r in rows if r["ended"] is None]
    failed = [r for r in rows if r["ended"] and r["state"] != "succeeded"]
    owner = dict(db.execute("SELECT * FROM owner").fetchone())
    summary = batch_status(rows, active)
    elapsed = (None if summary["state"] == "owner_unverified"
               else batch_elapsed(owner, active, None if active else max(r["ended"] for r in rows)))
    resources = dict(wall_seconds=round(elapsed, 3) if elapsed is not None else None,
                     cpu_ms=round(sum(r.get("cpu_ms", 0) for r in rows), 2),
                     max_task_peak_bytes=max(r.get("peak_bytes", 0) for r in rows),
                     measured_tasks=sum("cpu_ms" in r for r in rows))
    fields = ("id", "state", "exit_code", "error", "artifact", "input", "stdout_log", "stderr_log",
              "checkpoint_error", "check_error", "graceful_exit", "memory_limit_hit", "stdout_truncated", "stderr_truncated")
    failures = sorted(failed, key=lambda r: r["state"] == "blocked")
    summary["verification"] = {key: dict(Counter(r["verification"][key] for r in rows))
                               for key in EVIDENCE}
    if len(pending) > 8:
        summary["pending_omitted"] = len(pending) - 8
    hits = [r["id"] for r in rows if r.get("memory_limit_hit")]
    if hits:
        summary["memory_limit_hits"] = hits[:8]
        if len(hits) > 8:
            summary["memory_limit_hits_omitted"] = len(hits) - 8
    unchecked = [r["id"] for r in rows if r["state"] == "succeeded" and r.get("stderr_bytes")
                 and r["verification"]["business_checks"] != "passed"]
    if unchecked:
        summary["stderr_without_required_checks"] = unchecked[:8]
        if len(unchecked) > 8:
            summary["stderr_omitted"] = len(unchecked) - 8
    if summary["truncated"]:
        summary["truncated_tasks"] = [r["id"] for r in rows
                                      if r.get("stdout_truncated") or r.get("stderr_truncated")][:8]
    summary.update(pending=pending[:8], resources=resources,
                   failures=[{k: r[k] for k in fields if k in r} for r in failures[:8]],
                   failures_omitted=max(0, len(failures) - 8))
    return summary


def workflow(db, folder, args, handle):
    was_active = db.execute("SELECT 1 FROM task WHERE ended IS NULL LIMIT 1").fetchone()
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
    if args.command == "run" and args.file is None:
        data["execution"] = "rejoined" if was_active else "replayed"
    if args.results:
        data["results"] = {r["id"]: r["result"] for r in rows
                           if r["state"] == "succeeded" and "result" in r}
    if args.command == "run":
        if not active:
            if args.receipt or args.brief:
                try:
                    data["receipt_bytes"] = evidence.publish(db, folder, receipt(folder))
                    data["receipt"] = "receipt.json"
                except (OSError, ValueError, sqlite3.Error) as exc:
                    data.update(receipt_error=type(exc).__name__, collected_now=0)
                    return data
            # All rows are terminal. Use the same atomic acknowledgement as collect.
            ack, _ = snapshot(db, folder, "run", set())
            data.update(collected_now=sum(r["new"] for r in ack), uncollected=0)
        elif data["state"] != "owner_unverified":
            data["timed_out"] = True
    return data


def operate(folder, args):
    regular_file(folder / "state.db", message="unknown batch")
    db = connect(folder)
    cmd = args.command
    handle = event(folder, "control" if cmd == "cancel" else "result")
    try:
        if cmd in ("run", "summary"):
            return workflow(db, folder, args, handle)
        if cmd != "wait_any":
            rows, active = snapshot(db, folder, cmd, set(args.ids), grace=getattr(args, "grace", 0))
            if cmd == "cancel":
                win.check(win.signal(handle))
                if args.wait:
                    deadline = time.monotonic() + args.timeout if args.timeout is not None else math.inf
                    with closing_event(folder) as done:
                        while active:
                            rows, active = snapshot(db, folder, "recover", set(args.ids))
                            if not active or any(r.get("owner_unverified") for r in rows):
                                break
                            remaining = deadline - time.monotonic()
                            if remaining <= 0:
                                return dict(tasks=rows, active=True, timed_out=True)
                            win.wait([done], math.ceil(min(2, remaining) * 1000))
                return dict(tasks=rows, active=active)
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


def read_batch(folder, cutoff=None, *, full=False, metering=False):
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
        rows = list(db.execute("SELECT * FROM task ORDER BY rowid"))
        require(rows, "incomplete batch")
        active = any(r["ended"] is None for r in rows)
        alive = owner_alive(db, folder) if active else True
        tasks = [task_info(r, folder, alive, include_results=full, full=full) for r in rows]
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
        if full:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            return evidence.snapshot(db, folder, owner, summary, tasks), version
        if metering and db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='receipt'").fetchone():
            saved = db.execute("SELECT sha256,size FROM receipt").fetchone()
            if saved:
                summary.update(receipt_digest=saved[0], receipt_size=saved[1])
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
    return plan(json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields)), hashlib.sha256(raw).hexdigest()


def receipt(folder, *, audit=False):
    require(folder.resolve() == folder, "batch directory cannot be a link")
    regular_file(folder / "state.db", message="unknown batch")
    report, version = read_batch(folder, full=True)
    if not audit:
        return report
    owner = evidence.identity(report["owner"])
    if owner == "unknown":
        with closing(connect(folder, readonly=True)) as db:
            alive = owner_alive(db, folder)
        if alive is not None:
            owner = "running" if alive else "exited"
    return evidence.audit(report, version, owner)


def report_command(args):
    cmd, root = args.command, ROOT.resolve()
    if cmd == "schema":
        if args.kind == "result":
            return dict(fields=RESULT_FIELDS, key_pattern=RESULT_KEY.pattern, max_bytes=65536)
        return dict(fields=PLAN_KEYS, required=["tasks"], task_fields=TASK_KEYS, task_required=["id", "argv"],
                    tasks="1..256, ordered by dependencies", parallel="1..32", paths="relative to task cwd",
                    normalized_only="_limits and _resource_root are derived from host configuration")
    if cmd == "normalize":
        spec, source = load_plan(args.file)
        return dict(schema="ltr.plan/1", source_sha256=source, fingerprint=evidence.fingerprint(spec),
                    plan=evidence.public_plan(spec))
    if cmd == "validate-result":
        if args.all:
            require(args.plan and not args.file and not args.task, "use --all with --plan PLAN only")
        else:
            require(args.file and bool(args.plan) == bool(args.task), "supply FILE and optionally --plan and --task together")
        task = None
        if args.plan:
            raw = sys.stdin.buffer.read() if args.plan == "-" else Path(args.plan).read_bytes()
            data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields)
            require(isinstance(data, dict) and isinstance(data.get("tasks"), list), "expected plan tasks")
            if args.all:
                reports = checks = 0
                for item in ordered_tasks(data):
                    if "result" not in item:
                        continue
                    try:
                        result_contract(item)
                        item["cwd"] = str(Path(item.get("cwd", ".")).resolve())
                        result = read_result(report_path(item), item)
                    except (OSError, ValueError) as exc:
                        raise ValueError(f"{item['id']}: {exc}") from exc
                    checks += len(result.get("checks", {}))
                    reports += 1
                require(reports, "no declared result files")
                return dict(valid=True, task=None, reports=reports, checks=checks)
            matches = [t for t in data["tasks"] if isinstance(t, dict) and t.get("id") == args.task]
            require(len(matches) == 1, "expected exactly one matching task")
            task = matches[0]
            result_contract(task)
            require(task and "result" in task, "expected a task declaring result")
        result = read_result(args.file, task)
        return dict(valid=True, task=args.task, checks=len(result.get("checks", {})))
    if cmd == "explain":
        return dict(state=args.state, explanation=evidence.explain(args.state))
    if cmd == "reconcile":
        return evidence.reconcile(args.file, root, read_batch, unique_fields)
    if cmd == "handoff":
        report = evidence.project(root, args.project, read_batch)
        if args.output:
            return evidence.write(args.output, report)
        return report
    if cmd == "export":
        return evidence.write(args.output, receipt(root / ("b-" + args.batch)))
    if args.batch:
        require(not args.all and not args.project, "use a batch ID or --project NAME --all")
        audits = [receipt(root / ("b-" + args.batch), audit=True)]
        return dict(schema="ltr.audit/1", batches=audits, skipped={})
    require(args.all and args.project, "use a batch ID or --project NAME --all")
    project = evidence.project(root, args.project, read_batch)
    audits = []
    unknown = list(project["unknown"])
    skipped = project["skipped"]
    for k in project["batches"]:
        try:
            audits.append(receipt(root / ("b-" + k), audit=True))
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, sqlite3.Error):
            unknown.append(k)
            skipped["unreadable"] += 1
    return dict(schema="ltr.audit/1", batches=audits, unknown=sorted(set(unknown)), skipped=skipped)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def meter_reply(folder, command, line, wait_ms):
    try:
        record_usage(folder, command, line, wait_ms)
    except (OSError, sqlite3.Error):
        meter_warning(folder)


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

    init = add_command("init", "Manage global host instructions")
    init.add_argument("--host", choices=("codex", "antigravity", "claude", "all"), default="codex")
    init.add_argument("--global", action="store_true", help="user scope (always global)")
    mode = init.add_mutually_exclusive_group()
    mode.add_argument("--check", dest="action", action="store_const", const="check", help="verify without writing")
    mode.add_argument("--remove", dest="action", action="store_const", const="uninstall", help="remove the LTR block")
    init.set_defaults(action="install")
    add_command("normalize", "Show normalized plan metadata and fingerprints").add_argument("file")
    add_command("schema", "Show allowed fields and constraints").add_argument("kind", choices=("plan", "result"))
    add_command("explain", "Explain a task state").add_argument("state")
    check = add_command("validate-result", "Validate a result, optionally against a task in a plan")
    check.add_argument("file", type=Path, nargs="?")
    check.add_argument("--all", action="store_true", help="validate each declared result file in --plan")
    check.add_argument("--plan")
    check.add_argument("--task", type=name)
    audit = add_command("audit", "Recheck recorded processes and file hashes without collecting")
    audit.add_argument("--strict", action="store_true", help="fail on incomplete, skipped or missing evidence")
    audit.add_argument("batch", type=name, nargs="?")
    audit.add_argument("--project", type=name)
    audit.add_argument("--all", action="store_true", help="audit all batches in --project")
    export = add_command("export", "Save a private snapshot including result evidence to a fresh file")
    export.add_argument("batch", type=name)
    export.add_argument("--output", type=Path, required=True)
    handoff = add_command("handoff", "Summarize a project for another session")
    handoff.add_argument("--project", type=name, required=True)
    handoff.add_argument("--output", type=Path, help="save a snapshot for reconcile")
    add_command("reconcile", "Compare a handoff with current state").add_argument("file", type=Path)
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
    match = logs.add_mutually_exclusive_group()
    match.add_argument("--match-file", type=Path, help="read a literal UTF-8 search string without shell expansion")
    match.add_argument("--match", help="literal substring")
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
    gain.add_argument("--all", action="store_true", help="expand the complete program table in text reports")
    gain.add_argument("--cache-counts", action="store_true", help="save successfully verified pending token counts")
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
        "cancel": "Request cancellation, then wait (run/wait_any) to confirm terminal states",
        "recover": "Inspect task state and evidence without collecting",
    }
    for cmd, description in workflows.items():
        p = add_command(cmd, description)
        p.add_argument("batch")
        if cmd in ("run", "submit"):
            p.add_argument("--encoding", choices=ENCODINGS, help="opt into token counting for a new batch")
        if cmd in ("run", "summary"):
            view = p.add_mutually_exclusive_group()
            view.add_argument("--results", action="store_true", help="include validated task results")
            view.add_argument("--brief", action="store_true", help="return decision fields only (run saves a receipt)")
            if cmd == "run":
                p.add_argument("--receipt", choices=["auto"], help="save terminal evidence under the batch directory")
                p.add_argument("file", nargs="?", help="plan or - for stdin; omit to join an existing batch")
                p.add_argument("--timeout", type=int, help="limit client wait in seconds; jobs continue")
        elif cmd == "submit":
            p.add_argument("file", help="UTF-8 JSON plan or - for stdin")
            p.add_argument("--wait", action="store_true", help="also wait for the first event")
            p.set_defaults(ids=[])
        elif cmd == "cancel":
            p.add_argument("--all", action="store_true", help="cancel the entire batch")
            p.add_argument("--wait", action="store_true", help="wait for selected tasks to stop without collecting")
            p.add_argument("--timeout", type=int, help="limit --wait in seconds")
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
        sys.stdout.reconfigure(encoding="utf-8")
        print(ROOT.resolve())
        return
    if not args.command:
        parser.error("specify a command, or use --help")
    if args.command == "init":
        import guidance
        display.emit(args, display.render(args, guidance.init(args.action, args.host)))
        return
    if args.command == "usage":
        display.emit(args, display.render(args, reporting.usage(args.file, unique_fields)))
        return
    if args.command in ("normalize", "schema", "explain", "validate-result", "audit", "export", "handoff", "reconcile"):
        report = report_command(args)
        line = display.render(args, report)
        if args.command in ("audit", "export") and args.batch:
            meter_reply(ROOT.resolve() / ("b-" + args.batch), args.command, line, 0)
        display.emit(args, line)
        if args.command == "audit" and args.strict:
            batches = report["batches"]
            if any(b["state"] in ("running", "owner_unverified") for b in batches):
                sys.exit(3)
            if (not batches or report.get("unknown") or any(report["skipped"].values())
                    or any(not b["complete"] or b["legacy_results_without_digest"] for b in batches)):
                sys.exit(1)
        return
    if args.command == "validate":
        spec, _ = load_plan(args.file)
        for task in spec["tasks"]:
            # load_plan just hashed each input. Launch still rechecks mutable files.
            error = check_fresh_outputs(task)
            if error:
                raise ValueError(f"{task['id']}: {error[1]['error']}")
        inputs = {t["id"]: t["inputs"] for t in spec["tasks"] if "inputs" in t}
        display.emit(args, display.render(args, dict(valid=True, tasks=len(spec["tasks"]), parallel=spec["parallel"], inputs=inputs)))
        return
    if args.command == "gain":
        require(not args.cache_counts or args.encoding or args.batch, "--cache-counts needs --encoding or --batch")
        require((args.poll_seconds is None) == (args.tokens_per_poll is None),
                "supply --poll-seconds and --tokens-per-poll together")
        if args.poll_seconds is not None:
            positive(args.poll_seconds, 31536000)
            positive(args.tokens_per_poll, 100000000)
        if args.batch:
            batch_folder = ROOT.resolve() / ("b-" + args.batch)
            require(batch_folder.resolve() == batch_folder, "batch directory cannot be a link")
            regular_file(batch_folder / "state.db", message="unknown batch")
    if args.command in ("list", "prune", "stats", "gain"):
        if args.command == "list":
            positive(args.limit, 10000)
        display.emit(args, display.render(args, history(ROOT.resolve(), args, read_batch)))
        return
    if args.command == "cancel":
        require(args.wait or args.timeout is None, "--timeout requires --wait")
        require(bool(args.all) != bool(args.ids), "specify task IDs or --all")
        require(0 <= args.grace <= 3600, "grace must be between 0 and 3600 seconds")
    if args.command == "run" and args.encoding is not None:
        require(args.file is not None, "select --encoding at submission, not when rejoining")
    if args.command in ("run", "submit", "wait_any", "cancel"):
        require(args.timeout is None or 0 <= args.timeout <= 31536000, "invalid wait timeout")
    if args.command in ("submit", "wait_any"):
        require(0 <= args.merge_ms <= 60000, "invalid merge window")
    folder = ROOT.resolve() / ("b-" + name(args.batch))
    require(folder.resolve() == folder, "batch directory cannot be a link")
    if args.command == "_run":
        lock_path = folder / "owner.lock"
        regular_file(lock_path, must_exist=False, message="invalid owner lock")
        with lock_path.open("a+b") as lease:
            supervise(folder, lease)
        return
    data = {}
    if args.command == "submit" or (args.command == "run" and args.file is not None):
        data = submit(folder, *load_plan(args.file), args.encoding)
    command = args.command
    if command == "submit" and args.wait:
        command = "submit --wait"
        args.command = "wait_any"
    wait_ms = 0
    if command == "logs":
        if args.match_file:
            with args.match_file.open("rb") as stream:
                needle = stream.read(65537)
            require(len(needle) <= 65536, "--match-file exceeds 64 KiB")
            args.match = needle.decode("utf-8-sig").rstrip("\r\n")
            require(args.match and "\n" not in args.match and "\r" not in args.match, "expected one search line")
        regular_file(folder / "state.db", message="unknown batch")
        with closing(connect(folder, readonly=True)) as db:
            row = db.execute("SELECT * FROM task WHERE id=?", (args.task,)).fetchone()
            require(row, "unknown task")
            task = task_info(row, folder, True)
        data.update(reporting.logs(folder, args, task))
    elif args.command != "submit":
        start = time.monotonic()
        data.update(operate(folder, args))
        if args.command in ("run", "wait_any"):
            wait_ms = round((time.monotonic() - start) * 1000)
    if data.get("duplicate") is False and (command == "submit" or data.get("active")):
        host = win.host_job()
        if host:
            data["host_job"] = host
    if getattr(args, "brief", False):
        data = evidence.brief(data)
    line = display.render(args, dict(batch=args.batch, **data))
    meter_reply(folder, command, line, wait_ms)
    display.emit(args, line)
    if args.command == "cancel" and args.wait and data.get("active"):
        sys.exit(3)
    if data.get("receipt_error"):
        sys.exit(1)
    if args.command == "run" and data["state"] != "succeeded":
        sys.exit(3 if data["active"] else 1)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error, RuntimeError) as exc:
        sys.exit(json.dumps(dict(error=type(exc).__name__, message=str(exc)), separators=(",", ":")))
