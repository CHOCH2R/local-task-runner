"""Cooperative admission control across supervisors sharing a resource directory."""
from collections import Counter
from contextlib import closing
import hashlib
import json
import msvcrt
import os
import stat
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


def local_file(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError(f"expected a regular coordination file: {path}")


def policy(root, unique_fields):
    path = root / "limits.json"
    local_file(path)
    local_file(root / "reservations.db")
    local_file(root / "reservations.lock")
    try:
        settings = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields)
    except FileNotFoundError:
        if "LTR_RESOURCE_HOME" in os.environ:
            raise ValueError("shared resource directory requires limits.json") from None
        return {}
    if not isinstance(settings, dict) or settings.keys() - {"memory_mb", "parallel", "cpu_slots",
                                                            "groups", "resources", "min_free_mb"}:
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


def reservation(task):
    return task["reserve_memory_mb"] if "reserve_memory_mb" in task else task["memory_mb"]


def demand(task, group, limits):
    amounts = {"parallel": 1, "memory_mb": reservation(task),
               "cpu_slots": units(task.get("cpu_slots", 1))}
    configured = limits is not None
    limits = limits or {}
    needs = {k: v for k, v in amounts.items() if k in limits}
    if group is not None:
        prefix = "group/" + label(group) + "/"
        scoped = {prefix + k: v for k, v in amounts.items() if prefix + k in limits}
        if configured and not scoped:
            raise ValueError("resource_group missing from limits.json")
        needs.update(scoped)
    if configured and "cpu_slots" in task and not any(k.split("/")[-1] == "cpu_slots" for k in needs):
        raise ValueError(f"{task['id']}: cpu_slots requires a host or group cpu_slots limit in limits.json")
    if not isinstance(task.get("resources", {}), dict):
        raise ValueError("resources must map names to quantities")
    for resource, amount in task.get("resources", {}).items():
        needs["resource/" + label(resource)] = units(amount)
    if configured and any(v > limits.get(k, 0) for k, v in needs.items()):
        raise ValueError(f"{task['id']}: resource request exceeds limits.json")
    exclusive = task.get("exclusive", [])
    if not isinstance(exclusive, list) or type(task.get("exclusive_cwd", False)) is not bool:
        raise ValueError("exclusive must be a list and exclusive_cwd a boolean")
    for key in exclusive:
        needs["lock/" + label(key)] = 1
    if task.get("exclusive_cwd"):
        key = hashlib.sha256(os.path.normcase(output_identity(Path(task["cwd"]))).encode()).hexdigest()
        needs["cwd/" + key] = 1
    return needs


def output_identity(path):
    """Compare ordinary and extended Windows names without changing launch paths."""
    text = str(path)
    if text.startswith(("\\\\?\\", "\\\\.\\")):
        if text[4:8].upper() == "UNC\\":
            return Path("\\\\" + text[8:])
        if text[5:7] == ":\\":
            return Path(text[4:])
    return path


def output_locks(task):
    """Cooperating writers share an opaque path key across private state roots."""
    paths = set(task["artifacts"])
    paths.update(task[k] for k in ("result", "checkpoint") if k in task)
    locks = {}
    for path in paths:
        full = (Path(task["cwd"]) / path).resolve()
        key = hashlib.sha256(os.path.normcase(output_identity(full)).encode()).hexdigest()
        locks["output/" + key] = 1
    for path in task.get("_generated", {}):
        key = hashlib.sha256(os.path.normcase(output_identity(Path(path))).encode()).hexdigest()
        locks["reader/" + key] = 1
    return locks


def resource_root(home):
    path = os.getenv("LTR_RESOURCE_HOME")
    if path is None:
        return home
    root = Path(path)
    if not root.is_absolute() or not root.is_dir():
        raise ValueError("LTR_RESOURCE_HOME must be an absolute directory containing limits.json")
    return root.resolve()


def available_mb():
    import ctypes
    # MEMORYSTATUSEX: two DWORDs followed by eight-byte counters.
    status = (ctypes.c_uint64 * 8)()
    status[0] = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise ctypes.WinError()
    return status[2] // winjob.MIB


def ticket_info(token):
    # Legacy opaque tokens have normal priority. Labels are explicitly public.
    parts = token.split("|")
    if len(parts) not in (2, 5) or parts[0] not in ("high", "normal", "low"):
        return 1, {}
    labels = dict(zip(("project", "batch", "task"), parts[2:]))
    return ("high", "normal", "low").index(parts[0]), dict(priority=parts[0], **labels)


def ordered_tickets(rows):
    # Older supervisors obey rowid alone. A different order can make
    # two generations wait on each other indefinitely.
    if any("|" not in row[1] for row in rows):
        return rows, False
    return sorted(rows, key=lambda row: ticket_info(row[1])[0]), True


