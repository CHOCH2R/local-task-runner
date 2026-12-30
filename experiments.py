"""Project reports over existing batch ledgers. Never rerun or acknowledge work."""
from collections import Counter
from functools import partial
from pathlib import Path
import hashlib
import math
import os
import re
import stat

import evidence
from history import report_batches, linked, meter_path
from ltr import require, RESULT_KEY, artifact_path


def constraint(text):
    import operator
    match = re.fullmatch(r"([\w.-]+)\s*(>=|<=|==|!=|>|<)\s*(.+)", text.strip())
    require(match and RESULT_KEY.fullmatch(match[1]), "use a numeric filter such as WNS>=0")
    key, op, value = match.groups()
    if re.fullmatch(r"[+-]?[0-9]+", value):
        number = int(value)
    else:
        number = float(value)
        require(math.isfinite(number), "expected a finite threshold")
    test = {">=": operator.ge, "<=": operator.le, ">": operator.gt, "<": operator.lt,
            "==": operator.eq, "!=": operator.ne}[op]
    return lambda metrics: key in metrics and test(metrics[key], number)


def difference(value, prior):
    # Avoid rounding a large integer to a float before subtraction.
    if type(value) is int and type(prior) is int:
        return value - prior
    from fractions import Fraction
    delta = Fraction(value) - Fraction(prior)
    if delta.denominator == 1:
        return delta.numerator
    result = float(delta)
    require(math.isfinite(result), "metric delta overflow")
    return result


