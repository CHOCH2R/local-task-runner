"""Terminal views over the same reports returned to JSON clients."""
import json
import os
import sys
import time


def add_format(parser):
    parser.add_argument("--format", choices=("text", "json"),
                        help="default: JSON for go and redirected output, otherwise text")


def safe(text):
    """Keep terminal control codes and directional overrides inert."""
    if text.isprintable():
        return text
    return "".join(c if c.isprintable() else json.dumps(c)[1:-1] for c in text)


def num(value):
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:,.3f}".rstrip("0").rstrip(".")
    return f"{value:,}"


def quantity(n, unit):
    return f"{num(n)} {unit}" + ("" if n == 1 else "es" if unit.endswith("batch") else "s")


def pct(value):
    return "n/a" if value is None else f"{value:,.2f}%"


def size(value):
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{num(round(value, 2))} {unit}"
        value /= 1024


def duration(value):
    if value is None:
        return "n/a"
    if value < 60:
        return num(value) + "s"
    minutes, seconds = divmod(int(value), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}m {seconds:02}s"


def counts(items):
    return "  ".join(f"{k.replace('_', ' ')} {num(v)}" for k, v in items.items()) or "none"


def width(text):
    import unicodedata

    return sum(2 if unicodedata.east_asian_width(c) in ("F", "W") else 1
               for c in text if not unicodedata.combining(c))


def table(lines, headers, rows, *, rule=False):
    import shutil

    rows = [[safe(str(cell)) for cell in row] for row in rows]
    if not rows:
        return
    lines.append("")
    widths = [max(map(width, col)) for col in zip(headers, *rows)]
    columns = shutil.get_terminal_size().columns
    span = sum(widths) + 2 * (len(headers) - 1)
    if rule and not headers[-1] and span > columns:
        # Drop the optional bars before switching to stacked rows.
        span -= widths.pop() + 2
        headers = headers[:-1]
        for row in rows:
            row.pop()
    if span > columns:
        # Preserve full IDs and numeric precision on narrow consoles.
        lines.append(headers[0])
        for row in rows:
            lines.append(row[0])
            line = ""
            for h, v in zip(headers[1:], row[1:]):
                item = f"  {h} {v}"
                if line and width(line + item) > columns:
                    lines.append(line)
                    line = ""
                line += item
            lines.append(line)
        return
    for row in [headers, *rows]:
        cells = []
        for i, (cell, w) in enumerate(zip(row, widths)):
            pad = " " * (w - width(cell))
            cells.append(pad + cell if i else cell + pad)
        lines.append("  ".join(cells).rstrip())
        if row is headers:
            lines.append("─" * span if rule else "  ".join("-" * w for w in widths))


def meter(fraction, length=24, track="─"):
    filled = round(length * min(1, max(0, fraction)))
    return "━" * filled + track * (length - filled)


def change(lines, delta, percent):
    label = "Saved" if delta > 0 else "Added" if delta < 0 else "No change"
    lines.append(f"{label:<12}{num(abs(delta))} tokens")
    if percent is not None:
        ratio = abs(percent)
        direction = "Increase" if delta < 0 else "Reduction"
        lines.append(f"{direction:<12}{meter(ratio / 100)}  {pct(ratio)}"
                     + (" (bar capped)" if ratio > 100 else ""))
    else:
        lines.append("Rate        n/a  (zero baseline)")


def compact_tokens(value):
    if value is None or abs(value) < 1000:
        return num(value)
    for scale, unit in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= scale:
            return f"{value / scale:.2f}{unit}"


def shares(lines, label, entries, field, total, column, *, limit=None):
    ordered = sorted(entries.items(), key=lambda pair: -pair[1][field + "_bytes"])
    folded = limit is not None and len(ordered) > limit
    if folded:
        rest = [v for _, v in ordered[limit:]]
        other = {key: sum(v[key] for v in rest) if all(v[key] is not None for v in rest) else None
                 for key in rest[0]}
        ordered = ordered[:limit] + [(f"Other ({len(rest)})", other)]

    rows = []
    for key, item in ordered:
        amount = item[field + "_bytes"]
        share = amount / total if total else None
        ratio = "-" if share is None else "<0.1%" if 0 < share < .001 else f"{share:.1%}"
        count = num(item["calls"]) if field == "returned" else f"{item['measured_tasks']}/{item['tasks']}"
        rows.append([key, count, size(amount), compact_tokens(item[field + "_tokens"]), ratio,
                     meter(share or 0, 10, " ")])
    headers = [label, column, "Replies" if field == "returned" else "Captured", "Tokens", "Byte share", ""]
    table(lines, headers, rows, rule=True)
    if folded:
        lines.append("Add --all to show every program.")


