"""Cooperative admission control across supervisors sharing a resource directory."""
from collections import Counter
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3

import winjob


def label(text):
    if not isinstance(text, str) or not re.fullmatch("[a-z0-9][a-z0-9_-]{0,63}", text):
        raise ValueError("invalid resource name")
    return text


def units(value):
    if type(value) is not int or not 1 <= value <= 1048576:
        raise ValueError("resource quantities must be positive integers up to 1048576")
    return value


def policy(root, unique_fields):
    path = root / "limits.json"
    try:
        settings = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields)
    except FileNotFoundError:
        if "LTR_RESOURCE_HOME" in os.environ:
            raise ValueError("shared resource directory requires limits.json") from None
        return {}
    if not isinstance(settings, dict) or settings.keys() - {"memory_mb", "parallel", "cpu_slots",
                                                            "groups", "resources"}:
        raise ValueError("invalid limits.json")
    limits = {}
    for field in ("groups", "resources"):
        if not isinstance(settings.get(field, {}), dict):
            raise ValueError(f"limits.json {field} must be an object")
    for key, value in settings.pop("resources", {}).items():
        limits["resource/" + label(key)] = units(value)
    for group, values in settings.pop("groups", {}).items():
        if not isinstance(values, dict) or not values or values.keys() - {"memory_mb", "parallel", "cpu_slots"}:
            raise ValueError("invalid group limits")
        for key, value in values.items():
            limits["group/" + label(group) + "/" + key] = units(value)
    limits.update({key: units(value) for key, value in settings.items()})
    return limits


def demand(task, group, limits):
    amounts = {"parallel": 1, "memory_mb": task["memory_mb"],
               "cpu_slots": units(task.get("cpu_slots", 1))}
    needs = {k: v for k, v in amounts.items() if k in limits}
    if group is not None:
        prefix = "group/" + label(group) + "/"
        scoped = {prefix + k: v for k, v in amounts.items() if prefix + k in limits}
        if not scoped:
            raise ValueError("resource_group missing from limits.json")
        needs.update(scoped)
    if not isinstance(task.get("resources", {}), dict):
        raise ValueError("resources must map names to quantities")
    for resource, amount in task.get("resources", {}).items():
        needs["resource/" + label(resource)] = units(amount)
    if any(v > limits.get(k, 0) for k, v in needs.items()):
        raise ValueError(f"{task['id']}: resource request exceeds limits.json")
    exclusive = task.get("exclusive", [])
    if not isinstance(exclusive, list) or type(task.get("exclusive_cwd", False)) is not bool:
        raise ValueError("exclusive must be a list and exclusive_cwd a boolean")
    for key in exclusive:
        needs["lock/" + label(key)] = 1
    if task.get("exclusive_cwd"):
        key = hashlib.sha256(os.path.normcase(task["cwd"]).encode()).hexdigest()
        needs["cwd/" + key] = 1
    return needs


def resource_root(home):
    path = os.getenv("LTR_RESOURCE_HOME")
    if path is None:
        return home
    root = Path(path)
    if not root.is_absolute() or not root.is_dir():
        raise ValueError("LTR_RESOURCE_HOME must be an absolute directory containing limits.json")
    return root.resolve()


class Pool:
    """All dimensions are claimed in one transaction. Never hold it while launching."""
    def __init__(self, folder, limits, root=None):
        self.path = (root or folder.parent) / "reservations.db"
        # An opaque per-supervisor namespace prevents collisions across private homes.
        self.batch = os.urandom(16).hex()
        self.limits = limits
        self.pid = os.getpid()
        self.born = winjob.identity(self.pid)
        self.held = set()
        self.retired = set()

    def acquire(self, key, needs):
        if not needs:
            return True
        try:
            return self._reserve(key, needs)
        except sqlite3.OperationalError as exc:
            if not contention(exc):
                raise
            return False

    def _reserve(self, key, needs):
        with closing(sqlite3.connect(self.path, timeout=0)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS lease (
                batch TEXT, task TEXT, pid INTEGER, born INTEGER, demand TEXT,
                PRIMARY KEY(batch, task))""")
            used = Counter()
            alive = {}
            for pid, born, request in list(db.execute("SELECT pid,born,demand FROM lease")):
                owner = pid, born
                if owner not in alive:
                    try:
                        alive[owner] = winjob.identity(pid) == born
                    except PermissionError:
                        alive[owner] = True
                    if not alive[owner]:
                        db.execute("DELETE FROM lease WHERE pid=? AND born=?", owner)
                if alive[owner]:
                    used.update(json.loads(request))
            if any(used[k] + n > self.limits.get(k, 1) for k, n in needs.items()):
                return False
            db.execute("INSERT INTO lease VALUES (?,?,?,?,?)",
                       (self.batch, self._task(key), self.pid, self.born, json.dumps(needs)))
        self.held.add(key)
        return True

    def _task(self, key):
        return hashlib.sha256((self.batch + key).encode()).hexdigest()

    def release(self, key):
        if key in self.held:
            self.retired.add(key)
            self.retry_releases()

    def retry_releases(self):
        if not self.retired:
            return
        try:
            with closing(sqlite3.connect(self.path, timeout=0)) as db, db:
                db.executemany("DELETE FROM lease WHERE batch=? AND task=? AND pid=? AND born=?",
                               [(self.batch, self._task(k), self.pid, self.born) for k in self.retired])
        except sqlite3.OperationalError as exc:
            if not contention(exc):
                raise
            return  # Still reserved. On supervisor exit, the next claimant reaps it.
        self.held.difference_update(self.retired)
        self.retired.clear()


def contention(exc):
    return getattr(exc, "sqlite_errorcode", 0) & 255 in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
