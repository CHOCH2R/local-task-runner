"""Measure installed CLI cold calls separately from startup amortization."""
import argparse
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
import time

from choice import stage


def compare(root, baseline, count):
    env = dict(os.environ, LTR_HOME=str(root / "state"), TEMP=str(root), TMP=str(root))
    env.pop("LTR_RESOURCE_HOME", None)
    sources = (baseline, Path(__file__).resolve().parents[1])
    clients = []
    versions = {}
    schemas = {}
    for side, source in enumerate(sources):
        target = root / str(side)
        text = (source / "runner.py").read_text(encoding="utf-8")
        version, = re.findall(r'^VERSION = "([^"]+)"$', text, re.MULTILINE)
        versions[side] = f"ltr {version}\r\n".encode()
        schemas[side] = subprocess.check_output(
            [sys.executable, "-I", "-S", "-B", source / "runner.py", "schema", "plan"],
            cwd=root, env=env, timeout=60)
        stage(target, source)
        clients.append(target / "tool/bin/ltr.exe")

    def call(side, argv, payload=None, code=0):
        p = subprocess.run([clients[side], *argv], env=env, cwd=root, input=payload,
                           capture_output=True, timeout=60)
        assert p.returncode == code, (argv, p.returncode, p.stderr[:500])
        return p.stderr if code and not payload else p.stdout

    worker = [sys.executable, "-S", "-B", "-c", "print(123)"]
    (root / "plan.json").write_text(json.dumps(dict(tasks=[dict(id="one", argv=worker)])))
    call(0, ["exec", "fixture", "--", *worker])
    cases = ["--version", "--home", "host", "schema plan", "validate plan.json --brief",
             "summary fixture --brief", "logs fixture main", "exec"]
    requests = []
    for i in range(count):
        path = f"result-{i}.json"
        checks = {f"check{j}": True for j in range(1 + i % 9)}
        if i % 16 == 7:
            checks["check0"] = False
        (root / path).write_text(json.dumps(dict(status="success", checks=checks, metrics=dict(index=i))))
        requests.append(["validate-result", path])

    # Failure diagnostics evolve independently of the plan schema. Verify
    # each installed client's diagnostic against its corresponding source.
    failures = {}
    for side, source in enumerate(sources):
        p = subprocess.run([sys.executable, "-I", "-S", "-B", source / "runner.py", *requests[7]],
                           cwd=root, env=env, capture_output=True, timeout=60)
        assert p.returncode == 1 and json.loads(p.stderr)["error"] == "CheckFailure"
        failures[side] = json.loads(p.stderr)["message"]
    assert failures[1] == "result check failed: check0"

    def reports(side):
        if side:
            data = b"".join(json.dumps(request).encode() + b"\n" for request in requests)
            return list(map(json.loads, call(side, ["query"], data, code=1).splitlines()))
        return [json.loads(call(0, request, code=int(i % 16 == 7))) for i, request in enumerate(requests)]

    with (root / "results.jsonl").open("x") as log:
        for case in cases + ["reports"]:
            timings = [[], []]
            for pair in range(3 if case == "reports" else 5):
                replies = {}
                for side in (pair % 2, 1 - pair % 2):
                    start = time.perf_counter()
                    if case == "reports":
                        result = reports(side)
                    elif case == "exec":
                        result = json.loads(call(side, ["exec", f"job-{side}-{pair}", "--", *worker]))
                    else:
                        result = call(side, case.split())
                    seconds = round(time.perf_counter() - start, 5)
                    if case == "reports":
                        assert len(result) == count
                        for i, item in enumerate(result):
                            if i % 16 == 7:
                                assert item["error"] == "CheckFailure"
                                assert item.pop("message") == failures[side]
                                if side:
                                    assert item.pop("line") == i + 1
                            else:
                                assert item["valid"] and item["checks"] == 1 + i % 9
                    elif case == "exec":
                        assert result["execution"] == "submitted" and result["succeeded"] == 1
                        result = result["state"]
                    replies[side] = result
                    timings[side].append(seconds)
                    print(json.dumps(dict(case=case, pair=pair, side=side, seconds=seconds,
                                          requests=count if case == "reports" else 1)), file=log, flush=True)
                if case == "--version":
                    assert replies == versions, (replies, versions)
                elif case == "host":
                    for side, reply in replies.items():
                        expected = subprocess.check_output([sys.executable, "-I", "-S", "-B",
                                                            sources[side] / "runner.py", "host"],
                                                           cwd=root, env=env, timeout=60)
                        assert reply == expected
                    a, b = map(json.loads, (replies[0], replies[1]))
                    assert a["host_job"] == b["host_job"] and a["background_survival"] == b["background_survival"]
                elif case == "summary fixture --brief":
                    a, b = map(json.loads, (replies[0], replies[1]))
                    assert b.pop("acceptance") == "not_configured"
                    assert a == b, (a, b)
                elif case == "schema plan":
                    assert replies == schemas
                    old, new = (json.loads(schemas[i]) for i in (0, 1))
                    additions = {"fields": {"parameters"}, "task_fields": {
                        "conditions", "input_manifests", "reserve_memory_mb", "shards", "stall_warn", "watch",
                        "workload", "retry_of", "process_audit", "priority", "deadline", "estimated_seconds",
                        "min_host_free_mb", "min_disk_free_mb", "watch_dirs"}}
                    for key, extra in additions.items():
                        assert set(old[key]).isdisjoint(extra) and set(new[key]) == set(old[key]) | extra
                    for key in ("required", "task_required", "example"):
                        assert old[key] == new[key], key
                    assert set(new["task_rules"]) == set(new["task_fields"])
                    assert set(new["batch_rules"]) == set(new["fields"])
                else:
                    assert replies[0] == replies[1], case
            a, b = map(statistics.median, timings)
            print(case, a, b, round(a / b, 2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--reports", type=int, default=256)
    args = parser.parse_args()
    if not __debug__ or not 8 <= args.reports <= 4096:
        parser.error("enable assertions and use 8..4096 reports")
    work = Path(tempfile.mkdtemp(dir=args.work_dir.resolve(), prefix="startup-"))
    print(work, flush=True)
    compare(work, args.baseline.resolve(), args.reports)