def gain(d, show_all=False):
    import shutil

    title = "LTR  ·  Estimated token savings"
    if "batch" in d:
        title += "  /  " + d["batch"]
    lines = [f"{title}  ({d['method']})", "─" * min(60, shutil.get_terminal_size().columns)]
    sample = d if d["tracked_complete"] else d.get("complete_subset")
    tracked = d["tracked_batches"]
    if sample:
        count = sample.get("batches", tracked)
        change(lines, sample["saved_tokens"], sample["saved_pct"])
        lines.append(f"Tokens      {compact_tokens(sample['raw_tokens'])} captured  →  "
                     f"{compact_tokens(sample['returned_tokens'])} returned")
        lines.append(f"Coverage    {num(count)} of {num(tracked)} batches  ·  {quantity(sample['calls'], 'CLI call')}")
    else:
        lines.append("Saved       n/a  (no complete metered batches)")
    if tracked and not d["tracked_complete"]:
        excluded = tracked - (sample or {}).get("batches", 0)
        lines.append(f"Excluded    {quantity(excluded, 'incomplete batch')}  ·  full total unavailable")

    if tracked:
        lines.extend(["", f"All tracked  ·  {quantity(d['calls'], 'call')}  ·  "
                      f"{size(d['raw_bytes'])} captured  ·  {size(d['returned_bytes'])} replies"])
    shares(lines, "Command", d["by_command"], "returned", d["returned_bytes"], "Calls")
    shares(lines, "Program", d["by_program"], "raw", d["raw_bytes"], "Measured/All",
           limit=None if show_all else 8)
    table(lines, ("Task", "Program", "Measurement", "Tokens"),
          ((k, v["program"], v.get("token_error", v["measurement"]), num(v["raw_tokens"]))
           for k, v in d.get("tasks", {}).items()))
    table(lines, ("Group", "Batches", "Captured tok", "Reply tok", "Saved tok", "Saved %"),
          ((k, num(v["batches"]), num(v["raw_tokens"]), num(v["returned_tokens"]),
            num(v["saved_tokens"]) if v["complete"] else "incomplete", pct(v["saved_pct"]))
           for k, v in d.get("groups", {}).items()))
    if "polling_scenario" in d:
        p = d["polling_scenario"]
        lines.extend(["", f"Hypothetical polling every {p['interval_seconds']}s (excluded from net)",
                      f"{num(p['polls'])} polls x {num(p['tokens_per_poll'])} tokens = {num(p['tokens'])} tokens"])
    if tracked or d.get("skipped"):
        lines.extend(["", "Measurement notes"])
    if tracked:
        lines.append("Tasks       " + counts(d["measurement_counts"]))
    if d.get("batches_without_replies"):
        lines.append("No replies  " + quantity(d["batches_without_replies"], "batch"))
    if d.get("skipped"):
        lines.append("Skipped     " + counts(d["skipped"]))
    if d.get("token_errors"):
        lines.append("Errors      " + counts(d["token_errors"]))
    if d["unmetered_raw_bytes"]:
        lines.append("Unmetered   " + size(d["unmetered_raw_bytes"]) + " captured")
    payloads = d["payloads"]
    if payloads["receipts"]:
        lines.append(f"Receipts    {num(payloads['receipts'])} on disk  ·  {size(payloads['persisted_receipt_bytes'])}")
    if tracked:
        lines.append("Delivery    Actual model usage unknown")
    return lines


