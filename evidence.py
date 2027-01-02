"""Versioned, local evidence. Reports never include environment values or command arguments."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import stat

from coordination import output_identity
import winjob
from history import inventory, linked
from ltr import execution_facts, require


EXPLANATIONS = {
    "check_failed": "Valid report with false checks. Review failed_checks and metrics before changing the design.",
    "invalid_result": "Use a fresh, regular UTF-8 result file up to 64 KiB. Inspect ltr recover BATCH ID --results. With a plan, use ltr validate-result FILE --plan PLAN --task ID.",
    "invalid_artifact": "Check the declared relative path, freshness, nonempty content and any expected SHA-256.",
    "input_changed": "A pinned input changed or became unavailable. Inspect the file before submitting a new ID.",
    "queue_timeout": "The task exhausted its registration-to-launch deadline. Check dependencies and shared limits.",
    "timeout": "The running process reached the task deadline. Inspect logs and side effects before retrying.",
    "check_timeout": "Preflight or final checks exceeded check_timeout. Inspect retained files before retrying.",
    "blocked": "A prerequisite did not succeed. Inspect its result first.",
    "interrupted": "The supervisor exited early. Audit recorded identities and outputs before doing more work.",
    "owner_unverified": "Use the submitting account to check the supervisor. Do not resubmit uncertain work.",
    "needs_input": "The producer returned its declared decision code. Inspect its evidence before continuing.",
    "failed": "Inspect the task exit code and use ltr logs BATCH ID --stderr --tail 20.",
    "cancelled": "Cancellation may follow execution. Check graceful_exit, checkpoint and any side effects.",
    "cleanup_error": "Process cleanup could not be confirmed. Check recorded identities and the working directory.",
    "check_unavailable": "Both check workers were unavailable or a check failed internally. Inspect error, temp_unverified, logs and outputs before retrying.",
    "disk_limit": "Free space on the state or task drive dropped below reserve_mb. Free space or adjust reserve_mb before submitting a new ID.",
    "log_limit": "Task stdout or stderr exceeded log_mb under log_overflow=terminate. Inspect retained logs or use log_overflow=truncate.",
    "launch_error": "Process creation failed before user code started. Inspect error, executable path, working directory and permissions.",
    "invalid_checkpoint": "Checkpoint preflight failed because the declared path already existed or was unsafe. Use a fresh, link-free relative path inside cwd.",
    "unrecovered": "The supervisor exited before committing unfinished tasks. Inspect the batch first. Resume the original wait to record interruption, then audit outputs.",
}


def explain(state):
    if isinstance(state, str) and state.startswith("log_error:"):
        return "Writing task stdout or stderr failed with an OS error. Inspect disk space, permissions and supervisor.log before retrying."
    require(state in EXPLANATIONS, "available explanations: " + ", ".join(EXPLANATIONS))
    return EXPLANATIONS[state]


def fingerprint(spec):
    return hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()


def public_plan(spec):
    tasks = []
    for task in spec["tasks"]:
        safe = {k: v for k, v in task.items() if k not in ("argv", "env")}
        safe.update(program=task["argv"][0], argv_sha256=fingerprint(task["argv"]),
                    env_keys=sorted(task.get("env", {})))
        tasks.append(safe)
    return dict(spec, tasks=tasks)


def register(db, spec, source_sha256):
    db.execute("CREATE TABLE provenance (source_sha256 TEXT, plan TEXT)")
    db.execute("INSERT INTO provenance VALUES (?,?)", (source_sha256, json.dumps(public_plan(spec))))


def encode(report):
    return json.dumps(report, sort_keys=True, separators=(",", ":")).encode()


def write(path, report, *, replay=False, expected=None):
    """Publish without replacing user files, even under concurrent collectors on Windows."""
    import tempfile

    raw = encode(report)
    digest = hashlib.sha256(raw).hexdigest()
    require(expected is None or expected == (digest, len(raw)), "receipt differs from ledger")
    # A replay must verify the original bytes, but need not stage another copy.
    existing_file = replay and os.path.lexists(path)
    if not existing_file:
        out = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
        temp = Path(out.name)
        try:
            with out:
                out.write(raw)
                out.flush()
                os.fsync(out.fileno())
            try:
                temp.rename(path)
            except FileExistsError:
                if not replay:
                    raise
                existing_file = True
        finally:
            temp.unlink(missing_ok=True)
    if existing_file:
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or info.st_size != len(raw)):
            raise FileExistsError("conflicting receipt")
        with path.open("rb") as existing:
            finfo = os.fstat(existing.fileno())
            if (not stat.S_ISREG(finfo.st_mode) or finfo.st_nlink != 1
                    or not os.path.samestat(info, finfo)
                    or existing.read(len(raw) + 1) != raw):
                raise FileExistsError("conflicting receipt")
    return dict(path=str(path), bytes=len(raw), sha256=digest)


def snapshot(db, folder, owner, summary, tasks):
    source = plan = None
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='provenance'").fetchone():
        source, raw = db.execute("SELECT * FROM provenance").fetchone()
        plan = json.loads(raw)
    report = dict(schema="ltr.receipt/1", batch=folder.name[2:], owner=owner, source_sha256=source,
                  plan=plan, summary=summary, tasks=tasks)
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='runtime'").fetchone():
        report["runtime"] = dict(db.execute("SELECT * FROM runtime").fetchone())
    return report


def publish(db, folder, report):
    # Delivery can change between a crash and rejoin. Only pin the execution evidence.
    db.execute("CREATE TABLE IF NOT EXISTS receipt (sha256 TEXT PRIMARY KEY, size INTEGER)")
    saved = db.execute("SELECT sha256,size FROM receipt").fetchmany(2)
    require(len(saved) <= 1, "ambiguous receipt history")
    path = folder / "receipt.json"
    report["summary"].pop("uncollected")
    for task in report["tasks"]:
        task.pop("received")
        task.pop("consumed")
    # The collecting client can be older than the supervisor. Select the
    # original encoding by size, then verify the complete bytes and digest.
    expected = tuple(saved[0]) if saved else None
    try:
        size = expected[1] if expected else path.lstat().st_size
    except FileNotFoundError:
        size = None
    if size is not None and size > len(encode(report)):
        if any(row[1] == "grace" for row in db.execute("PRAGMA table_info(task)")):
            deadlines = dict(db.execute("SELECT id,grace FROM task"))
            for task in report["tasks"]:
                task["grace"] = deadlines[task["id"]]
    info = write(path, report, replay=True, expected=expected)
    db.execute("INSERT OR IGNORE INTO receipt VALUES (?,?)", (info["sha256"], info["bytes"]))
    return info["bytes"]


def event_task(task):
    """Drop bulk provenance only. Retain the outcome and diagnostic flags."""
    keys = ("id", "state", "exit_code", "verification", "new", "error", "result_error", "result_evidence", "check_error",
            "checkpoint_error", "checkpoint", "artifact", "input", "graceful_exit",
            "termination_reason", "exited_during_grace", "stdout_log_error", "stderr_log_error")
    result = {k: task[k] for k in keys if k in task}
    for k in ("cancelled", "memory_limit_hit", "temp_retained", "temp_unverified",
              "stdout_truncated", "stderr_truncated", "owner_unverified"):
        if task.get(k):
            result[k] = task[k]
    if task.get("stderr_bytes") and task["verification"]["business_checks"] != "passed":
        result["stderr_without_required_checks"] = True
    # Huge paths and diagnostic strings remain available through recover.
    if len(json.dumps(result, separators=(",", ":"))) > 3072:
        fields = ("artifact", "input", "checkpoint", "error", "check_error", "result_error")
        for field in sorted(fields, key=lambda k: len(json.dumps(result.get(k))), reverse=True):
            result.pop(field, None)
            result["details_omitted"] = True
            if len(json.dumps(result, separators=(",", ":"))) <= 3072:
                break
    return result


def decisions(rows):
    """A failed check, a missing report and no configured gate are different facts."""
    def outcome(field):
        values = {r.get("verification", {}).get(field, "unknown") for r in rows} - {"not_declared"}
        if not values:
            return "not_configured"
        if "failed" in values:
            return "failed"
        if values == {"passed"}:
            return "passed"
        if values <= {"reported_only", "passed"}:
            return "reported_only"
        return "unverified"

    info = dict(**execution_facts(rows), process=outcome("exit_code"), artifacts=outcome("artifacts"),
                acceptance=outcome("business_checks"))
    for field in ("artifact_files_declared", "artifact_files_passed"):
        if any(field in r for r in rows):
            info[field] = sum(r.get(field, 0) for r in rows)
    guests = sorted({r["guest"] for r in rows if r.get("guest")})
    if guests:
        info.update(telemetry_scope="windows_bridge" if all(r.get("guest") for r in rows) else "mixed_windows_jobs",
                    guests=guests, guest_activity="unknown")
    if len(rows) == 1:
        for field in ("completed_shards", "pending_shards", "reuse_skipped", "process_tree", "admission"):
            if field in rows[0]:
                info[field] = rows[0][field]
        report = rows[0].get("result", {})
        if report.get("metrics"):
            info["metrics"] = report["metrics"]
        failed = [k for k, v in report.get("checks", {}).items() if not v]
        if failed:
            info["failed_checks"] = failed
    waiting = {r["id"]: r["waiting_for"] for r in rows if r.get("waiting_for") and r["state"] == "queued"}
    if waiting:
        info["waiting_for"] = waiting
    warnings = {r["id"]: r["stall_warning"] for r in rows if r.get("stall_warning")}
    if warnings:
        info["stall_warnings"] = warnings
    return info


def relocation(value):
    if value is None:
        return None
    old, sep, new = value.partition("=")
    require(sep and Path(old).is_absolute() and Path(new).is_absolute(), "expected --map-root OLD=NEW (absolute)")
    target = Path(new).resolve()
    require(target.is_dir(), "replacement root must exist")
    return output_identity(Path(old)), target


def relocate(path, mapping):
    if mapping and output_identity(path).is_relative_to(mapping[0]):
        relative = output_identity(path).relative_to(mapping[0])
        require(".." not in relative.parts, "invalid relocation")
        target = mapping[1] / relative
        require(target.resolve().is_relative_to(mapping[1]), "relocated path outside replacement root")
        return target
    return path


def inspect_batch(snapshot, context, alive, version, args, receipt_state):
    from plans import input_digest
    summary, tasks = snapshot["summary"], snapshot["tasks"]
    runtime = snapshot.get("runtime")
    data = dict(batch=snapshot["batch"], **context["identity"], state=summary["state"],
                active=summary["active"], counts=summary["counts"], receipt=receipt_state,
                runtime=runtime, version_changed=runtime["supervisor"] != version if runtime else None,
                uncollected=summary["uncollected"], acknowledges=False, **decisions(tasks))
    if data.get("cwd_changed"):
        data["submitted_from"] = context.get("submitted_from")
    for flag in ("has_failure", "needs_input", "has_failed_checks", "has_result_error",
                 "temp_unverified", "temp_retained", "artifacts_fresh", "checks_passed"):
        if flag in summary:
            data[flag] = summary[flag]
    data["checks_required"] = context["checks_required"]
    data["checks_passed"] = summary["verification"]["business_checks"].get("passed", 0)
    if alive is False:
        data.update(state="unrecovered", active=None, tree_exited=None)
        if not data["started_tasks"]:
            data["execution_started"] = None
    elif alive is None:
        data.update(owner_unverified=True, active=None)
    data["dispatch"] = ("reconcile" if data["state"] in ("unrecovered", "owner_unverified", "interrupted")
                        else "running" if data["active"] and data["execution_started"]
                        else "waiting" if data["active"] else "decision_required" if data.get("needs_input")
                        else "expired" if any(t.get("error") == "admission_deadline" for t in tasks)
                        else "reconcile" if receipt_state not in ("verified", "not_requested")
                        else "audit_pending" if context.get("audit_requested") and not context.get("audit_completed")
                        else "terminal")
    data["tasks"] = {t["id"]: t["state"] for t in tasks}
    data["uncollected_ids"] = [t["id"] for t in tasks if t["ended"] and not t["consumed"]]
    if data["state"] == "unrecovered":
        actions = ["check_cleanup", "resume_original_wait_to_record_interruption"]
    elif data["state"] in ("owner_unverified", "interrupted"):
        actions = ["recover", "check_cleanup"]
    elif data["active"]:
        actions = ["resume_original_wait"]
    elif data.get("needs_input"):
        actions = ["request_decision", "review_evidence"]
    else:
        actions = ["review_evidence"]
        if data["uncollected"]:
            actions.append("collect_reviewed_ids")
    if data["dispatch"] == "audit_pending":
        actions = ["resume_audited_wait"]
    elif data["dispatch"] == "expired":
        actions = ["review_deadline", "new_id_for_retest"]
    elif data["dispatch"] == "reconcile" and receipt_state not in ("verified", "not_requested"):
        actions.insert(0, "reconcile_receipt")
    if data.get("cwd_changed"):
        actions.insert(0, "confirm_plan_id")
    data.update(next_actions=actions, retest_requires_new_id=True)
    plan = snapshot.get("plan")
    if plan:
        data["policy"] = plan.get("_limits", {})
    if context.get("audit_requested"):
        data.update(audit_requested=True, audit_completed=bool(context["audit_completed"]),
                    resume_requires_audit=True)
    require(not args.map_root or args.verify_inputs, "inspect --map-root requires --verify-inputs")
    if args.verify_inputs:
        mapping = relocation(args.map_root)
        seen, issues, pending = {}, [], 0
        specs = {t["id"]: t for t in plan["tasks"]} if plan else {}
        for task in tasks:
            spec = specs.get(task["id"])
            if not spec:
                issues.append(dict(task=task["id"], reason="plan_unavailable"))
                continue
            cwd = relocate(Path(spec["cwd"]), mapping)
            bindings = [(cwd, k, v, False) for k, v in spec.get("inputs", {}).items()]
            for key in spec.get("_generated", {}):
                digest = task.get("generated_inputs", {}).get(key)
                if not digest and "pid" not in task and task["state"] != "succeeded":
                    if task["state"] == "queued":
                        pending += 1
                    else:
                        data["never_bound"] = data.get("never_bound", 0) + 1
                    continue
                path = relocate(Path(key), mapping)
                bindings.append((path.parent, path.name, digest, True))
            for root, key, expected, generated in bindings:
                path = str(root / key)
                identity = str(root), path, generated
                if identity not in seen:
                    try:
                        seen[identity] = input_digest(root, key, generated=generated)
                    except (ValueError, OSError, RuntimeError):
                        seen[identity] = None
                if not expected or seen[identity] != expected:
                    issues.append(dict(task=task["id"], path=path, reason="unbound" if not expected else
                                       "changed" if seen[identity] else "unavailable"))
        data.update(inputs="mismatch" if issues else "pending" if pending else "not_bound" if data.get("never_bound") else "verified" if seen else "not_declared",
                    pending_bindings=pending, files=len(seen), issues=issues[:16], omitted=max(0, len(issues) - 16))
        if issues:
            actions.insert(0, "review_input_changes")
    return data


def brief(data, query_line=None, *, quick=False):
    checks = data["verification"]["business_checks"]
    result = dict(state=data["state"], active=data["active"], tasks=data["total"],
                  seconds=data["resources"]["wall_seconds"])
    for key in ("telemetry_scope", "guests", "guest_activity", "process_tree", "admission", "exit_code", "peak_bytes", "completed_shards", "pending_shards", "acceptance", "metrics", "failed_checks", "waiting_for", "stall_warnings", "audit", "audit_issues", "next_action", "action_reason", "reuse_skipped", "retry"):
        if key in data:
            result[key] = data[key]
    if quick or data["state"] != "succeeded" or "process_tree" in data:
        for key in ("execution_started", "started_tasks", "tree_exited", "process", "artifacts"):
            result[key] = data[key]
    if quick or data.get("artifact_files_declared", 0) != data["verification"]["artifacts"].get("passed", 0):
        for key in ("artifact_files_declared", "artifact_files_passed"):
            if key in data:
                result[key] = data[key]
    for name in ("artifacts", "result"):
        counts = data["verification"][name]
        if counts.get("passed"):
            result[name + "_passed"] = counts["passed"]
    for field in ("checks_required", "checks_passed", "verified", "succeeded",
                  "collected_now", "execution", "host_job", "client_job",
                  "plan_id", "project", "cwd_changed", "has_failure", "needs_input",
                  "has_failed_checks", "has_result_error", "memory_parallel_upper_bound", "limiting_factor",
                  "submitted_from", "artifacts_fresh", "artifacts_pinned", "background_survival", "host_warning"):
        if field in data:
            result[field] = data[field]
    for field in ("duplicate", "registered", "timed_out", "truncated", "truncated_tasks", "truncated_omitted", "temp_retained", "temp_unverified",
                  "stderr_without_required_checks", "stderr_omitted",
                  "uncollected", "pending", "pending_omitted", "failures_omitted", "memory_limit_hits",
                  "memory_limit_hits_omitted", "receipt", "receipt_error"):
        if data.get(field):
            result[field] = data[field]
    if data["state"] != "succeeded":
        result.update(counts=data["counts"], failures=[])
        for item in data["failures"]:
            failure = {k: v for k, v in item.items() if k not in ("stdout_log", "stderr_log")}
            for key in ("stdout_truncated", "stderr_truncated"):
                if not failure.get(key):
                    failure.pop(key, None)
            result["failures"].append(failure)
    if any(k not in ("passed", "not_declared") for k in checks):
        result["business_checks"] = checks
    bound_summary(result, query_line)
    return result


def bound_summary(result, query_line=None):
    """Reserve space for the batch ID. Retain outcomes and counts under pressure."""
    budget = 4096 - 80
    if query_line is not None:
        budget -= 40 + len(str(query_line))

    def fits():
        return len(json.dumps(result, separators=(",", ":"))) <= budget

    if fits():
        return
    result["details_omitted"] = True
    for key in ("pending_shards", "metrics", "failed_checks", "waiting_for", "stall_warnings"):
        if key in result:
            del result[key]
            if fits():
                return
    if "submitted_from" in result:
        del result["submitted_from"]
        if fits():
            return
    # Keep at least one representative per warning and the first root cause.
    for field, omitted in (("pending", "pending_omitted"), ("stderr_without_required_checks", "stderr_omitted"),
                           ("truncated_tasks", "truncated_omitted"), ("memory_limit_hits", "memory_limit_hits_omitted")):
        items = result.get(field, [])
        if len(items) > 1:
            result[omitted] = result.get(omitted, 0) + len(items) - 1
            result[field] = items[:1]
            if fits():
                return
    failures = result.get("failures", [])
    while len(failures) > 1:
        failures.pop()
        result["failures_omitted"] = result.get("failures_omitted", 0) + 1
        if fits():
            return
    if failures:
        for field in ("artifact", "input", "result_error", "error", "check_error"):
            if field in failures[0]:
                del failures[0][field]
                if fits():
                    return


def identity(record):
    if "pid" not in record:
        return "not_recorded"
    if not record.get("born"):
        return "unknown"
    try:
        return "running" if winjob.identity(record["pid"]) == record["born"] else "exited"
    except OSError:
        return "unknown"


def audit(receipt, version, owner, receipt_state, pruned, mapping=None):
    """Report observed differences separately from execution and acceptance."""
    issues = []
    checked = 0
    legacy_results = []
    processes = Counter()
    plan = receipt["plan"]
    if plan is None:
        issues.append(dict(reason="legacy_plan_unavailable"))
    specs = {t["id"]: t for t in plan["tasks"]} if plan else {}
    # Each unique input path is one observation per audit. Compare that
    # observation to every task binding. Never cache observations across scans.
    inputs = {}

    def observe(kind, path, root, strict):
        # Generated inputs may be hard-linked cache entries. Other private
        # evidence files require one link. Never mix the two policies.
        single = kind != "generated_input"
        try:
            if strict:
                info = path.lstat()
                if (not path.is_relative_to(root) or path.resolve() != path
                        or linked(path.parent)
                        or not stat.S_ISREG(info.st_mode) or (single and info.st_nlink != 1)
                        or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                    return None, "missing_or_moved"
            elif not path.resolve().is_relative_to(root) or not path.is_file():
                return None, "missing_or_moved"
            with path.open("rb") as stream:
                before = os.fstat(stream.fileno())
                if not stat.S_ISREG(before.st_mode) or (strict and (
                        (single and before.st_nlink != 1) or not os.path.samestat(info, before))):
                    return None, "missing_or_moved"
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
                after = os.fstat(stream.fileno())
                if before.st_size != after.st_size or before.st_mtime_ns != after.st_mtime_ns:
                    return None, "changed"
                return digest, None
        except FileNotFoundError:
            return None, "missing_or_moved"
        except (OSError, RuntimeError):
            return None, "unreadable"

    def mismatch(observation, expected):
        actual, reason = observation
        return reason or ("changed" if actual != expected else None)

    def check(kind, path, expected, root, *, strict=False):
        nonlocal checked
        if not expected:
            reason = "unverified"
        elif kind in ("input", "generated_input"):
            # Literal spelling preserves case-sensitive Windows directories.
            key = kind, str(path), str(root)
            if key not in inputs:
                inputs[key] = observe(kind, path, root, strict)
            reason = mismatch(inputs[key], expected)
        else:
            reason = mismatch(observe(kind, path, root, strict), expected)
        if reason:
            issues.append(dict(task=t["id"], kind=kind, path=str(path), reason=reason))
        else:
            checked += 1

    def read_logs(task):
        count, errors = 0, []
        for side in ("stdout", "stderr"):
            if task["ended"] is None or side + "_log" not in task:
                continue
            log = Path(task[side + "_log"])
            stamp = pruned.get((task["id"], side))
            if stamp is None and (task["id"], side) in pruned:
                errors.append(dict(task=task["id"], kind=side, path=str(log), reason="prune_pending"))
                continue
            if stamp is not None:
                errors.append(dict(task=task["id"], kind=side, path=str(log), pruned_at=stamp,
                                   reason="reappeared_after_prune" if os.path.lexists(log) else "pruned"))
                continue
            expected = task.get(side + "_sha256")
            reason = mismatch(observe(side, log, log.parent.parent, True), expected) if expected else "unverified"
            if reason:
                errors.append(dict(task=task["id"], kind=side, path=str(log), reason=reason))
            else:
                count += 1
        return count, errors

    tasks = receipt["tasks"]
    # Only independent stream reads run concurrently. Keep issue ordering,
    # process checks, and shared input comparisons in the calling thread.
    if sum("stdout_log" in task for task in tasks) >= 16:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=4) as pool:
            logs = list(pool.map(read_logs, tasks))
    else:
        logs = map(read_logs, tasks)
    for t, (log_count, log_errors) in zip(tasks, logs):
        status = identity(t)
        if status == "unknown" and t["ended"] and t.get("tree_exited"):
            status = "exited"
        processes[status] += 1
        if status == "unknown" or (t["ended"] and status == "running"):
            issues.append(dict(task=t["id"], reason="worker_" + status))
        if t.get("temp_unverified") or t["state"] in ("cleanup_error", "interrupted"):
            issues.append(dict(task=t["id"], reason="cleanup_unverified"))
        if t["ended"] is None:
            continue
        checked += log_count
        issues.extend(log_errors)
        spec = specs.get(t["id"])
        if spec:
            cwd = relocate(Path(spec["cwd"]), mapping)
            if "shards" in spec and "pid" in t:
                shard_root = Path(t["stdout_log"]).parent / "shards"
                for path, digest in t.get("shard_files", {}).items():
                    check("shard", shard_root / path, digest, shard_root, strict=True)
                if t["state"] == "succeeded" and set(t.get("shard_commits", {})) != set(spec["shards"]):
                    issues.append(dict(task=t["id"], kind="shard", reason="unverified"))
            for key, digest in spec.get("inputs", {}).items():
                check("input", cwd / key, digest, cwd)
            if t["state"] == "succeeded" or t.get("generated_inputs"):
                for path in spec.get("_generated", {}):
                    digest = t.get("generated_inputs", {}).get(path)
                    mapped = relocate(Path(path), mapping)
                    check("generated_input", mapped, digest, mapped.parent, strict=True)
            if "result" in spec and "pid" in t:
                path = cwd / spec["result"]
                if t["state"] == "succeeded" or "result" in t or "result_sha256" in t:
                    if version < 2 and "result_sha256" not in t:
                        legacy_results.append(t["id"])
                    else:
                        check("result", path, t.get("result_sha256"), cwd, strict=True)
                elif t.get("result_evidence") == "rejected":
                    private = Path(t["stdout_log"]).parent
                    check("rejected_result", private / "rejected.result", t.get("rejected_sha256"), private, strict=True)
                elif t.get("result_evidence") == "unrecorded" or os.path.lexists(path):
                    issues.append(dict(task=t["id"], kind="result", path=str(path), reason="unrecorded"))
            if t["state"] == "succeeded" or (t["state"] == "invalid_artifact" and "pid" in t) or t.get("artifact_sha256"):
                for key in spec["artifacts"]:
                    path = cwd / key
                    if t.get("artifact_errors", {}).get(key) == "missing_file":
                        try:
                            path.lstat()
                        except FileNotFoundError:
                            continue  # A recorded absence is reproducible failure evidence.
                        except OSError:
                            pass
                    check("artifact", path, t.get("artifact_sha256", {}).get(key), cwd)
            if t["state"] == "cancelled" and "pid" in t and "checkpoint" in spec and "checkpoint" not in t:
                issues.append(dict(task=t["id"], kind="checkpoint", reason=t.get("checkpoint_error", "unverified")))
            elif "checkpoint" in t:
                check("checkpoint", relocate(Path(t["checkpoint"]["path"]), mapping), t["checkpoint"]["sha256"], cwd, strict=True)
    state = receipt["summary"]["state"]
    if owner == "unknown" or (receipt["summary"]["active"] and owner != "running"):
        issues.append(dict(reason="supervisor_" + owner))
    if receipt_state not in ("verified", "not_requested"):
        issues.append(dict(kind="receipt", reason=receipt_state))
    complete = not issues and not receipt["summary"]["active"]
    return dict(batch=receipt["batch"], state=state, supervisor=owner, workers=processes,
                strict_complete=complete and not legacy_results, missing_result_digests=len(legacy_results),
                receipt=receipt_state,
                legacy_results_without_digest=legacy_results,
                files_checked=checked, issues=issues, complete=complete)


def project(root, name, read_batch, *, legacy=False):
    skipped = Counter()
    rows = {}
    unknown = []
    for _, batch, tasks in inventory(root, read_batch, skipped, unknown=unknown):
        if batch["project"] == name:
            if legacy:
                # Compare a v1 file using the same fields and classification it saved.
                rows[batch["batch"]] = dict(state=batch["state"], counts=batch["counts"],
                                            uncollected=batch["uncollected"], started=batch["started"],
                                            failed=[t["id"] for t in tasks if t["ended"] and t["state"] != "succeeded"],
                                            pending=[t["id"] for t in tasks if not t["ended"]])
                continue
            item = {k: batch[k] for k in ("state", "counts", "plan_id", "uncollected", "started",
                    "needs_input", "has_failure", "has_failed_checks", "has_result_error",
                    "temp_unverified", "temp_retained") if k in batch}
            item.update(pending=[t["id"] for t in tasks if not t["ended"]],
                        uncollected_ids=[t["id"] for t in tasks if t["ended"] and not t["consumed"]],
                        decisions=[t["id"] for t in tasks if t["state"] == "needs_input"],
                        blocked=[t["id"] for t in tasks if t["state"] == "blocked"],
                        failed=[t["id"] for t in tasks if t["ended"] and
                                (t["state"] not in ("succeeded", "needs_input", "blocked") or
                                 t.get("verification", {}).get("business_checks") == "failed")],
                        cleanup_unverified=[t["id"] for t in tasks if t.get("temp_unverified") or
                                            t["state"] in ("interrupted", "cleanup_error")])
            rows[batch["batch"]] = item
    return dict(schema="ltr.handoff/1" if legacy else "ltr.handoff/2", home=str(root), project=name, batches=rows,
                unknown=sorted(unknown), skipped=skipped)


def reconcile(path, root, read_batch, unique_fields):
    before = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields)
    require(isinstance(before, dict) and before.get("schema") in ("ltr.handoff/1", "ltr.handoff/2")
            and before.get("home") == str(root) and isinstance(before.get("project"), str)
            and isinstance(before.get("batches"), dict) and isinstance(before.get("unknown"), list)
            and all(isinstance(k, str) for k in before["unknown"]),
            "use an LTR handoff file from this LTR_HOME")
    now = project(root, before["project"], read_batch, legacy=before["schema"] == "ltr.handoff/1")
    old, current = before["batches"], now["batches"]
    unknown = set(before["unknown"]) | set(now["unknown"])
    return dict(schema="ltr.reconcile/1", project=before["project"], unknown=sorted(unknown),
                missing=sorted(old.keys() - current.keys() - unknown),
                added=sorted(current.keys() - old.keys() - unknown), skipped=now["skipped"],
                changed={k: v for k, v in current.items() if k in old and old[k] != v})
