"""Reproducible, local Windows workloads. Run from a checkout with python -B."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import sqlite3
import subprocess
import sys
import tempfile
import time

import display
import winjob
from runner import VERSION
from token_meter import ENCODINGS, database_uri

HERE = Path(__file__).resolve().parent
PROFILES = {"short": 1, "wait": 30, "long": 600, "parallel": .1, "noisy": 0,
            "dag": .1, "recovery": 2}


def execute(directory, argv, interval):
    # Apply the same outer containment and resource accounting to both clients.
    directory.mkdir()
    task = dict(argv=argv, cwd=str(directory.parent), timeout=1200, memory_mb=4096)
    start = time.monotonic()
    job = winjob.Job(task, directory, 32 * winjob.MIB, "truncate", math.inf)
    wakes = 0
    try:
        while not winjob.wait([job.process], interval * 1000 if interval else winjob.INFINITE):
            wakes += 1
        job.begin_finish(None)
        stats = job.finish()
        while stats is None:
            time.sleep(.005)
            stats = job.finish()
        elapsed = time.monotonic() - start
        if (stats["exit_code"] or job.reason or job.problem or stats["stdout_truncated"]
                or stats["stderr_truncated"]):
            raise RuntimeError(f"benchmark failed, inspect {directory}")
    finally:
        job.close()
    return dict(seconds=round(elapsed, 4), cpu_ms=stats["cpu_ms"],
                peak_bytes=stats["peak_bytes"], client_timeouts=wakes)


def sample(root, profile, mode, interval):
    root.mkdir()
    os.environ["LTR_HOME"] = str(root / "state")
    os.environ.pop("LTR_RESOURCE_HOME", None)
    payload = root / "work.py"
    lines = 1000000 if profile == "noisy" else 1
    payload.write_text(f"import sys,time\ntime.sleep({PROFILES[profile]})\n"
                       f"sys.stdout.buffer.write(b'ok\\r\\n' * {lines})\n", encoding="ascii")
    expected = hashlib.sha256(b"ok\r\n" * lines).hexdigest()
    exe = sys.executable
    runner = [exe, "-B", str(HERE / "runner.py")]
    client = root / "client"
    if mode in ("powershell", "poll"):
        ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        os.environ["BENCH_PYTHON"] = exe
        argv = [str(ps), "-NoProfile", "-NonInteractive", "-Command",
                "& $env:BENCH_PYTHON -B .\\work.py\nexit $LASTEXITCODE"]
        out = execute(client, argv, interval if mode == "poll" else 0)
        logs = [client / "stdout.log"]
        out["response_bytes"] = logs[0].stat().st_size
    else:
        count = {"parallel": 32, "dag": 4}.get(profile, 1)
        tasks = [dict(id=f"t{i}", argv=[exe, "-B", str(payload)], memory_mb=96,
                      after=[f"t{i-1}"] if profile == "dag" and i else []) for i in range(count)]
        spec = root / "plan.json"
        spec.write_text(json.dumps(dict(tasks=tasks, parallel=count)), encoding="utf8")
        flags = [] if mode == "ltr" else ["--encoding", mode]
        batch = root / "state/b-trial"
        if profile == "recovery":
            # The submitter must outlive neither the workload nor the next client.
            start = time.monotonic()
            submission = subprocess.check_output(
                [*runner, "submit", "trial", str(spec), *flags], cwd=root, timeout=60)
            submit_seconds = time.monotonic() - start
            db = sqlite3.connect(database_uri(batch / "state.db"), uri=True)
            try:
                state = db.execute("SELECT state FROM task").fetchone()[0]
            finally:
                db.close()
            out = execute(client, [*runner, "run", "trial"], 0)
            out.update(state_before_rejoin=state,
                       supervisor_pid=json.loads(submission)["pid"], submit_response_bytes=len(submission),
                       submit_seconds=round(submit_seconds, 4))
        else:
            out = execute(client, [*runner, "run", "trial", str(spec), *flags], 0)
        summary = json.loads((client / "stdout.log").read_bytes())
        if profile == "recovery":
            if summary["execution"] not in ("rejoined", "replayed"):
                raise RuntimeError("unexpected recovery source")
            out.update(execution=summary["execution"], measurement_scope=summary["execution"] + "_client_only")
        if summary["counts"] != {"succeeded": count} or summary["collected_now"] != count:
            raise RuntimeError(f"unexpected task outcomes in {root}")
        logs = [batch / ("t-" + t["id"]) / "stdout.log" for t in tasks]
        def report(command):
            return json.loads(subprocess.check_output([*runner, command, "--batch", "trial"]
                              if command == "gain" else [*runner, command], cwd=root, timeout=60))
        gain = report("gain")
        if not gain["tracked_complete"]:
            raise RuntimeError(f"incomplete meter in {root}: {gain.get('token_errors')}")
        out.update(response_bytes=(client / "stdout.log").stat().st_size,
                   batch_response_bytes=gain["returned_bytes"], batch_saved_tokens=gain["saved_tokens"],
                   method=gain["method"], task_resources=summary["resources"],
                   pickup_seconds=report("stats")["averages"]["delivery_seconds"])
    for path in logs:
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise RuntimeError(f"output mismatch at {path}")
    out["retained_bytes"] = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    display.add_format(parser)
    parser.add_argument("--profile", choices=PROFILES, default="short")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument("--poll-seconds", type=int, default=10)
    parser.add_argument("--encoding", choices=ENCODINGS)
    parser.add_argument("--work-dir", type=Path, default=HERE / ".lab")
    args = parser.parse_args()
    if not (1 <= args.runs <= 100 and 0 <= args.warmup <= 10 and 1 <= args.poll_seconds <= 3600):
        parser.error("runs 1..100, warmup 0..10, poll-seconds 1..3600")
    args.work_dir.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="bench-", dir=args.work_dir.resolve()))
    modes = ["ltr"]
    if args.profile in ("short", "wait", "long", "noisy"):
        modes = ["powershell", "poll", *modes]
    if args.encoding:
        modes.append(args.encoding)
    results = {mode: [] for mode in modes}
    for i in range(args.warmup + args.runs):
        for mode in modes[i % len(modes):] + modes[:i % len(modes)]:
            row = sample(root / f"{i}-{mode}", args.profile, mode, args.poll_seconds)
            if i >= args.warmup:
                results[mode].append(row)
    percentiles = {}
    for mode, rows in results.items():
        times = sorted(r["seconds"] for r in rows)
        percentiles[mode] = {f"p{p}": times[math.ceil(p * len(times) / 100)-1] for p in (50, 95, 99)}
    report = dict(version=VERSION, python=platform.python_version(), os=platform.platform(),
                  profile=args.profile, warmup=args.warmup, runs=args.runs,
                  poll_seconds=args.poll_seconds, evidence=str(root), samples=results,
                  seconds=percentiles, model_requests=None)
    if display.use_json(args):
        print(json.dumps(report, separators=(",", ":")))
    else:
        lines = [f"Benchmark  /  {args.profile}  /  {args.runs} runs, {args.warmup} warmup",
                 f"LTR {VERSION}  |  Python {report['python']}  |  {report['os']}"]
        display.table(lines, ("Mode", "p50 (s)", "p95 (s)", "p99 (s)"),
                      ((mode, *values.values()) for mode, values in percentiles.items()))
        print(display.text_report([*lines, "", f"Evidence  {root}"]), end="\r\n")


if __name__ == "__main__":
    main()