def stats(d):
    t, avg = d["totals"], d["averages"]
    lines = [f"Batches  {num(d['batches'])}  |  {counts(d['batch_states'])}",
             f"Tasks    {num(d['tasks'])}  |  {counts(d['task_states'])}"]
    if d["tasks"]:
        succeeded = d["task_states"].get("succeeded", 0)
        lines.append(f"{meter(succeeded / d['tasks'])}  {succeeded}/{d['tasks']} tasks succeeded")
        lines.extend(["", f"Batch wall time  {duration(t.get('batch_wall_seconds'))}  |  "
                      f"CPU  {num(t.get('cpu_ms'))} ms  |  Peak task  {size(d['max_task_peak_bytes'])}",
                      f"Mean run  {duration(avg['seconds'])}  |  Queue  {duration(avg['queue_seconds'])}  |  "
                      f"Delivery  {duration(avg['delivery_seconds'])}",
                      f"Output  {size(t.get('stdout_bytes', 0))} stdout  |  {size(t.get('stderr_bytes', 0))} stderr"])
        warnings(lines, t)
        lines.append(f"Single-task batches  {t['single_task_batches']}/{d['batches']}  |  "
                     f"Under 10s  {t.get('under_10s', 0)}/{t.get('timed_batches', 0)} timed")
        if t.get("under_10s", 0) * 2 > d["batches"] and t["single_task_batches"] * 2 > d["batches"]:
            lines.append("Consider grouping related short tasks into one plan.")
    lines.append(f"Worker wall union  {duration(d['measured_wall_union_seconds'])}  |  "
                 f"Peak concurrency  {d['peak_concurrency']}  |  Unresolved  {d['unresolved']}")
    details(lines, {k: d[k] for k in ("estimate", "reported_usage", "audits", "inventory_complete") if k in d})
    table(lines, ("Group", "Batches", "Tasks", "Passed", "Active", "Uncollected", "Wall"),
          ((k, v["batches"], v["tasks"], v["succeeded"], v["active"], v["uncollected"],
            duration(v.get("wall_seconds"))) for k, v in d["groups"].items()))
    return lines


def warnings(lines, data):
    flags = {k: data[k] for k in ("uncollected", "truncated", "temp_retained", "temp_unverified") if data.get(k)}
    if flags:
        lines.append("Attention  " + counts(flags))


def listing(d):
    def state(b):
        labels = [b["state"]]
        if b.get("has_failure") and b["state"] not in ("failed", "interrupted"):
            labels.append("failed")
        if b.get("needs_input") and b["state"] != "needs_input":
            labels.append("needs_input")
        if b.get("has_result_error"):
            labels.append("result error")
        return " + ".join(labels)

    rows = d["batches"]
    lines = [f"Batches  {len(rows)} of {num(d['total'])}  (newest first)"]
    table(lines, ("Batch", "Project", "State", "Tasks", "Unacked", "Start UTC", "Wall"),
          ((b["batch"], b["project"] or "-", state(b), b["total"], b["uncollected"],
            time.strftime("%m-%d %H:%M", time.gmtime(b["started"])) if b["started"] else "-",
            duration(b["wall_seconds"])) for b in rows))
    return lines


def usage(d):
    lines = ["Model usage  ·  input including cache + output"]
    change(lines, d["delta"]["total"], d["reduction_pct"])
    lines.append(f"Duplicate responses ignored  {d['duplicates']}")
    table(lines, ("Metric", "Baseline", "LTR", "Baseline - LTR"),
          ((k.replace("_", " "), num(d["baseline"][k]), num(d["ltr"][k]), num(v))
           for k, v in d["delta"].items()))
    return lines


def details(lines, data, indent="  "):
    for label, value in data.items():
        if isinstance(value, dict):
            lines.append(indent + label)
            details(lines, value, indent + "  ")
        elif isinstance(value, list):
            if value and isinstance(value[0], dict):
                for row in value:
                    lines.append(indent + label)
                    details(lines, row, indent + "  ")
            else:
                lines.append(f"{indent}{label}  " + ", ".join(map(str, value)))
        elif value is None:
            lines.append(f"{indent}{label}  null")
        elif value is not None:
            lines.append(f"{indent}{label}  {value}")


