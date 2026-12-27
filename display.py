"""Terminal views over the same reports returned to JSON clients."""
import json
import shutil
import sys
import time
import unicodedata


def add_format(parser):
    parser.add_argument("--format", choices=("text", "json"),
                        help="default: text in a terminal, JSON when redirected")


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
    return sum(2 if unicodedata.east_asian_width(c) in ("F", "W") else 1
               for c in text if not unicodedata.combining(c))


def table(lines, headers, rows):
    rows = [[safe(str(cell)) for cell in row] for row in rows]
    if not rows:
        return
    lines.append("")
    widths = [max(map(width, col)) for col in zip(headers, *rows)]
    columns = shutil.get_terminal_size().columns
    if sum(widths) + 2 * (len(headers) - 1) > columns:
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
    for row in [headers, ["-" * w for w in widths], *rows]:
        cells = []
        for i, (cell, w) in enumerate(zip(row, widths)):
            pad = " " * (w - width(cell))
            cells.append(pad + cell if i else cell + pad)
        lines.append("  ".join(cells))


def gain(d):
    title = "Estimated token savings" + ("  /  " + d["batch"] if "batch" in d else "")
    lines = [f"{title}  ({d['method']})",
             f"{quantity(d['tracked_batches'], 'tracked batch')}  |  {quantity(d['calls'], 'CLI call')}"]
    if d["tracked_complete"]:
        lines.append(f"Net saved   {num(d['saved_tokens'])} tokens  ({pct(d['saved_pct'])})")
    elif d["tracked_batches"]:
        lines.append("Net saved   n/a  (incomplete measurements, totals below are partial)")
    else:
        lines.append("Net saved   n/a  (no metered batches in this selection)")
    if d["tracked_batches"]:
        peak = max(d["raw_tokens"] or 0, d["returned_tokens"] or 0, 1)
        for label, key in (("Captured", "raw"), ("Returned", "returned")):
            tokens = d[key + "_tokens"]
            bar = "#" * round(20 * (tokens or 0) / peak)
            lines.append(f"{label:<10}{num(tokens):>15} tokens  {size(d[key + '_bytes']):>11}  {bar}".rstrip())
        lines.append("Tasks      " + counts(d["measurement_counts"]))
        if d["measurement_counts"].get("active"):
            lines.append("Wait for active tasks or select a finished batch with --batch ID.")
    if d.get("token_errors"):
        lines.append("Token errors  " + counts(d["token_errors"]))
    if d["unmetered_raw_bytes"]:
        lines.append("Unmetered output  " + size(d["unmetered_raw_bytes"]))

    table(lines, ("Command", "Calls", "Returned", "Tokens"),
          ((k, num(v["calls"]), size(v["returned_bytes"]), num(v["returned_tokens"]))
           for k, v in sorted(d["by_command"].items(), key=lambda x: -x[1]["returned_bytes"])))
    table(lines, ("Program", "Measured/Tasks", "Captured", "Tokens"),
          ((k, f"{v['measured_tasks']}/{v['tasks']}", size(v["raw_bytes"]), num(v["raw_tokens"]))
           for k, v in sorted(d["by_program"].items(), key=lambda x: -x[1]["raw_bytes"])))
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
    return lines


def stats(d):
    t, avg = d["totals"], d["averages"]
    lines = [f"Batches  {num(d['batches'])}  |  {counts(d['batch_states'])}",
             f"Tasks    {num(d['tasks'])}  |  {counts(d['task_states'])}"]
    if d["tasks"]:
        lines.extend(["", f"Batch wall time  {duration(t.get('batch_wall_seconds'))}  |  "
                      f"CPU  {num(t.get('cpu_ms'))} ms  |  Peak task  {size(d['max_task_peak_bytes'])}",
                      f"Mean run  {duration(avg['seconds'])}  |  Queue  {duration(avg['queue_seconds'])}  |  "
                      f"Delivery  {duration(avg['delivery_seconds'])}",
                      f"Output  {size(t.get('stdout_bytes', 0))} stdout  |  {size(t.get('stderr_bytes', 0))} stderr"])
        warnings(lines, t)
    table(lines, ("Group", "Batches", "Tasks", "Passed", "Active", "Uncollected", "Wall"),
          ((k, v["batches"], v["tasks"], v["succeeded"], v["active"], v["uncollected"],
            duration(v.get("wall_seconds"))) for k, v in d["groups"].items()))
    return lines


def warnings(lines, data):
    flags = {k: data[k] for k in ("uncollected", "truncated", "temp_retained", "temp_unverified") if data.get(k)}
    if flags:
        lines.append("Attention  " + counts(flags))


