"""Small producer API. Copy this file next to your script or put app/ on sys.path."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys


RESULT_KEY = re.compile(r"[a-zA-Z0-9_.-]{1,64}")
RESULT_FIELDS = {"status": "required, literal success", "metrics": "up to 128 finite numbers",
                 "checks": "up to 128 boolean true values", "artifacts": "distinct declared relative paths"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_fields(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON field")
    return obj


class CheckFailure(ValueError):
    """A required check was absent or a reported check did not pass."""


def artifact_path(value):
    require(isinstance(value, str) and ":" not in value and "\0" not in value,
            "invalid artifact path")
    path = Path(value)
    require(path.parts and not path.anchor and ".." not in path.parts,
            "output outside working directory or invalid artifact path")
    return path


def validate(doc, task=None):
    require(isinstance(doc, dict) and doc.keys() <= RESULT_FIELDS.keys()
            and doc.get("status") == "success", "invalid result status or fields")
    for key in ("metrics", "checks"):
        data = doc.get(key, {})
        require(isinstance(data, dict) and len(data) <= 128 and all(
            isinstance(k, str) and RESULT_KEY.fullmatch(k) for k in data), f"invalid {key} keys or count")
        if key == "metrics":
            require(all(type(v) in (int, float) and abs(v) <= sys.float_info.max
                        for v in data.values()),
                    "expected flat, finite numeric metrics")
        else:
            if not all(v is True for v in data.values()):
                raise CheckFailure("result check failed")
            if task and not data.keys() >= set(task.get("required_checks", ())):
                raise CheckFailure("missing required check")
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


def read_result_evidence(path, task=None):
    entry = path.lstat()
    require(stat.S_ISREG(entry.st_mode) and not entry.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT,
            "expected a regular result file")
    with path.open("rb") as stream:
        finfo = os.fstat(stream.fileno())
        require(stat.S_ISREG(finfo.st_mode) and finfo.st_nlink == 1 and os.path.samestat(entry, finfo),
                "result file has multiple hard links or changed")
        raw = stream.read(65537)
    require(len(raw) <= 65536, "result exceeds 64 KiB")
    report = validate(json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields), task)
    return report, hashlib.sha256(raw).hexdigest()


def read_result(path, task=None):
    return read_result_evidence(path, task)[0]


class Result:
    """Publish a fresh report only when the block and all checks succeed."""
    def __init__(self, path):
        self.path = Path(path)
        self.doc = dict(status="success", checks={}, metrics={}, artifacts=[])

    def __enter__(self):
        return self

    def check(self, key, passed):
        require(key not in self.doc["checks"], "duplicate check")
        self.doc["checks"][key] = passed

    def metric(self, key, value):
        require(key not in self.doc["metrics"], "duplicate metric")
        self.doc["metrics"][key] = value

    def artifact(self, path):
        self.doc["artifacts"].append(Path(path).as_posix() if isinstance(path, os.PathLike) else str(path))

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            raw = json.dumps(validate(self.doc), separators=(",", ":")).encode()
            require(len(raw) <= 65536, "result exceeds 64 KiB")
            with self.path.open("xb") as out:
                out.write(raw)