def workflow(d, recover):
    lines = ["Batch  " + d["batch"]]
    if "plan_id" in d and "state" not in d:
        lines.append(f"Plan  {d['plan_id']}  |  Project  {d.get('project', '-')}")
    if "already_collected" in d:
        lines.append(f"Collected now  {d['collected_now']}  |  Already collected  {d['already_collected']}")
    if "pid" in d:
        action = "Already registered" if d["duplicate"] else "Submitted"
        lines.append(f"{action}  |  Supervisor PID {d['pid']}")
    if d.get("timed_out"):
        lines.append("Client wait timed out. Confirm task and host state before retrying.")
    if d.get("more"):
        lines.append("More events remain. Continue with wait_any." if "collected_now" in d
                     else "More events remain. Collect handled IDs before waiting again.")
    if d.get("drained"):
        lines.append("No active tasks or uncollected results in this selection.")
    if "state" in d:
        r = d["resources"]
        lines[0] += f"  /  {d['state']}  /  {quantity(d['total'], 'task')}"
        done = d["total"] - sum(d["counts"].get(k, 0) for k in ("queued", "running", "checking"))
        lines.append(f"{meter(done / d['total'])}  {done}/{d['total']} finished")
        lines.append(counts(d["counts"]))
        if "plan_id" in d:
            lines.append(f"Plan  {d['plan_id']}  |  Project  {d.get('project', '-')}")
        lines.append(f"Wall  {duration(r['wall_seconds'])}  |  CPU  {num(r['cpu_ms'])} ms  |  "
                     f"Peak task  {size(r['max_task_peak_bytes'])}  |  Measured  {r['measured_tasks']}")
        if "collected_now" in d:
            lines.append(f"Collected now  {d['collected_now']}")
        warnings(lines, d)
        details(lines, {k: d[k] for k in ("process", "artifacts", "acceptance", "metrics", "waiting_for", "audit", "audit_issues", "next_action", "active", "checks_required", "checks_passed", "has_failure",
                        "has_failed_checks", "has_result_error", "needs_input", "artifacts_fresh", "artifacts_pinned",
                        "submitted_from", "memory_parallel_upper_bound") if k in d})
        for k, v in d["verification"].items():
            lines.append(f"{k.replace('_', ' '):<17} {counts(v)}")
        if d.get("memory_limit_hits"):
            lines.append("Memory limit hit  " + ", ".join(d["memory_limit_hits"]))
            if d.get("memory_limit_hits_omitted"):
                lines.append(f"{d['memory_limit_hits_omitted']} more tasks hit the memory limit")
        if d.get("truncated_tasks"):
            lines.append("Truncated logs (first 8)  " + ", ".join(d["truncated_tasks"]))
        if d.get("stderr_without_required_checks"):
            lines.append("Stderr present (no required checks)  " + ", ".join(d["stderr_without_required_checks"]))
            if d.get("stderr_omitted"):
                lines.append(f"{d['stderr_omitted']} more tasks with stderr")
        if d["pending"]:
            lines.append("Pending  " + ", ".join(d["pending"]))
            if d.get("pending_omitted"):
                lines.append(f"{d['pending_omitted']} more pending")
    elif "active" in d:
        lines.append("Active tasks remain in this selection." if d["active"]
                     else "No active tasks remain in this selection.")
    if d.get("batch_active") and not d.get("active"):
        lines.append("This batch still has active tasks.")
    if "selected" in d:
        lines.append(f"Selected  {d['selected']}  |  {counts(d['counts'])}")
        details(lines, {k: d[k] for k in ("temp_retained", "temp_unverified", "checkpoint_error",
                        "has_failure", "has_failed_checks", "has_result_error", "needs_input") if k in d})
    if d.get("owner_unverified"):
        lines.append("Supervisor identity is uncertain. Reconcile before proceeding.")
    for task in d.get("tasks", d.get("failures", [])):
        info = task.copy()
        title = f"{info.pop('id')}  /  {info.pop('state')}"
        if "exit_code" in info:
            title += f"  /  exit {info.pop('exit_code')}"
        if "pid" in info:
            title += f"  /  PID {info.pop('pid')}"
        if "new" in info:
            title += "  /  collected now" if info.pop("new") else "  /  already collected"
        lines.extend(["", title])
        if info.pop("cancelled", False):
            lines.append("  Cancellation requested")
        checks = [f"{k.replace('_', ' ')} {v.replace('_', ' ')}"
                  for k, v in info.pop("verification", {}).items() if v != "not_declared"]
        if checks:
            lines.append("  Checks  " + "  |  ".join(checks))
        if "seconds" in info:
            lines.append(f"  Run {duration(info.pop('seconds'))}  |  Queue {duration(info.pop('queue_seconds', None))}"
                         f"  |  CPU {num(info.pop('cpu_ms', None))} ms  |  Peak {size(info.pop('peak_bytes', 0))}")
        for stream in ("stdout", "stderr"):
            if stream + "_bytes" in info:
                amount = info.pop(stream + "_bytes")
                clipped = info.pop(stream + "_truncated", False)
                if recover or amount or clipped:
                    lines.append(f"  {stream}  {size(amount)}" + ("  (truncated)" if clipped else ""))
                if not recover and task["state"] == "succeeded" and not clipped:
                    info.pop(stream + "_log", None)
        if not recover:
            for key in ("born", "ended", "received", "consumed", "launched", "stdout_last_output", "stderr_last_output"):
                info.pop(key, None)
        for key in ("ended", "received", "consumed", "launched", "stdout_last_output", "stderr_last_output"):
            if info.get(key):
                info[key] = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(info[key]))
        details(lines, info)
    if d.get("failures_omitted"):
        lines.append(f"{d['failures_omitted']} more failures. Run ltr recover {d['batch']}")
    if d.get("results"):
        lines.extend(["", "Validated results"])
        details(lines, d["results"])
    return lines