def compare(batches, args):
    filters = [constraint(text) for text in args.where or ()]
    rows, baseline = [], {}
    require(not args.ascending or args.sort, "--ascending requires --sort METRIC")
    for _, batch, tasks in batches:
        for t in tasks:
            if t["ended"] is None or (args.task and t["id"] != args.task):
                continue
            metrics = t.get("result", {}).get("metrics", {})
            if batch["batch"] == args.baseline:
                baseline[t["id"]] = metrics, t.get("input_id"), t.get("conditions")
            if not all(test(metrics) for test in filters):
                continue
            decision = evidence.decisions([t])
            rows.append(dict(batch=batch["batch"], task=t["id"], state=t["state"],
                             acceptance=decision["acceptance"], input_id=t.get("input_id"),
                             metrics=metrics, ended=t["ended"]))
            if "conditions" in t:
                rows[-1]["conditions"] = t["conditions"]
    if args.sort:
        require(any(args.sort in row["metrics"] for row in rows), "no matching metric")
        rows.sort(key=lambda r: (args.sort not in r["metrics"],
                                 r["metrics"].get(args.sort, 0) * (1 if args.ascending else -1),
                                 r["batch"], r["task"]))
    else:
        rows.sort(key=lambda r: (-r["ended"], r["batch"], r["task"]))
    selected = rows[:args.limit]
    if args.baseline:
        require(baseline, "no matching baseline tasks")
        for row in selected:
            prior, identity, fixed = baseline.get(row["task"], ({}, None, None))
            matched = identity == row["input_id"] if identity and row["input_id"] else None
            row.update(baseline_input_id=identity, same_inputs=matched)
            if fixed or row.get("conditions"):
                current = row.get("conditions", {})
                fixed = fixed or {}
                row["changed_conditions"] = sorted(k for k in current.keys() | fixed.keys()
                                                   if current.get(k) != fixed.get(k))
            row["delta"] = {k: difference(v, prior[k]) for k, v in row["metrics"].items() if k in prior}
    if args.csv:
        import csv
        keys = sorted({key for row in selected for key in row["metrics"]})
        columns = ["batch", "task", "state", "acceptance", "input_id", "ended"]
        if args.baseline:
            columns.extend(("baseline_input_id", "same_inputs", "changed_conditions"))
        with args.csv.open("x", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(columns + ["metric." + k for k in keys] +
                            (["delta." + k for k in keys] if args.baseline else []))
            for row in selected:
                writer.writerow([row.get(k) for k in columns] + [row["metrics"].get(k) for k in keys] +
                                ([row["delta"].get(k) for k in keys] if args.baseline else []))
    return dict(total=len(rows), rows=selected)


def project_report(root, args, read_batch):
    skipped = Counter()
    reader = partial(read_batch, report=args.command, project=args.project)
    batches = report_batches(root, args, reader, skipped, [], None)
    if args.command == "compare":
        return dict(project=args.project, skipped=skipped, **compare(batches, args))
    if args.command == "storage":
        totals = Counter()
        for folder, batch, tasks in batches:
            totals["batches"] += 1
            meter = meter_path(folder)
            if meter.parent != folder and meter.is_file() and not linked(meter):
                totals["usage_bytes"] += meter.stat().st_size
            for key in ("state.db", "gain.db", "receipt.json", "supervisor.log"):
                path = folder / key
                if path.is_file() and not linked(path):
                    totals["metadata_bytes"] += path.stat().st_size
            for t in tasks:
                directory = folder / ("t-" + t["id"])
                if not directory.is_dir() or linked(directory):
                    continue
                for name in t.get("shard_files", {}):
                    path = directory / "shards" / artifact_path(name, "shard")
                    if path.is_file() and path.resolve() == path and not linked(path):
                        totals["shard_bytes"] += path.stat().st_size
                for side in ("stdout", "stderr"):
                    path = directory / (side + ".log")
                    if path.is_file() and not linked(path):
                        size = path.stat().st_size
                        totals["log_bytes"] += size
                        if batch["state"] != "succeeded":
                            totals["non_success_log_bytes"] += size
        return dict(project=args.project, skipped=skipped, **totals)
    return archive(args, batches, read_batch, skipped)


def archive(args, batches, read_batch, skipped):
    import tempfile
    import zipfile
    counts = Counter()
    require(not os.path.lexists(args.output), "choose a new archive path")
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        path = Path(tmp) / "project.zip"
        with zipfile.ZipFile(path, "x", compression=zipfile.ZIP_DEFLATED) as out:
            for folder, batch, _ in batches:
                if batch["active"]:
                    skipped["active"] += 1
                    continue
                report, _ = read_batch(folder, full=True)
                require(not report["summary"]["active"] and report["owner"]["project"] == args.project,
                        "project changed during export")
                out.writestr(folder.name + "/snapshot.json", evidence.encode(report))
                counts["batches"] += 1
                for task in report["tasks"]:
                    if "pid" not in task:
                        continue
                    base = folder / ("t-" + task["id"])
                    sources = []
                    for side in ("stdout", "stderr"):
                        file = base / (side + ".log")
                        digest = task.get(side + "_sha256")
                        if not digest or not os.path.lexists(file):
                            skipped["unavailable_logs"] += 1
                            continue
                        sources.append((file, digest, "logs"))
                    if task.get("rejected_sha256"):
                        sources.append((base / "rejected.result", task["rejected_sha256"], "rejected_reports"))
                    for key, digest in task.get("shard_files", {}).items():
                        sources.append((base / "shards" / artifact_path(key, "shard"), digest, "shard_files"))
                    for file, digest, category in sources:
                        info = file.lstat()
                        require(file.resolve() == file and stat.S_ISREG(info.st_mode)
                                and info.st_nlink == 1 and not linked(file), "unsafe archive source")
                        entry = zipfile.ZipInfo(file.relative_to(folder.parent).as_posix())
                        if task["state"] == "succeeded":
                            entry.compress_type = zipfile.ZIP_DEFLATED
                        actual = hashlib.sha256()
                        with file.open("rb") as src, out.open(entry, "w", force_zip64=True) as dst:
                            require(os.path.samestat(info, os.fstat(src.fileno())), "log replaced")
                            while block := src.read(1024 * 1024):
                                actual.update(block)
                                dst.write(block)
                        require(actual.hexdigest() == digest, f"{category} digest changed: {file}")
                        counts[category] += 1
            require(counts["batches"], "no completed batches to archive")
            out.writestr("index.json", evidence.encode(dict(project=args.project, skipped=skipped, **counts)))
        path.rename(args.output)
    return dict(project=args.project, path=str(args.output), bytes=args.output.stat().st_size,
                skipped=skipped, **counts)


def sealed_files(folder, tasks, partial=None):
    """Only ledger-owned files are eligible. Unexpected files require review."""
    allowed = {"state.db", "owner.lock", "supervisor.log", "receipt.json", "gain.db", "gain.incomplete"}
    for task in tasks:
        prefix = "t-" + task["id"] + "/"
        if "pid" in task:
            allowed.update(prefix + f for f in ("stdout.log", "stderr.log", "cancel.request"))
        if task.get("rejected_sha256"):
            allowed.add(prefix + "rejected.result")
        for member in task.get("shard_files", {}):
            allowed.add(prefix + "shards/" + member)
    unfinished = {f"t-{t['id']}/shards/s-{k}" for t in tasks if t["state"] != "succeeded"
                  for k in t.get("pending_shards", ())}
    files = {}
    pending = [folder]
    while pending:
        for child in pending.pop().iterdir():
            relative = child.relative_to(folder).as_posix()
            info = child.lstat()
            require(not linked(child), f"linked path: {relative}")
            if stat.S_ISDIR(info.st_mode):
                pending.append(child)
                continue
            if relative not in allowed:
                require(partial is not None and relative.rpartition("/")[0] in unfinished,
                        f"untracked file: {relative}")
                partial.append(relative)
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, f"non-private file: {relative}")
            with child.open("rb") as stream:
                require(os.path.samestat(info, os.fstat(stream.fileno())), "file changed during seal")
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            current = child.lstat()
            require(os.path.samestat(info, current) and info.st_mtime_ns == current.st_mtime_ns
                    and info.st_size == current.st_size, "file changed during seal")
            files[relative] = digest
    return files


