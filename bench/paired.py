"""Pair a source checkout with a baseline in fresh, private Windows directories."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, type=Path, help="directory containing the older runner.py")
    parser.add_argument("--work-dir", required=True, type=Path)
    parser.add_argument("--runs", default=5, type=int)
    parser.add_argument("--tasks", default=64, type=int, choices=range(1,257), metavar="N")
    parser.add_argument("--reports", default=0, type=int, choices=range(257), metavar="N")
    args = parser.parse_args()
    if not 1 <= args.runs <= 30:
        parser.error("use 1..30 runs")
    sources = [args.baseline.resolve(), Path(__file__).resolve().parents[1]]
    root = Path(tempfile.mkdtemp(dir=args.work_dir.resolve(), prefix="paired-"))
    env = dict(os.environ, TEMP=str(root), TMP=str(root))
    env.pop("LTR_RESOURCE_HOME", None)
    shared = root / "shared.dat"
    shared.write_bytes(bytes(range(256)) * 131072)
    digest = hashlib.sha256(shared.read_bytes()).hexdigest()
    cmd = [sys.executable, "-S", "-B", "-c", "print(123)"]
    tasks = [dict(id=f"t{i}", argv=cmd, inputs=[shared.name]) for i in range(args.tasks)]
    tasks[-1].update(result="fresh.json", required_checks=["ok"])
    (root / "shared.json").write_text(json.dumps(dict(tasks=tasks)))
    (root / "output.json").write_text('{"status":"success","checks":{"ok":true}}')
    (root / "short.json").write_text(json.dumps(dict(tasks=[dict(id=f"t{i}", argv=cmd) for i in range(4)])))
    cases = {
        "version": ["--version"],
        "shared_input_validate": ["validate", "shared.json"],
        "target_report": ["validate-result", "output.json", "--plan", "shared.json", "--task", tasks[-1]["id"]],
        "short_batch": ["run", "short", "short.json", "--brief"],
    }
    if args.reports:
        reports = [dict(id=f"r{i}", argv=cmd, result=f"r{i}.json", required_checks=["ok"])
                   for i in range(args.reports)]
        (root / "reports.json").write_text(json.dumps(dict(tasks=reports)))
        for item in reports:
            (root / item["result"]).write_bytes((root / "output.json").read_bytes())
        cases["all_reports"] = ["validate-result", "--plan", "reports.json", "--all"]
    rows = []
    print(root, flush=True)
    for n in range(args.runs + 1):
        for case, argv in cases.items():
            for side in (n % 2, 1 - n % 2):
                env["LTR_HOME"] = str(root / f"home-{side}-{n}")
                start = time.perf_counter()
                cli = [sys.executable, "-S", "-B", sources[side] / "runner.py"]
                if case == "all_reports" and side == 0:
                    for item in reports:
                        raw = subprocess.check_output([*cli, "validate-result", item["result"], "--plan",
                                                       "reports.json", "--task", item["id"]],
                                                      cwd=root, env=env, timeout=120)
                        assert json.loads(raw)["checks"] == 1
                else:
                    raw = subprocess.check_output([*cli, *argv], cwd=root, env=env, timeout=120)
                seconds = time.perf_counter() - start
                if case != "version":
                    result = json.loads(raw)
                    if case == "shared_input_validate":
                        assert result["inputs"] == {t["id"]: {shared.name: digest} for t in tasks}
                    elif case == "all_reports":
                        assert result["valid"] and (side == 0 or result["checks"] == result["reports"] == args.reports)
                    elif case == "target_report":
                        assert result["valid"] and result["checks"] == 1
                    else:
                        assert result["state"] == "succeeded" and result["collected_now"] == 4
                else:
                    assert raw.startswith(b"ltr ")
                rows.append(dict(case=case, side=side, run=n, seconds=seconds))
                (root / "samples.json").write_text(json.dumps(rows, indent=2))
    for case in cases:
        a, b = [statistics.median(row["seconds"] for row in rows
                                  if row["run"] and row["side"] == side and row["case"] == case)
                for side in (0, 1)]
        print(f"{case} {a:.4f}s -> {b:.4f}s ({a/b:.2f}x)")


if __name__ == "__main__":
    main()