def use_json(args):
    return args.format == "json" or (args.format is None and not sys.stdout.isatty())


def terminal_color():
    if not sys.stdout.isatty() or os.getenv("NO_COLOR") or os.getenv("TERM") == "dumb":
        return False
    if sys.platform != "win32":
        return True
    import ctypes
    import msvcrt

    mode = ctypes.c_ulong()
    handle = ctypes.c_void_p(msvcrt.get_osfhandle(sys.stdout.fileno()))
    return bool(ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)) and mode.value & 4)


def text_report(lines, *, highlight=False):
    # Make internal Windows line endings explicit for byte and token accounting.
    sys.stdout.reconfigure(encoding="utf-8", newline="")
    lines = [safe(line) for line in lines]
    if highlight and terminal_color():
        # Apply trusted styles only after escaping the report, including filenames.
        for i, line in enumerate(lines):
            if i == 0 or line.startswith(("Command  ", "Program  ", "Measurement notes")):
                lines[i] = f"\x1b[36m{line}\x1b[0m"
            elif i == 2 and "tokens" in line:
                color = 33 if line.startswith("Added") else 32
                lines[i] = f"\x1b[1;{color}m{line}\x1b[0m"
    return "\r\n".join(lines)


def emit(args, line):
    print(line, end="\n" if use_json(args) else "\r\n")


