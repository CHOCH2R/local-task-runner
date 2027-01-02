"""Small producer API. Copy this file next to your script or put app/ on sys.path."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys


USAGE_SCOPES = ("container", "guest_process", "accelerator")
ACCOUNTING_METRICS = {s + "." + k for s in USAGE_SCOPES for k in ("cpu_ms", "peak_bytes", "busy_ms")}
RESULT_KEY = re.compile(r"[a-zA-Z0-9_.-]{1,64}")
RESULT_FIELDS = {"status": "success or failed. Failed requires a false check. Any false check rejects either status", "metrics": "up to 128 finite numbers",
                 "checks": "up to 128 booleans, all true for acceptance", "artifacts": "distinct declared relative paths"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_fields(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON field")
    return obj


class CheckFailure(ValueError):
    """A required check was absent or a reported check did not pass."""


def artifact_path(value, field="artifact"):
    require(isinstance(value, str) and ":" not in value and "\0" not in value,
            f"invalid {field} path")
    path = Path(value)
    require(path.parts and not path.anchor and ".." not in path.parts,
            f"{field} outside working directory or invalid {field} path. Use a relative path inside cwd")
    require(not any(part.endswith((".", " ")) for part in path.parts),
            "ambiguous Windows path ending in a dot or space")
    for part in path.parts:
        stem = part.partition(".")[0].rstrip(" ").upper()
        require(not re.fullmatch(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]", stem),
                f"reserved Windows device name in {field} path: {part}")
    return path


def validate_structure(doc, task=None):
    require(isinstance(doc, dict), "result: expected a JSON object")
    extra = doc.keys() - RESULT_FIELDS.keys()
    if extra:
        raise ValueError(f"result.{min(extra)[:64]}: unknown field. Put numeric measurements in metrics")
    require(doc.get("status") in ("success", "failed"), "result.status: expected success or failed")
    for key in ("metrics", "checks"):
        data = doc.get(key, {})
        require(isinstance(data, dict) and len(data) <= 128 and all(
            isinstance(k, str) and RESULT_KEY.fullmatch(k) for k in data), f"invalid {key} keys or count")
        for k, v in data.items():
            if key == "metrics":
                require(type(v) in (int, float) and abs(v) <= sys.float_info.max,
                        f"result.metrics.{k}: got {type(v).__name__}, expected a finite number")
            else:
                require(type(v) is bool, f"result.checks.{k}: got {type(v).__name__}, expected true or false")
    require(doc["status"] != "failed" or not all(doc.get("checks", {}).values()),
            "failed status requires a false check")
    outputs = doc.get("artifacts", [])
    require(isinstance(outputs, list), "invalid or undeclared result artifact")
    declared = {artifact_path(k) for k in task.get("artifacts", ())} if task is not None else None
    seen = set()
    for p in outputs:
        norm = artifact_path(p)
        require(norm not in seen and (declared is None or norm in declared),
                "invalid or undeclared result artifact")
        seen.add(norm)
    return doc


def check_values(doc, required):
    checks = doc.get("checks", {})
    failed = [key for key, passed in checks.items() if not passed]
    missing = sorted(set(required) - checks.keys())
    reasons = []
    for label, keys in (("result check failed", failed), ("missing required check", missing)):
        if keys:
            suffix = f" (+{len(keys) - 4} more)" if len(keys) > 4 else ""
            reasons.append(f"{label}: {', '.join(keys[:4])}{suffix}")
    if reasons:
        raise CheckFailure(". ".join(reasons))


def validate(doc, task=None):
    validate_structure(doc, task)
    check_values(doc, task.get("required_checks", ()) if task else ())
    return doc


def result_bytes(path):
    path = Path(path)
    entry = path.lstat()
    require(stat.S_ISREG(entry.st_mode) and not entry.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT,
            "expected a regular result file")
    with path.open("rb") as stream:
        finfo = os.fstat(stream.fileno())
        require(stat.S_ISREG(finfo.st_mode) and finfo.st_nlink == 1 and os.path.samestat(entry, finfo),
                "result file has multiple hard links or changed")
        raw = stream.read(65537)
    require(len(raw) <= 65536, "result exceeds 64 KiB")
    return raw


def read_result_evidence(path, task=None):
    raw = result_bytes(path)
    digest = hashlib.sha256(raw).hexdigest()
    try:
        report = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields)
        return validate(report, task), digest
    except CheckFailure as exc:
        exc.report, exc.digest = report, digest
        raise
    except (ValueError, OverflowError, RecursionError) as exc:
        exc.rejected = raw
        raise


def read_result(path, task=None):
    return read_result_evidence(path, task)[0]


class Result:
    """Publish valid reports including failed checks. LTR gates downstream work."""
    def __init__(self, path):
        self.path = Path(os.path.abspath(path))
        managed = os.getenv("LTR_RESULT_FILE")
        self._managed = Path(managed) if managed else None
        self._required = os.getenv("LTR_REQUIRED_CHECKS")
        self.doc = dict(status="success", checks={}, metrics={}, artifacts=[])

    def __enter__(self):
        return self

    def check(self, key, passed):
        require(key not in self.doc["checks"], "duplicate check")
        self.doc["checks"][key] = passed

    def _declared(self):
        if not self._managed:
            return False
        try:
            return self.path.samefile(self._managed)
        except FileNotFoundError:
            return False

    def require_passed(self):
        """Check the saved report after the block. Only the supervisor gates artifacts."""
        if self._managed:
            require(self._declared(), "not the task's declared result file")
            require(self._required is not None, "supervisor did not supply its check contract")
        doc = read_result(self.path)
        if self._managed and self._required:
            check_values(doc, self._required.split(","))

    def metric(self, key, value):
        require(key not in self.doc["metrics"], "duplicate metric")
        self.doc["metrics"][key] = value

    def usage(self, scope, *, cpu_ms=None, peak_bytes=None, busy_ms=None):
        """Record worker-supplied observations without adding them to Job counters."""
        require(scope in USAGE_SCOPES, "invalid resource scope")
        for key, value in (("cpu_ms", cpu_ms), ("peak_bytes", peak_bytes), ("busy_ms", busy_ms)):
            if value is not None:
                require(type(value) in (int, float) and 0 <= value <= sys.maxsize, "invalid resource measurement")
                self.metric(scope + "." + key, value)

    def artifact(self, path):
        self.doc["artifacts"].append(Path(path).as_posix() if isinstance(path, os.PathLike) else str(path))

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            if not all(self.doc["checks"].values()):
                self.doc["status"] = "failed"
            raw = json.dumps(validate_structure(self.doc), separators=(",", ":")).encode()
            require(len(raw) <= 65536, "result exceeds 64 KiB")
            with self.path.open("xb") as out:
                out.write(raw)
            if not self._declared():
                validate(self.doc)  # Standalone producers still signal failed checks.


def shard_order(graph):
    from graphlib import TopologicalSorter
    require(isinstance(graph, dict) and 1 <= len(graph) <= 4096,
            "shards: expected 1..4096 IDs mapped to prerequisite arrays")
    for key, deps in graph.items():
        require(re.fullmatch("[a-z0-9][a-z0-9_-]{0,63}", key) and isinstance(deps, list)
                and all(isinstance(dep, str) and dep in graph for dep in deps)
                and len(deps) == len(set(deps)), f"shards.{key}: invalid ID or prerequisites")
    return tuple(TopologicalSorter(graph).static_order())


def shard_file(path, *, small=False, copy=None, stop=None):
    info = path.lstat()
    require(path.resolve() == path and stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and not info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
            and info.st_size > 0, f"invalid shard file: {path.name}")
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        require(os.path.samestat(info, before) and before.st_nlink == 1, "shard changed")
        if small:
            raw = stream.read(1048577)
            require(len(raw) <= 1048576, "shard record exceeds 1 MiB")
            return raw
        digest = hashlib.sha256()
        while block := stream.read(1024 * 1024):
            if stop and stop.is_set():
                raise ValueError("shard check stopped")
            digest.update(block)
            if copy:
                copy.write(block)
        after = os.fstat(stream.fileno())
        require((before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns), "shard changed")
        return digest.hexdigest()


def read_shard(directory, key, contract, parents, *, target=None, stop=None):
    record = shard_file(directory / "commit.json", small=True)
    doc = json.loads(record, object_pairs_hook=unique_fields)
    require(isinstance(doc, dict) and doc.get("id") == key and doc.get("contract") == contract
            and doc.get("parents") == parents and isinstance(doc.get("files"), dict) and doc["files"],
            "shard identity or dependency changed")
    for name, expected in doc["files"].items():
        member = artifact_path(name, "shard")
        require(len(member.parts) == 1 and member.name == name and name.lower() != "commit.json",
                "expected a plain shard filename")
        if target:
            with (target / name).open("xb") as out:
                actual = shard_file(directory / name, copy=out)
        else:
            actual = shard_file(directory / name, stop=stop)
        require(expected == actual, f"shard {key}: digest mismatch for {name}")
    if target:
        (target / "commit.json").write_bytes(record)
    return hashlib.sha256(record).hexdigest(), doc["files"]


class Shards:
    """Cooperative checkpoints for one worker. Each batch owns a fresh directory."""
    def __init__(self):
        import tempfile
        self.root = Path(os.environ["LTR_SHARDS"])
        config = json.loads(shard_file(self.root / "index.json", small=True), object_pairs_hook=unique_fields)
        self.graph = config["graph"]
        self.contract = config["contract"]
        self.done = {}
        self.pending = []
        for key in shard_order(self.graph):
            deps = self.graph[key]
            if config["previous"] and all(dep in self.done for dep in deps):
                source = Path(config["previous"]) / ("s-" + key)
                with tempfile.TemporaryDirectory(dir=self.root) as tmp:
                    stage = Path(tmp) / "data"
                    stage.mkdir()
                    try:
                        digest, _ = read_shard(source, key, self.contract, self._parents(key), target=stage)
                        if config["pinned"] is not None:
                            require(config["pinned"].get(key) == digest, "shard differs from ledger")
                    except (OSError, ValueError, KeyError, TypeError):
                        pass  # Missing, changed and dependent work stays pending.
                    else:
                        stage.rename(self.directory(key))
                        self.done[key] = digest
                        continue
            self.directory(key).mkdir()
            self.pending.append(key)
        self.reused = tuple(self.done)
        if self.reused:
            with (self.root / "reuse.json").open("xb") as stream:
                stream.write(json.dumps(self.reused).encode())

    def directory(self, key):
        require(key in self.graph, "unknown shard")
        return self.root / ("s-" + key)

    def _parents(self, key):
        require(all(k in self.done for k in self.graph[key]), "commit prerequisite shards first")
        return {k: self.done[k] for k in self.graph[key]}

    def commit(self, key, files):
        """Call after closing and validating all output files for this shard."""
        import tempfile
        directory = self.directory(key)
        parents = self._parents(key)
        require(key not in self.done and isinstance(files, (list, tuple)) and files,
                "expected pending shard and a nonempty list of filenames")
        hashes = {}
        for filename in files:
            path = artifact_path(filename, "shard")
            require(len(path.parts) == 1 and path.name == filename and filename.lower() != "commit.json"
                    and filename not in hashes, "expected distinct plain shard filenames")
            hashes[filename] = shard_file(directory / filename)
        raw = json.dumps(dict(id=key, contract=self.contract, parents=parents, files=hashes),
                         sort_keys=True, separators=(",", ":")).encode()
        require(len(raw) <= 1048576, "shard record exceeds 1 MiB")
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            marker = Path(tmp) / "commit.json"
            with marker.open("xb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            marker.rename(directory / "commit.json")
        self.done[key] = hashlib.sha256(raw).hexdigest()


def cgroup_usage(directory="/sys/fs/cgroup"):
    """Linux cgroup v2 counters. CPU is cumulative and peak covers the cgroup lifetime."""
    root = Path(directory)
    stats = dict(line.split() for line in (root / "cpu.stat").read_text().splitlines())
    return dict(cpu_ms=int(stats["usage_usec"]) / 1000, peak_bytes=int((root / "memory.peak").read_text()))


LAUNCHED_STATES = frozenset(("running", "checking", "succeeded", "failed", "needs_input", "timeout",
                             "invalid_result", "check_failed", "log_limit"))


def execution_facts(tasks):
    """Unknown launch and cleanup facts must never authorize another execution."""
    started = [t for t in tasks if t.get("pid") or type(t.get("exit_code")) is int]
    uncertain = any(t["state"] in ("interrupted", "cleanup_error") or t.get("owner_unverified")
                    or t.get("owner_exited") or (t["state"] in LAUNCHED_STATES and not t.get("pid"))
                    for t in tasks)
    exited = None
    if any(t.get("tree_exited") is False for t in started):
        exited = False
    elif started and not uncertain and all(t.get("tree_exited") is True for t in started):
        exited = True
    return dict(execution_started=True if started else None if uncertain else False,
                started_tasks=len(started), tree_exited=exited)


class Receipt:
    """Read execution facts from a saved snapshot. This does not re-audit files."""
    def __init__(self, doc):
        require(isinstance(doc, dict) and doc.get("schema") == "ltr.receipt/1", "unsupported receipt schema")
        tasks = doc.get("tasks")
        require(isinstance(tasks, list) and tasks and all(isinstance(t, dict) and isinstance(t.get("id"), str)
                and isinstance(t.get("state"), str) for t in tasks), "invalid receipt tasks")
        states = [t["state"] for t in tasks]
        require(len({t["id"] for t in tasks}) == len(tasks) and isinstance(doc.get("summary"), dict)
                and doc["summary"].get("counts") == {s: states.count(s) for s in set(states)},
                "receipt task counts disagree")
        self.raw = doc
        self.runtime = doc.get("runtime") or {}
        require(isinstance(self.runtime, dict), "invalid receipt runtime")
        self.revision = self.runtime.get("receipt_revision", 2 if "build_id" in self.runtime else 1)
        self.legacy = self.revision == 1
        require(type(self.revision) is int and self.revision in (1, 2), "unsupported receipt revision")
        self.missing_evidence = [k for k in ("supervisor", "kernel_sha256", "plan_schema",
                                 "build_id", "scheduler_protocol") if not self.runtime.get(k)]
        if not self.legacy and "receipt_revision" not in self.runtime:
            self.missing_evidence.append("receipt_revision")
        facts = execution_facts(tasks)
        self.execution_started = facts["execution_started"]
        self.tree_exited = facts["tree_exited"]
        codes = [t.get("exit_code") for t in tasks]
        self.execution_succeeded = (False if any(code is not None and code != 0 for code in codes)
                                    else True if all(type(code) is int for code in codes) else None)
        checks = [t.get("verification", {}).get("business_checks") for t in tasks]
        self.validation_succeeded = (False if "failed" in checks else True if "passed" in checks and
                                     set(checks) <= {"passed", "not_declared"} else None)
        for task in tasks:
            if task.get("pid") or "exit_code" in task or task["state"] in LAUNCHED_STATES:
                for field in ("pid", "born", "tree_exited", "exit_code"):
                    value = task.get(field)
                    if (type(value) is not (bool if field == "tree_exited" else int)
                            or (field in ("pid", "born") and value <= 0)):
                        self.missing_evidence.append(task["id"] + "." + field)
        self.recovery_required = (any(s in ("queued", "running", "checking", "interrupted", "cleanup_error")
                                      for s in states) or any(t.get("temp_unverified") for t in tasks)
                                  or self.execution_started is None
                                  or (self.execution_started and self.tree_exited is not True)
                                  or (not self.legacy and bool(self.missing_evidence)))


def load_receipt(path, *, sha256=None):
    raw = Path(path).read_bytes()
    require(sha256 is None or hashlib.sha256(raw).hexdigest() == sha256, "receipt digest mismatch")
    return Receipt(json.loads(raw, object_pairs_hook=unique_fields))


class Job:
    """A client for one stable batch. Reconnecting never submits another plan."""
    def __init__(self, name, options, process=None):
        self.name, self.options, self.process = name, options, process
        self.result = None

    def _call(self, command, *options, plan=None):
        import subprocess
        run = subprocess.run([*self.options, command, self.name, *options, "--format", "json"],
                             input=json.dumps(plan).encode() if plan else None, capture_output=True)
        if not run.stdout:
            raise RuntimeError(run.stderr.decode("utf8", "replace"))
        return dict(json.loads(run.stdout), cli_exit_code=run.returncode)

    def inspect(self):
        return self._call("inspect")

    def wait(self):
        if self.result is None:
            if self.process is None:
                self.result = self._call("run", "--brief")
            else:
                output, err = self.process.communicate()
                if not output:
                    raise RuntimeError(err.decode("utf8", "replace"))
                self.result = dict(json.loads(output), cli_exit_code=self.process.returncode)
        return self

    def verify(self):
        return self._call("audit", "--strict")


def recover(name, *, home=None, cli="ltr"):
    require(isinstance(name, str) and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", name), "invalid batch ID")
    home = home if home is not None else os.getenv("LTR_HOME")
    return Job(name, [cli] if home is None else [cli, "--home-dir", home])


def run_many(name, commands, *, parallel=2, home=None, cli="ltr", project=None):
    """Group independent short argv arrays into one supervised batch."""
    require(isinstance(commands, dict) and commands, "expected a mapping from task IDs to argv arrays")
    tasks = [dict(id=key, argv=argv, timeout=None, reserve_memory_mb=2048) for key, argv in commands.items()]
    plan = dict(tasks=tasks, parallel=parallel)
    if project is not None:
        plan["project"] = project
    return recover(name, home=home, cli=cli)._call("run", "-", "--light", "--brief", plan=plan)


def submit(name, command, *, inputs=(), outputs=(), cpu=None, memory=None, timeout=None, deadline=None,
           audit=False, process_audit=False, home=None, cli="ltr", project=None, exclusive=(),
           min_host_free=None, disk_free=None, priority=None, estimate=None, workload=None, light=False):
    """Start a whole-batch go client. Keep it alive and call wait() before the host exits."""
    import subprocess
    require(isinstance(command, (list, tuple)) and command, "command requires an argv array")
    job = recover(name, home=home, cli=cli)
    argv = [*job.options, "go", name]
    for flag, values in (("--input", inputs), ("--artifact", outputs), ("--exclusive", exclusive)):
        require(isinstance(values, (tuple, list)), f"{flag} requires a sequence")
        for value in values:
            argv.extend((flag, value))
    for flag, value in (("--cpu", cpu), ("--memory", memory), ("--task-timeout", timeout),
                        ("--deadline", deadline), ("--project", project), ("--min-host-free", min_host_free),
                        ("--disk-free", disk_free), ("--priority", priority), ("--estimate", estimate),
                        ("--workload", workload)):
        if value is not None:
            argv.extend((flag, str(value)))
    if audit:
        argv.append("--audit")
    if process_audit:
        argv.append("--process-audit")
    if light:
        argv.append("--light")
    job.process = subprocess.Popen([*argv, "--", *command], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return job
