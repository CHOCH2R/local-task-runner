"""Local Task Runner for Windows. Supervise one batch of commands per ID."""
import sys

VERSION = "1.4.2"
PLAN_SCHEMA = "ltr.plan/1"

if sys.platform != "win32" or sys.version_info < (3, 11) or sys.maxsize <= 2**32:
    sys.exit("Local Task Runner requires Windows and 64-bit Python 3.11+")
if __name__ == "__main__" and sys.argv[1:] == ["--version"]:
    print("ltr " + VERSION)
    sys.exit(0)

import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
INSTALLED = Path(__file__).name == "__main__.py"


def default_home():
    if "LTR_HOME" in os.environ:
        return Path(os.environ["LTR_HOME"])
    if not INSTALLED:
        return HERE / ".ltr"
    marker = HERE.parent / ".local-task-runner.json"
    config = json.loads(marker.read_bytes()) if marker.exists() else {}
    return Path(config.get("state_dir") or HERE.parent / "state")


ROOT = default_home()
if __name__ == "__main__" and sys.argv[1:] == ["--home"] and ROOT.is_absolute():
    sys.stdout.reconfigure(encoding="utf-8")
    print(ROOT.resolve())
    sys.exit(0)

from collections import Counter
from contextlib import closing, contextmanager
import hashlib
import math
import msvcrt
import sqlite3
import stat
import threading
import time

if sys.flags.isolated and str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import winjob as win
import coordination
import evidence
from ltr import (ACCOUNTING_METRICS, RESULT_KEY, RESULT_FIELDS, CheckFailure, artifact_path, read_result,
                 read_result_evidence, require, unique_fields, read_shard, shard_file, shard_order)
from history import RegistrationPending, StreamMeter, prune_records, receipt_status, age, check_encoding, history, meter_warning, record_usage, start_meter
from token_meter import ENCODINGS, database_uri
from plans import (PRIORITY, deadline_time, PLAN_FIELDS, TASK_FIELDS, check_fresh_outputs, command_plan, expand, input_digest, name,
                   plan, positive, report_path, report_tasks)

ACTIVE = ("queued", "running", "checking")
EVIDENCE = ("exit_code", "artifacts", "result", "business_checks")
CHECK_SLOTS = 2


def preflight(task, stop=None, measurement=None):
    """Check mutable launch conditions, separately from the idempotent plan hash."""
    for path, digest in task.get("_bound", {}).items():
        file = Path(path)
        try:
            if input_digest(file.parent, file.name, stop, generated=True, measurement=measurement) != digest:
                return "input_changed", dict(error="generated_input_changed", input=path)
        except (ValueError, OSError, RuntimeError):
            return "input_changed", dict(error="generated_input_unavailable", input=path)
    for path, expected in task.get("inputs", {}).items():
        try:
            if input_digest(Path(task["cwd"]), path, stop, measurement=measurement) != expected:
                return "input_changed", dict(error="input_digest_mismatch", input=path)
        except (ValueError, OSError, RuntimeError):
            return "input_changed", dict(error="input_unavailable", input=path)
    return check_fresh_outputs(task, stop)


def regular_file(path, *, must_exist=True, message="expected a regular file"):
    if not os.path.lexists(path):
        require(not must_exist, message)
        return
    info = path.lstat()
    require(path.resolve() == path and stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and not info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT, message)


def connect(folder, *, readonly=False, committed=False):
    path = folder / "state.db"
    db = sqlite3.connect(database_uri(path) if readonly else path, uri=readonly,
                         timeout=3 if readonly else 15, isolation_level=None)
    db.row_factory = sqlite3.Row
    if not readonly:
        db.execute("PRAGMA synchronous=FULL")
    db.execute("PRAGMA temp_store=MEMORY")
    if committed:
        try:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='registering'").fetchone():
                raise RegistrationPending("batch registration has not committed")
        except BaseException:
            db.close()
            raise
    return db


def event(folder, kind):
    key = hashlib.sha256(str(coordination.output_identity(folder)).lower().encode()).hexdigest()
    return win.check(win.create_event(None, False, False, "Local\\ltr-" + key + kind))


@contextmanager
def closing_event(folder, kind="result"):
    handle = event(folder, kind)
    try:
        yield handle
    finally:
        win.close(handle)


def prepare_batch(folder):
    # Publish an initialized database atomically. If a submitter dies before
    # registration, the empty preparation can be retried by the next submitter.
    import tempfile

    if not folder.exists():
        folder.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder.parent, prefix=".register-") as tmp:
            staging = Path(tmp) / folder.name
            staging.mkdir()
            with closing(connect(staging)) as db:
                db.execute("CREATE TABLE registering (id TEXT)")
            try:
                staging.rename(folder)
            except FileExistsError:
                pass  # A competing submitter published its database first.
    require(folder.resolve() == folder, "batch directory cannot be a link")
    regular_file(folder / "supervisor.log", must_exist=False, message="invalid supervisor log")
    regular_file(folder / "state.db", must_exist=False, message="invalid batch state")


def cwd_digest(directory=None):
    return hashlib.sha256(os.path.normcase(coordination.output_identity((directory or Path.cwd()).resolve())).encode()).hexdigest()


class BatchConflict(ValueError):
    def __init__(self, existing, requested, reason):
        super().__init__(reason + ". Use a new batch ID for new work. Only rejoin the original with run BATCH --brief")
        self.data = dict(error="batch_conflict", message=str(self), existing_plan_id=existing[:12],
                         requested_plan_id=requested[:12], new_execution_requires_new_id=True)


def kernel_digest():
    """Identify the code implementing the execution and evidence contracts."""
    digest = hashlib.sha256()
    for module in ("runner", "winjob", "coordination", "plans", "ltr", "evidence", "history", "token_meter"):
        path = Path(__file__) if module == "runner" else HERE / (module + ".py")
        digest.update(module.encode() + b"\0" + hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).digest())
    return digest.hexdigest()


def validate_outputs(spec):
    for task in spec["tasks"]:
        error = check_fresh_outputs(task)
        if error:
            raise ValueError(f"{task['id']}: {error[1]['error']}")


def runtime_identity():
    kernel = kernel_digest()
    launcher = HERE.parent / "bin/ltr.exe" if INSTALLED else Path(__file__)
    skill = HERE.parent / "skill" if INSTALLED else HERE / ".agents/skills/local-task-runner"
    return dict(kernel_sha256=kernel, build_id=f"{VERSION}+{kernel[:16]}",
                runner_binary_sha256=hashlib.sha256(launcher.read_bytes()).hexdigest() if launcher.is_file() else None,
                skill_sha256=hashlib.sha256((skill / "SKILL.md").read_bytes()).hexdigest() if (skill / "SKILL.md").is_file() else None,
                scheduler_protocol="ltr.pool/2", plan_schema=PLAN_SCHEMA, receipt_schema="ltr.receipt/1",
                receipt_revision=2, result_schema="ltr.result/1")