def render(args, data):
    if use_json(args):
        if args.command == "logs":
            sys.stdout.reconfigure(encoding="utf-8")
        return json.dumps(data, separators=(",", ":"), ensure_ascii=args.command != "logs")
    cmd = args.command
    if cmd == "resources":
        lines = [f"Pool  {data['root']}  |  Host available  {data['available_mb']} MiB  |  Floor  {data['min_free_mb']} MiB"]
        table(lines, ("Resource", "Capacity", "Reserved", "Available", "Waiting"),
              ((k, r["capacity"], r["used"], r["available"], r["waiting"]) for k, r in data["resources"].items()))
        details(lines, {k: data[k] for k in ("holders", "queue", "observed_pids") if data.get(k)})
    elif cmd in ("inspect", "capabilities", "storage", "archive", "seal"):
        lines = []
        details(lines, {k: v for k, v in data.items() if k not in ("skipped", "new_execution")})
    elif cmd == "compare":
        lines = [f"{data['project']}  /  {len(data['rows'])} of {data['total']} tasks"]
        keys = sorted({k for row in data["rows"] for k in row["metrics"]})
        table(lines, ("Batch", "Task", "State", "Acceptance", "Inputs", *keys),
              ((r["batch"], r["task"], r["state"], r["acceptance"], r["input_id"] or "-",
                *(r["metrics"].get(k, "-") for k in keys)) for r in data["rows"]))
        if args.baseline:
            for row in data["rows"]:
                lines.append(f"{row['batch']}/{row['task']} vs {args.baseline}  {row['delta']}  "
                             f"baseline inputs {row['baseline_input_id'] or '-'}  same inputs {row['same_inputs']}")
                if row.get("changed_conditions"):
                    lines.append("Changed conditions  " + ", ".join(row["changed_conditions"]))
    elif cmd == "gain":
        lines = gain(data, args.all)
    elif cmd == "stats":
        lines = stats(data)
    elif cmd in ("list", "ps"):
        lines = listing(data)
        if cmd == "ps":
            lines.append(f"Active or unresolved  {data['active']}")
            for batch in data["batches"]:
                if batch["active"]:
                    details(lines, {batch["batch"]: {k: batch[k] for k in ("supervisor_pid", "waiting_for", "stalled")}})
            details(lines, data["pool"])
    elif cmd == "usage":
        lines = usage(data)
    elif cmd == "audit":
        total = len(data["batches"])
        complete = sum(b["strict_complete"] if args.strict else b["complete"] for b in data["batches"])
        lines = [f"Audit  ·  {complete}/{total} evidence checks complete"]
        if not total:
            lines.append("No matching batches found.")
        table(lines, ("Batch", "State", "Supervisor", "Receipt", "Files", "Issues", "Complete", "Strict"),
              ((b["batch"], b["state"], b["supervisor"], b["receipt"], b["files_checked"],
                len(b["issues"]) + b["missing_result_digests"], b["complete"], b["strict_complete"])
               for b in data["batches"]))
        for batch in data["batches"]:
            if batch["legacy_results_without_digest"]:
                lines.append(batch["batch"] + "  Legacy result files without a recorded digest  "
                             + ", ".join(batch["legacy_results_without_digest"]))
            for issue in batch["issues"]:
                lines.append(batch["batch"] + "  " + "  ".join(map(str, issue.values())))
        if data.get("unknown"):
            lines.append("Unavailable batches  " + ", ".join(data["unknown"]))
        if data.get("registration_pending"):
            lines.append(f"Uncommitted registrations in this home  {data['registration_pending']}")
    elif cmd == "handoff" and "batches" in data:
        lines = [f"Project  {data['project']}  /  {len(data['batches'])} batches"]
        table(lines, ("Batch", "State", "Uncollected", "Pending", "Failed"),
              ((k, b["state"], b["uncollected"], ", ".join(b["pending"]) or "-", ", ".join(b["failed"]) or "-")
               for k, b in data["batches"].items()))
        for key, batch in data["batches"].items():
            lines.append(f"{key}  /  Plan {batch['plan_id']}")
            details(lines, {k: batch[k] for k in ("has_failure", "has_failed_checks", "has_result_error",
                            "decisions", "blocked", "uncollected_ids", "cleanup_unverified", "temp_retained")
                            if batch.get(k)})
        if data["unknown"]:
            lines.append("Unavailable batches  " + ", ".join(data["unknown"]))
    elif cmd == "explain":
        lines = [data["state"], data["explanation"]]
    elif cmd in ("export", "handoff"):
        lines = [f"Saved  {data['path']}  ({size(data['bytes'])})", "SHA-256  " + data["sha256"]]
    elif cmd == "validate-result":
        lines = ["Valid result" + ("  /  " + data["task"] if data["task"] else ""),
                 f"Reported checks  {data['checks']}"]
        if data.get("reports"):
            lines.append(f"Reports  {data['reports']}")
    elif cmd == "schema":
        lines = [f"{args.kind.capitalize()} fields"]
        if args.kind == "result":
            table(lines, ("Field", "Constraint"), data["fields"].items())
        details(lines, {k: v for k, v in data.items() if k not in ("fields", "task_fields")})
    elif cmd == "reconcile":
        lines = [f"Project  {data['project']}  ·  {len(data['changed'])} changed"]
        for field in ("unknown", "missing", "added"):
            if data[field]:
                lines.append(field.capitalize() + "  " + ", ".join(data[field]))
        details(lines, data["changed"])
    elif cmd == "normalize":
        lines = ["Normalized plan"]
        details(lines, data)
    elif getattr(args, "brief", False) and cmd in ("summary", "run"):
        lines = [f"{data['batch']}  /  {data['state']}  /  {duration(data['seconds'])}",
                 f"Tasks {data['tasks']}  |  Checks passed {data['checks_passed']}  |  Required {data['checks_required'] if data['checks_required'] is not None else 'unknown'}"]
        if data.get("failures"):
            table(lines, ("Task", "State", "Exit", "Reason"),
                  ((f["id"], f["state"], f.get("exit_code", "-"), f.get("error", "-")) for f in data["failures"]))
            for failure in data["failures"]:
                for k, value in failure.items():
                    if k not in ("id", "state", "exit_code", "error"):
                        lines.append(f"{failure['id']}  {k}  {value}")
            lines.append(f"Details  ltr recover {data['batch']} ID --results")
        details(lines, {k: v for k, v in data.items() if k not in
                        ("batch", "state", "seconds", "tasks", "verified", "checks_required", "checks_passed", "failures",
                         "host_job", "client_job", "cwd_changed", "execution")})
    elif cmd == "logs":
        batch = data["batch"]
        lines = []
        for entry in data.get("streams", {"one": data}).values():
            flags = [k for k in ("scan_limited", "more_lines", "clipped") if entry[k]]
            lines.append(f"{batch} / {entry['task']} / {entry['stream']}  (untrusted, {size(entry['file_bytes'])})")
            if entry["source_truncated"]:
                flags.insert(0, "source_truncated")
            if entry.get("source_status"):
                flags.insert(0, "source " + entry["source_status"])
            if entry.get("decode_loss"):
                flags.append(f"decode_loss ({entry['encoding']}). Matches may be missing. Check --encoding")
            if entry.get("replacement_character"):
                flags.append("replacement character")
            if flags:
                lines.append("Partial excerpt  " + ", ".join(flags))
            if args.match is not None:
                lines.append("Filtered by literal match")
            excerpt = entry["text"].replace("\r\n", "\n").removesuffix("\n")
            lines.extend(excerpt.split("\n") if entry["text"] else ["(empty excerpt)"])
    elif cmd == "prune":
        action = "Preview only - eligible" if data["dry_run"] else "Deleted"
        lines = [f"{action}  {quantity(data['files'], 'log file')}  ({size(data['bytes'])})"]
        if data.get("logs"):
            details(lines, {"logs": data["logs"]})
    elif cmd == "validate":
        lines = [f"Valid plan  |  {quantity(data['tasks'], 'task')}  |  Parallel limit {data['parallel']}"]
        if "memory_parallel_upper_bound" in data:
            lines.append(f"Memory budget permits at most {data['memory_parallel_upper_bound']} concurrent tasks")
        if "input_bindings" in data:
            lines.append(f"Static inputs  {data['input_bindings']}  |  Generated bindings  {data['generated_bindings']}")
        else:
            details(lines, data["inputs"])
    elif cmd == "host":
        lines = [f"Current Windows job  {data['host_job']}", data["recommendation"]]
    elif cmd == "init":
        status = ", ".join(f"{host} {state}" for host, state in data["instructions"].items())
        lines = [f"Global {data['host']} instructions  /  {status}", *(data["changed"] or [data["path"]]), *data["notes"]]
    else:
        lines = workflow(data, cmd == "recover")
        if cmd == "wait_any" and data.get("tasks") and "collected_now" not in data and not data.get("more"):
            lines.append("Collect handled IDs before the next wait_any.")
        if data.get("receipt_error"):
            lines.append("Receipt failed  " + data["receipt_error"])
        elif data.get("receipt"):
            lines.append("Receipt  " + data["receipt"])
    if data.get("pending_registration"):
        lines.append("Pending registration  " + ", ".join(data["pending_registration"]))
    if data.get("batch_state"):
        lines.append("Batch outcome  " + data["batch_state"])
        if data.get("has_result_error"):
            lines.append("Declared result missing or invalid.")
        if data.get("needs_input") and data.get("has_failure"):
            lines.append("Both failure and a pending decision were recorded.")
    if data.get("cwd_changed"):
        lines.insert(0, "Working directory differs from the original submission.")
    elif "cwd_changed" in data and data["cwd_changed"] is None:
        lines.insert(0, "Original submission directory unknown.")
    if data.get("execution") == "submitted":
        lines.insert(0, "New batch registered.")
    if data.get("execution") in ("replayed", "rejoined"):
        state = "Previous result" if data.get("execution") == "replayed" else "Existing batch"
        lines.insert(0, state + "  |  No new execution. Use a fresh batch ID to rerun.")
    if data.get("client_job"):
        lines.insert(0, f"Current client job  {data['client_job']}")
    if cmd != "host" and data.get("host_job") and (data.get("client_job") or data["host_job"] != "none"):
        lines.insert(0, f"Original host job  {data['host_job']}  |  Closing the host may interrupt this batch.")
    if cmd != "gain" and data.get("skipped"):
        lines.append("Skipped  " + counts(data["skipped"]))
    return text_report(lines, highlight=cmd == "gain")
