"""Bounded task log delivery and opt-in comparison of exported model usage."""
from collections import Counter
import json
import os
import stat

from history import linked


def logs(folder, args, task):
    if not 512 <= args.max_tokens <= 65536:
        raise ValueError("--max-tokens must be 512..65536")
    limit = args.head if args.head is not None else args.tail
    limit = 50 if limit is None else limit
    if not 1 <= limit <= 10000:
        raise ValueError("expected 1..10000 lines")
    stream = "stderr" if args.stderr else "stdout"
    directory = folder / ("t-" + args.task)
    path = directory / (stream + ".log")
    entry = path.lstat()
    if (linked(directory) or linked(path) or not stat.S_ISREG(entry.st_mode)
            or entry.st_nlink != 1):
        raise ValueError("expected a regular task log")
    # Bound the search window even for a very long line with no newline.
    window = 4 * 1024 * 1024
    tail = args.head is None
    with path.open("rb") as source:
        finfo = os.fstat(source.fileno())
        if not stat.S_ISREG(finfo.st_mode) or finfo.st_nlink != 1 or not os.path.samestat(entry, finfo):
            raise ValueError("expected a regular task log")
        size = finfo.st_size
        offset = max(0, size - window) if tail else 0
        source.seek(offset)
        raw = source.read(min(size, window))
    decoded = raw.decode("utf-8", errors="replace")
    lines = decoded.splitlines(keepends=True)
    if args.match is not None:
        lines = [line for line in lines if args.match in line]
    selected = lines[-limit:] if tail else lines[:limit]
    text = "".join(selected)
    data = dict(task=args.task, stream=stream, untrusted=True, file_bytes=size,
                scan_limited=size > window, more_lines=len(lines) > limit, clipped=False)
    truncated = task.get(stream + "_truncated")
    data["source_truncated"] = truncated
    if "\ufffd" in decoded:
        data["replacement_character"] = True
    if args.match is not None:
        data["filtered"] = True
    if task["ended"] is None:
        data["source_status"] = "unfinished"
    elif stream + "_log_error" in task:
        data["source_status"] = "log_error"
    elif truncated is None or (not truncated and task.get(stream + "_bytes") != size):
        data["source_status"] = "unknown"
    # ASCII JSON consumes at most one ordinary byte-level BPE token per byte.
    # Include the outer batch envelope, escaping, and the truncation indicator.
    budget = args.max_tokens - len(json.dumps(dict(batch=args.batch, **data, text=""),
                                              separators=(",", ":")))
    def part(length):
        return text[len(text) - length:] if tail else text[:length]

    low, high = 0, min(len(text), budget)
    while low < high:
        mid = (low + high + 1) // 2
        if len(json.dumps(part(mid))) - 2 <= budget:
            low = mid
        else:
            high = mid - 1
    data.update(text=part(low), clipped=low < len(text))
    return data


def usage(path, unique_fields):
    """Accept only explicitly attributed, per-response deltas, never cumulative events."""
    seen = {}
    groups = {"baseline": Counter(), "ltr": Counter()}
    duplicates = 0
    with path.open(encoding="utf-8-sig") as source:
        for n, line in enumerate(source, 1):
            if not line.strip():
                continue
            row = json.loads(line, object_pairs_hook=unique_fields)
            fields = {"variant", "response_id", "input_tokens", "cached_input_tokens", "output_tokens"}
            if not isinstance(row, dict) or row.keys() != fields:
                raise ValueError(f"expected normalized response counters on line {n}")
            rid, variant = row["response_id"], row["variant"]
            if not isinstance(rid, str) or not rid.strip() or variant not in groups:
                raise ValueError(f"invalid response ID or variant on line {n}")
            if any(type(row[k]) is not int or row[k] < 0 for k in fields - {"variant", "response_id"}):
                raise ValueError(f"invalid counters on line {n}")
            if rid in seen:
                if row != seen[rid]:
                    raise ValueError(f"conflicting duplicate response on line {n}")
                duplicates += 1
                continue
            seen[rid] = row
            total, cached, output = row["input_tokens"], row["cached_input_tokens"], row["output_tokens"]
            if total < cached:
                raise ValueError(f"cached tokens exceed input on line {n}")
            groups[variant].update(responses=1, uncached_input=total-cached, cached_input=cached,
                                   output=output, total=total+output)
    if not all(groups.values()):
        raise ValueError("provide both baseline and ltr responses")
    before, after = groups.values()
    delta = {k: before[k] - after[k] for k in before}
    return dict(groups, duplicates=duplicates, delta=delta,
                reduction_pct=round(100 * delta["total"] / before["total"], 2) if before["total"] else None)
