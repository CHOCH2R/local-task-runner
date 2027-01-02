"""Read-only batch inventory and conservative log retention for Local Task Runner."""
from collections import Counter, defaultdict
from contextlib import closing, nullcontext
from functools import partial
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
import time

from token_meter import MAX_BYTES, database_uri, measure


def receipt_status(folder, binding):
    path = folder / "receipt.json"
    try:
        info = path.lstat()
        if (not binding or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            return "unverified"
        with path.open("rb") as stream:
            opened = os.fstat(stream.fileno())
            if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1
                    or not os.path.samestat(info, opened)):
                return "unverified"
            digest, size = binding
            if opened.st_size != size or hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                return "changed"
        return "verified"
    except FileNotFoundError:
        return "missing" if binding else "not_requested"
    except OSError:
        return "unverified"


def age(value):
    if not re.fullmatch(r"[0-9]{1,6}[dh]", value):
        raise ValueError("use an age in hours or days, e.g. 12h or 30d")
    return int(value[:-1]) * (3600 if value[-1] == "h" else 86400)


def linked(path):
    return bool(path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)


class RegistrationPending(ValueError):
    """The submitter has not committed an owner or any tasks."""


def inventory(root, read_batch, skipped, batch=None, cutoff=None, unknown=None):
    if not root.exists():
        return
    folders = [root / ("b-" + batch)] if batch else root.glob("b-*")
    yield from scan(folders, read_batch, skipped, cutoff, unknown, explicit=bool(batch))


def scan(folders, read_batch, skipped, cutoff=None, unknown=None, *, explicit=False, pending=None):
    for folder in folders:
        try:
            if not re.fullmatch(r"b-[a-z0-9][a-z0-9_-]{0,63}", folder.name):
                skipped["unmanaged"] += 1
                continue
            db = folder / "state.db"
            try:
                info = db.lstat()
            except FileNotFoundError:
                info = None
            if (linked(folder) or info is None or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                if unknown is not None:
                    unknown.append(folder.name[2:])
                skipped["unmanaged"] += 1
                continue
            item = read_batch(folder, cutoff)
            if item is None:
                skipped["outside_window"] += 1
                continue
            summary, tasks = item
        except RegistrationPending:
            if explicit:
                raise
            skipped["registration_pending"] += 1
            if pending is not None:
                pending.append(folder.name[2:])
            continue
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, sqlite3.Error):
            if unknown is not None:
                unknown.append(folder.name[2:])
            skipped["unreadable"] += 1
            continue
        yield folder, summary, tasks


# Deletion requires positive evidence. New terminal states default to retention.
PRUNABLE = frozenset({
    "succeeded", "failed", "needs_input", "blocked", "cancelled", "timeout",
    "queue_timeout", "check_failed", "invalid_result", "invalid_artifact", "disk_limit", "log_limit",
    "launch_error", "input_changed", "invalid_checkpoint",
})


def valid_times(started, task, now):
    ended, received, consumed = task["ended"], task["received"], task["consumed"]
    stamps = (started, ended, consumed) if received is None else (started, ended, received, consumed)
    return (all(type(t) in (int, float) and math.isfinite(t) and 0 < t <= now for t in stamps)
            and all(earlier <= later + 1 for earlier, later in zip(stamps, stamps[1:])))


