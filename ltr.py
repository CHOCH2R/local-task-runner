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
    require(isinstance(doc, dict) and doc.keys() <= RESULT_FIELDS.keys()
            and doc.get("status") in ("success", "failed"), "invalid result status or fields")
    for key in ("metrics", "checks"):
        data = doc.get(key, {})
        require(isinstance(data, dict) and len(data) <= 128 and all(
            isinstance(k, str) and RESULT_KEY.fullmatch(k) for k in data), f"invalid {key} keys or count")
        if key == "metrics":
            require(all(type(v) in (int, float) and abs(v) <= sys.float_info.max
                        for v in data.values()),
                    "expected flat, finite numeric metrics")
        else:
            require(all(type(v) is bool for v in data.values()), "checks must be booleans")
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


def read_result_evidence(path, task=None):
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
    report = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields)
    digest = hashlib.sha256(raw).hexdigest()
    try:
        return validate(report, task), digest
    except CheckFailure as exc:
        exc.report, exc.digest = report, digest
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
