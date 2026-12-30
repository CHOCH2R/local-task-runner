"""Small producer API. Copy this file next to your script or put app/ on sys.path."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys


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