def prune_records(db):
    tables = {name for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    records = {}
    if "pruned" in tables:
        records.update(((task, side), stamp) for task, side, stamp in db.execute("SELECT * FROM pruned"))
    if "pruning" in tables:
        records.update(((task, side), None) for task, side in db.execute("SELECT task,stream FROM pruning"))
    return records


def prune_stream(db, path, key, dry_run, skipped):
    # Commit the intent before unlinking. After interruption, resume only for
    # the same file, or finish recording an already completed unlink.
    with db:
        db.execute("BEGIN" if dry_run else "BEGIN IMMEDIATE")
        tables = {name for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        try:
            info = path.lstat()
        except FileNotFoundError:
            info = None
        if "pruned" in tables and db.execute(
                "SELECT 1 FROM pruned WHERE task=? AND stream=?", key).fetchone():
            if info:
                skipped["reappeared_after_prune"] += 1
            return None
        intent = None
        if "pruning" in tables:
            intent = db.execute("SELECT identity FROM pruning WHERE task=? AND stream=?", key).fetchone()
        if info:
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or
                    info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                skipped["unmanaged_file"] += 1
                return None
            identity = f"{info.st_dev}:{info.st_ino}:{info.st_size}:{info.st_mtime_ns}"
            if intent and intent[0] != identity:
                skipped["replaced_during_prune"] += 1
                return None
        elif not intent:
            return None
        if dry_run:
            return info.st_size if info else None
        if not intent:
            db.execute("CREATE TABLE IF NOT EXISTS pruning (task TEXT, stream TEXT, identity TEXT,"
                       "PRIMARY KEY(task,stream))")
            db.execute("INSERT INTO pruning VALUES (?,?,?)", (*key, identity))
            db.commit()
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM pruning WHERE task=? AND stream=?", key).fetchone():
                return None  # Another client finished the same intent.
        if info:
            current = path.lstat()
            if (not os.path.samestat(info, current) or current.st_nlink != 1 or
                    current.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
                    or (current.st_size, current.st_mtime_ns) != (info.st_size, info.st_mtime_ns)):
                skipped["replaced_during_prune"] += 1
                return None
            path.unlink()
        db.execute("CREATE TABLE IF NOT EXISTS pruned (task TEXT, stream TEXT, stamp REAL,"
                   "PRIMARY KEY(task,stream))")
        db.execute("INSERT INTO pruned VALUES (?,?,?)", (*key, time.time()))
        db.execute("DELETE FROM pruning WHERE task=? AND stream=?", key)
        return info.st_size if info else None


def prune_logs(folder, batch, tasks, cutoff, dry_run, skipped, details=None):
    if (batch["active"] or batch["uncollected"] or batch["state"] == "interrupted"
            or batch["temp_unverified"]):
        skipped["protected"] += 1
        return 0, 0
    if any(t["state"] not in PRUNABLE for t in tasks):
        skipped["unknown_or_protected_state"] += 1
        return 0, 0
    now = time.time()
    if not all(valid_times(batch["started"], t, now) for t in tasks):
        skipped["invalid_timestamps"] += 1
        return 0, 0
    # Tolerate subsecond wall-clock corrections, but always age from the
    # newest observation so clock skew can never shorten the retention period.
    if max(batch["started"], batch["ended"], *(t[k] or 0 for t in tasks for k in ("received", "consumed"))) >= cutoff:
        skipped["recent"] += 1
        return 0, 0
    try:
        meter = meter_path(folder)
    except OSError:
        skipped["unreadable_meter"] += 1
        return 0, 0
    if os.path.lexists(meter):
        try:
            if linked(meter) or meter.lstat().st_nlink != 1:
                raise ValueError("invalid meter")
            with closing(sqlite3.connect(database_uri(meter), uri=True, timeout=3)) as db:
                if meter_encoding(db) and not os.path.lexists(meter.with_suffix(".incomplete")):
                    pending = {r[0] for r in db.execute("SELECT id FROM output WHERE tokens IS NULL AND reason IS NULL")}
                    if any(t["id"] in pending and "stdout_bytes" in t for t in tasks):
                        skipped["uncounted_logs"] += 1
                        return 0, 0
        except (OSError, sqlite3.Error, ValueError):
            skipped["unreadable_meter"] += 1
            return 0, 0
    files = size = 0
    uri = database_uri(folder / "state.db", "ro" if dry_run else "rw")
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=3)) as db:
            for task in tasks:
                if "pid" not in task:
                    continue
                directory = folder / ("t-" + task["id"])
                if not directory.is_dir() or linked(directory):
                    continue
                for side in ("stdout", "stderr"):
                    amount = prune_stream(db, directory / (side + ".log"), (task["id"], side), dry_run, skipped)
                    if amount is not None:
                        files += 1
                        size += amount
                        if details is not None:
                            details.append(dict(batch=batch["batch"], task=task["id"], stream=side, bytes=amount))
    except (OSError, sqlite3.Error):
        skipped["io_error"] += 1
    return files, size


def meter_path(folder, *, create=False):
    """New meters live outside the evidence tree. Historical meters stay frozen."""
    legacy = folder / "gain.db"
    root = folder.parent / ".usage"
    if create:
        root.mkdir(exist_ok=True)
    if os.path.lexists(root) and (linked(root) or not root.is_dir()):
        raise OSError("invalid usage directory")
    path = root / (folder.name + ".db")
    if not create and (os.path.lexists(folder / "gain.incomplete") or
                       (not os.path.lexists(path) and os.path.lexists(legacy))):
        return legacy
    return path