def failure_record(folder, tasks, audit, repair, read_batch):
    """Record rejections without rewriting results or certifying missing evidence."""
    import base64
    from ltr import result_bytes
    from plans import report_path
    failed = [t for t in tasks if t["state"] not in ("succeeded", "blocked")]
    require(failed and all(t["ended"] for t in failed), "expected terminal failure")
    notes = dict(repair=repair, partial_files=[], tasks={}, strict_complete=audit["strict_complete"])
    for t in failed:
        entry = {k: t[k] for k in ("state", "error", "result_error", "rejected_sha256",
                                    "pending_shards", "result_evidence") if k in t}
        entry["failed_checks"] = [k for k, v in t.get("result", {}).get("checks", {}).items() if not v]
        notes["tasks"][t["id"]] = entry
    # A historical malformed report has no submission-time digest. Capture
    # only its present bytes, never claim they were the original bytes.
    if audit["issues"]:
        report, _ = read_batch(folder, full=True)
        specs = {t["id"]: t for t in report["plan"]["tasks"]}
        for issue in audit["issues"]:
            key = issue.get("task")
            require(issue.get("kind") == "result" and issue["reason"] == "unrecorded" and
                    notes["tasks"].get(key, {}).get("result_evidence") == "unrecorded",
                    "cannot archive missing or changed evidence")
            raw = result_bytes(report_path(specs[key]))
            notes["tasks"][key]["observed_at_seal"] = dict(sha256=hashlib.sha256(raw).hexdigest(),
                                                           base64=base64.b64encode(raw).decode())
    return notes


