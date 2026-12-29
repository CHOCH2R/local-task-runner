"""Deterministic worker. Write independent on-disk witnesses for the scorer."""
import json
from pathlib import Path
import sys
import time

key, mode, delay, lines = sys.argv[1:]
with Path(key + ".start").open("a") as stream:
    print(time.monotonic_ns(), file=stream)
time.sleep(float(delay))
sys.stdout.buffer.write((key + " processed\r\n").encode() * int(lines))
if mode == "error":
    print("record rejected: E417", file=sys.stderr)
else:
    if mode != "missing":
        Path(key + ".out").write_bytes((key + " complete").encode())
    result = dict(status="success", checks={"ready": mode != "bad"})
    Path(key + ".json").write_text(json.dumps(result), encoding="utf8")
Path(key + ".end").write_text(str(time.monotonic_ns()), encoding="ascii")
sys.exit(7 if mode == "error" else 0)