def cache_meter(folder):
    """Explicit --cache-counts can upgrade a frozen meter outside the batch."""
    import tempfile
    source = meter_path(folder)
    if source.parent != folder:
        return source
    if linked(source) or source.lstat().st_nlink != 1:
        raise OSError("invalid legacy meter")
    path = meter_path(folder, create=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        copy = Path(tmp) / "meter.db"
        with closing(sqlite3.connect(database_uri(source), uri=True)) as old, closing(sqlite3.connect(copy)) as new:
            old.backup(new)
        try:
            copy.rename(path)
        except FileExistsError:
            pass  # A concurrent cache request published its snapshot first.
    return path


def meter_warning(folder):
    # Don't let telemetry errors roll back an authorized submission or its acknowledgement.
    try:
        meter_path(folder, create=True).with_suffix(".incomplete").touch(exist_ok=False)
    except FileExistsError:
        return
    except OSError:
        print('{"warning":"gain_incomplete_marker_failed"}', file=sys.stderr)
    print('{"warning":"gain_record_failed"}', file=sys.stderr)


def meter_encoding(db):
    # The earlier byte-only schema has no encoding column.
    row = db.execute("SELECT * FROM output LIMIT 1")
    names = [column[0] for column in row.description]
    first = row.fetchone()
    if first is None:
        raise sqlite3.DatabaseError("empty gain meter")
    return first[names.index("encoding")] if "encoding" in names else None


def check_encoding(folder, encoding):
    path = meter_path(folder)
    if os.path.lexists(path):
        info = path.lstat()
        if (stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                and not info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            with closing(sqlite3.connect(database_uri(path), uri=True, timeout=3)) as db:
                if meter_encoding(db) == encoding:
                    return
    raise ValueError("batch already registered with a different or unavailable token meter")


def start_meter(folder, tasks, encoding=None):
    # Independent from state.db so recovery still works during a reserved write.
    programs = {t["id"]: Path(t["argv"][0]).name.lower() for t in tasks}
    try:
        path = meter_path(folder, create=True)
        if os.path.lexists(path):
            # A lost submitter may have committed the meter but not the owner.
            # Reuse only an empty matching meter. Never rewrite another file.
            if not linked(path) and path.lstat().st_nlink == 1:
                with closing(sqlite3.connect(database_uri(path), uri=True, timeout=3)) as db:
                    if (meter_encoding(db) == encoding
                            and not db.execute("SELECT 1 FROM call LIMIT 1").fetchone()
                            and dict(db.execute("SELECT id,program FROM output")) == programs):
                        return
            meter_warning(folder)
            return
        path.touch(exist_ok=False)
        with closing(sqlite3.connect(path, timeout=1)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE output (
                id TEXT PRIMARY KEY, program TEXT, encoding TEXT, tokens INTEGER, reason TEXT)""")
            db.execute("""CREATE TABLE call (
                command TEXT, returned INTEGER, wait_ms INTEGER, tokens INTEGER, reason TEXT)""")
            db.executemany("INSERT INTO output(id,program,encoding) VALUES (?,?,?)",
                           [(k, v, encoding) for k, v in programs.items()])
    except (OSError, sqlite3.Error):
        meter_warning(folder)


class StreamMeter:
    """Reuse only the current usage writer, never task data or an open transaction."""
    def __init__(self, batch_size=1):
        self.db = None
        self.path = None
        self.batch_size = batch_size
        self.pending = []
        self.folder = None

    def flush(self):
        if not self.pending:
            return
        packet, self.pending = self.pending, []
        try:
            with self.db:
                self.db.executemany("INSERT INTO call(command,returned,wait_ms) VALUES (?,?,?)",
                                    [row for row, _ in packet])
        except sqlite3.Error:
            meter_warning(self.folder)
        for _, line in packet:
            print(line)

    def writer(self, path):
        if self.path != path:
            self.close()
            self.db = sqlite3.connect(database_uri(path, "rw"), uri=True, timeout=5)
            self.db.execute("PRAGMA journal_mode=WAL").fetchone()
            self.db.execute("PRAGMA synchronous=FULL")
            self.path = path
        return self.db

    def close(self):
        self.flush()
        if self.db is not None:
            self.db.close()
            self.db = self.path = None


def record_usage(folder, command, line, wait_ms, writer=None):
    if os.getenv("LTR_NO_METER") == "1":
        return
    path = meter_path(folder)
    if path.parent == folder or os.path.lexists(path.with_suffix(".incomplete")) or not os.path.lexists(path):
        return  # Older or incomplete batches have no complete baseline.
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise OSError("linked gain database")
    size = len(line.encode("utf-8"))
    # A lost reply cannot be reconstructed. Allow competing collectors to commit.
    connection = (nullcontext(writer.writer(path)) if writer else
                  closing(sqlite3.connect(database_uri(path, "rw"), uri=True, timeout=5)))
    with connection as db, db:
        encoding = meter_encoding(db)
        if encoding is None:
            if writer and writer.batch_size > 1:
                writer.folder = folder
                writer.pending.append(((command, size, wait_ms), line))
                return True
            db.execute("INSERT INTO call(command,returned,wait_ms) VALUES (?,?,?)",
                       (command, size, wait_ms))
            return
        pending = [r[0] for r in db.execute(
            "SELECT id FROM output WHERE tokens IS NULL AND reason IS NULL")]
        # A reply cannot be reconstructed. Commit it before counting logs.
        request = {folder.name: pending} if pending else {}
        recorded = False
        counts = []
        error = None
        for batch, key, value, issue in measure(folder.parent, encoding, line, request):
            if batch == "reply":
                db.execute("INSERT INTO call VALUES (?,?,?,?,?)", (command, size, wait_ms, value, issue))
                db.commit()
                recorded = True
                error = issue
            elif key is None:
                error = issue
            elif cacheable(value, issue):
                counts.append((value, issue, key))
        if not recorded:
            error = error or "reply_not_counted"
            db.execute("INSERT INTO call VALUES (?,?,?,?,?)", (command, size, wait_ms, None, error))
        db.executemany("""UPDATE output SET tokens=?,reason=?
                          WHERE id=? AND tokens IS NULL AND reason IS NULL""", counts)
        if error:
            print(f'{{"warning":"{error}"}}', file=sys.stderr)


def cacheable(value, issue):
    return value is not None or issue in ("binary", "truncated", "too_large", "invalid_utf8", "log_error")


def estimate(raw, returned, raw_tokens, returned_tokens):
    delta = raw_tokens - returned_tokens
    return dict(raw_bytes=raw, returned_bytes=returned, raw_tokens=raw_tokens,
                returned_tokens=returned_tokens, saved_tokens=delta,
                saved_pct=round(delta * 100 / raw_tokens, 2) if raw_tokens else None)


def group_key(batch, args):
    project = batch["project"] or "(unassigned)"
    if args.daily:
        day = time.strftime("%Y-%m-%d", time.gmtime(batch["started"])) if batch["started"] else "undated"
        return day + "/" + project if args.by_project else day
    return project


def packets(group):
    """Pack across batches and within one batch without splitting a stream."""
    request = defaultdict(list)
    size = 0
    for folder, _, rows, _, _, keys in group:
        pending = set(keys)
        for row in rows:
            if row["id"] not in pending:
                continue
            amount = row["stdout_bytes"] + row["stderr_bytes"]
            if request and size + amount > MAX_BYTES:
                yield request
                request = defaultdict(list)
                size = 0
            request[folder.name].append(row["id"])
            size += amount
    if request:
        yield request


def count_pending(group, encoding, persist, skipped):
    """Preserve completed counts even if a later task exceeds its budget."""
    root = group[0][0].parent
    meters = {folder.name: outputs for folder, _, _, outputs, _, _ in group}
    for request in packets(group):
        results = defaultdict(dict)
        errors = {}
        for batch, key, value, issue in measure(root, encoding, None, request):
            if key is None:
                errors[batch] = issue
            else:
                results[batch][key] = value, issue
        for batch, keys in request.items():
            outputs = meters[batch]
            counts = results[batch]
            reason = errors.get(batch, errors.get(None, "not_counted"))
            for key in keys:
                outputs[key] = (outputs[key][0], *counts.get(key, (None, reason)))
            if persist and counts:
                try:
                    folder = root / batch
                    path = cache_meter(folder)
                    if linked(path) or path.lstat().st_nlink != 1:
                        raise OSError("invalid meter")
                    with closing(sqlite3.connect(database_uri(path, "rw"), uri=True, timeout=3)) as db, db:
                        db.executemany("""UPDATE output SET tokens=?,reason=? WHERE id=? AND encoding=?
                                          AND tokens IS NULL AND reason IS NULL""",
                                       [(value, issue, key, encoding) for key, (value, issue) in counts.items()
                                        if cacheable(value, issue)])
                except (OSError, sqlite3.Error):
                    skipped["cache_write_failed"] += 1
    for folder, batch, rows, outputs, calls, _ in group:
        yield folder, batch, rows, outputs, calls


def read_meter(folder, batch, rows, args):
    """Read one matching meter. The aggregator alone updates totals and token caches."""
    encoding = args.encoding
    try:
        path = meter_path(folder)
        incomplete = os.path.lexists(path.with_suffix(".incomplete"))
        if incomplete or not path.is_file() or linked(path) or path.lstat().st_nlink != 1:
            return dict(meter_error="incomplete" if incomplete else "unmetered")
        with closing(sqlite3.connect(database_uri(path), uri=True, timeout=3)) as db:
            db.execute("BEGIN")
            recorded = meter_encoding(db)
            if args.batch and encoding is None:
                encoding = recorded
            if encoding and recorded != encoding:
                return dict(meter_error="different_encoding")
            fields = "tokens,reason" if encoding else "NULL,NULL"
            outputs = {k: (p, t, e) for k, p, t, e in db.execute(
                "SELECT id,program," + fields + " FROM output")}
            # Keep only command totals in memory. Count polling intervals per
            # call before summing, since each wait has a separate deadline.
            interval = (args.poll_seconds or 1) * 1000
            extra = "sum(tokens),reason" if encoding else "NULL,NULL"
            group = "command,reason" if encoding else "command"
            calls = list(db.execute(f"""
                SELECT command, count(*), sum(returned), {extra},
                       sum(CASE WHEN wait_ms > 0 THEN (wait_ms - 1) / ? ELSE 0 END)
                FROM call GROUP BY {group}""", (interval,)))
            if outputs.keys() != {r["id"] for r in rows}:
                raise sqlite3.DatabaseError("meter task mismatch")
    except (OSError, sqlite3.Error):
        return dict(meter_error="unreadable_meter", meter_encoding=encoding)
    binding = (batch["receipt_digest"], batch["receipt_size"]) if "receipt_digest" in batch else None
    return dict(meter=(encoding, outputs, calls), receipt_status=receipt_status(folder, binding))


def gain(batches, args, skipped):
    programs, commands = defaultdict(Counter), defaultdict(Counter)
    encoding = args.encoding
    missing = Counter()
    tasks = {}
    tracked = unmetered_bytes = raw_total = 0
    receipts = receipt_bytes = no_replies = 0
    coverage = Counter()
    comparable = Counter()
    groups = defaultdict(Counter)

    def metered():
        nonlocal encoding, unmetered_bytes
        group_rows = []
        pending_bytes = 0
        for folder, batch, rows in batches:
            if "meter_error" in batch:
                reason = batch["meter_error"]
                encoding = batch.get("meter_encoding", encoding)
                skipped[reason] += 1
                if reason in ("incomplete", "unmetered"):
                    unmetered_bytes += sum(r.get("stdout_bytes", 0) + r.get("stderr_bytes", 0) for r in rows)
                continue
            encoding, outputs, calls = batch.pop("meter")
            keys = [r["id"] for r in rows if encoding and r["ended"] is not None
                    and "stdout_bytes" in r and "stderr_bytes" in r
                    and outputs[r["id"]][1:] == (None, None)]
            pending = set(keys)
            size = sum(r["stdout_bytes"] + r["stderr_bytes"] for r in rows if r["id"] in pending)
            if group_rows and pending_bytes + size > MAX_BYTES:
                yield from count_pending(group_rows, encoding, args.cache_counts, skipped)
                group_rows.clear()
                pending_bytes = 0
            pending_bytes += size
            group_rows.append((folder, batch, rows, outputs, calls, keys))
            if len(group_rows) == 16 or not encoding:
                yield from count_pending(group_rows, encoding, args.cache_counts, skipped)
                group_rows.clear()
                pending_bytes = 0
        if group_rows:
            yield from count_pending(group_rows, encoding, args.cache_counts, skipped)

    for folder, batch, rows, outputs, calls in metered():
        tracked += 1
        status = batch["receipt_status"]
        if status == "verified":
            receipt_bytes += batch["receipt_size"]
            receipts += 1
        elif status != "not_requested":
            skipped["unverified_receipt"] += 1
        bucket = Counter()
        bucket["batches"] += 1
        for row in rows:
            key = row["id"]
            program, tokens, reason = outputs[key]
            if row["ended"] is None:
                status = "active"
            elif (row["state"].startswith("log_error:") or "stdout_log_error" in row
                  or "stderr_log_error" in row):
                status = "missing"
                tokens = None
            elif "stdout_bytes" in row and "stderr_bytes" in row:
                status = "measured"
            elif "pid" not in row and row["state"] in (
                    "blocked", "queue_timeout", "disk_limit", "cancelled", "check_unavailable",
                    "check_timeout", "launch_error",
                    "invalid_artifact", "invalid_result", "input_changed", "invalid_checkpoint"):
                status = "not_started"
            else:
                status = "missing"
            coverage[status] += 1
            measured = status == "measured"
            raw = row["stdout_bytes"] + row["stderr_bytes"] if measured else 0
            raw_total += raw
            if not measured:
                tokens = None
            elif not encoding:
                tokens = raw / 4
            unavailable = measured and tokens is None
            if unavailable:
                missing[reason or "not_counted"] += 1
            bucket.update(raw_bytes=raw, raw_tokens=tokens or 0,
                          missing=int(unavailable or status in ("active", "missing")))
            programs[program].update(tasks=1, measured=int(measured), raw=raw,
                                     tokens=tokens or 0, missing=int(unavailable))
            if args.batch:
                tasks[key] = dict(program=program, measured=measured, measurement=status,
                                  raw_bytes=raw if measured else None, raw_tokens=tokens)
                if unavailable:
                    tasks[key]["token_error"] = reason or "not_counted"
        for command, count, returned, tokens, reason, polls in calls:
            if not encoding:
                tokens = returned / 4
            if tokens is None:
                missing[reason or "reply_not_counted"] += count
            bucket.update(calls=count, returned_bytes=returned, returned_tokens=tokens or 0,
                          missing=count if tokens is None else 0)
            commands[command].update(calls=count, returned=returned, polls=polls,
                                     tokens=tokens or 0, missing=count if tokens is None else 0)
        if not calls:
            # A disconnected first client may never have emitted a reply.
            # Without a reply observation, do not claim 100% compression.
            no_replies += 1
            bucket["missing"] += 1
        groups[group_key(batch, args)].update(bucket)
        if not bucket["missing"]:
            comparable.update(bucket)
    total = Counter()
    for counts in commands.values():
        total.update(counts)
    complete = bool(tracked) and not (coverage["active"] or coverage["missing"] or missing or no_replies)
    raw_tokens = sum(p["tokens"] for p in programs.values())
    result = dict(method=encoding or "bytes/4", tracked_batches=tracked, skipped=skipped,
                  tracked_complete=complete, measurement_counts=coverage,
                  unmetered_raw_bytes=unmetered_bytes,
                  tasks_without_measurement=coverage.total() - coverage["measured"],
                  calls=total["calls"], **estimate(raw_total, total["returned"], raw_tokens, total["tokens"]),
                  by_command={k: dict(calls=v["calls"], returned_bytes=v["returned"],
                                      returned_tokens=None if v["missing"] else v["tokens"])
                              for k, v in sorted(commands.items())},
                  by_program={k: dict(tasks=v["tasks"], measured_tasks=v["measured"],
                                      raw_bytes=v["raw"], raw_tokens=None if v["missing"] else v["tokens"])
                              for k, v in sorted(programs.items())})
    result["payloads"] = dict(generated_bytes=total["returned"], delivered_bytes=None,
                              receipts=receipts, persisted_receipt_bytes=receipt_bytes)
    if no_replies:
        result["batches_without_replies"] = no_replies
    if not complete and comparable["batches"]:
        result["complete_subset"] = dict(
            batches=comparable["batches"], calls=comparable["calls"],
            **estimate(comparable["raw_bytes"], comparable["returned_bytes"],
                       comparable["raw_tokens"], comparable["returned_tokens"]))
    if encoding:
        result["token_errors"] = missing
        if not tracked or coverage["missing"] or any(p["missing"] for p in programs.values()):
            result["raw_tokens"] = None
        if not tracked or total["missing"]:
            result["returned_tokens"] = None
    if not complete:
        result["saved_tokens"] = result["saved_pct"] = None
    if args.daily or args.by_project:
        result["groups"] = {}
        for key, v in sorted(groups.items()):
            group = estimate(v["raw_bytes"], v["returned_bytes"], v["raw_tokens"], v["returned_tokens"])
            group.update(batches=v["batches"], calls=v["calls"], complete=not v["missing"])
            if v["missing"]:
                for field in ("saved_tokens", "saved_pct", "raw_tokens", "returned_tokens"):
                    group[field] = None
            result["groups"][key] = group
    if args.batch:
        result.update(batch=args.batch, tasks=tasks)
    if args.poll_seconds:
        result["polling_scenario"] = dict(interval_seconds=args.poll_seconds,
                                          tokens_per_poll=args.tokens_per_poll,
                                          polls=total["polls"],
                                          tokens=total["polls"] * args.tokens_per_poll,
                                          by_command={k: v["polls"] * args.tokens_per_poll
                                                      for k, v in commands.items() if v["polls"]})
    return result


def report_batches(root, args, read_batch, skipped, pending, cutoff):
    """Bound read-ahead and preserve filesystem order for deterministic aggregation."""
    batch = getattr(args, "batch", None)
    folders = [root / ("b-" + batch)] if batch else list(root.glob("b-*"))

    def partition(chunk):
        excluded, registering, items = Counter(), [], []
        for folder, summary, rows in scan(chunk, read_batch, excluded, cutoff,
                                          explicit=bool(batch), pending=registering):
            if args.project and summary["project"] != args.project:
                continue
            if args.command in ("list", "ps"):
                if getattr(args, "active", False) and not summary["active"]:
                    continue
                rows = None
            elif args.command == "gain":
                summary.update(read_meter(folder, summary, rows, args))
            items.append((folder, summary, rows))
        return items, excluded, registering

    def merge(partitions):
        for items, excluded, registering in partitions:
            skipped.update(excluded)
            pending.extend(registering)
            yield from items

    if len(folders) < 32:
        yield from merge([partition(folders)])
    else:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=4) as pool:
            if args.command == "list":
                # Listing sorts compact summaries, so each reader can take a full stripe.
                yield from merge(pool.map(partition, (folders[i::4] for i in range(4))))
            else:
                for start in range(0, len(folders), 64):
                    chunks = (folders[i:i + 8] for i in range(start, min(start + 64, len(folders)), 8))
                    yield from merge(pool.map(partition, chunks))


def state_roots(path):
    from coordination import output_identity
    from ltr import unique_fields
    entries = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields)
    if not isinstance(entries, dict) or not entries:
        raise ValueError("--roots requires a nonempty object of named absolute state paths")
    roots, seen = [], set()
    for key, value in entries.items():
        if not key or not isinstance(value, str) or not Path(value).is_absolute():
            raise ValueError("each named root must be an absolute directory")
        root = Path(value).resolve(strict=True)
        if not root.is_dir() or output_identity(root) in seen:
            raise ValueError("expected distinct state directories")
        seen.add(output_identity(root))
        roots.append(root)
    return roots


def coverage(intervals):
    """Sweep measured worker lifetimes as half-open intervals on this host."""
    total = previous = count = peak = 0
    for point, change in sorted(intervals):
        if count:
            total += point - previous
        count += change
        peak = max(count, peak)
        previous = point
    return round(total, 3), peak


def percentiles(values):
    if not values:
        return {"samples": 0}
    values.sort()
    return dict(samples=len(values), **{f"p{p}": round(values[math.ceil(len(values) * p / 100) - 1], 3)
                                      for p in (50, 90, 95)})


def history(root, args, read_batch, *, audit=None):
    skipped = Counter()
    pending = []
    since = getattr(args, "since", None)
    cutoff = time.time() - since if since is not None else None
    if args.command == "prune":
        batches = inventory(root, partial(read_batch, project=args.project), skipped)
    else:
        reader = partial(read_batch, report=args.command, project=args.project)
        roots = state_roots(args.roots) if args.command == "stats" and args.roots else [root]
        batches = (entry for home in roots for entry in report_batches(home, args, reader, skipped, pending, cutoff))
    if args.command in ("list", "ps"):
        items = [batch for _, batch, _ in batches]
        items.sort(key=lambda b: (b["started"] or 0, b["batch"]), reverse=True)
        if args.command == "ps":
            active = [b for b in items if b["active"]]
            recent = [b for b in items if not b["active"]][:args.limit]
            return dict(active=len(active), total=len(items), batches=active + recent,
                        skipped=skipped, pending_registration=sorted(pending))
        result = dict(batches=items[:args.limit], total=len(items), skipped=skipped)
        if pending:
            result["pending_registration"] = sorted(pending)[:args.limit]
        return result
    if args.command == "gain":
        return gain(batches, args, skipped)
    if args.command == "prune":
        cutoff = time.time() - args.older_than
        dry_run = args.dry_run or not args.logs_only
        files = size = 0
        details = [] if args.details else None
        for folder, batch, tasks in batches:
            if args.project and batch["project"] != args.project:
                continue
            if args.successful_only and batch["state"] != "succeeded":
                skipped["retained_non_success"] += 1
                continue
            count, amount = prune_logs(folder, batch, tasks, cutoff, dry_run, skipped, details)
            files += count
            size += amount
        return dict(dry_run=dry_run, files=files, bytes=size, skipped=skipped,
                    **({"logs": details} if details is not None else {}))

    states, counts, totals = Counter(), Counter(), Counter()
    peak = 0
    groups = defaultdict(Counter)
    owners, intervals = set(), []
    forecasts = {k: [] for k in ("seconds", "peak_bytes", "queue_seconds", "run_plus_queue_seconds")}
    audits, reported, usage_samples = Counter(), Counter(), Counter()
    unresolved = 0
    for folder, batch, tasks in batches:
        if batch["identity"] in owners:
            skipped["duplicate_supervisor"] += 1
            continue
        owners.add(batch["identity"])
        if batch.get("supervisor_cpu_ms") is not None:
            totals["supervisor_cpu_ms"] += batch["supervisor_cpu_ms"]
            totals["supervisor_samples"] += 1
        unresolved += int(batch["active"] or batch["state"] in ("owner_unverified", "unrecovered"))
        if audit:
            try:
                verified = audit(folder, audit=True)["strict_complete"]
                audits["passed" if verified else "failed"] += 1
            except (OSError, ValueError, KeyError, TypeError, RuntimeError, sqlite3.Error):
                audits["failed"] += 1
        if args.daily or args.by_project:
            group = groups[group_key(batch, args)]
            group.update(batches=1, tasks=len(tasks), succeeded=batch["counts"].get("succeeded", 0),
                         active=sum(t["ended"] is None for t in tasks), uncollected=batch["uncollected"])
            if batch["ended"] and batch["wall_seconds"] is not None:
                group["wall_seconds"] += batch["wall_seconds"]
            for task in tasks:
                if task["ended"] is not None:
                    group.update(cpu_ms=task.get("cpu_ms", 0), queue_seconds=task.get("queue_seconds", 0))
                    group["max_task_peak_bytes"] = max(group["max_task_peak_bytes"], task.get("peak_bytes", 0))
        states[batch["state"]] += 1
        totals["single_task_batches"] += len(tasks) == 1
        if batch["ended"] is not None and batch["wall_seconds"] is not None:
            totals["timed_batches"] += 1
            totals["under_10s"] += batch["wall_seconds"] < 10
        counts.update(batch["counts"])
        for key in ("uncollected", "truncated", "temp_retained", "temp_unverified"):
            totals[key] += batch[key]
        if batch["ended"] is not None and batch["wall_seconds"] is not None:
            totals["batch_wall_seconds"] += batch["wall_seconds"]
        for task in tasks:
            if task["ended"] is None:
                continue
            peak = max(peak, task.get("peak_bytes", 0))
            if "seconds" in task:
                duration = task["seconds"]
                for threshold in (5, 10, 30, 180):
                    totals[f"tasks_under_{threshold}s"] += duration < threshold
                if "retry_of" in task:
                    totals["retry_tasks"] += 1
                    totals["retry_seconds"] += duration
                    totals["retry_cpu_ms"] += task.get("cpu_ms", 0)
                if task.get("launched") and duration:
                    start = task["launched"]
                    intervals.extend(((start, 1), (start + duration, -1)))
                if args.workload and task.get("workload") == args.workload and task["state"] == "succeeded":
                    for field in ("seconds", "peak_bytes", "queue_seconds"):
                        if field in task:
                            forecasts[field].append(task[field])
                    if "queue_seconds" in task:
                        forecasts["run_plus_queue_seconds"].append(duration + task["queue_seconds"])
            for field, value in task["usage"].items():
                usage_samples[field] += 1
                if field.endswith(".peak_bytes"):
                    reported[field] = max(reported[field], value)
                else:
                    reported[field] += value
            totals["reused_shards"] += task.get("reused_shards", 0)
            for key in ("cpu_ms", "seconds", "queue_seconds", "stdout_bytes", "stderr_bytes"):
                totals[key] += task.get(key, 0)
            totals["measured_tasks"] += "seconds" in task
            totals["queue_samples"] += "queue_seconds" in task
            if task["received"] is not None and task["received"] >= task["ended"]:
                totals["delivery_samples"] += 1
                totals["delivery_seconds"] += task["received"] - task["ended"]
    averages = {}
    for key, samples in (("seconds", "measured_tasks"), ("queue_seconds", "queue_samples"),
                         ("delivery_seconds", "delivery_samples")):
        averages[key] = round(totals[key] / totals[samples], 3) if totals[samples] else None
    union, concurrency = coverage(intervals)
    details = dict(roots=len(roots), unresolved=unresolved,
                   inventory_complete=not bool(skipped.keys() - {"outside_window"}),
                   measured_wall_union_seconds=union, peak_concurrency=concurrency,
                   interval_samples=len(intervals) // 2, cpu_scope="windows_job_tree",
                   reported_usage={k: dict(samples=usage_samples[k], value=v) for k, v in reported.items()})
    if audit:
        details["audits"] = audits
    if args.workload:
        estimate = {k: percentiles(values) for k, values in forecasts.items()}
        if args.deadline and forecasts["run_plus_queue_seconds"]:
            estimate["p90_fits_deadline"] = time.time() + estimate["run_plus_queue_seconds"]["p90"] <= args.deadline
        details["estimate"] = dict(workload=args.workload, **estimate)
    return dict(batches=states.total(), batch_states=states, tasks=counts.total(), task_states=counts,
                averages=averages, **details,
                groups={k: {fk: round(fv, 3) if isinstance(fv, float) else fv for fk, fv in v.items()}
                        for k, v in sorted(groups.items())},
                max_task_peak_bytes=peak, totals={k: round(v, 3) for k, v in totals.items()},
                skipped=skipped)
