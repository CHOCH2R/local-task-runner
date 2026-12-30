"""Compare end-to-end CLI latency on the same Windows machine, with real workers."""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time


def invoke(source, cwd, args, expected=0, plan=None):
    env = dict(os.environ, LTR_HOME=str(cwd / "state"), TEMP=str(cwd), TMP=str(cwd))
    env.pop("LTR_RESOURCE_HOME", None)
    env.pop("PYTHONOPTIMIZE", None)
    cmd = [sys.executable, "-I", "-S", "-B", source / "runner.py", *args]
    payload = json.dumps(plan).encode() if plan else None
    start = time.perf_counter()
    p = subprocess.run(cmd, cwd=cwd, env=env, input=payload, capture_output=True, timeout=600)
    seconds = time.perf_counter() - start
    assert p.returncode == expected, (p.returncode, p.stderr, p.stdout[:500])
    return json.loads(p.stdout), round(seconds, 5)


def prepare(source, root):
    # A partitioned dataset. Each task consumes one slice and pins the full input.
    with (root / "corpus").open("xb") as out:
        for i in range(256):
            out.write(bytes([i]) * 1048576)
    tasks = []
    for i in range(256):
        code = (f"f=open('corpus','rb');f.seek({i}*1048576);"
                f"assert f.read(1048576)==bytes([{i}])*1048576")
        tasks.append(dict(id=f"part-{i}", argv=[sys.executable, "-S", "-B", "-c", code],
                          memory_mb=96, inputs=["corpus"]))
    report, _ = invoke(source, root, ["run", "parts", "-", "--brief"],
                       plan=dict(tasks=tasks, parallel=8))
    assert report["succeeded"] == report["collected_now"] == len(tasks)


def measure(case, source, root, batch):
    if case == "audit":
        report, elapsed = invoke(source, root, ["audit", "parts", "--strict"])
        audit, = report["batches"]
        assert audit["receipt"] == "verified" and audit["complete"] and not audit["issues"]
        assert audit["workers"] == {"exited": 256} and audit["files_checked"] == 768
    elif case == "summary":
        report, elapsed = invoke(source, root, ["summary", "parts", "--brief"])
        assert report["succeeded"] == 256 and report["seconds"] is not None
    elif case == "blocked":
        cmd = [sys.executable, "-S", "-B", "-c", "raise SystemExit(7)"]
        tasks = [dict(id="root", argv=cmd)]
        tasks.extend(dict(id=f"t{i}", argv=cmd, after=["root" if i < 128 else f"t{i-128}"])
                     for i in range(255))
        report, elapsed = invoke(source, root, ["run", batch, "-", "--brief"], 1, dict(tasks=tasks))
        assert report["counts"] == {"failed": 1, "blocked": 255} and report["collected_now"] == 256
        assert report["failures"][0]["id"] == "root" and report["failures"][0]["exit_code"] == 7
        saved = json.loads((root / "state" / ("b-" + batch) / "receipt.json").read_bytes())
        assert len(saved["tasks"]) == 256 and sum("pid" in t for t in saved["tasks"]) == 1
    else:
        report, elapsed = invoke(source, root, ["exec", batch, "--", sys.executable, "-S", "-B", "-c", "pass"])
        assert report["execution"] == "submitted" and report["succeeded"] == 1
    return elapsed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    args = parser.parse_args()
    if not __debug__:
        parser.error("assertions must be enabled")
    sources = (args.baseline.resolve(), Path(__file__).resolve().parents[1])
    root = Path(tempfile.mkdtemp(dir=args.work_dir.resolve(), prefix="commands-"))
    print(root, flush=True)
    prepare(sources[0], root)
    with (root / "results.jsonl").open("x") as log:
        for case in ("exec", "blocked", "summary", "audit"):
            samples = [[], []]
            for pair in range(3):
                for side in (pair % 2, 1 - pair % 2):
                    seconds = measure(case, sources[side], root, f"{case}-{pair}-{side}")
                    samples[side].append(seconds)
                    print(json.dumps(dict(case=case, pair=pair, side=side, seconds=seconds)), file=log, flush=True)
            before, after = map(statistics.median, samples)
            print(case, before, after, round(before / after, 2), flush=True)

    # A fresh audit must still detect changed bytes and map each finding to
    # the right task, including every reader of the same input.
    with (root / "corpus").open("r+b") as stream:
        stream.write(b"x")
    (root / "state/b-parts/t-part-17/stderr.log").write_bytes(b"changed")
    for source in sources:
        report, _ = invoke(source, root, ["audit", "parts", "--strict"], 1)
        audit, = report["batches"]
        issues = audit["issues"]
        assert not audit["complete"] and len(issues) == 257
        assert {i["task"] for i in issues if i["kind"] == "input"} == {f"part-{i}" for i in range(256)}
        assert [i["task"] for i in issues if i["kind"] == "stderr"] == ["part-17"]
        assert all(i["reason"] == "changed" for i in issues)
    print("Verified all 257 changes on both clients")