def resources(home, unique_fields, process=None):
    """A read-only snapshot. Uncoordinated process observations cannot grant a lease."""
    from token_meter import database_uri
    root = resource_root(home)
    limits = policy(root, unique_fields)
    path = root / "reservations.db"
    used, waiting = Counter(), Counter()
    queue, holders = [], []
    if path.exists():
        with closing(sqlite3.connect(database_uri(path), uri=True, timeout=3)) as db:
            db.execute("BEGIN")
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master")}
            for table, rows in (("lease", holders), ("waiter", queue)):
                if table not in tables:
                    continue
                entries = list(db.execute(f"SELECT batch,task,pid,born,demand FROM {table} ORDER BY rowid"))
                for _, token, pid, born, raw in ordered_tickets(entries)[0]:
                    try:
                        if winjob.identity(pid) != born:
                            continue
                        alive = True
                    except PermissionError:
                        alive = None
                    demand = json.loads(raw)
                    visible = {k: v for k, v in demand.items() if not k.startswith(("output/", "reader/", "cwd/"))}
                    if table == "lease":
                        used.update(visible)
                    else:
                        waiting.update(visible.keys())
                    if visible:
                        entry = dict(pid=pid, alive=alive, demand=visible, **ticket_info(token)[1])
                        if table == "waiter":
                            entry["position"] = waiting[next(iter(visible))]
                            entry["positions"] = {k: waiting[k] for k in visible}
                        rows.append(entry)
    result = dict(root=str(root), available_mb=available_mb(), min_free_mb=limits.pop("min_free_mb", 0),
                  resources={k: dict(capacity=limits.get(k, 1), used=used[k], waiting=waiting[k],
                                     available=max(0, limits.get(k, 1) - used[k]))
                             for k in sorted(limits.keys() | used.keys() | waiting.keys())},
                  holders=holders, queue=queue)
    if process:
        import csv
        import subprocess
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+\.exe", process, re.I):
            raise ValueError("use a process image name such as vivado.exe")
        raw = subprocess.check_output([Path(os.environ["SystemRoot"]) / "System32/tasklist.exe",
                                       "/fi", "imagename eq " + process, "/fo", "csv", "/nh"], timeout=10)
        result["observed_pids"] = [int(r[1]) for r in csv.reader(raw.decode("mbcs", "replace").splitlines())
                                   if len(r) > 1 and r[0].lower() == process.lower()]
    return result


