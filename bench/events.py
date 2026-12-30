"""Paired event delivery with independent ledger, artifact and outcome checks."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from token_meter import database_uri


def measure(folder, runner, compact, inputs, failed):
    folder.mkdir()
    expected = {}
    for i in range(inputs):
        file = folder / f"module{i:04d}.txt"
        file.write_bytes(str(i).encode())
        expected[file.name] = hashlib.sha256(file.read_bytes()).hexdigest()
    env = dict(os.environ, LTR_HOME=str(folder / "state"), TEMP=str(folder), TMP=str(folder))
    env.pop("LTR_RESOURCE_HOME", None)
    script = ("from pathlib import Path;import json;"
              "Path('witness').open('x').write('once');"
              f"json.dump(dict(status='success', checks=dict(ready={not failed})),open('result.json','x'))")
    plan = dict(tasks=[dict(id="check", inputs=list(expected), result="result.json",
                            required_checks=["ready"], argv=[sys.executable, "-S", "-B", "-c", script])])
    (folder / "plan.json").write_text(json.dumps(plan))
    replies = []

    def call(*args):
        raw = subprocess.check_output([sys.executable, "-S", "-B", runner, *args],
                                      cwd=folder, env=env, timeout=60)
        replies.append(raw.rstrip(b"\r\n"))
        return json.loads(raw)["tasks"][0]

    start = time.perf_counter()
    flags = ["--brief", "--collect"] if compact else []
    event = call("submit", "probe", "plan.json", "--wait", *flags)
    ack = event if compact else call("collect", "probe", "check")
    seconds = time.perf_counter() - start
    assert ack["new"] and ack["id"] == event["id"] == "check"
    rejection = "check_failed" if compact else "invalid_result"
    assert ack["state"] == event["state"] == (rejection if failed else "succeeded")
    assert event["verification"]["business_checks"] == ("failed" if failed else "passed")
    if failed:
        assert event["error"] == ("result check failed: ready" if compact else "result check failed")
    assert (folder / "witness").read_bytes() == b"once"
    db = sqlite3.connect(database_uri(folder / "state/b-probe/state.db"), uri=True)
    try:
        hashes, consumed, detail = db.execute("SELECT input_hashes,consumed,detail FROM task").fetchone()
        assert consumed and json.loads(hashes) == expected
        assert json.loads(detail)["result_sha256"] == hashlib.sha256((folder / "result.json").read_bytes()).hexdigest()
    finally:
        db.close()
    (folder / "replies.jsonl").write_bytes(b"\n".join(replies))
    return dict(inputs=inputs, failed=failed, seconds=round(seconds, 4),
                calls=len(replies), reply_bytes=sum(map(len, replies)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.runs <= 30:
        parser.error("use 1..30 runs")
    root = Path(tempfile.mkdtemp(dir=args.work_dir.resolve(), prefix="events-"))
    print(root, flush=True)
    rows = []
    for inputs, failed in [(1, False), (128, False), (128, True)]:
        for i in range(args.runs):
            for side in (i % 2, 1 - i % 2):
                source = Path(__file__).resolve().parents[1] if side else args.baseline.resolve()
                row = measure(root / str(len(rows)), source / "runner.py", side, inputs, failed)
                rows.append(dict(row, run=i, side=side))
                with (root / "results.jsonl").open("a") as out:
                    print(json.dumps(rows[-1]), file=out)
        for field in ("reply_bytes", "seconds"):
            a, b = (statistics.median(r[field] for r in rows if r["side"] == side
                                      and r["inputs"] == inputs and r["failed"] == failed) for side in (0, 1))
            print(inputs, failed, field, a, b, round(a / b, 2), flush=True)
