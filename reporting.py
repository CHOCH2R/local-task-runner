"""Bounded task log delivery and opt-in comparison of exported model usage."""
from collections import Counter
import codecs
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
    if args.stream == "both":
        if args.max_tokens < 1024:
            raise ValueError("--stream both requires --max-tokens of at least 1024")
        streams = {s: excerpt(folder, args, task, s, limit, args.max_tokens // 2)
                   for s in ("stdout", "stderr")}
        return dict(streams=streams)
    return excerpt(folder, args, task, args.stream, limit, args.max_tokens)


def excerpt(folder, args, task, stream, limit, max_tokens):
    directory = folder / ("t-" + args.task)
    path = directory / (stream + ".log")
    try:
        entry = path.lstat()
    except FileNotFoundError:
        reason = "log missing or pruned" if task.get("pid") else "no process log was created"
        raise ValueError(f"{args.task} ({task['state']}): {reason}. Use recover {args.batch} {args.task}") from None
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
        bom = source.read(2) == b"\xff\xfe"
        encoding = args.encoding
        if encoding == "auto":
            encoding = "utf-16-le" if bom else "utf-8"
        offset = max(0, size - window) if tail else 0
        if encoding == "utf-16-le" and offset % 2:
            offset += 1
        width = 2 if encoding == "utf-16-le" else 1
        source.seek(max(0, offset - width))
        previous = source.read(width) if offset else b""
        partial = offset > (2 if bom and width == 2 else 0) and previous != "\n".encode(encoding)
        raw = source.read(window)
    if partial:
        # Discard the incomplete line before decoding any split code point.
        # A single very long line still needs a bounded excerpt.
        newline = "\n".encode(encoding)
        end = raw.find(newline)
        while end >= 0 and end % width:
            end = raw.find(newline, end + 1)
        if 0 <= end < len(raw) - width:
            raw = raw[end + width:]
        elif width == 2 and len(raw) >= 2 and 0xdc <= raw[1] <= 0xdf:
            raw = raw[2:]
        elif width == 1:
            # A clipped line may start inside a multibyte sequence.
            for skip in range(4 if encoding != "gbk" else 2):
                try:
                    raw[skip:].decode(encoding)
                except UnicodeDecodeError as exc:
                    if exc.start >= 4:
                        raw = raw[skip:]
                        break
                else:
                    raw = raw[skip:]
                    break
    decoder = codecs.getincrementaldecoder(encoding)
    try:
        decoded = decoder().decode(raw, final=tail or size <= window)
        loss = False
    except UnicodeDecodeError:
        decoded = decoder(errors="replace").decode(raw, final=tail or size <= window)
        loss = True
    if not offset:
        decoded = decoded.removeprefix("\ufeff")
    lines = decoded.splitlines(keepends=True)
    if size > window and len(lines) > 1:
        if not tail and not lines[-1].endswith(("\r", "\n")):
            lines.pop()
    if args.match is not None:
        lines = [line for line in lines if args.match in line]
    selected = lines[-limit:] if tail else lines[:limit]
    text = "".join(selected)
    data = dict(task=args.task, stream=stream, untrusted=True, file_bytes=size,
                scan_limited=size > window, more_lines=len(lines) > limit, clipped=False)
    truncated = task.get(stream + "_truncated")
    data["source_truncated"] = truncated
    if loss:
        data["decode_loss"] = True
    if loss or encoding != "utf-8":
        data["encoding"] = encoding
    if "\ufffd" in text:
        data["replacement_character"] = True
    if args.match is not None:
        data["filtered"] = True
    if task["ended"] is None:
        data["source_status"] = "unfinished"
    elif stream + "_log_error" in task:
        data["source_status"] = "log_error"
    elif truncated is None or (not truncated and task.get(stream + "_bytes") != size):
        data["source_status"] = "unknown"
    # UTF-8 JSON consumes at most one ordinary byte-level BPE token per byte.
    # Include the outer batch envelope, escaping, and the truncation indicator.
    envelope = dict(batch=args.batch, **data, text="")
    if hasattr(args, "query_line"):
        envelope = dict(line=args.query_line, exit_code=0, result=envelope)
    budget = max_tokens - (24 if args.stream == "both" else 0) - len(json.dumps(envelope, separators=(",", ":"), ensure_ascii=False).encode())
    if budget < 0:
        raise ValueError("increase --max-tokens to fit log metadata")

    def part(length):
        return text[len(text) - length:] if tail else text[:length]

    low, high = 0, min(len(text), budget)
    while low < high:
        mid = (low + high + 1) // 2
        if len(json.dumps(part(mid), ensure_ascii=False).encode()) - 2 <= budget:
            low = mid
        else:
            high = mid - 1
    data.update(text=part(low), clipped=low < len(text))
    if "\ufffd" not in data["text"]:
        data.pop("replacement_character", None)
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