class Pool:
    """All dimensions are claimed in one transaction. Never hold it while launching."""
    def __init__(self, folder, limits, root=None, *, tasks=(), project=None):
        self.priorities = {t["id"]: t.get("priority", "normal") for t in tasks}
        self.public = (project or "", folder.name[2:]) if os.getenv("LTR_SHARE_LABELS") == "1" else None
        self.path = (root or folder.parent) / "reservations.db"
        # An opaque per-supervisor namespace prevents collisions across private homes.
        self.batch = "v2-" + os.urandom(16).hex()
        self.lock = None
        self.limits = limits
        self.pid = os.getpid()
        self.born = winjob.identity(self.pid)
        self.held = set()
        self.waiting = {}
        self.reasons = {}
        self.retired = set()
        self.contended = False
        self.capacity_wait = None
        self.changed = None

    def listen(self):
        # A hint local to the Windows session. A missed wake or dead owner
        # is reconciled by the scheduler's bounded fallback.
        key = hashlib.sha256(os.path.normcase(output_identity(self.path)).encode()).hexdigest()
        self.changed = winjob.create_event(None, False, False, "Local\\ltr-pool-" + key)

    def begin_round(self):
        """Reuse capacity denials only within this dispatch pass."""
        self.contended = False
        self.capacity_wait = {}
        self.reasons.clear()

    def acquire(self, key, needs):
        if not needs:
            return True
        if self.contended or key in self.retired:
            self.reasons[key] = "coordination_busy"
            return False
        if self.capacity_wait and key not in self.waiting:
            for k, n in needs.items():
                if n > self.capacity_wait.get(k, n):
                    self.reasons[key] = k
                    return False
        try:
            return self._reserve(key, needs)
        except sqlite3.OperationalError as exc:
            if not contention(exc):
                raise
            self.reasons[key] = "coordination_busy"
            self.contended = True
            return False

    def _owner_lock(self, batch):
        # Only an opaque slot is shared. Windows releases it on process exit.
        path = self.path.with_suffix(".lock")
        local_file(path)
        lock = path.open("a+b" if batch == self.batch else "r+b")
        try:
            lock.seek(int(batch[3:10], 16))
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            return lock
        except BaseException:
            lock.close()
            raise

    def _alive(self, batch, pid, born):
        try:
            return winjob.identity(pid) == born
        except PermissionError:
            if not re.fullmatch("v2-[a-f0-9]{32}", batch):
                return True
            try:
                self._owner_lock(batch).close()
            except OSError:
                return True
            return False

    def close(self):
        if self.waiting:
            self.retired.update(self.waiting)
            self.retry_releases()
        if self.changed:
            winjob.close(self.changed)
            self.changed = None
        self._unlock()

    def _unlock(self):
        if self.lock is not None:
            self.lock.close()
            self.lock = None

    def _reserve(self, key, needs):
        local_file(self.path)
        with closing(sqlite3.connect(self.path, timeout=0.05)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS lease (
                batch TEXT, task TEXT, pid INTEGER, born INTEGER, demand TEXT,
                PRIMARY KEY(batch, task))""")
            if self.lock is None:
                for attempt in range(4):
                    try:
                        self.lock = self._owner_lock(self.batch)
                        break
                    except PermissionError:
                        if attempt == 3:
                            raise
                        self.batch = "v2-" + os.urandom(16).hex()
            db.execute("""CREATE TABLE IF NOT EXISTS waiter (
                batch TEXT, task TEXT, pid INTEGER, born INTEGER, demand TEXT,
                PRIMARY KEY(batch, task))""")
            used, ahead, alive = Counter(), set(), {}
            token = self._task(key)
            rank = ticket_info(token)[0]
            # A ticket protects the scarce dimension only. Unrelated work
            # stays runnable and queued clients never consume a reservation.
            for table in ("lease", "waiter"):
                entries = list(db.execute(f"SELECT batch,task,pid,born,demand FROM {table} ORDER BY rowid"))
                by_priority = False
                if table == "waiter":
                    entries, by_priority = ordered_tickets(entries)
                for batch, task, pid, born, request in entries:
                    owner = batch, pid, born
                    if owner not in alive:
                        alive[owner] = self._alive(*owner)
                    if not alive[owner]:
                        db.execute(f"DELETE FROM {table} WHERE batch=? AND task=?", (batch, task))
                    elif table == "lease":
                        used.update(json.loads(request))
                    elif (batch == self.batch and task == token) or (by_priority and ticket_info(task)[0] > rank):
                        break
                    else:
                        ahead.update(json.loads(request))
            for k, n in needs.items():
                if k.startswith("reader/"):
                    writer = "output/" + k[7:]
                    available = int(not used[writer] and writer not in ahead)
                elif k.startswith("output/") and (used["reader/" + k[7:]] or "reader/" + k[7:] in ahead):
                    available = 0
                else:
                    available = 0 if k in ahead else self.limits.get(k, 1) - used[k]
                if n > available:
                    if self.capacity_wait is not None:
                        self.capacity_wait[k] = available
                    self.reasons[key] = k
                    # Keep the ticket and priority on previously scarce resources
                    # when another dimension becomes the bottleneck.
                    ticket = self.waiting.get(key, {})
                    if k not in ticket:
                        ticket = {**ticket, k: n}
                        db.execute("""INSERT INTO waiter VALUES (?,?,?,?,?)
                                      ON CONFLICT(batch,task) DO UPDATE SET demand=excluded.demand""",
                                   (self.batch, token, self.pid, self.born, json.dumps(ticket)))
                        db.commit()
                        self.waiting[key] = ticket
                    return False
            if key in self.waiting:
                db.execute("DELETE FROM waiter WHERE batch=? AND task=?", (self.batch, token))
            db.execute("INSERT INTO lease VALUES (?,?,?,?,?)",
                       (self.batch, self._task(key), self.pid, self.born, json.dumps(needs)))
        self.waiting.pop(key, None)
        self.held.add(key)
        return True

    def _task(self, key):
        opaque = hashlib.sha256((self.batch + key).encode()).hexdigest()
        fields = [self.priorities.get(key, "normal"), opaque]
        if self.public:
            fields.extend((*self.public, key))
        return "|".join(fields)

    def release(self, key):
        if key in self.held or key in self.waiting:
            if self.capacity_wait:
                self.capacity_wait.clear()
            self.retired.add(key)
            self.retry_releases()

    def retry_releases(self):
        if not self.retired:
            return
        try:
            local_file(self.path)
            with closing(sqlite3.connect(self.path, timeout=0.05)) as db, db:
                for table in ("lease", "waiter"):
                    db.executemany(f"DELETE FROM {table} WHERE batch=? AND task=? AND pid=? AND born=?",
                                   [(self.batch, self._task(k), self.pid, self.born) for k in self.retired])
        except sqlite3.OperationalError as exc:
            if not contention(exc):
                raise
            return  # Still reserved. On supervisor exit, the next claimant reaps it.
        for key in self.retired:
            self.waiting.pop(key, None)
        self.held.difference_update(self.retired)
        self.retired.clear()
        if self.changed:
            winjob.signal(self.changed)
        if not self.held and not self.waiting:
            self._unlock()


def contention(exc):
    return getattr(exc, "sqlite_errorcode", 0) & 255 in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