def listing(d):
    rows = d["batches"]
    lines = [f"Batches  {len(rows)} of {num(d['total'])}  (newest first)"]
    table(lines, ("Batch", "Project", "State", "Tasks", "Unacked", "Start UTC", "Wall"),
          ((b["batch"], b["project"] or "-", b["state"], b["total"], b["uncollected"],
            time.strftime("%m-%d %H:%M", time.gmtime(b["started"])) if b["started"] else "-",
            duration(b["wall_seconds"])) for b in rows))
    return lines


def usage(d):
    lines = [f"Total reduction  {num(d['delta']['total'])} tokens  ({pct(d['reduction_pct'])})",
             f"Duplicate responses ignored  {d['duplicates']}"]
    table(lines, ("Metric", "Baseline", "LTR", "Baseline - LTR"),
          ((k.replace("_", " "), num(d["baseline"][k]), num(d["ltr"][k]), num(v))
           for k, v in d["delta"].items()))
    return lines


def details(lines, data, indent="  "):
    for key, value in data.items():
        label = key
        if isinstance(value, dict):
            lines.append(indent + label)
            details(lines, value, indent + "  ")
        elif isinstance(value, list):
            lines.append(f"{indent}{label}  " + ", ".join(map(str, value)))
        elif value is not None:
            lines.append(f"{indent}{label}  {value}")


def workflow(d, recover):
    lines = ["Batch  " + d["batch"]]
    if "pid" in d:
        action = "Already registered" if d["duplicate"] else "Submitted"
        lines.append(f"{action}  |  Supervisor PID {d['pid']}")
    if d.get("timed_out"):
        lines.append("Wait timed out. Work continues in the background.")
    if d.get("drained"):
        lines.append("No active tasks or uncollected results in this selection.")
    if "state" in d:
        r = d["resources"]
        lines[0] += f"  /  {d['state']}  /  {quantity(d['total'], 'task')}"
        lines.append(counts(d["counts"]))
        lines.append(f"Wall  {duration(r['wall_seconds'])}  |  CPU  {num(r['cpu_ms'])} ms  |  "
                     f"Peak task  {size(r['max_task_peak_bytes'])}  |  Measured  {r['measured_tasks']}")
        if "collected_now" in d:
            lines.append(f"Collected now  {d['collected_now']}")
        warnings(lines, d)
        for k, v in d["verification"].items():
            lines.append(f"{k.replace('_', ' '):<17} {counts(v)}")
        if d["pending"]:
            lines.append("Pending (up to 8)  " + ", ".join(d["pending"]))
    elif "active" in d:
        lines.append("Active tasks remain in this selection." if d["active"]
                     else "No active tasks remain in this selection.")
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
                amount = size(info.pop(stream + "_bytes"))
                clipped = info.pop(stream + "_truncated", False)
                if recover or amount != "0 B" or clipped:
                    lines.append(f"  {stream}  {amount}" + ("  (truncated)" if clipped else ""))
                if not recover and task["state"] == "succeeded" and not clipped:
                    info.pop(stream + "_log", None)
        if not recover:
            for key in ("born", "ended", "received", "consumed"):
                info.pop(key, None)
        for key in ("ended", "received", "consumed"):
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


def text_report(lines):
    # Make internal Windows line endings explicit for byte and token accounting.
    sys.stdout.reconfigure(encoding="utf-8", newline="")
    return "\r\n".join(safe(line) for line in lines)


def render(args, data):
    if use_json(args):
        return json.dumps(data, separators=(",", ":"))
    cmd = args.command
    if cmd == "gain":
        lines = gain(data)
    elif cmd == "stats":
        lines = stats(data)
    elif cmd == "list":
        lines = listing(data)
    elif cmd == "usage":
        lines = usage(data)
    elif cmd == "logs":
        flags = [k for k in ("scan_limited", "more_lines", "clipped") if data[k]]
        lines = [f"{data['batch']} / {data['task']} / {data['stream']}  (untrusted, {size(data['file_bytes'])})"]
        if flags:
            lines.append("Partial excerpt  " + ", ".join(flags))
        excerpt = data["text"].replace("\r\n", "\n").removesuffix("\n")
        lines.extend(excerpt.split("\n") if data["text"] else ["(empty excerpt)"])
    elif cmd == "prune":
        action = "Preview only - eligible" if data["dry_run"] else "Deleted"
        lines = [f"{action}  {quantity(data['files'], 'log file')}  ({size(data['bytes'])})"]
    elif cmd == "validate":
        lines = [f"Valid plan  |  {quantity(data['tasks'], 'task')}  |  Parallel limit {data['parallel']}"]
        details(lines, data["inputs"])
    elif cmd == "init":
        status = "Installed" if data["installed"] else "Removed"
        if not data["changed"]:
            status = "Up to date" if data["installed"] else "Already absent"
        lines = [f"Global Codex instructions  /  {status}", *(data["changed"] or [data["path"]])]
    else:
        lines = workflow(data, cmd == "recover")
    if data.get("skipped"):
        lines.append("Skipped  " + counts(data["skipped"]))
    return text_report(lines)
