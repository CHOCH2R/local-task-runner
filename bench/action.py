"""The live agent's only interface. The external driver owns the workload."""
from pathlib import Path
import sys
import time

action = sys.argv[1]
if action not in ("start", "status", "log"):
    sys.exit("use start, status or log")
with Path("requests").open("a") as stream:
    print(action, file=stream)
if action == "start":
    Path("start").touch(exist_ok=False)
    if Path("blocking").exists():
        deadline = time.monotonic() + 610
        while not Path("response").exists() and time.monotonic() < deadline:
            time.sleep(0.1)
path = Path("error-log" if action == "log" else "response")
reply = path.read_text(encoding="utf8") if path.exists() else "pending"
with Path("reply-sizes").open("a") as stream:
    print(len(reply.encode()), file=stream)
print(reply)
