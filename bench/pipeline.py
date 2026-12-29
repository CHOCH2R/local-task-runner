"""Two gzip shards, independent validators, consolidation and publication."""
import gzip
import json
from pathlib import Path
import sys
import time


def run(key, mode, n):
    part = int(key[1:]) % 2
    target = Path(key + ".out")
    if key in ("w0", "w1"):
        with gzip.open(target, "wt", encoding="ascii", newline="") as out:
            for i in range(n):
                # Keep the row count unchanged. Only one validator should reject its input.
                if mode == "reject" and part == 1 and i == n // 2:
                    i -= 1
                out.write(f"{i},{2 * i + part}\n")
        return True
    if key in ("w2", "w3"):
        count = total = 0
        mismatch = None
        with gzip.open(f"w{part}.out", "rt", encoding="ascii") as source:
            for line in source:
                index, value = map(int, line.split(","))
                if mismatch is None and (index != count or value != 2 * count + part):
                    mismatch = count
                count += 1
                total += value
        target.write_text(json.dumps([count, total]))
        if mismatch is not None or count != n:
            print(f"sequence mismatch at row {mismatch}", file=sys.stderr)
            return False
    elif key == "w4":
        stats = [json.loads(Path(name).read_text()) for name in ("w2.out", "w3.out")]
        target.write_text(json.dumps(list(map(sum, zip(*stats)))))
    else:
        rows, total = json.loads(Path("w4.out").read_text())
        target.write_text(json.dumps(dict(rows=rows, total=total)))
        print(f"published {rows} rows, sum {total}", file=sys.stderr)
    return True


if __name__ == "__main__":
    key, mode, count = sys.argv[1:]
    with Path(key + ".start").open("a") as stream:
        print(time.monotonic_ns(), file=stream)
    ready = run(key, mode, int(count))
    Path(key + ".json").write_text(json.dumps(dict(status="success", checks=dict(ready=ready))))
    Path(key + ".end").write_text(str(time.monotonic_ns()))
