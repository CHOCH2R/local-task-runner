"""Compare ranked task metrics on a real Windows ledger with shared input files."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def trial(old, new, root, runs, mixed):
    env = dict(os.environ, LTR_HOME=str(root / "state"), TEMP=str(root), TMP=str(root))
    env.pop("LTR_RESOURCE_HOME", None)
    files = [f"rtl_{i}.sv" for i in range(137)]
    for file in files:
        (root / file).write_text("module x; endmodule\n" * 16, encoding="ascii")

    def cli(source, *args, payload=None):
        command = [sys.executable, "-I", "-S", "-B", source / "runner.py", *args]
        proc = subprocess.run(command, env=env, cwd=root, input=payload, capture_output=True, timeout=180)
        if proc.returncode not in (0, 1 if mixed and args[0] == "run" else 0):
            raise RuntimeError(proc.stderr or proc.stdout)
        return proc.stdout

    tasks = []
    for i in range(128):
        passed = not mixed or i % 2 == 0
        report = json.dumps(dict(status="success" if passed else "failed",
                                 checks=dict(timing=passed), metrics=dict(wns=i)))
        code = f"open('r{i}.json','x').write({report!r})"
        tasks.append(dict(id=f"t{i}", argv=[sys.executable, "-I", "-S", "-B", "-c", code],
                          inputs=files, memory_mb=256, result=f"r{i}.json", required_checks=["timing"]))
    plan = json.dumps(dict(project="bench", parallel=6, tasks=tasks)).encode()
    setup = json.loads(cli(old, "run", "many", "-", "--brief", payload=plan))
    assert setup["checks_passed"] == (64 if mixed else 128)
    requests = [["recover", "many", t["id"], "--results"] for t in tasks]
    methods = ["recover", "query", "compare"]
    if not mixed:
        methods.insert(2, "summary")
    for run in range(runs):
        for method in methods[::(-1)**run]:
            start = time.perf_counter()
            if method == "compare":
                raw = cli(new, "compare", "--project", "bench", "--sort", "wns", "--limit", "128")
                ranked = [(r["task"], r["metrics"]["wns"]) for r in json.loads(raw)["rows"]]
            else:
                if method == "summary":
                    raw = cli(old, "summary", "many", "--results")
                    results = json.loads(raw)["results"]
                else:
                    if method == "query":
                        raw = cli(old, "query", payload=b"".join(json.dumps(q).encode() + b"\n" for q in requests))
                    else:
                        raw = b"".join(cli(old, *q) for q in requests)
                    records = [json.loads(line)["tasks"][0] for line in raw.splitlines()]
                    results = {t["id"]: t["result"] for t in records}
                ranked = sorted(((k, v["metrics"]["wns"]) for k, v in results.items()), key=lambda p: -p[1])
            elapsed = time.perf_counter() - start
            assert ranked == [(f"t{i}", i) for i in reversed(range(128))]
            print(json.dumps(dict(mode=method, mixed=mixed, run=run, seconds=elapsed, bytes=len(raw))), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--mixed", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=args.work_dir.resolve()) as tmp:
        trial(args.baseline.resolve(), Path(__file__).resolve().parents[1], Path(tmp), args.runs, args.mixed)