def submit(folder, spec, source_sha256, encoding=None, *, context, audit=False, light=False):
    import subprocess

    raw = json.dumps(spec, sort_keys=True).encode()
    fingerprint = hashlib.sha256(raw).hexdigest()
    audit_requested = audit
    if audit and not folder.exists():
        try:
            validate_outputs(spec)
        except ValueError:
            if not folder.exists():
                raise
        else:
            audit = False  # Already validated before publishing the registration.
    prepare_batch(folder)
    with closing(connect(folder, readonly=True)) as probe:
        probe.execute("SELECT count(*) FROM sqlite_master").fetchone()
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
                            raise BatchConflict(old["fingerprint"], fingerprint, f"{row['id']}: inputs changed")
                        task["inputs"] = original
                matches = old["fingerprint"] == evidence.fingerprint(legacy)
                if not matches and "_resource_root" not in legacy:
                    matches = old["fingerprint"] == evidence.fingerprint(dict(legacy, _resource_root=str(folder.parent)))
            if not matches:
                raise BatchConflict(old["fingerprint"], fingerprint, "batch ID already bound to another plan or limits policy")
            if encoding:
                check_encoding(folder, encoding)
            active = db.execute("SELECT 1 FROM task WHERE ended IS NULL LIMIT 1").fetchone()
            context.update(submission_context(db))
            return dict(duplicate=True, pid=old["pid"], execution="rejoined" if active else "replayed")
        if audit:
            validate_outputs(spec)
        db.execute("DROP TABLE IF EXISTS registering")
        db.execute("""CREATE TABLE context (host_job TEXT, checks_required INTEGER, cwd_digest TEXT,
                    submitted_from TEXT, monitor INTEGER)""")
        db.execute("INSERT INTO context VALUES (?,?,?,?,?)", (win.host_job() or "none",
                   sum(bool(t.get("required_checks")) for t in spec["tasks"]), cwd_digest(), str(Path.cwd()),
                   any(t.get("stall_warn") for t in spec["tasks"])))
        if audit_requested:
            request_audit(db)
        db.execute("""CREATE TABLE task (
            id TEXT PRIMARY KEY, state TEXT, detail TEXT DEFAULT '{}',
            cancelled INTEGER DEFAULT 0, ended REAL, received REAL, consumed REAL,
            input_hashes TEXT, grace INTEGER DEFAULT 0, event_seq INTEGER)""")
        db.executemany("INSERT INTO task(id,state,input_hashes) VALUES (?,'queued',?)",
                       [(t["id"], json.dumps(t["inputs"]) if "inputs" in t else None)
                        for t in spec["tasks"]])
        evidence.register(db, spec, source_sha256)
        runtime = dict(submitter=VERSION, supervisor=None, supervisor_cpu_ms=None, **runtime_identity())
        db.execute(f"CREATE TABLE runtime ({','.join(runtime)})")
        db.execute(f"INSERT INTO runtime VALUES ({','.join('?' for _ in runtime)})", tuple(runtime.values()))
        temp = folder / "tmp"
        temp.mkdir(exist_ok=True)
        env = dict(os.environ, TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp))
        regular_file(folder / "supervisor.log", must_exist=False, message="invalid supervisor log")
        with (folder / "supervisor.log").open("ab") as log:
            entry = ["-I", str(HERE / "__main__.py")] if INSTALLED else ["-E", "-s", str(Path(__file__).resolve())]
            # Windows venv launchers can proxy a different PID. Start the
            # stdlib-only supervisor directly, preserving task argv and PATH.
            child = subprocess.Popen(
                [sys._base_executable, "-B", "-S", "-X", "utf8", *entry, "_run", str(folder.parent), folder.name[2:]],
                stdin=subprocess.PIPE, stdout=log, stderr=log, env=env,
                cwd=HERE,
                creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
        with child.stdin:
            child.stdin.write(raw)
        born = win.identity(child.pid)
        require(born, "supervisor failed during startup")
        if not light:
            start_meter(folder, spec["tasks"], encoding)
        db.execute("INSERT INTO owner VALUES (?,?,?,?,?,NULL,?,'tick64')",
                   (fingerprint, child.pid, born, time.time(), win.ticks() / 1000, spec.get("project")))
        context.update(submission_context(db))
    return {"duplicate": False, "pid": child.pid, "execution": "submitted"}


def check_artifacts(task, stop, detail):
    cwd = Path(task["cwd"])
    hashes, errors = {}, {}
    for path, expected in task["artifacts"].items():
        if stop.is_set():
            return
        try:
            declared = cwd / path
            file = declared.resolve()
            if not file.is_relative_to(cwd):
                errors[path] = "invalid_file"
                continue
            if not file.is_file():
                try:
                    declared.lstat()
                except FileNotFoundError:
                    errors[path] = "missing_file"
                else:
                    errors[path] = "invalid_file"
                continue
            digest = hashlib.sha256()
            with file.open("rb") as data:
                while chunk := data.read(1024 * 1024):
                    if stop.is_set():
                        return
                    digest.update(chunk)
                if expected is None and not data.tell():
                    errors[path] = "empty_file"
            hashes[path] = digest.hexdigest()
            if expected is not None and hashes[path] != expected:
                errors[path] = "digest_mismatch"
        except (OSError, RuntimeError):
            errors[path] = "artifact_io_error"
    if hashes:
        detail["artifact_sha256"] = hashes
    if errors:
        first = next(iter(errors))
        detail.update(error=errors[first], artifact=first, artifact_errors=errors)
        return False
    return True


def retained_temp(folder, key):
    tmp = folder / ("t-" + key) / "tmp"
    try:
        tmp.lstat()
    except FileNotFoundError:
        return False
    except OSError:
        pass
    return True


def remove_readonly(func, path, error):
    # Retry only a private, read-only regular file, never a link or directory.
    info = os.lstat(path)
    if (func not in (os.remove, os.unlink) or not isinstance(error[1], PermissionError)
            or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not info.st_file_attributes & stat.FILE_ATTRIBUTE_READONLY):
        raise error[1]
    os.chmod(path, stat.S_IWRITE)
    func(path)


def bind_shards(spec, folder, previous):
    sharded = [t for t in spec["tasks"] if "shards" in t]
    require(not previous or sharded, "--resume-from requires tasks with shards")
    if not previous:
        return
    old = folder.parent / ("b-" + previous)
    require(old != folder and old.resolve() == old, "resume under a new ID from a local batch")
    regular_file(old / "state.db", message="unknown resume batch")
    with closing(connect(old, readonly=True, committed=True)) as db:
        db.execute("BEGIN")
        context = submission_context(db)
        require(context["identity"].get("project") == spec.get("project") and
                not context["identity"].get("cwd_changed"), "resume from the original project and directory")
        if db.execute("SELECT 1 FROM task WHERE ended IS NULL").fetchone():
            require(owner_alive(db, old) is False, "resume source still active or unverified")
        for task in sharded:
            row = db.execute("SELECT detail FROM task WHERE id=?", (task["id"],)).fetchone()
            require(row, "resume task missing")
            detail = json.loads(row["detail"])
            if "pid" not in detail and not os.path.lexists(old / ("t-" + task["id"]) / "shards"):
                continue  # No prior worker or shard files to reuse.
            if not detail.get("tree_exited"):
                require(detail.get("pid") and detail.get("born") and
                        win.identity(detail["pid"]) != detail["born"], "previous worker exit unconfirmed")
            task["_resume"] = dict(batch=previous, plan_id=context["identity"]["plan_id"],
                                   contract=detail.get("shard_contract"), pinned=detail.get("shard_commits"))


def shard_contract(task):
    # A new batch may extend the graph. Each shard separately binds its parents.
    fields = ("id", "argv", "env", "cwd", "inputs", "_bound")
    return evidence.fingerprint({k: task[k] for k in fields if k in task})


def check_shards(task, root, stop):
    commits, files, missing = {}, {}, []
    contract = shard_contract(task)
    files["index.json"] = shard_file(root / "index.json", stop=stop)
    for key in shard_order(task["shards"]):
        if stop.is_set():
            raise ValueError("shard check stopped")
        prefix = "s-" + key
        try:
            parents = {k: commits[k] for k in task["shards"][key]}
            digest, members = read_shard(root / prefix, key, contract, parents, stop=stop)
        except (OSError, ValueError, TypeError, KeyError):
            missing.append(key)
            continue
        commits[key] = digest
        files[prefix + "/commit.json"] = digest
        files.update({prefix + "/" + name: value for name, value in members.items()})
    detail = dict(shard_commits=commits, shard_files=files, pending_shards=missing)
    if task.get("_resume") and (root / "reuse.json").exists():
        raw = shard_file(root / "reuse.json", small=True, stop=stop)
        keys = json.loads(raw)
        require(isinstance(keys, list) and all(isinstance(k, str) and k in commits for k in keys),
                "invalid shard reuse record")
        detail["reused_shards"] = len(set(keys))
        files["reuse.json"] = hashlib.sha256(raw).hexdigest()
    return detail


def finalize(task, tmp, result, stop):
    """Only the supervisor commits results. A late worker cannot change a terminal state."""
    import shutil

    detail = {}
    try:
        if tmp.resolve() != tmp or tmp.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            detail["temp_retained"] = True
        else:
            shutil.rmtree(tmp, onerror=remove_readonly)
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
        if not check_artifacts(task, stop, detail):
            result = "invalid_artifact"
    if "shards" in task and not stop.is_set():
        try:
            detail.update(check_shards(task, tmp.parent / "shards", stop))
        except (OSError, ValueError, RuntimeError):
            detail.update(shard_commits={}, pending_shards=list(task["shards"]))
        if detail["pending_shards"] and result == "succeeded":
            result = "invalid_artifact"
            detail["error"] = "unverified_shard: " + detail["pending_shards"][0]
    if "result" in task and result != "cancelled" and not stop.is_set():
        # Report evidence survives a producer raising after publication. Never
        # promote process or artifact failure to success based on a report.
        try:
            detail["result"], detail["result_sha256"] = read_result_evidence(report_path(task), task)
        except (ValueError, OSError, RuntimeError, OverflowError) as exc:
            if isinstance(exc, CheckFailure):
                detail.update(checks_failed=True, result=exc.report, result_sha256=exc.digest)
                if not set(task.get("required_checks", ())) <= exc.report.get("checks", {}).keys():
                    detail["result_evidence"] = "missing_checks"
            else:
                detail["result_evidence"] = "not_produced" if isinstance(exc, FileNotFoundError) else "unrecorded"
            if hasattr(exc, "rejected"):
                try:
                    with (tmp.parent / "rejected.result").open("xb") as rejected:
                        rejected.write(exc.rejected)
                        rejected.flush()
                        os.fsync(rejected.fileno())
                except OSError:
                    pass  # Keep unrecorded. Strict audit will withhold acknowledgement.
                else:
                    detail.update(result_evidence="rejected", rejected_sha256=hashlib.sha256(exc.rejected).hexdigest())
            if isinstance(exc, FileNotFoundError):
                message = "result_not_produced"
            elif isinstance(exc, json.JSONDecodeError):
                message = f"result: invalid JSON at line {exc.lineno}, column {exc.colno}"
            else:
                message = str(exc) if type(exc) in (ValueError, CheckFailure) else "unreadable_or_invalid_json"
            if result == "succeeded":
                result = "check_failed" if detail.get("checks_failed") and "result_evidence" not in detail else "invalid_result"
                detail["error"] = message
            else:
                detail["result_error"] = message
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
        from concurrent.futures import Future
        self.result = Future()
        self.started = time.monotonic()
        self.measurement = {}
        self.deadline = self.started + task.get("check_timeout", 3600)

    def unavailable(self, reason):
        if self.outcome is None:
            return "check_unavailable", dict(error=reason)
        outcome = "check_unavailable" if self.outcome == "succeeded" else self.outcome
        return outcome, dict(temp_unverified=True, error=reason)

    def overdue(self):
        # Sample time first. A completed worker has already judged its own
        # deadline, even if the scheduler was delayed by a database writer.
        return time.monotonic() >= self.deadline and not self.result.done()

    def timed_out(self):
        if self.outcome is None:
            return "check_timeout", dict(error="preflight_timeout")
        result = "check_timeout" if self.outcome == "succeeded" else self.outcome
        return result, dict(temp_unverified=True, check_error="check_timeout")

    def run(self):
        try:
            if self.outcome is None:
                result, detail = preflight(self.task, self.stop, self.measurement) or (None, {})
                self.measurement["preflight_seconds"] = round(time.monotonic() - self.started, 6)
            else:
                result, detail = finalize(self.task, self.tmp, self.outcome, self.stop)
            if time.monotonic() >= self.deadline:
                result, detail = self.timed_out()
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
    elif task["artifacts"] and code == 0 and state in ("succeeded", "check_failed", "invalid_result"):
        artifacts = "passed"
    if detail.get("checks_failed"):
        report = "failed" if detail.get("result_evidence") == "missing_checks" else "passed"
        checks = "failed"
    elif state == "invalid_result" or detail.get("result_evidence"):
        report = "failed"
    elif state == "succeeded" and "result" in detail:
        report = "passed"
        checks = "not_declared"
        if detail["result"].get("checks"):
            checks = "passed" if "required_checks" in task else "reported_only"
    return dict(exit_code="unverified" if code is None else "passed" if code == 0 else "failed",
                artifacts=artifacts, result=report, business_checks=checks)


def supervise(folder, lease):
    import shutil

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
        runtime = dict(db.execute("SELECT * FROM runtime").fetchone())
        if "kernel_sha256" in runtime:
            require(runtime["kernel_sha256"] == kernel_digest(), "runner changed during registration")
        db.execute("UPDATE runtime SET supervisor=?", (VERSION,))
        db.execute("PRAGMA user_version=2")  # Successful reports bind their exact source bytes.
    wake = event(folder, "result")
    observer = event(folder, "observer")
    control = event(folder, "control")
    tasks = {t["id"]: t for t in spec["tasks"]}
    pool = coordination.Pool(folder, spec.get("_limits", {}), Path(spec.get("_resource_root", folder.parent)),
                             tasks=tasks.values(), project=spec.get("project"))
    demands = {k: coordination.demand(t, spec.get("resource_group"), pool.limits) | coordination.output_locks(t)
               for k, t in tasks.items()}
    reservations = {k: coordination.reservation(t) for k, t in tasks.items()}
    produced = {}
    state = dict.fromkeys(tasks, "queued")
    jobs = {}
    checks = {}
    workers = []
    probes = {}
    measurements = {}
    probe_workers = []
    started = time.monotonic() - (win.ticks() / 1000 - owner["start_tick"])
    stalled_since = None
    probe_stalled_since = None
    queue_deadlines = {k: started + t["queue_timeout"] for k, t in tasks.items()
                       if "queue_timeout" in t}
    deadlines = {}
    for k, t in tasks.items():
        if "deadline" in t:
            latest = deadline_time(t["deadline"]) - t.get("estimated_seconds", 0)
            deadlines[k] = started + latest - owner["started"]
            queue_deadlines[k] = min(deadlines[k], queue_deadlines.get(k, math.inf))
    dispatch_order = sorted(tasks, key=lambda k: (PRIORITY[tasks[k].get("priority", "normal")],
                                                   queue_deadlines.get(k, math.inf)))
    directories = {cwd: Path(cwd) for cwd in {t["cwd"] for t in tasks.values()}}
    volumes = {key: directories[t["cwd"]] for key, t in tasks.items()}
    reserve = spec["reserve_mb"] * win.MIB
    min_free = pool.limits.get("min_free_mb", 0)
    last_reasons = {}
    admission = {}

    def admission_block(key, task):
        required = max(min_free, task.get("min_host_free_mb", 0))
        if required and (available := coordination.available_mb()) < required:
            return dict(reason="min_free_mb", required_mb=required, available_mb=available)
        if required := task.get("min_disk_free_mb"):
            try:
                cwd = volumes[key]
                available = min(shutil.disk_usage(folder).free, shutil.disk_usage(cwd).free) // win.MIB
            except OSError:
                available = None
            if available is None or available < required:
                return dict(reason="min_disk_free_mb", required_mb=required, available_mb=available)
        return None

    low_since = {}
    next_sample = 0

    def below_reserve(directory):
        try:
            # A predecessor may still be creating the working directory.
            while not directory.exists() and directory != directory.parent:
                directory = directory.parent
            return shutil.disk_usage(directory).free < reserve
        except OSError:
            return True

    def bind_detail(key, detail):
        if key in measurements:
            detail.update(measurements[key])
        if tasks[key]["artifacts"]:
            detail["artifact_files_declared"] = len(tasks[key]["artifacts"])
            if "artifact_sha256" in detail or "artifact_errors" in detail:
                detail["artifact_files_passed"] = len(detail.get("artifact_sha256", {}).keys()
                                                      - detail.get("artifact_errors", {}).keys())
        program = Path(tasks[key]["argv"][0]).stem.lower()
        if program in ("wsl", "docker", "podman"):
            detail.update(telemetry_scope="windows_bridge", guest=program, guest_activity="unknown")
        if "conditions" in tasks[key]:
            detail["conditions"] = tasks[key]["conditions"]
        if tasks[key].get("_bound"):
            detail["generated_inputs"] = tasks[key]["_bound"]
        if "shards" in tasks[key]:
            detail["shard_contract"] = shard_contract(tasks[key])
            prior = tasks[key].get("_resume")
            if prior and prior["contract"] != detail["shard_contract"]:
                detail["reuse_skipped"] = "shard_contract_changed"

    sequence = 0

    def write_terminal(key, outcome, detail):
        nonlocal sequence
        sequence += 1
        bind_detail(key, detail)
        if outcome == "queue_timeout":
            if key in deadlines and deadlines[key] == queue_deadlines[key]:
                detail["error"] = "admission_deadline"
            if key in last_reasons:
                detail["admission"] = admission.get(key, dict(reason=last_reasons[key]))
        for field in ("retry_of", "workload"):
            if field in tasks[key]:
                detail[field] = tasks[key][field]
        detail["verification"] = verification(tasks[key], outcome, detail)
        if detail["verification"]["artifacts"] == "passed":
            task = tasks[key]
            fresh = task.get("fresh_artifacts", False) or (
                "result" in task and all(Path(k) == Path(task["result"]) for k in task["artifacts"]))
            detail["artifact_policy"] = dict(fresh=fresh, digest=all(task["artifacts"].values()))
        detail.pop("checks_failed", None)
        db.execute("UPDATE task SET state=?,detail=?,ended=?,event_seq=? WHERE id=?",
                   (outcome, json.dumps(detail), time.time(), sequence, key))

    def block_dependents(terminal):
        # Tasks are topologically ordered. Descendants of a failed task have
        # never been admitted, so they own no probes, processes or leases.
        for key, task in tasks.items():
            if state[key] != "queued" or not any(dep in terminal for dep in task["after"]):
                continue
            detail = {}
            if db.execute("SELECT cancelled FROM task WHERE id=?", (key,)).fetchone()[0]:
                outcome = "cancelled"
            elif time.monotonic() >= queue_deadlines.get(key, math.inf):
                outcome = "queue_timeout"
                detail["queue_seconds"] = round(time.monotonic() - started, 3)
            else:
                outcome = "blocked"
            write_terminal(key, outcome, detail)
            terminal[key] = outcome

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
                # The first committed terminal write wins over later requests.
                # A running cancellation remains binding during finalization.
                if request:
                    if outcome != "cancelled":
                        if detail.get("temp_unverified") and "error" in detail:
                            detail["check_error"] = detail["error"]
                        for field in ("result", "result_sha256", "result_evidence", "result_error",
                                      "checks_failed", "error", "input", "artifact", "artifact_sha256", "artifact_errors"):
                            detail.pop(field, None)
                    outcome = "cancelled"
            write_terminal(key, outcome, detail)
            terminal = {key: outcome}
            if outcome != "succeeded":
                block_dependents(terminal)
            if all(k in terminal or s not in ACTIVE for k, s in state.items()):
                db.execute("UPDATE owner SET wall_seconds=?", (time.monotonic() - started,))
                db.execute("UPDATE runtime SET supervisor_cpu_ms=?", (round(time.process_time() * 1000, 2),))
        if outcome == "succeeded":
            produced[key] = detail.get("artifact_sha256", {})
        state.update(terminal)
        pool.release(key)
        win.check(win.signal(wake))
        win.signal(observer)

    def reconcile_checks():
        nonlocal stalled_since
        workers[:] = [w for w in workers if not w.result.done()]
        for key, (check, stats) in list(checks.items()):
            if check.result.done():
                result, detail = check.result.result()
                stats.update(detail)
            elif cancelled.get(key) == 2 or check.overdue():
                check.stop.set()
                if cancelled.get(key) == 2:
                    result = "cancelled"
                    stats["temp_unverified"] = True
                else:
                    result, detail = check.timed_out()
                    stats.update(detail)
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

    activity = {}

    def sample_progress():
        for key, job in jobs.items():
            task = tasks[key]
            if not task.get("stall_warn") or job.deadline is not None or win.wait([job.process], 0):
                continue
            paths = [*task["artifacts"], *task.get("watch", [])]
            paths += [task[k] for k in ("checkpoint", "result") if k in task]
            stamps = []
            for path in paths:
                try:
                    info = (Path(task["cwd"]) / path).lstat()
                    stamps.append((info.st_size, info.st_mtime_ns))
                except OSError:
                    stamps.append(None)
            last, previous, warned = activity.get(key, (job.started, stamps, False))
            changed = job.directory_activity()
            last = max(last, job.last_output_tick) if stamps == previous and not changed else now
            quiet = now - last >= task["stall_warn"]
            activity[key] = last, stamps, quiet
            if quiet == warned:
                continue
            detail = json.loads(db.execute("SELECT detail FROM task WHERE id=?", (key,)).fetchone()[0])
            if quiet:
                try:
                    accounting = job.query(1, win.Accounting)
                    peak = job.query(9, win.Limits).peak_job
                except OSError:
                    activity.pop(key)
                    continue
                detail["stall_warning"] = dict(idle_seconds=int(now - last), peak_bytes=peak,
                                               cpu_ms=(accounting.user + accounting.system) // 10000,
                                               at_tick=win.ticks(), reason="no_observed_output_or_file_change",
                                               telemetry_scope=detail.get("telemetry_scope", "windows_job_tree"))
                if detail.get("guest"):
                    detail["stall_warning"].update(guest=detail["guest"], guest_activity="unknown")
                if job.watch_dirs and not all(job.watch_dirs.values()):
                    detail["stall_warning"]["watch_unavailable"] = True
            else:
                detail.pop("stall_warning", None)
            db.execute("UPDATE task SET detail=? WHERE id=?", (json.dumps(detail), key))
            win.signal(observer)
            win.signal(wake)

    def supervise_running():
        for key, job in list(jobs.items()):
            try:
                if job.deadline is None:
                    reason = None
                    if not job.reason and not win.wait([job.process], 0):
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
                try:
                    partial = job.exit_evidence()
                except OSError:
                    partial = {}
                job.close()
                del jobs[key]
                finish(key, "cleanup_error", pid=job.pid, born=job.created, **partial,
                       error="timeout" if isinstance(exc, TimeoutError)
                       else getattr(exc, "winerror", None) or exc.errno)
                continue
            job.close()
            del jobs[key]
            stats.update(pid=job.pid, born=job.created, queue_seconds=job.queue_seconds,
                         launch_tick=win.ticks() / 1000 - (time.monotonic() - job.started))
            bind_detail(key, stats)
            result = outcome(tasks[key], job, stats["exit_code"])
            state[key] = "checking"
            with db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("UPDATE task SET state='checking',detail=? WHERE id=?",
                           (json.dumps(stats), key))
                if db.execute("SELECT cancelled FROM task WHERE id=?", (key,)).fetchone()[0]:
                    result = "cancelled"  # Inspect any checkpoint even if the process won the wake race.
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
            if blocked := admission_block(key, task):
                admission[key] = blocked
                pool.reasons[key] = blocked["reason"]
                return "deferred", {}
            dest = folder / ("t-" + key)
            try:
                if "shards" in task:
                    contract = shard_contract(task)
                    old = task.get("_resume")
                    if old and old["contract"] != contract:
                        old = None  # New batch, new binding: recompute every shard.
                    directory = dest / "shards"
                    previous = folder.parent / ("b-" + old["batch"]) / dest.name / "shards" if old else None
                    cfg = dict(graph=task["shards"], contract=contract, pinned=old["pinned"] if old else None,
                               previous=str(previous) if old else None)
                    raw = evidence.encode(cfg)
                    if len(raw) > 1048576:
                        return "launch_error", dict(error="shard graph exceeds 1 MiB")
                dest.mkdir()
                if "shards" in task:
                    directory.mkdir()
                    (directory / "index.json").write_bytes(raw)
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
                detail = dict(pid=job.pid, born=job.created, queue_seconds=job.queue_seconds,
                              launch_tick=win.ticks() / 1000 - (time.monotonic() - job.started))
                bind_detail(key, detail)
                db.execute("UPDATE task SET state='running',detail=? WHERE id=?",
                           (json.dumps(detail), key))
                return
            try:
                dest.rmdir()
            except OSError:
                detail["temp_unverified"] = True
            return failure, detail

    def dispatch_ready():
        nonlocal probe_stalled_since, next_sample
        probe_workers[:] = [w for w in probe_workers if not w.result.done()]
        if len(probe_workers) < CHECK_SLOTS or not all(w.stop.is_set() for w in probe_workers):
            probe_stalled_since = None
        elif probe_stalled_since is None:
            probe_stalled_since = time.monotonic()
        used = sum(reservations[k] for k in (*jobs, *probes))
        for key in dispatch_order:
            task = tasks[key]
            if state[key] != "queued":
                continue
            if key in cancelled:
                finish(key, "cancelled")
                continue
            deadline = queue_deadlines.get(key, math.inf)
            if time.monotonic() >= deadline:
                finish(key, "queue_timeout", queue_seconds=round(time.monotonic() - started, 3))
                continue
            if any(state[d] != "succeeded" for d in task["after"]):
                continue
            if key in probes:
                probe = probes[key]
                if probe.overdue():
                    used -= reservations[key]
                    finish(key, "check_timeout", error="preflight_timeout")
                    continue
                if not probe.result.done():
                    if now - probe.started >= 1:
                        pool.reasons[key] = "preflight"
                    continue
                result, detail = probe.result.result()
                measurements[key] = probe.measurement
                if result:
                    used -= reservations[key]
                    finish(key, result, **detail)
                    continue
            else:
                if len(jobs) + len(probes) >= spec["parallel"]:
                    continue
                if used + reservations[key] > spec["memory_mb"]:
                    continue
            blocked = admission_block(key, task)
            if blocked:
                if key in probes:
                    probes.pop(key)
                    used -= reservations[key]
                pool.release(key)
                admission[key] = blocked
                pool.reasons[key] = blocked["reason"]
                continue
            admission.pop(key, None)
            if low or volumes[key] in full:
                # Allow active temp cleanup and one fresh sample before failing a ready task.
                if (checks or not sampled or now - low_since[volumes[key]] < 1
                        or any(volumes[k] == volumes[key] or low for k in jobs)):
                    continue
                if not (below_reserve(folder) or below_reserve(volumes[key])):
                    next_sample = 0
                    return
                finish(key, "disk_limit")
                continue
            if stalled_since is not None:
                if time.monotonic() - stalled_since >= 1:
                    finish(key, "check_unavailable", error="check_workers_unavailable")
                continue
            if key in probes:
                probes.pop(key)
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
                used += reservations[key]
                if needed:
                    probe = Check(folder, task, None, None)
                    try:
                        probe.start()
                    except (RuntimeError, OSError):
                        used -= reservations[key]
                        finish(key, "check_unavailable", error="preflight_start_error")
                        continue
                    probes[key] = probe
                    probe_workers.append(probe)
                    continue
            # Timer-driven sampling must never authorize a launch on stale
            # space data. Retry admission after a transient dip.
            if (not sampled or time.monotonic() >= next_sample) and (
                    below_reserve(folder) or below_reserve(volumes[key])):
                pool.release(key)
                # Invalidate the whole sample before admitting another probe.
                next_sample = 0
                return
            error = launch_ready(key, task, deadline)
            if error:
                used -= reservations[key]
                if error[0] == "deferred":
                    pool.release(key)
                else:
                    finish(key, error[0], **error[1])
                continue
            state[key] = "running"
            win.signal(observer)
            win.signal(wake)

    def wait_for_event():
        running = [j.process for j in jobs.values() if j.deadline is None]
        deadlines = [next_sample, *(c.deadline for c, _ in checks.values())]
        deadlines.extend(c.deadline for c in probes.values() if not c.result.done())
        deadlines.extend(d for k, d in queue_deadlines.items() if state[k] == "queued")
        delay = 0.02 if len(running) != len(jobs) else 1
        if pool.contended or pool.retired:
            delay = min(delay, 0.05)
        if pool.capacity_wait:
            if pool.changed:
                running.append(pool.changed)
            # Auto-reset events wake one waiter. Give other contenders a last
            # chance before a short queue deadline, including across sessions.
            if any(state[k] == "queued" and d - time.monotonic() <= 1 for k, d in queue_deadlines.items()):
                delay = min(delay, 0.05)
        delay = min(delay, max(0, min(deadlines) - time.monotonic()))
        win.wait([control, *running], math.ceil(delay * 1000))

    try:
        if any(demands.values()):
            pool.listen()
        while any(s in ACTIVE for s in state.values()):
            pool.begin_round()
            pool.retry_releases()
            requests = list(db.execute("SELECT id,cancelled,grace FROM task WHERE cancelled"))
            cancelled = {k: n for k, n, _ in requests}
            offset = time.monotonic() - win.ticks() / 1000
            grace = {k: until + offset if until else 0 for k, _, until in requests}
            now = time.monotonic()
            sampled = now >= next_sample
            if sampled:
                low = below_reserve(folder)
                pending = {volumes[k] for k, s in state.items() if s in ("queued", "running")}
                full = {directory for directory in pending if below_reserve(directory)}
                for directory in pending:
                    if low or directory in full:
                        low_since.setdefault(directory, now)
                    else:
                        low_since.pop(directory, None)
                next_sample = now + 1
                sample_progress()
            supervise_running()
            reconcile_checks()
            dispatch_ready()
            # Publish only transitions, never a heartbeat write per queued task.
            for key in [k for k in pool.waiting if state[k] != "queued"]:
                pool.release(key)
            if pool.reasons != last_reasons:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    for key in last_reasons.keys() | pool.reasons.keys():
                        reason = pool.reasons.get(key)
                        if state[key] == "queued" and reason != last_reasons.get(key):
                            detail = {"waiting_for": reason} if reason else {}
                            if reason and key in admission:
                                detail["admission"] = admission[key]
                            db.execute("UPDATE task SET detail=? WHERE id=?", (json.dumps(detail), key))
                last_reasons = pool.reasons.copy()
            if jobs or checks or "queued" in state.values():
                wait_for_event()
    finally:
        for job in jobs.values():
            job.close()
        win.close(wake)
        win.close(observer)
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


def unpack_task(r, alive):
    item = dict(r)
    detail = json.loads(item.pop("detail"))
    require(isinstance(detail, dict) and item.keys().isdisjoint(detail), "invalid task detail")
    item.update(detail)
    if alive is None and r["ended"] is None:
        item["owner_unverified"] = True
    return item


def task_info(r, folder, alive, include_results=False, full=False):
    key = r["id"]
    item = unpack_task(r, alive)
    hashes = item.pop("input_hashes", None)
    if hashes:
        item["inputs"] = json.loads(hashes)
    if "verification" not in item:
        # Old batches and interrupted jobs do not retain the original plan.
        status = "pending" if item["ended"] is None else "unknown"
        item["verification"] = dict.fromkeys(EVIDENCE, status)
        if "exit_code" in item:
            item["verification"]["exit_code"] = "passed" if item["exit_code"] == 0 else "failed"
    if "shard_commits" in item:
        item["completed_shards"] = len(item["shard_commits"])
    if not full:
        if "process_tree" in item:
            item["process_tree"].pop("records", None)
        item.pop("shard_commits", None)
        item.pop("shard_files", None)
        for field in ("stdout_sha256", "stderr_sha256", "artifact_sha256", "artifact_errors", "result_sha256"):
            item.pop(field, None)
    if not include_results:
        item.pop("result", None)
    if "pid" in item:
        folder = coordination.output_identity(folder)
        for stream in ("stdout", "stderr"):
            item[stream + "_log"] = str(folder / ("t-" + key) / (stream + ".log"))
    item.pop("grace", None)
    item["cancelled"] = int(bool(r["cancelled"]))
    return item


def record_delivery(db, command, item, grace=0, prior_grace=None, observed=None):
    key = item["id"]
    if command == "cancel" and item["state"] in ACTIVE:
        # A request during checking can also stop the check worker.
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
        item["received"] = observed if observed is not None else time.time()
        db.execute("UPDATE task SET received=? WHERE id=?", (item["received"], key))
    if command in ("run", "collect"):
        require(item["ended"], "cannot collect active task")
        item["new"] = not item["consumed"]
        if item["new"]:
            item["consumed"] = time.time()
            db.execute("UPDATE task SET consumed=? WHERE id=?", (item["consumed"], key))


def interrupt_unfinished(db, folder):
    sequenced = any(r[1] == "event_seq" for r in db.execute("PRAGMA table_info(task)"))
    for row in list(db.execute("SELECT id,detail FROM task WHERE ended IS NULL")):
        detail = json.loads(row["detail"])
        if retained_temp(folder, row["id"]):
            detail["temp_retained"] = True
        db.execute("UPDATE task SET state='interrupted',detail=?,ended=? WHERE id=?",
                   (json.dumps(detail), time.time(), row["id"]))
        if sequenced:
            db.execute("UPDATE task SET event_seq=(SELECT coalesce(max(event_seq),0)+1 FROM task) WHERE id=?",
                       (row["id"],))


def snapshot(db, folder, command, ids, *, include_results=False, grace=0, collect=False,
             brief=False, limit=None, observed=None, observe=False, audited=False):
    # Decide selection and acknowledgement from small rows. Fetch large
    # details only for candidate events, never for the run acknowledgement.
    headers = "id,state,ended,received,consumed"
    lazy = command in ("wait_any", "collect", "run") or (command == "recover" and bool(ids))
    fields = headers if lazy else "*"
    if command == "summary":
        # Input manifests are only returned by recover and receipts.
        fields = headers + ",detail,cancelled"
    query = f"SELECT {fields} FROM task ORDER BY ended IS NULL, ended, rowid"
    if observe:
        db.execute("BEGIN")
    rows = list(db.execute(query))
    require(ids <= {r["id"] for r in rows}, "unknown task")
    alive = owner_alive(db, folder) if any(r["ended"] is None for r in rows) else True
    # A dead supervisor only authorizes a state transition in a mutating command.
    unrecovered = observe and alive is False
    if unrecovered:
        alive = None
    write = command in ("run", "collect", "cancel") or alive is False or (
        command == "wait_any" and any(r["ended"] and not r["consumed"] and (collect or not r["received"])
                                      and (not ids or r["id"] in ids) for r in rows))
    with db:
        if write:
            db.execute("BEGIN IMMEDIATE")
            if audited:
                db.execute("UPDATE audit_policy SET completed=1 WHERE completed=0")
            elif command in ("run", "collect") or collect:
                # A different client may have upgraded the policy while we waited.
                require(audit_status(db) is not False,
                        f"verification required before acknowledgement. Use ltr run {folder.name[2:]} --brief --audit")
            if alive is False:
                interrupt_unfinished(db, folder)
            rows = list(db.execute(query))
        result = []
        more = False
        # Compact JSON reserves 640 bytes for the bounded batch ID, host,
        # supervisor, execution and paging fields. Charge "new" before commit.
        remaining = 4096 - 640
        for r in rows:
            key = r["id"]
            if ids and key not in ids:
                continue
            if command == "wait_any" and (not r["ended"] or r["consumed"]):
                continue
            if limit and len(result) >= limit:
                more = True
                break
            if command == "run":
                item = dict(r)
                record_delivery(db, command, item)
                result.append(item)
                continue
            if lazy:
                fields = headers + ",detail,cancelled" if brief else "*"
                detail = db.execute(f"SELECT {fields} FROM task WHERE id=?", (key,)).fetchone()
                # A replaying wait holds no writer lock. Terminal details are
                # immutable, but another collector can advance delivery times.
                r = dict(detail) | dict(r) if command == "wait_any" and not write else detail
            item = task_info(r, folder, alive, include_results, full=command == "recover" and include_results)
            if unrecovered and r["ended"] is None:
                item["owner_exited"] = True
            item_brief = None
            if brief:
                item_brief = evidence.event_task(item)
                # Reserve the larger (already collected) acknowledgement too,
                # so the entire page fits a later collect --brief even on retry.
                size = len(json.dumps(dict(item_brief, new=False), separators=(",", ":"))) + 1
                if collect or command == "collect":
                    item_brief["new"] = not item["consumed"]
                if size > remaining:
                    require(command != "collect", "too many IDs for brief collection; select fewer IDs")
                    require(result, "event exceeds brief budget; use wait_any without --brief")
                    more = True
                    break
                remaining -= size
            prior_grace = r["grace"] if "grace" in r.keys() else None
            record_delivery(db, "collect" if collect else command, item, grace, prior_grace,
                            observed.get(key) if observed else None)
            result.append(item_brief if brief else item)
        active = any(not r["ended"] and (not ids or r["id"] in ids) for r in rows)
        return result, active, any(not r["ended"] for r in rows), alive is None, more


def terminal_state(counts):
    if "cleanup_error" in counts or "interrupted" in counts:
        return "interrupted"
    if "needs_input" in counts:
        return "needs_input"
    return "succeeded" if set(counts) == {"succeeded"} else "failed"


def decision_flags(counts, rows):
    flags = {}
    for row in rows:
        if row.get("verification", {}).get("business_checks") == "failed":
            flags.update(has_failed_checks=True, has_failure=True)
        if row.get("result_evidence") in ("not_produced", "unrecorded", "rejected", "missing_checks"):
            flags["has_result_error"] = True
    if "needs_input" in counts:
        flags["needs_input"] = True
    if counts.keys() - {*ACTIVE, "succeeded", "needs_input", "blocked"}:
        flags["has_failure"] = True
    return flags


def batch_status(rows, active):
    counts = Counter(r["state"] for r in rows)
    if any(r.get("owner_exited") for r in rows):
        state = "unrecovered"
    elif any(r.get("owner_unverified") for r in rows):
        state = "owner_unverified"
    else:
        state = "running" if active else terminal_state(counts)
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
    # The supervisor commits wall_seconds with the last terminal task.
    owner = dict(db.execute("SELECT * FROM owner").fetchone())
    pending = [r["id"] for r in rows if r["ended"] is None]
    failed = [r for r in rows if r["ended"] and r["state"] != "succeeded"]
    summary = batch_status(rows, active)
    summary.update(decision_flags(summary["counts"], rows))
    summary.update(evidence.decisions(rows))
    policies = [r.get("artifact_policy") for r in rows if r["verification"]["artifacts"] == "passed"]
    if policies:
        summary["artifacts_fresh"] = None if None in policies else sum(p["fresh"] for p in policies)
        if any(p and p["digest"] for p in policies):
            summary["artifacts_pinned"] = sum(bool(p and p["digest"]) for p in policies)
    elapsed = (None if summary["state"] in ("owner_unverified", "unrecovered")
               else batch_elapsed(owner, active, None if active else max(r["ended"] for r in rows)))
    resources = dict(wall_seconds=round(elapsed, 3) if elapsed is not None else None,
                     cpu_ms=round(sum(r.get("cpu_ms", 0) for r in rows), 2),
                     max_task_peak_bytes=max(r.get("peak_bytes", 0) for r in rows),
                     measured_tasks=sum("cpu_ms" in r for r in rows))
    fields = ("id", "state", "exit_code", "admission", "error", "result_error", "result_evidence", "artifact", "input", "stdout_log", "stderr_log",
              "termination_reason", "exited_during_grace",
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
        if summary["truncated"] > 8:
            summary["truncated_omitted"] = summary["truncated"] - 8
        summary["truncated_tasks"] = [r["id"] for r in rows
                                      if r.get("stdout_truncated") or r.get("stderr_truncated")][:8]
    if failures:
        root = failures[0]
        if root.get("temp_unverified") or root["state"] in ("interrupted", "cleanup_error"):
            summary["next_action"] = "inspect BATCH"
            summary["action_reason"] = "verify_cleanup"
        elif root["state"] == "needs_input":
            summary["next_action"] = f"recover BATCH {root['id']} --results"
            summary["action_reason"] = "decision_required"
        elif root.get("result_error") or root["state"] in ("invalid_result", "check_failed"):
            summary["action_reason"] = root["state"]
            summary["next_action"] = f"recover BATCH {root['id']} --results"
        elif root["state"] == "input_changed":
            summary["next_action"] = "inspect BATCH --verify-inputs"
        elif root["state"] == "queue_timeout":
            summary["next_action"] = "inspect BATCH" if root.get("error") == "admission_deadline" else "resources"
            summary["action_reason"] = root.get("error") or root.get("admission", {}).get("reason", "queue_timeout")
        elif root.get("pid") and (root.get("stderr_bytes") or root.get("stdout_bytes")):
            stream = " --stderr" if root.get("stderr_bytes") else ""
            summary["next_action"] = f"logs BATCH {root['id']}{stream} --tail 10"
        else:
            summary["next_action"] = f"recover BATCH {root['id']}"
        summary["retry"] = "review_first"
    summary.update(pending=pending[:8], resources=resources,
                   failures=[{k: r[k] for k in fields if k in r} for r in failures[:8]],
                   failures_omitted=max(0, len(failures) - 8))
    return summary


def workflow(db, folder, args, handle):
    was_active = (args.command == "run" and args.file is None and
                  db.execute("SELECT 1 FROM task WHERE ended IS NULL LIMIT 1").fetchone())
    timeout = args.timeout if args.command == "run" else 0
    deadline = time.monotonic() + timeout if timeout is not None else math.inf
    warned = {}
    announced = set()
    submitted = getattr(args, "registration", {}).get("execution") == "submitted"

    def announce(rows):
        for key, raw in rows:
            if key not in announced and json.loads(raw).get("pid"):
                base = folder / ("t-" + key)
                print(json.dumps(dict(event="started" if submitted else "log_paths", batch=args.batch, task=key,
                                      stdout_log=str(base / "stdout.log"), stderr_log=str(base / "stderr.log")),
                                 separators=(",", ":")), file=sys.stderr, flush=True)
                announced.add(key)

    while True:
        if getattr(args, "log_paths", False):
            announce(db.execute("SELECT id,detail FROM task WHERE state='running'").fetchall())
        if getattr(args, "monitor", False):
            for key, raw in db.execute("SELECT id,detail FROM task WHERE state='running'"):
                warning = json.loads(raw).get("stall_warning")
                if warning and warned.get(key) != warning["at_tick"]:
                    warned[key] = warning["at_tick"]
                    print(json.dumps(dict(batch=args.batch, task=key, event="stall_warning", **warning)),
                          file=sys.stderr, flush=True)
        remaining = deadline - time.monotonic()
        if (remaining <= 0 or not db.execute("SELECT 1 FROM task WHERE ended IS NULL LIMIT 1").fetchone()
                or not owner_alive(db, folder)):
            rows, active, *_ = snapshot(db, folder, "summary", set(), include_results=True,
                                        observe=args.command == "summary")
            if remaining <= 0 or not active or any(r.get("owner_unverified") for r in rows):
                break
        # Recheck even if a concurrent client consumed the notification.
        win.wait([handle], math.ceil(min(remaining, 2) * 1000))

    if getattr(args, "log_paths", False) and submitted:
        announce(db.execute("SELECT id,detail FROM task WHERE ended IS NOT NULL").fetchall())
    data = summarize(db, rows, active)
    if getattr(args, "quick", False) and len(rows) == 1:
        for key in ("exit_code", "peak_bytes"):
            if key in rows[0]:
                data[key] = rows[0][key]
    if args.command == "run" and args.file is None:
        data["execution"] = "rejoined" if was_active else "replayed"
    if args.results:
        data["results"] = {r["id"]: r["result"] for r in rows
                           if r["state"] == "succeeded" and "result" in r}
    if args.command == "run":
        if not active:
            if args.receipt or args.brief or args.audit:
                try:
                    data["receipt_bytes"] = evidence.publish(db, folder, receipt(folder))
                    data["receipt"] = "receipt.json"
                except (OSError, ValueError, sqlite3.Error) as exc:
                    data.update(receipt_error=type(exc).__name__, collected_now=0)
                    return data
            if args.audit:
                checked = receipt(folder, audit=True)
                data["audit"] = "passed" if checked["strict_complete"] else "failed"
                if data["audit"] == "failed":
                    data.update(collected_now=0, audit_issues=len(checked["issues"]) + checked["missing_result_digests"],
                                next_action="audit BATCH --strict")
                    return data
            # All rows are terminal. Use the same atomic acknowledgement as collect.
            ack, *_ = snapshot(db, folder, "run", set(), audited=args.audit_required)
            data.update(collected_now=sum(r["new"] for r in ack), uncollected=0)
        elif data["state"] != "owner_unverified":
            data["timed_out"] = True
    return data


def request_audit(db):
    # This separate policy also works for older ledgers without a context table.
    db.execute("CREATE TABLE audit_policy (completed INTEGER NOT NULL)")
    db.execute("INSERT INTO audit_policy VALUES (0)")


def audit_status(db):
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='audit_policy'").fetchone():
        return bool(db.execute("SELECT completed FROM audit_policy").fetchone()[0])
    return None


def submission_context(db):
    owner = db.execute("SELECT * FROM owner").fetchone()
    require(owner, "batch never committed")
    owner = dict(owner)
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='context'").fetchone():
        context = dict(db.execute("SELECT * FROM context").fetchone())
    else:
        context = dict(host_job="unknown", checks_required=None)
    completed = audit_status(db)
    if completed is not None:
        context.update(audit_requested=True, audit_completed=completed)
    identity = dict(plan_id=owner["fingerprint"][:12])
    if owner.get("project"):
        identity["project"] = owner["project"]
    if not context.get("cwd_digest"):
        identity["cwd_changed"] = None
    elif context["cwd_digest"] != cwd_digest():
        identity["cwd_changed"] = True
    return dict(context, identity=identity)


def operate(folder, args, context):
    regular_file(folder / "state.db", message="unknown batch")
    cmd = args.command
    db = connect(folder, readonly=cmd in ("summary", "recover"), committed=True)
    handle = None
    try:
        if cmd in ("run", "cancel", "wait_any"):
            handle = event(folder, "control" if cmd == "cancel" else "result")
        context.update(submission_context(db))
        identity = context["identity"]
        expected = getattr(args, "expect_plan", None)
        require(expected is None or expected == identity["plan_id"], "unexpected plan ID. Check summary BATCH --brief")
        if identity.get("cwd_changed") and cmd in ("run", "collect", "cancel", "wait_any"):
            require(expected, "different submission directory. Verify summary BATCH --brief, "
                    "then use --expect-plan PLAN_ID with run BATCH, wait_any, collect or cancel")
        if cmd == "run":
            if args.audit and not context.get("audit_requested"):
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    if db.execute("SELECT 1 FROM task WHERE consumed IS NULL LIMIT 1").fetchone():
                        if audit_status(db) is None:
                            request_audit(db)
                        context["audit_requested"] = True
            args.audit_required = bool(context.get("audit_requested"))
            args.audit = args.audit or args.audit_required
            if "monitor" in context:
                args.monitor = context["monitor"]
            elif args.file is None and db.execute("SELECT 1 FROM sqlite_master WHERE name='provenance'").fetchone():
                args.monitor = any(t.get("stall_warn") for t in
                                   json.loads(db.execute("SELECT plan FROM provenance").fetchone()[0])["tasks"])
        if cmd != "run" and context.get("audit_requested") and not context["audit_completed"]:
            require(cmd != "collect" and not (cmd == "wait_any" and args.collect),
                    f"verification required before acknowledgement. Use ltr run {args.batch} --brief --audit")
        if cmd in ("run", "summary"):
            return workflow(db, folder, args, handle)
        if cmd == "collect" and args.counts_only:
            rows, _, active, uncertain, _ = snapshot(db, folder, "run", set(args.ids))
            new = sum(r["new"] for r in rows)
            return dict(collected_now=new, already_collected=len(rows) - new, batch_active=active,
                        **({"owner_unverified": True} if uncertain else {}))
        if cmd != "wait_any":
            rows, active, batch_active, uncertain, more = snapshot(
                db, folder, cmd, set(args.ids), grace=getattr(args, "grace", 0),
                include_results=cmd == "recover" and args.results, brief=cmd == "collect" and args.brief,
                observe=cmd == "recover")
            if cmd == "cancel":
                win.check(win.signal(handle))
                if args.wait:
                    deadline = time.monotonic() + args.timeout if args.timeout is not None else math.inf
                    with closing_event(folder) as done:
                        while active and not uncertain:
                            rows, active, batch_active, uncertain, more = snapshot(db, folder, "recover", set(args.ids))
                            if not active or uncertain:
                                break
                            remaining = deadline - time.monotonic()
                            if remaining <= 0:
                                return dict(tasks=rows, active=True, batch_active=batch_active, timed_out=True)
                            win.wait([done], math.ceil(min(2, remaining) * 1000))
            response = dict(tasks=rows, batch_active=batch_active)
            if cmd == "cancel":
                response["active"] = active
            if uncertain:
                response["owner_unverified"] = True
                if any(t.get("owner_exited") for t in rows):
                    response["owner_exited"] = True
            return response
        deadline = time.monotonic() + args.timeout if args.timeout is not None else math.inf
        selection = set(args.ids)
        limit = args.limit or (16 if args.brief or args.collect else None)
        while True:
            # Peek without a write or an open cursor during the merge window.
            # Record delivery only for the final page after competing consumers.
            observed = {}
            if args.merge_ms:
                until = min(deadline, time.monotonic() + args.merge_ms / 1000)
                while True:
                    pending = ready = 0
                    for key, ended in db.execute("SELECT id,ended FROM task WHERE consumed IS NULL"):
                        if selection and key not in selection:
                            continue
                        if ended is None:
                            pending += 1
                        else:
                            ready += 1
                            observed.setdefault(key, time.time())
                    left = until - time.monotonic()
                    if not pending or not ready or (limit and ready >= limit) or left <= 0 or not owner_alive(db, folder):
                        break
                    win.wait([handle], math.ceil(min(2, left) * 1000))
            rows, active, batch_active, uncertain, more = snapshot(
                db, folder, cmd, selection, collect=args.collect, brief=args.brief, limit=limit,
                observed=observed)
            response = dict(active=active, batch_active=batch_active)
            if args.brief or args.collect or args.limit:
                response["more"] = more
            if uncertain:
                response["owner_unverified"] = True
            if rows:
                if args.collect:
                    response["collected_now"] = len(rows)
                return dict(response, tasks=rows)
            if not active:
                if not batch_active:
                    counts = Counter(state for state, in db.execute("SELECT state FROM task"))
                    details = (json.loads(d) for d, in db.execute(
                        "SELECT detail FROM task WHERE state NOT IN ('succeeded','blocked')"))
                    response.update(batch_state=terminal_state(counts), **decision_flags(counts, details))
                return dict(response, drained=True)
            if uncertain:
                return response
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return dict(response, timed_out=True)
            # The event is only a hint. Reconcile lost signals and supervisor death locally.
            win.wait([handle], math.ceil(min(remaining, 2) * 1000))
    finally:
        if handle is not None:
            win.close(handle)
        db.close()


def read_batch(folder, cutoff=None, *, full=False, report=None, project=None):
    with closing(connect(folder, readonly=True)) as db:
        db.execute("BEGIN")
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='registering'").fetchone():
            require(db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 1,
                    "inconsistent registration")
            raise RegistrationPending("batch registration has not committed")
        owner = db.execute("SELECT * FROM owner").fetchone()
        require(owner, "missing owner")
        owner = dict(owner)
        if project and owner.get("project") != project:
            return {"project": owner.get("project")}, []
        started = owner.get("started")
        require(started is None or (type(started) in (int, float) and math.isfinite(started)
                                    and started > 0), "invalid registration time")
        if cutoff is not None and (started is None or started < cutoff):
            return None
        fields = "id,state,ended,received,consumed,detail" if report in ("list", "ps", "archive", "storage", "seal") else "*"
        rows = list(db.execute(f"SELECT {fields} FROM task ORDER BY rowid"))
        require(rows, "incomplete batch")
        active = any(r["ended"] is None for r in rows)
        alive = owner_alive(db, folder) if active else True
        if report is None or full:
            tasks = [task_info(r, folder, alive, include_results=full, full=full) for r in rows]
        else:
            # Inventory consumers need measurements and status only. Validate
            # legacy input JSON, but don't retain manifests or build log paths.
            tasks = []
            for row in rows:
                item = unpack_task(row, alive)
                if report == "compare":
                    inputs = item.pop("input_hashes", None)
                    generated = item.pop("generated_inputs", None)
                    if inputs or generated:
                        item["input_id"] = evidence.fingerprint([json.loads(inputs) if inputs else {}, generated])[:12]
                elif report not in ("list", "ps", "archive", "storage", "seal"):
                    require("cancelled" in item, "invalid task record")
                    hashes = item.pop("input_hashes", None)
                    if hashes:
                        json.loads(hashes)
                    if report == "stats":
                        metrics = item.get("result", {}).get("metrics", {})
                        item["usage"] = {key: value for key, value in metrics.items()
                                         if key in ACCOUNTING_METRICS and type(value) in (int, float)
                                         and 0 <= value <= sys.maxsize}
                    for field in ("result", "artifact_sha256", "artifact_errors", "generated_inputs",
                                  "checkpoint", "artifact", "input"):
                        item.pop(field, None)
                tasks.append(item)
        for task in tasks:
            name(task["id"])
            require(isinstance(task["state"], str) and
                    (task["state"] in ACTIVE) == (task["ended"] is None), "invalid state")
            for key in ("ended", "received", "consumed", "seconds", "cpu_ms", "queue_seconds", "launched",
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
            snapshot = evidence.snapshot(db, folder, owner, summary, tasks)
            if report == "audit":
                # Resolve liveness before releasing the task snapshot. A normal
                # terminal commit may race a second probe after the read lock.
                if not active:
                    alive = owner_alive(db, folder)
                supervisor = "unknown" if alive is None else "running" if alive else "exited"
                return snapshot, version, supervisor, receipt_binding(db), prune_records(db)
            return snapshot, version
        # Do not change the immutable summary serialized in old receipts.
        summary.update(decision_flags(summary["counts"], tasks))
        if report == "ps":
            summary["supervisor_pid"] = owner["pid"]
            summary["waiting_for"] = {t["id"]: t["waiting_for"] for t in tasks if t["state"] == "queued" and t.get("waiting_for")}
            summary["stalled"] = [t["id"] for t in tasks if t.get("stall_warning")]
        if report == "stats":
            summary["identity"] = (owner["pid"], owner["born"])
            if any(r[1] == "supervisor_cpu_ms" for r in db.execute("PRAGMA table_info(runtime)")):
                summary["supervisor_cpu_ms"] = db.execute("SELECT supervisor_cpu_ms FROM runtime").fetchone()[0]
        if report == "gain":
            binding = receipt_binding(db)
            if binding:
                summary.update(receipt_digest=binding[0], receipt_size=binding[1])
        summary.update(batch=folder.name[2:], started=started, plan_id=owner["fingerprint"][:12],
                       project=name(owner["project"]) if owner.get("project") else None,
                       ended=None if active else max(t["ended"] for t in tasks))
        summary["wall_seconds"] = (batch_elapsed(owner, active, summary["ended"])
                                   if alive else None)
        elapsed = summary["wall_seconds"]
        require(elapsed is None or (type(elapsed) in (int, float) and math.isfinite(elapsed)
                                    and elapsed >= 0), "invalid batch duration")
        return summary, tasks


def declarations(file, args):
    raw = sys.stdin.buffer.read() if file == "-" else Path(file).read_bytes()
    data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields)
    return expand(data, args.param, args.matrix), hashlib.sha256(raw).hexdigest()


def load_plan(args):
    data, source = declarations(args.file, args)
    return plan(data, ROOT.resolve()), source


def receipt_binding(db):
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='receipt'").fetchone():
        saved = db.execute("SELECT sha256,size FROM receipt").fetchmany(2)
        require(len(saved) <= 1, "ambiguous receipt history")
        if saved:
            return tuple(saved[0])


def receipt(folder, *, audit=False, mapping=None):
    require(folder.resolve() == folder, "batch directory cannot be a link")
    regular_file(folder / "state.db", message="unknown batch")
    if not audit:
        return read_batch(folder, full=True)[0]
    report, version, owner, binding, pruned = read_batch(folder, full=True, report="audit")
    status = receipt_status(folder, binding)
    return evidence.audit(report, version, owner, status, pruned, mapping)


def report_command(args):
    cmd = args.command
    if cmd == "schema":
        if args.kind == "result":
            return dict(fields=RESULT_FIELDS, key_pattern=RESULT_KEY.pattern, max_bytes=65536)
        return dict(fields=list(PLAN_FIELDS), required=["tasks"], task_fields=list(TASK_FIELDS),
                    task_required=["id", "argv"], batch_rules=PLAN_FIELDS, task_rules=TASK_FIELDS,
                    tasks="1..256, any order", parallel="1..32", id_pattern="[a-z0-9][a-z0-9_-]{0,63}",
                    paths="input and output paths inside task cwd. SHA-256 is 64 lowercase hex digits",
                    timeouts="integer seconds 1..31536000. Task timeout also accepts null to disable the deadline", identity="normalized plan, bound inputs and limits policy",
                    normalized_only="_limits and _resource_root derive from host configuration; _generated binds prerequisites",
                    example={"parallel": 2, "tasks": [
                        dict(id="build", argv=["python", "build.py"], artifacts={"out": None}, fresh_artifacts=True),
                        dict(id="test", argv=["python", "test.py"], after=["build"], inputs=["out"],
                             result="check.json", required_checks=["ready"])]})
    if cmd == "normalize":
        spec, source = load_plan(args)
        return dict(schema=PLAN_SCHEMA, source_sha256=source, fingerprint=evidence.fingerprint(spec),
                    plan=evidence.public_plan(spec))
    if cmd == "validate-result":
        if args.all:
            require(args.plan and not args.file and not args.task, "use --all with --plan PLAN only")
        else:
            require(args.file and bool(args.plan) == bool(args.task), "supply FILE and optionally --plan and --task together")
        task = None
        if args.plan:
            data, _ = declarations(args.plan, args)
            require(isinstance(data, dict) and isinstance(data.get("tasks"), list), "expected plan tasks")
            if args.all:
                reports = checks = 0
                for item in report_tasks(data):
                    if "result" not in item:
                        continue
                    try:
                        result = read_result(report_path(item), item)
                    except (OSError, ValueError) as exc:
                        raise ValueError(f"{item['id']}: {exc}") from exc
                    checks += len(result.get("checks", {}))
                    reports += 1
                require(reports, "no declared result files")
                return dict(valid=True, task=None, reports=reports, checks=checks)
            matches = [t for t in report_tasks(data) if t["id"] == args.task]
            require(len(matches) == 1, "expected exactly one matching task")
            task = matches[0]
            require(task and "result" in task, "expected a task declaring result")
        result = read_result(args.file, task)
        return dict(valid=True, task=args.task, checks=len(result.get("checks", {})))
    if cmd == "explain":
        return dict(state=args.state, explanation=evidence.explain(args.state))
    root = ROOT.resolve()
    if cmd == "reconcile":
        return evidence.reconcile(args.file, root, read_batch, unique_fields)
    if cmd == "handoff":
        report = evidence.project(root, args.project, read_batch)
        if args.output:
            return evidence.write(args.output, report)
        return report
    if cmd == "export":
        return evidence.write(args.output, receipt(root / ("b-" + args.batch)))
    mapping = evidence.relocation(args.map_root)
    if args.batch:
        require(not args.all and not args.project, "use a batch ID or --project NAME --all")
        audits = [receipt(root / ("b-" + args.batch), audit=True, mapping=mapping)]
        return dict(schema="ltr.audit/1", batches=audits, skipped={})
    require(args.all and args.project, "use a batch ID or --project NAME --all")
    project = evidence.project(root, args.project, read_batch)
    audits = []
    unknown = list(project["unknown"])
    skipped = project["skipped"]
    pending = skipped.pop("registration_pending", 0)
    for k in project["batches"]:
        try:
            audits.append(receipt(root / ("b-" + k), audit=True, mapping=mapping))
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, sqlite3.Error):
            unknown.append(k)
            skipped["unreadable"] += 1
    return dict(schema="ltr.audit/1", batches=audits, unknown=sorted(set(unknown)), skipped=skipped,
                registration_pending=pending)


def run_supervisor():
    require(len(sys.argv) == 4 and Path(sys.argv[2]).is_absolute(), "invalid supervisor arguments")
    folder = Path(sys.argv[2]) / ("b-" + name(sys.argv[3]))
    require(folder.resolve() == folder, "batch directory cannot be a link")
    lock_path = folder / "owner.lock"
    regular_file(lock_path, must_exist=False, message="invalid owner lock")
    with lock_path.open("a+b") as lease:
        supervise(folder, lease)


def fail(exc, **info):
    sys.exit(json.dumps(dict(error=type(exc).__name__, message=str(exc), **info), separators=(",", ":")))


CLI_ERRORS = (OverflowError, ValueError, KeyError, TypeError, OSError, sqlite3.Error, RuntimeError)
if __name__ == "__main__" and sys.argv[1:2] == ["_run"]:
    try:
        run_supervisor()
    except CLI_ERRORS as exc:
        fail(exc)
    sys.exit(0)


import argparse
import display


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def meter_reply(folder, command, line, wait_ms, writer):
    try:
        return record_usage(folder, command, line, wait_ms, writer)
    except (OSError, sqlite3.Error):
        meter_warning(folder)


COMMANDS = {
    "go": "Run a command with soft memory reservation and no default runtime deadline",
    "ps": "List active and recent batches with shared resource occupancy",
    "capabilities": "Show version, features and active limits",
    "resources": "Inspect shared leases and queue tickets",
    "inspect": "Read one batch without acknowledgement or state changes",
    "seal": "Check project closure and record or verify a byte manifest",
    "events": "Stream terminal task events as JSON Lines without acknowledging them",
    "compare": "Rank saved task metrics across experiments",
    "storage": "Measure project log and ledger space",
    "archive": "Export terminal evidence and verified logs to a fresh ZIP",
    "host": "Inspect the current host job before choosing a wait mode",
    "init": "Manage global host instructions",
    "normalize": "Show normalized plan metadata and fingerprints",
    "schema": "Show allowed fields and constraints",
    "explain": "Explain a task state",
    "validate-result": "Validate a result, optionally against a task in a plan",
    "audit": "Recheck recorded processes and file hashes without collecting",
    "export": "Save a private snapshot including result evidence to a fresh file",
    "handoff": "Summarize a project for another session",
    "reconcile": "Compare a handoff with current state",
    "validate": "Check a plan without launching tasks",
    "list": "List batches, most recent first",
    "stats": "Summarize task outcomes, timings and resource use",
    "usage": "Compare exported baseline and LTR token counts",
    "logs": "Read a bounded excerpt of untrusted task output",
    "gain": "Estimate token savings from captured output and CLI replies",
    "prune": "Preview log retention or delete eligible logs",
    "exec": "Run a recoverable command or repeat it in stages",
    "run": "Submit or rejoin a batch, wait and collect all results",
    "summary": "Show batch progress and checks without collecting",
    "submit": "Start a batch in the background",
    "wait_any": "Wait for uncollected results from any selected task",
    "collect": "Acknowledge completed tasks by ID",
    "cancel": "Cancel selected tasks. Use --wait to confirm termination",
    "recover": "Inspect task state and evidence without collecting",
    "query": "Read independent JSON argument arrays from stdin, one per line",
    "session": "Execute trusted CLI requests in order over JSON Lines, including writes and job launches",
}
QUERIES = {"ps", "capabilities", "resources", "inspect", "compare", "storage", "host", "schema", "explain", "normalize", "validate", "validate-result",
           "list", "stats", "gain", "summary", "recover", "logs", "audit"}
EXIT_HELP = "Exit 0 on success, 1 on error or a rejected gate, 3 when unresolved."


def memory_size(text):
    import re
    match = re.fullmatch(r"([0-9]+)(MiB|GiB)?", text, re.I)
    require(match, "expected MiB or GiB, e.g. 512MiB or 8GiB")
    return int(match[1]) * (1024 if (match[2] or "").lower() == "gib" else 1)


def duration_seconds(text):
    import re
    match = re.fullmatch(r"([0-9]+)([smh]?)", text)
    require(match, "expected a duration such as 30s, 15m or 2h")
    return int(match[1]) * {"": 1, "s": 1, "m": 60, "h": 3600}[match[2]]


def configure(p, cmd):
    """One option definition for direct calls and streamed queries."""
    if cmd == "session":
        p.set_defaults(status=True)
        p.epilog = ("One trusted JSON argv array per line. Supports mutations. Each line returns a status envelope. "
                    "Use files for plans. Use query for read-only input and a separate call for events. "
                    "The session ends at EOF.")
        return
    if cmd == "query":
        p.add_argument("--batch-size", type=int, default=1,
                       help="buffer up to N metered replies for one commit (1..64). For offline streams only")
        p.add_argument("--status", action="store_true", help="wrap each reply with its line number and exit_code")
        p.epilog = ("Each nonblank UTF-8 input line is a JSON array like [\"summary\", \"build-1\", \"--brief\"]. "
                    "PowerShell: use ConvertTo-Json -Compress -InputObject $argv. At EOF exit 1 if any request failed, "
                    "else 3 if unresolved, else 0. Commands: " + ", ".join(sorted(QUERIES)))
        return
    p.epilog = EXIT_HELP + " Durations accept seconds or suffixes s, m, h (e.g. 15m)."
    if cmd == "events":
        p.add_argument("batch", type=name)
        p.add_argument("--timeout", type=duration_seconds, help="stop observing after N seconds without stopping work")
        mode = p.add_mutually_exclusive_group()
        mode.add_argument("--after-seq", type=int, help="resume after this batch's last terminal sequence number")
        mode.add_argument("--live", action="store_true", help="skip existing completions and warnings")
        p.add_argument("--task", type=name, help="observe only this task")
        p.add_argument("--once", action="store_true", help="return after the first event, including stall warnings")
        return
    display.add_format(p)
    if cmd == "seal":
        p.add_argument("--project", type=name, required=True)
        p.add_argument("--batch", type=name, action="append", help="seal only named batches (repeatable)")
        p.add_argument("--extend", type=Path, help="reverify an earlier manifest and add named batches")
        p.add_argument("--record-failure", action="append", metavar="ID[=REPAIR]",
                       help="document a rejected report or partial shard, optionally linking a successful batch")
        mode = p.add_mutually_exclusive_group()
        mode.add_argument("--output", type=Path, help="publish a new JSON manifest outside the state directory")
        mode.add_argument("--verify", type=Path, help="compare a saved seal with current files")
        return
    if cmd in ("run", "submit"):
        p.add_argument("--resume-from", type=name, metavar="OLD_BATCH",
                       help="recover matching committed shards into a new batch with an explicit plan")
    if cmd == "ps":
        scope = p.add_mutually_exclusive_group()
        scope.add_argument("--active-or-recent", action="store_true", help="only this directory's active or last-day batches")
        scope.add_argument("--session-start", action="store_true", help="read an Antigravity SessionStart payload from stdin")
        p.add_argument("--project", type=name)
        p.add_argument("--limit", type=int, default=5, help="recent terminal batches in addition to active work")
        p.add_argument("--process", help="also observe an external process image")
        return
    if cmd in ("run", "exec", "go"):
        p.add_argument("--log-paths", action="store_true", help="announce local stdout/stderr log paths on stderr for each worker")
        p.add_argument("--audit", action="store_true",
                       help="validate, publish and strictly recheck evidence before acknowledging results")
    if cmd in ("validate", "normalize", "validate-result", "submit", "run"):
        p.add_argument("--param", action="append", metavar="NAME=VALUE", help="bind a template parameter (repeatable)")
        p.add_argument("--matrix", metavar="NAME=A,B", help="expand independent copies of a task graph")
    if cmd in ("inspect", "audit"):
        p.add_argument("--map-root", metavar="OLD=NEW", help="verify relocated files under an absolute replacement root")
    if cmd == "inspect":
        p.add_argument("batch", type=name)
        p.add_argument("--notify-after", type=duration_seconds, metavar="SECONDS",
                       help="return on completion or elapsed runtime, without cancelling. Keep the original call alive")
        p.add_argument("--task", type=name, help="watch this worker from launch. Required for multi-task notifications")
        p.add_argument("--verify-inputs", action="store_true", help="rehash all bound inputs")
        return
    if cmd == "resources":
        p.add_argument("--process", help="also list observed PIDs for an image such as vivado.exe")
        return
    if cmd == "capabilities":
        return
    if cmd in ("storage", "archive", "compare"):
        p.add_argument("--project", type=name, required=True)
        if cmd == "archive":
            p.add_argument("--output", type=Path, required=True)
        if cmd == "compare":
            p.add_argument("--sort", metavar="METRIC", help="numeric metric, highest first")
            p.add_argument("--ascending", action="store_true")
            p.add_argument("--where", action="append", metavar="METRIC>=N", help="numeric constraint (repeatable)")
            p.add_argument("--baseline", type=name, help="include differences from matching task IDs")
            p.add_argument("--task", type=name)
            p.add_argument("--limit", type=int, default=20)
            p.add_argument("--csv", type=Path, help="write ranked rows to a fresh CSV")
        return
    if cmd in ("list", "stats", "gain", "prune"):
        p.add_argument("--project", type=name, help="filter by project ID")
    if cmd in ("stats", "gain"):
        p.add_argument("--daily", action="store_true", help="group by UTC registration date")
        p.add_argument("--by-project", action="store_true", help="group by project")
    if cmd == "init":
        p.add_argument("--host", choices=("codex", "antigravity", "claude", "all"), default="codex")
        p.add_argument("--global", action="store_true", help="user scope (always global)")
        mode = p.add_mutually_exclusive_group()
        mode.add_argument("--check", dest="action", action="store_const", const="check", help="verify without writing")
        mode.add_argument("--remove", dest="action", action="store_const", const="uninstall", help="remove the LTR block")
        p.set_defaults(action="install")
    elif cmd == "normalize":
        p.add_argument("file")
    elif cmd == "schema":
        p.add_argument("kind", choices=("plan", "result"))
    elif cmd == "explain":
        p.add_argument("state", help=", ".join(evidence.EXPLANATIONS) + ", log_error:ERRNO")
    elif cmd == "validate-result":
        p.add_argument("file", type=Path, nargs="?")
        p.add_argument("--all", action="store_true", help="validate each declared result file in --plan")
        p.add_argument("--plan")
        p.add_argument("--task", type=name)
    elif cmd == "audit":
        p.add_argument("--strict", action="store_true", help="fail on incomplete, skipped or missing evidence")
        p.add_argument("batch", type=name, nargs="?")
        p.add_argument("--project", type=name)
        p.add_argument("--all", action="store_true", help="audit all batches in --project")
    elif cmd == "export":
        p.add_argument("batch", type=name)
        p.add_argument("--output", type=Path, required=True)
    elif cmd == "handoff":
        p.add_argument("--project", type=name, required=True)
        p.add_argument("--output", type=Path, help="save a snapshot for reconcile")
    elif cmd == "reconcile":
        p.add_argument("file", type=Path)
    elif cmd == "validate":
        p.add_argument("file", help="plan or - for stdin")
        p.add_argument("--brief", action="store_true", help="return input counts in place of digests")
    elif cmd == "list":
        p.add_argument("--active", action="store_true", help="show only unfinished batches")
        p.add_argument("--limit", type=int, default=20, help="maximum rows (default 20)")
    elif cmd == "stats":
        p.add_argument("--roots", type=Path, help="JSON object naming authorized absolute state directories, aggregate only")
        p.add_argument("--audit", action="store_true", help="count strict local audit outcomes without listing task data")
        p.add_argument("--workload", type=name, help="estimate successful runtime and peak memory for this workload")
        p.add_argument("--deadline", help="compare p90 run plus queue with an ISO timestamp with UTC offset")
        p.add_argument("--since", type=age, metavar="AGE", help="registration window, e.g. 12h or 7d")
    elif cmd == "usage":
        p.add_argument("file", type=Path, help="response JSONL")
    elif cmd == "logs":
        p.add_argument("batch")
        p.add_argument("task", type=name)
        side = p.add_mutually_exclusive_group()
        side.add_argument("--head", type=int, metavar="N", help="first N matching lines")
        side.add_argument("--tail", type=int, metavar="N", help="last N matching lines (default 50)")
        match = p.add_mutually_exclusive_group()
        match.add_argument("--match-file", type=Path, help="read a literal UTF-8 search string without shell expansion")
        match.add_argument("--match", help="literal substring")
        p.add_argument("--encoding", choices=("auto", "utf-8", "utf-16-le", "gbk", "gb18030"), default="auto")
        stream = p.add_mutually_exclusive_group()
        stream.add_argument("--stdout", dest="stream", action="store_const", const="stdout", help="read stdout (default)")
        stream.add_argument("--stderr", dest="stream", action="store_const", const="stderr")
        stream.add_argument("--stream", choices=("stdout", "stderr", "both"))
        p.set_defaults(stream="stdout")
        p.add_argument("--max-tokens", type=int, default=4096, help="excerpt budget (512..65536, default 4096)")
    elif cmd == "gain":
        scope = p.add_mutually_exclusive_group()
        scope.add_argument("--since", type=age, metavar="AGE", help="registration window, e.g. 12h or 7d")
        scope.add_argument("--batch", type=name, help="show one batch with task details")
        p.add_argument("--all", action="store_true", help="expand the complete program table in text reports")
        p.add_argument("--cache-counts", action="store_true", help="save successfully verified pending token counts")
        p.add_argument("--encoding", choices=ENCODINGS, help="only batches metered with this encoding")
        p.add_argument("--poll-seconds", type=int, help="hypothetical polling interval, requires --tokens-per-poll")
        p.add_argument("--tokens-per-poll", type=int, help="cost of each hypothetical poll, requires --poll-seconds")
    elif cmd == "prune":
        p.add_argument("--successful-only", action="store_true", help="retain logs of unsuccessful batches")
        p.add_argument("--details", action="store_true", help="list each eligible log and its size")
        p.add_argument("--older-than", type=age, required=True, metavar="AGE", help="time since the latest completion or acknowledgement, e.g. 30d")
        p.add_argument("--dry-run", action="store_true", help="preview only, even with --logs-only")
        p.add_argument("--logs-only", action="store_true", help="delete eligible stdout and stderr logs")
    elif cmd in ("exec", "go"):
        p.usage = "%(prog)s " + ("[BATCH]" if cmd == "go" else "BATCH") + " [options] -- PROGRAM [ARG ...]"
        p.set_defaults(quick=cmd == "go")
        if cmd == "go":
            p.set_defaults(format="json")
        p.add_argument("--process-audit", action="store_true", help="observe Job process identities and exits in the private receipt")
        p.add_argument("--light", action="store_true", help="skip usage metering on new work, keep execution and receipt checks")
        p.add_argument("--min-host-free", dest="min_host_free_mb", type=memory_size, help="wait for available physical memory, e.g. 8GiB")
        p.add_argument("--disk-free", dest="min_disk_free_mb", type=memory_size, help="wait for free space on work and state volumes")
        p.add_argument("--priority", choices=PRIORITY)
        p.add_argument("--deadline", help="latest start (ISO timestamp with UTC offset), never kills running work")
        p.add_argument("--estimate", dest="estimated_seconds", type=duration_seconds, help="allow this runtime before --deadline")
        p.add_argument("--workload", type=name, help="group comparable tasks for historical estimates")
        p.add_argument("--retry-of", type=name, help="attribute this attempt to a prior batch")
        p.add_argument("--argv-file", type=Path, help="JSON string array instead of -- PROGRAM, for complex quoting")
        p.add_argument("--gpu", action="store_true", help="reserve the cooperative gpu lock")
        p.add_argument("--threads", type=int, help="set OMP, MKL, OpenBLAS and NumExpr thread counts")
        p.add_argument("--stall-warn", type=duration_seconds, help="warn after inactivity, e.g. 15m. Never terminates a worker")
        p.add_argument("--watch-dir", dest="watch_dirs", action="append", help="watch changes to direct entries in a relative directory")
        p.add_argument("--watch", action="append", help="also track a relative progress file (repeatable)")
        p.epilog = ("Stages form one gated plan. Each group waits for every task in the preceding group. "
                    "Every task must exit zero and pass all specified checks and artifact requirements. "
                    "Use cmd.exe /d /c npm test for batch scripts or pwsh -NoProfile -File script.ps1. "
                    "Rejoin with run BATCH --brief. Required audits persist. Durations accept s, m, h. " + EXIT_HELP)
        p.add_argument("--stages", help='space-separated stages, comma-separated IDs, e.g. "a,b check". '
                                        'Only --stages expands {id}. Quote "{id}" in PowerShell')
        p.add_argument("--project", type=name)
        p.add_argument("--parallel", type=int, help="concurrency limit. Budget 2048 MiB per worker with --memory-mb")
        p.add_argument("--memory-mb", type=int, help="total memory budget in MiB (default 4096)")
        memory = p.add_mutually_exclusive_group()
        memory.add_argument("--task-memory-mb", "--hard-memory-mb", type=int, help="hard Job memory cap and reservation in MiB")
        memory.add_argument("--reserve-memory-mb", "--memory", type=memory_size, help="schedule by estimated MiB without a Job memory cap")
        p.add_argument("--queue-timeout", type=duration_seconds, help="seconds from registration to launch")
        p.add_argument("--exclusive", action="append", type=name, help="shared lock ID (repeatable)")
        p.add_argument("--exclusive-cwd", action="store_true")
        p.add_argument("--resource", action="append", metavar="NAME=N", help="units from limits.json (repeatable)")
        p.add_argument("--resource-group", type=name)
        p.add_argument("--cpu-slots", "--slots", "--cpu", type=int)
        p.add_argument("--input", action="append", dest="inputs", help="bind a relative input (repeatable)")
        p.add_argument("--input-manifest", action="append", dest="input_manifests", help="bind a SHA256SUMS list and its files")
        timer = p.add_mutually_exclusive_group()
        timer.add_argument("--task-timeout", type=duration_seconds, help="terminate the worker tree after N seconds (go defaults to unlimited, exec to 86400)")
        timer.add_argument("--no-task-timeout", action="store_true", help="disable the worker runtime deadline")
        p.add_argument("--cwd", help="working directory for all workers")
        p.add_argument("--artifact", action="append", help="require a fresh nonempty file (repeatable)")
        p.add_argument("--result", help="fresh JSON report path per task")
        p.add_argument("--check", action="append", help="required true check in --result (repeatable)")
        p.add_argument("batch", type=name, nargs="?" if cmd == "go" else None)
        p.add_argument("--brief", action="store_true", default=True, help=argparse.SUPPRESS)
        p.set_defaults(results=False, receipt=False, file="<argv>", encoding=None)
        p.add_argument("--timeout", type=duration_seconds, help="client wait only. A host that closes the job on return can stop the batch")
    elif cmd != "host":
        p.add_argument("batch")
        if cmd in ("run", "wait_any", "collect", "cancel"):
            p.add_argument("--expect-plan", help="confirm plan_id from summary before acting across directories")
        if cmd == "collect":
            view = p.add_mutually_exclusive_group()
            view.add_argument("--brief", action="store_true", help="omit bulk evidence")
            view.add_argument("--counts-only", action="store_true", help="return acknowledgement totals only")
        if cmd in ("run", "submit"):
            meter = p.add_mutually_exclusive_group()
            meter.add_argument("--encoding", choices=ENCODINGS, help="opt into token counting for a new batch")
            meter.add_argument("--light", action="store_true", help="skip new usage meter creation")
        if cmd in ("run", "summary"):
            view = p.add_mutually_exclusive_group()
            view.add_argument("--results", action="store_true", help="include validated task results")
            view.add_argument("--brief", action="store_true", help="return decision fields and save a receipt" if cmd == "run" else "return decision fields only")
            if cmd == "run":
                p.add_argument("--receipt", choices=["auto"], help="save terminal evidence under the batch directory")
                p.add_argument("file", nargs="?", help="plan or - for stdin; omit to join an existing batch")
                p.add_argument("--timeout", type=duration_seconds, help="limit the client wait in seconds")
        elif cmd == "submit":
            p.add_argument("file", help="UTF-8 JSON plan or - for stdin")
            p.add_argument("--wait", action="store_true", help="also wait for the first event")
            p.set_defaults(ids=[])
        elif cmd == "cancel":
            p.add_argument("--brief", action="store_true", help="summarize the full selection without bulk task details")
            p.add_argument("--all", action="store_true", help="cancel the entire batch")
            p.add_argument("--wait", action="store_true", help="wait for selected tasks to stop without collecting")
            p.add_argument("--timeout", type=duration_seconds, help="limit --wait in seconds")
            p.add_argument("--grace", type=duration_seconds, default=0, help="seconds to allow a cooperative checkpoint")
            p.add_argument("ids", nargs="*", metavar="ID", help="task IDs unless using --all")
        else:
            p.add_argument("ids", nargs="+" if cmd == "collect" else "*", metavar="ID",
                           help="task IDs" if cmd == "collect" else "task IDs (default all)")
        if cmd == "recover":
            p.add_argument("--results", action="store_true", help="include one task's saved report and digests")
        if cmd in ("wait_any", "submit"):
            p.add_argument("--brief", action="store_true", help="omit bulk evidence; recover by task ID")
            p.add_argument("--collect", action="store_true", help="acknowledge returned events atomically")
            p.add_argument("--limit", type=int, help="maximum events per page, 1..256 (brief/collect default 16)")
            p.add_argument("--timeout", type=duration_seconds, help="client wait only. A host that closes the job on return can stop the batch")
            p.add_argument("--merge-ms", type=int, default=200, help="group completions within N ms (default 200)")


def inline_command(args, program):
    if args.command in ("exec", "go"):
        if args.argv_file:
            require(program is None, "choose --argv-file or -- PROGRAM")
            program = json.loads(args.argv_file.read_text(encoding="utf-8-sig"))
            require(isinstance(program, list) and all(isinstance(a, str) for a in program), "expected a JSON argv array")
        require(program, "use go [BATCH] -- PROGRAM [ARG ...]" if args.quick else "use exec BATCH -- PROGRAM [ARG ...]")
        if not args.batch:
            args.batch = (args.project or "job")[:32] + time.strftime("-%Y%m%d-%H%M%S-") + os.urandom(6).hex()
        args.command = "run"
    return program


def query(options, writer):
    """Reuse the client and usage writer. Read fresh task state for each request."""
    session = options.command == "session"
    client = runtime_identity()
    allowed = (COMMANDS.keys() - {"query", "session", "events"}) if session else QUERIES
    parsers = {}
    status = 0
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    for number, line in enumerate(sys.stdin.buffer, 1):
        args = None
        try:
            text = line.decode("utf-8-sig").strip()
            if not text:
                continue
            argv = json.loads(text)
            require(isinstance(argv, list) and argv and all(isinstance(a, str) and "\0" not in a for a in argv),
                    "expected a nonempty JSON array of command arguments")
            cmd = argv[0]
            require(cmd in allowed, f"unsupported {options.command} command. See {options.command} --help")
            program = None
            if cmd in ("exec", "go") and "--" in argv:
                boundary = argv.index("--")
                program, argv = argv[boundary + 1:], argv[:boundary]
            if cmd not in parsers:
                parser = Parser(prog="ltr " + cmd, add_help=False, allow_abbrev=False)
                configure(parser, cmd)
                parser.set_defaults(command=cmd)
                parsers[cmd] = parser
            args = parsers[cmd].parse_args(argv[1:])
            args.writer = writer
            args.client_identity = client
            if writer.pending and (cmd not in ("logs", "summary", "recover", "audit") or
                                   getattr(args, "batch", None) != writer.folder.name[2:]):
                writer.flush()
            if session and (cmd not in QUERIES or getattr(args, "csv", None) or getattr(args, "cache_counts", False)):
                require(kernel_digest() == client["kernel_sha256"], "runner updated. Restart the session")
            if not session:
                require(getattr(args, "notify_after", None) is None, "query cannot wait for reminders")
                require(not getattr(args, "csv", None), "query cannot write CSV")
                require(not getattr(args, "cache_counts", False), "query does not support gain --cache-counts")
            program = inline_command(args, program)
            require(not getattr(args, "active_or_recent", False) and not getattr(args, "session_start", False),
                    "use plain ps in query")
            require(args.format != "text", f"{options.command} requires JSON output")
            if options.status:
                args.query_line = number
            require(getattr(args, "file", None) != "-" and getattr(args, "plan", None) != "-",
                    "query reserves stdin. Pass a file path")
            args.format = "json"
            code = dispatch(args, program)
            if code and status != 1:
                status = code
        except CLI_ERRORS as exc:
            writer.flush()
            error = dict(line=number, error=type(exc).__name__, message=str(exc))
            if isinstance(exc, BatchConflict):
                error.update(exc.data)
            error.update(getattr(args, "registration", {}))
            if options.status:
                error["exit_code"] = 1
            print(json.dumps(error, separators=(",", ":")))
            status = 1
    return status


def main():
    global ROOT
    parser = Parser(prog="ltr" if INSTALLED else None, description=__doc__, allow_abbrev=False,
                    epilog="Use COMMAND --help for details. Reports use text in a terminal and "
                           "JSON in pipes. Override with COMMAND --format text or --format json.")
    parser.add_argument("--version", action="version", version="ltr " + VERSION)
    parser.add_argument("--home-dir", type=Path, help="absolute state directory for this call")
    parser.add_argument("--home", action="store_true", help="print the absolute state directory")
    commands = parser.add_subparsers(dest="command", title="commands", metavar="COMMAND")

    # For global help and invalid commands retain argparse's full catalogue.
    argv = sys.argv[1:]
    index = 0
    while index < len(argv) and argv[index].split("=")[0] == "--home-dir":
        index += 1 if "=" in argv[index] else 2
    selected = argv[index] if index < len(argv) and argv[index] in COMMANDS else None
    if index < len(argv) and argv[index].split("=")[0] == "--format":
        parser.error("place --format after COMMAND, e.g. ltr summary BATCH --format json")
    for cmd, description in COMMANDS.items():
        if selected and cmd != selected:
            continue
        p = commands.add_parser(cmd, allow_abbrev=False, help=description, description=description)
        configure(p, cmd)
    # Split the opaque worker argv before parsing any exec positionals.
    program = None
    if selected in ("go", "exec") and "--" in argv:
        boundary = argv.index("--")
        argv, program = argv[:boundary], argv[boundary + 1:]
    args, extras = parser.parse_known_args(argv)
    if extras:
        if args.command in ("exec", "go"):
            parser.error(f"unexpected {args.command} argument {extras[0]!r}. Put --home-dir before {args.command} and worker options after --")
        parser.error("unrecognized arguments: " + " ".join(extras))
    program = inline_command(args, program)
    if args.home_dir:
        ROOT = args.home_dir
    require(ROOT.is_absolute(), "LTR_HOME must be an absolute path")
    if args.home:
        require(not args.command, "use --home on its own")
        sys.stdout.reconfigure(encoding="utf-8")
        print(ROOT.resolve())
        return
    if not args.command:
        parser.error("specify a command, or use --help")
    if args.command in ("query", "session"):
        with closing(StreamMeter(positive(getattr(args, "batch_size", 1), 64, "--batch-size"))) as writer:
            return query(args, writer)
    try:
        return dispatch(args, program)
    except CLI_ERRORS as exc:
        if hasattr(args, "registration"):
            fail(exc, **args.registration)
        raise


def events(args):
    """Independent subscribers replay terminal states and never compete with consumers."""
    folder = ROOT.resolve() / ("b-" + args.batch)
    require(folder.resolve() == folder, "batch directory cannot be a link")
    regular_file(folder / "state.db", message="unknown batch")
    if args.timeout is not None:
        require(0 <= args.timeout <= 31536000, "invalid event timeout")
    deadline = time.monotonic() + args.timeout if args.timeout is not None else math.inf
    seen, warned = set(), {}
    with closing(connect(folder, readonly=True, committed=True)) as db, closing_event(folder, "observer") as wake:
        identity = submission_context(db)["identity"]
        sequenced = any(r[1] == "event_seq" for r in db.execute("PRAGMA table_info(task)"))
        if args.after_seq is not None:
            require(sequenced and 0 <= args.after_seq <= db.execute("SELECT coalesce(max(event_seq),0) FROM task").fetchone()[0],
                    "invalid cursor or legacy batch without event sequences")
        order = "event_seq" if sequenced else "ended,rowid"
        initial = True
        while True:
            # Pair liveness with the same snapshot. Never hold a read lock while
            # writing to a slow consumer's pipe.
            with db:
                db.execute("BEGIN")
                rows = list(db.execute(f"SELECT id,state,ended FROM task WHERE ? IS NULL OR id=? ORDER BY {order}",
                                       (args.task, args.task)))
                require(rows, "unknown task")
                if initial and args.after_seq is not None:
                    seen.update(r[0] for r in db.execute("SELECT id FROM task WHERE event_seq<=?", (args.after_seq,))
                                if args.task is None or r[0] == args.task)
                if initial and args.live:
                    seen.update(r["id"] for r in rows if r["ended"] is not None)
                    for r in rows:
                        if r["state"] == "running":
                            raw = db.execute("SELECT detail FROM task WHERE id=?", (r["id"],)).fetchone()[0]
                            warned[r["id"]] = json.loads(raw).get("stall_warning", {}).get("at_tick")
                alive = owner_alive(db, folder) if any(r["ended"] is None for r in rows) else True
            if initial and len(seen) == len(rows):
                print(json.dumps(dict(batch=args.batch, **identity, event="drained")), flush=True)
                return 0
            initial = False
            for key, state, ended in rows:
                if state == "running":
                    raw = db.execute("SELECT detail FROM task WHERE id=?", (key,)).fetchone()[0]
                    warning = json.loads(raw).get("stall_warning")
                    if warning and warned.get(key) != warning["at_tick"]:
                        warned[key] = warning["at_tick"]
                        print(json.dumps(dict(batch=args.batch, **identity, task=key,
                                              event="stall_warning", **warning)), flush=True)
                        if args.once:
                            return 0
                if ended is None or key in seen:
                    continue
                row = db.execute("SELECT * FROM task WHERE id=?", (key,)).fetchone()
                item = evidence.event_task(task_info(row, folder, True))
                kind = {"succeeded": "completed", "needs_input": "decision",
                        "blocked": "blocked", "cancelled": "cancelled"}.get(state, "failed")
                meta = dict(requires_attention=state != "succeeded",
                            artifacts_verified=item["verification"]["artifacts"] == "passed")
                if sequenced:
                    meta["sequence"] = row["event_seq"]
                print(json.dumps(dict(batch=args.batch, **identity, event=kind, task=item, **meta),
                                 separators=(",", ":")), flush=True)
                seen.add(key)
                if args.once:
                    return 0
            if len(seen) == len(rows):
                return 0
            left = deadline - time.monotonic()
            if not alive or left <= 0:
                reason = "timeout" if alive else "unrecovered" if alive is False else "owner_unverified"
                print(json.dumps(dict(batch=args.batch, **identity, event=reason)), flush=True)
                return 3
            win.wait([wake], math.ceil(min(2, left) * 1000))


def observe_worker(folder, selection, seconds):
    """Wait independently of the launching client. Never start or acknowledge work."""
    with closing(connect(folder, readonly=True, committed=True)) as db, closing_event(folder, "observer") as handle:
        ids = [row[0] for row in db.execute("SELECT id FROM task")]
        if selection is None:
            require(len(ids) == 1, "use --task ID for a multi-task batch")
            selection = ids[0]
        require(selection in ids, "unknown task")
        while True:
            state, raw = db.execute("SELECT state,detail FROM task WHERE id=?", (selection,)).fetchone()
            if state not in ACTIVE or not owner_alive(db, folder):
                return selection
            delay = 1
            if state in ("running", "checking"):
                start = json.loads(raw).get("launch_tick")
                if start is None and state == "checking":
                    return selection
                require(start is not None, "this batch predates launch-time reminders")
                remaining = start + seconds - win.ticks() / 1000
                if remaining <= 0:
                    return selection
                delay = min(remaining, 2)
            win.wait([handle], math.ceil(delay * 1000))


def memory_limit(spec):
    remaining = spec["memory_mb"]
    for i, memory in enumerate(sorted(coordination.reservation(t) for t in spec["tasks"])):
        remaining -= memory
        if remaining < 0 and i < spec["parallel"]:
            return dict(memory_parallel_upper_bound=i, limiting_factor="memory_mb")
    return {}


def deliver(args, data, code=0, *, folder=None, command=None, wait_ms=0):
    if hasattr(args, "query_line"):
        data = dict(line=args.query_line, exit_code=code, result=data)
    line = display.render(args, data)
    writer = getattr(args, "writer", None)
    if folder is not None and meter_reply(folder, command or args.command, line, wait_ms, writer):
        if len(writer.pending) >= writer.batch_size or len(line) > 65536:
            writer.flush()
        return code
    if writer:
        writer.flush()
    display.emit(args, line)
    return code


def recent(args):
    """Bound host context to this directory. Never read reports, logs or worker arguments."""
    from history import inventory
    cwd = Path.cwd()
    if args.session_start:
        payload = json.load(sys.stdin.buffer)
        if (payload.get("hookEventName") != "SessionStart" or not payload.get("cwd")
                or payload.get("rootConversationId") not in (None, payload.get("conversationId"))):
            return 0
        cwd = Path(payload["cwd"])
        if not cwd.is_absolute():
            return 0
    digest = cwd_digest(cwd)
    cutoff = time.time() - 86400

    def matching(folder, _):
        with closing(connect(folder, readonly=True, committed=True)) as db:
            db.execute("BEGIN")
            if not db.execute("SELECT 1 FROM context WHERE cwd_digest=?", (digest,)).fetchone():
                return None
            owner = db.execute("SELECT * FROM owner").fetchone()
            if not owner or args.project and owner["project"] != args.project:
                return None
            rows = db.execute("SELECT state,ended FROM task").fetchall()
            if not rows:
                return None
            active = any(t["ended"] is None for t in rows)
            if active:
                alive = owner_alive(db, folder)
                state = "running" if alive else "unrecovered" if alive is False else "owner_unverified"
            else:
                if max(t["ended"] for t in rows) < cutoff:
                    return None
                state = terminal_state(Counter(t["state"] for t in rows))
            return (active, owner["started"], folder.name[2:], state), []

    items = sorted((r for _, r, _ in inventory(ROOT.resolve(), matching, Counter())), reverse=True)
    if not items:
        return 0
    page = {key: state for _, _, key, state in items[:min(args.limit, 10)]}
    if args.session_start:
        line = "LTR in this directory (active or past 24h): " + ", ".join(f"{k}={s}" for k, s in page.items())
        if len(items) > len(page):
            line += f" (+{len(items) - len(page)} more)"
        print(json.dumps(dict(injectSteps=[dict(systemMessage=dict(systemMessage=line))])))
    else:
        print(json.dumps(dict(batches=page, omitted=len(items) - len(page)), separators=(",", ":")))
    return 0


def dispatch(args, program=None):
    inline = program is not None
    for field in ("output", "csv"):
        destination = getattr(args, field, None)
        if destination:
            target = coordination.output_identity(destination.resolve())
            home = coordination.output_identity(ROOT.resolve())
            if target.is_relative_to(home):
                parts = target.relative_to(home).parts
                require(parts and not parts[0].lower().startswith(("b-", ".usage")) and args.command != "seal",
                        "choose an export path outside the batch and usage directories")
    if (getattr(args, "param", None) or getattr(args, "matrix", None) is not None):
        require(args.plan if args.command == "validate-result" else args.file, "template options require a plan")
    if args.command == "events":
        return events(args)
    if args.command == "seal":
        import experiments
        result = experiments.seal(ROOT.resolve(), args, read_batch, receipt)
        return deliver(args, result, 3 if result["active"] else int(not result["complete"]))
    if args.command == "capabilities":
        root = coordination.resource_root(ROOT.resolve())
        return deliver(args, dict(version=VERSION, **(getattr(args, "client_identity", None) or runtime_identity()),
                                  resource_root=str(root),
                                  limits=coordination.policy(root, unique_fields),
                                  features=["session", "query_batch_size", "session_start", "argv_file", "watch_dirs", "log_paths", "completion_cursor",
                                            "multi_root_stats", "workload_estimates", "process_audit", "admission_deadlines",
                                            "light", "shared_resources", "fresh_artifacts", "event_wait", "input_manifests",
                                            "parameters", "matrix", "inspect", "compare", "archive", "query_status",
                                            "soft_reservations", "runtime_reminders", "isolated_meter", "run_audit", "seal", "events", "shard_resume", "go", "ps", "stall_warn"]))
    if args.command == "ps":
        positive(args.limit, 10000, "--limit")
        if args.active_or_recent or args.session_start:
            require(not args.process and not getattr(args, "query_line", None) and args.format != "text",
                    "this compact ps mode emits JSON directly")
            return recent(args)
        report = history(ROOT.resolve(), args, read_batch)
        report["pool"] = coordination.resources(ROOT.resolve(), unique_fields, args.process)
        return deliver(args, report)
    if args.command == "resources":
        return deliver(args, coordination.resources(ROOT.resolve(), unique_fields, args.process))
    if args.command == "inspect":
        folder = ROOT.resolve() / ("b-" + args.batch)
        require(folder.resolve() == folder, "batch directory cannot be a link")
        regular_file(folder / "state.db", message="unknown batch")
        require(args.notify_after is not None or not args.task, "--task requires --notify-after")
        notice = None
        if args.notify_after is not None:
            positive(args.notify_after, 31536000, "--notify-after")
            notice = observe_worker(folder, args.task, args.notify_after)
        with closing(connect(folder, readonly=True, committed=True)) as db:
            db.execute("BEGIN")
            context = submission_context(db)
            rows = list(db.execute("SELECT * FROM task ORDER BY rowid"))
            alive = owner_alive(db, folder) if any(r["ended"] is None for r in rows) else True
            tasks = [task_info(r, folder, alive, include_results=True) for r in rows]
            summary = summarize(db, tasks, any(r["ended"] is None for r in rows))
            snapshot = evidence.snapshot(db, folder, dict(db.execute("SELECT * FROM owner").fetchone()), summary, tasks)
            binding = receipt_binding(db)
        report = evidence.inspect_batch(snapshot, context, alive, VERSION, args, receipt_status(folder, binding))
        if report["runtime"] and report["runtime"].get("kernel_sha256"):
            client = getattr(args, "client_identity", None)
            kernel = client["kernel_sha256"] if client else kernel_digest()
            report["kernel_changed"] = report["runtime"]["kernel_sha256"] != kernel
        if notice:
            current = report["tasks"][notice]
            report["notification"] = dict(task=notice, state=current,
                                          reason="owner_exited" if alive is False else
                                          "owner_unknown" if alive is None else
                                          "still_checking" if current == "checking" else
                                          "still_running" if current == "running" else "worker_finished")
        code = 3 if report["state"] in ("owner_unverified", "unrecovered") else 0
        return deliver(args, report, code or int(report.get("inputs") == "mismatch"))
    if args.command in ("compare", "storage", "archive"):
        if args.command == "compare":
            positive(args.limit, 10000, "--limit")
        import experiments
        return deliver(args, experiments.project_report(ROOT.resolve(), args, read_batch))
    if args.command == "host":
        host = win.host_job() or "none"
        return deliver(args, dict(host_job=host, background_survival="unknown",
                       recommendation=("Closing this host job can kill detached work. " if host == "kill_on_close" else "") +
                       "Keep the full go or run call alive. Use native completion notifications when available."))
    if args.command == "init":
        import guidance
        if INSTALLED:
            manifest = json.loads((HERE.parent / ".local-task-runner.json").read_bytes())
            selected = guidance.HOSTS if args.host == "all" else [args.host]
            for host in selected:
                profile = manifest.get("profiles", {}).get(host)
                require(profile and host in manifest.get("hosts", ()),
                        f"{host} is not registered. Use install.cmd --host to select hosts")
                require(str(guidance.home_for(host)) == profile[0] and
                        Path(profile[1]).resolve() == HERE.parent / "skill" and
                        (Path(profile[1]) / "SKILL.md").is_file(), f"{host}: check the installed profile and skill")
        report = guidance.init(args.action, args.host)
        return deliver(args, report, int(args.action == "check" and not report["installed"]))
    if args.command == "usage":
        import reporting
        return deliver(args, reporting.usage(args.file, unique_fields))
    if args.command in ("normalize", "schema", "explain", "validate-result", "audit", "export", "handoff", "reconcile"):
        report = report_command(args)
        folder = ROOT.resolve() / ("b-" + args.batch) if args.command in ("audit", "export") and args.batch else None
        code = 0
        if args.command == "audit" and args.strict:
            batches = report["batches"]
            if any(b["state"] in ("running", "owner_unverified") for b in batches):
                code = 3
            elif (not batches or report.get("unknown") or any(report["skipped"].values())
                  or any(not b["strict_complete"] for b in batches)):
                code = 1
        return deliver(args, report, code, folder=folder)
    if args.command == "validate":
        spec, _ = load_plan(args)
        validate_outputs(spec)
        inputs = {t["id"]: t["inputs"] for t in spec["tasks"] if "inputs" in t}
        report = dict(valid=True, tasks=len(spec["tasks"]), parallel=spec["parallel"])
        report.update(memory_limit(spec))
        if args.brief:
            report["input_bindings"] = sum(len(digests) for digests in inputs.values())
            report["generated_bindings"] = sum(len(t.get("_generated", {})) for t in spec["tasks"])
        else:
            report["inputs"] = inputs
        return deliver(args, report)
    if args.command == "gain":
        require(not args.cache_counts or args.encoding or args.batch, "--cache-counts needs --encoding or --batch")
        require((args.poll_seconds is None) == (args.tokens_per_poll is None),
                "supply --poll-seconds and --tokens-per-poll together")
        if args.poll_seconds is not None:
            positive(args.poll_seconds, 31536000, "--poll-seconds")
            positive(args.tokens_per_poll, 100000000, "--tokens-per-poll")
        if args.batch:
            batch_folder = ROOT.resolve() / ("b-" + args.batch)
            require(batch_folder.resolve() == batch_folder, "batch directory cannot be a link")
            regular_file(batch_folder / "state.db", message="unknown batch")
    if args.command in ("list", "prune", "stats", "gain"):
        if args.command == "list":
            positive(args.limit, 10000, "--limit")
        if args.command == "stats":
            if args.deadline:
                require(args.workload, "--deadline requires --workload")
                args.deadline = deadline_time(args.deadline)
            if args.roots:
                require(not args.by_project, "--roots does not disclose project names")
            result = history(ROOT.resolve(), args, read_batch, audit=receipt if args.audit else None)
            code = 0
            if args.audit:
                if result["unresolved"]:
                    code = 3
                elif not result["batches"] or result["audits"].get("failed") or not result["inventory_complete"]:
                    code = 1
            return deliver(args, result, code)
        return deliver(args, history(ROOT.resolve(), args, read_batch))
    if args.command == "recover" and args.results:
        require(len(args.ids) == 1, "recover --results requires exactly one task ID")
    if args.command == "cancel":
        require(args.wait or args.timeout is None, "--timeout requires --wait")
        require(bool(args.all) != bool(args.ids), "specify task IDs or --all")
        require(0 <= args.grace <= 3600, "grace must be between 0 and 3600 seconds")
    if getattr(args, "resume_from", None):
        require(args.file, "--resume-from requires a plan")
    if args.command == "run" and not inline and args.expect_plan is not None:
        require(args.file is None, "use --expect-plan only when rejoining without a plan file")
    if args.command == "run" and args.light:
        require(args.file is not None, "select --light at submission, not when rejoining")
    if args.command == "run" and args.encoding is not None:
        require(args.file is not None, "select --encoding at submission, not when rejoining")
    if args.command in ("run", "submit", "wait_any", "cancel"):
        require(args.timeout is None or 0 <= args.timeout <= 31536000, "invalid wait timeout")
    if args.command in ("submit", "wait_any"):
        require(0 <= args.merge_ms <= 60000, "invalid merge window")
        if args.limit is not None:
            positive(args.limit, 256, "--limit")
    folder = ROOT.resolve() / ("b-" + name(args.batch))
    require(folder.resolve() == folder, "batch directory cannot be a link")
    data = {}
    context = {}
    if args.command == "submit" and not args.wait:
        require(not args.collect and not args.brief and args.timeout is None and args.limit is None, "use --wait for event options")
    if inline or args.command == "submit" or (args.command == "run" and args.file is not None):
        if inline:
            raw = command_plan(args, program)
            source = evidence.fingerprint(raw)
            spec = plan(raw, ROOT.resolve())
        else:
            spec, source = load_plan(args)
            bind_shards(spec, folder, args.resume_from)
        require(not any(t.get("retry_of") == args.batch for t in spec["tasks"]), "retry requires a new batch ID")
        args.monitor = any(t.get("stall_warn") for t in spec["tasks"])
        data = submit(folder, spec, source, args.encoding, context=context, audit=getattr(args, "audit", False),
                      light=getattr(args, "light", False))
        args.registration = dict(registered=True, batch=args.batch, execution=data["execution"],
                                 plan_id=context["identity"]["plan_id"], recovery=f"ltr inspect {args.batch}")
        data.update(memory_limit(spec))
    command = ("go" if args.quick else "exec") if inline else args.command
    if command == "submit" and args.wait:
        command = "submit --wait"
        args.command = "wait_any"
    wait_ms = 0
    if command == "logs":
        import reporting
        if args.match_file:
            with args.match_file.open("rb") as stream:
                needle = stream.read(65537)
            require(len(needle) <= 65536, "--match-file exceeds 64 KiB")
            args.match = needle.decode("utf-8-sig").rstrip("\r\n")
            require(args.match and "\n" not in args.match and "\r" not in args.match, "expected one search line")
        regular_file(folder / "state.db", message="unknown batch")
        with closing(connect(folder, readonly=True, committed=True)) as db:
            row = db.execute("SELECT id,state,ended,detail FROM task WHERE id=?", (args.task,)).fetchone()
            require(row, "unknown task")
            task = unpack_task(row, True)
        data.update(reporting.logs(folder, args, task))
    elif args.command != "submit":
        start = time.monotonic()
        data.update(operate(folder, args, context))
        data.update(context["identity"])
        if args.command == "cancel":
            if args.brief:
                tasks = data.pop("tasks")
                counts = Counter(t["state"] for t in tasks)
                data.update(counts=counts, selected=len(tasks), **decision_flags(counts, tasks))
                for flag in ("temp_retained", "temp_unverified", "checkpoint_error"):
                    if total := sum(bool(t.get(flag)) for t in tasks):
                        data[flag] = total
            if args.wait:
                command = "cancel --wait"
        if args.command in ("run", "wait_any") or command == "cancel --wait":
            wait_ms = round((time.monotonic() - start) * 1000)
    if command == "submit":
        data.update(context["identity"])
    if command == "submit" or data.get("batch_active") or data.get("active"):
        data["host_job"] = context["host_job"]
        if data["host_job"] != "none":
            data["background_survival"] = "unknown"
            data["host_warning"] = "Closing the host may stop this batch. Keep the full call alive."
        current = win.host_job() or "none"
        if current != data["host_job"]:
            data["client_job"] = current
    if args.command in ("summary", "run"):
        passed = data["verification"]["business_checks"].get("passed", 0)
        data.update(checks_required=context["checks_required"], checks_passed=passed,
                    verified=passed, succeeded=data["counts"].get("succeeded", 0))
        if data.get("next_action"):
            data["next_action"] = "ltr " + data["next_action"].replace("BATCH", args.batch)
        if data.get("cwd_changed") and context.get("submitted_from"):
            data["submitted_from"] = context["submitted_from"]
        if data.get("receipt_error"):
            data["registered"] = True
        if args.brief:
            data = evidence.brief(data, getattr(args, "query_line", None), quick=getattr(args, "quick", False))
    code = 0
    if (data.get("timed_out") or data.get("owner_unverified") or data.get("state") in ("owner_unverified", "unrecovered")
            or (args.command == "cancel" and args.wait and data.get("active"))):
        code = 3
    elif data.get("receipt_error") or data.get("audit") == "failed":
        code = 1
    elif args.command == "run" and data["state"] != "succeeded":
        code = 3 if data["active"] else 1
    return deliver(args, dict(batch=args.batch, **data), code, folder=folder, command=command, wait_ms=wait_ms)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BatchConflict as exc:
        sys.exit(json.dumps(exc.data, separators=(",", ":")))
    except CLI_ERRORS as exc:
        fail(exc)