def seal(root, args, read_batch, receipt):
    """Check a whole project or a frozen set of explicitly named batches."""
    import json
    import sqlite3
    import time
    from history import scan
    from ltr import unique_fields
    from plans import name
    skipped, members, issues, active = Counter(), {}, [], []
    selected = set(args.batch or ())
    failures, previous = {}, {}
    require(not args.verify or not (args.extend or selected or args.record_failure),
            "--verify takes its selection and failure records from the manifest")
    require(not args.extend or (args.output and selected), "--extend requires --batch and a fresh --output")
    if args.verify or args.extend:
        saved = json.loads((args.verify or args.extend).read_bytes(), object_pairs_hook=unique_fields)
        require(isinstance(saved, dict) and saved.get("schema") == "ltr.seal/1" and saved.get("project") == args.project
                and isinstance(saved.get("batches"), dict) and saved["batches"]
                and saved.get("scope", "project") in ("project", "selection"), "wrong seal format or project")
        fields = {"schema", "project", "batches"}
        if saved.get("scope") == "selection":
            fields.add("scope")
        require(saved.keys() == fields, "unexpected seal fields")
        previous = saved["batches"]
        for key, item in previous.items():
            name(key)
            require(isinstance(item, dict), "invalid seal member")
            if "failure" in item:
                failures[key] = item["failure"]["repair"]
        if args.extend or saved.get("scope") == "selection":
            selected.update(previous)
    for token in args.record_failure or ():
        key, sep, repair = token.partition("=")
        require(name(key) not in failures, "duplicate failure record")
        failures[key] = name(repair) if sep else None
    folders = {root / ("b-" + k) for k in selected} if selected else set(root.glob("b-*"))
    reader = partial(read_batch, project=args.project, report="seal")
    for folder, batch, tasks in scan(sorted(folders), reader, skipped):
        if batch["project"] != args.project:
            continue
        key = batch["batch"]
        if batch["active"]:
            active.append(key)
            continue
        try:
            audit = receipt(folder, audit=True)
            if audit["supervisor"] == "running":
                # The last terminal commit precedes supervisor handle cleanup.
                deadline = time.monotonic() + 0.5
                while audit["supervisor"] == "running" and time.monotonic() < deadline:
                    time.sleep(0.05)
                    audit = receipt(folder, audit=True)
                if audit["supervisor"] == "running":
                    active.append(key)
                    continue
            item = dict(state=batch["state"], plan_id=batch["plan_id"])
            if key in failures:
                require(batch["state"] != "succeeded" and audit["supervisor"] == "exited"
                        and audit["receipt"] == "verified" and not audit["missing_result_digests"],
                        "failure recording requires a failed batch with a verified receipt")
                item["failure"] = failure_record(folder, tasks, audit, failures[key], read_batch)
                item["failure"]["uncollected"] = batch["uncollected"]
            else:
                if batch["uncollected"]:
                    issues.append(dict(batch=key, reason="uncollected"))
                if not audit["strict_complete"] or audit["receipt"] != "verified":
                    issues.append(dict(batch=key, reason="incomplete_evidence", receipt=audit["receipt"],
                                       issues=audit["issues"][:2]))
                    continue
            partial_files = item.get("failure", {}).get("partial_files")
            item["files"] = sealed_files(folder, tasks, partial_files)
            if partial_files:
                partial_files.sort()
            members[key] = item
        except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
            issues.append(dict(batch=key, reason=str(exc)))
    if not selected and set(root.glob("b-*")) != folders:
        issues.append(dict(reason="inventory_changed"))
    for key in sorted(selected - members.keys() - set(active)):
        if not any(i.get("batch") == key for i in issues):
            issues.append(dict(batch=key, reason="missing_or_wrong_project"))
    for key, repair in failures.items():
        if key not in members or (repair and members.get(repair, {}).get("state") != "succeeded"):
            issues.append(dict(batch=key, reason="missing_failure_or_successful_repair"))
    document = dict(schema="ltr.seal/1", project=args.project, batches=members)
    if selected:
        document["scope"] = "selection"
    if args.verify or args.extend:
        for key in sorted(previous.keys() | (members.keys() if args.verify else set())):
            if key not in members or evidence.encode(members[key]) != evidence.encode(previous.get(key)):
                issues.append(dict(batch=key, reason="seal_mismatch"))
    pending = skipped.pop("registration_pending", 0)
    complete = bool(members) and not (issues or active or skipped)
    result = dict(project=args.project, complete=complete, batches=len(members), active=active, registration_pending=pending,
                  outcomes=Counter(b["state"] for b in members.values()), skipped=skipped,
                  files=sum(len(b["files"]) for b in members.values()),
                  issues=issues[:16], omitted=max(0, len(issues) - 16))
    if failures:
        result["recorded_failures"] = {key: {k: item["failure"][k] for k in ("strict_complete", "repair", "uncollected")}
                                       for key, item in members.items() if "failure" in item}
    if complete:
        result["sha256"] = hashlib.sha256(evidence.encode(document)).hexdigest()
        if args.output:
            result.update(evidence.write(args.output, document))
    return result
