"""Compare Windows notification paths locally. No model calls or host-specific APIs."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


RUNNER = Path(__file__).resolve().parents[1] / "runner.py"


def sample(mode, folder, duration):
    folder.mkdir()
    env = dict(os.environ, LTR_HOME=str(folder / "state"))
    env.pop("LTR_RESOURCE_HOME", None)
    tasks = []
    for key, delay, code in [("early", 1, 7), ("other", duration, 0)]:
        script = (f"import time,pathlib; time.sleep({delay}); "
                  f"pathlib.Path('{key}').open('x').write(str(time.perf_counter())); raise SystemExit({code})")
        tasks.append(dict(id=key, argv=[sys.executable, "-S", "-B", "-c", script], timeout=duration + 30))
    (folder / "plan.json").write_text(json.dumps(dict(tasks=tasks)))
    events = queries = 0
    observed = None
    start = time.perf_counter()

    def command(*args, expected=0):
        p = subprocess.run([sys.executable, "-S", "-B", RUNNER, *args], cwd=folder, env=env,
                           stdout=subprocess.PIPE, timeout=duration + 60)
        assert p.returncode == expected, (args, p.returncode, p.stdout)
        return json.loads(p.stdout)

    if mode.startswith("ltr"):
        seen = set()
        if mode == "ltr-events":
            result = command("submit", "sample", "plan.json", "--wait", "--merge-ms", "0")
            while True:
                events += 1
                for task in result["tasks"]:
                    assert task["id"] not in seen
                    seen.add(task["id"])
                    if task["id"] == "early":
                        assert task["exit_code"] == 7
                        observed = time.perf_counter()
                ids = [t["id"] for t in result["tasks"]]
                ack = command("collect", "sample", *ids)
                assert [t["id"] for t in ack["tasks"] if t["new"]] == ids
                if not result["active"]:
                    break
                result = command("wait_any", "sample", "--merge-ms", "0")
        else:
            result = command("run", "sample", "plan.json", "--brief", expected=1)
            assert result["failures"][0]["exit_code"] == 7 and result["collected_now"] == 2
            events = 1
            observed = time.perf_counter()
    else:
        with ThreadPoolExecutor(2) as workers:
            jobs = {workers.submit(subprocess.run, t["argv"], cwd=folder, env=env,
                                   timeout=duration + 30): t["id"] for t in tasks}
            if mode == "poll":
                while True:
                    queries += 1
                    if observed is None and any(j.done() and k == "early" for j, k in jobs.items()):
                        observed = time.perf_counter()
                    if all(j.done() for j in jobs):
                        break
                    time.sleep(2)
            for job in as_completed(jobs):
                early = jobs[job] == "early"
                assert job.result().returncode == (7 if early else 0)
                if mode == "native-events":
                    events += 1
                    if early:
                        observed = time.perf_counter()
            if mode == "barrier":
                events = 1
                observed = time.perf_counter()
    end = time.perf_counter()
    if mode.startswith("ltr"):
        rows = command("recover", "sample")["tasks"]
        assert len(rows) == 2 and all(t["consumed"] for t in rows)
        assert {t["id"]: (t["state"], t["exit_code"]) for t in rows} == {
            "early": ("failed", 7), "other": ("succeeded", 0)}
        if mode == "ltr-events":
            assert seen == {"early", "other"}
    failure = float((folder / "early").read_text())
    assert (folder / "other").is_file() and observed >= failure
    return dict(mode=mode, seconds=round(end - start, 3), first_error_delay=round(observed - failure, 3),
                status_queries=queries, completion_events=events)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", required=True, type=Path)
    parser.add_argument("--seconds", type=int, default=30)
    args = parser.parse_args()
    if not 5 <= args.seconds <= 3600:
        parser.error("use 5..3600 seconds")
    root = Path(tempfile.mkdtemp(dir=args.work_dir.resolve(), prefix="decisions-"))
    print(root, flush=True)
    for mode in ("poll", "barrier", "native-events", "ltr-barrier", "ltr-events"):
        result = json.dumps(sample(mode, root / mode, args.seconds))
        with (root / "samples.jsonl").open("a") as out:
            print(result, file=out)
        print(result, flush=True)
