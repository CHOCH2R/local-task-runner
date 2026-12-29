"""Disconnect the waiting client twice during a long, real data transformation."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from compare import REPO, prepare, private_batch, verify, winjob


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--shard-rows", type=int, default=60_000_000)
    args = parser.parse_args()
    if args.shard_rows <= 0:
        parser.error("expected a positive row count")
    args.work_dir.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(dir=args.work_dir.resolve(), prefix="reconnect-"))
    print("Private evidence", root, flush=True)
    tasks = prepare(root, "publish", shard_rows=args.shard_rows)
    env = dict(os.environ, LTR_HOME=str(root / "state"))
    env.pop("LTR_RESOURCE_HOME", None)
    cli = [sys._base_executable, "-B", REPO / "runner.py"]
    options = dict(cwd=root, env=env, stdin=subprocess.DEVNULL)
    run = [*cli, "run", "trial", "--brief"]
    identities = {}
    with private_batch(root, env):
        for stage, pair in enumerate((("w0", "w1"), ("w2", "w3"))):
            argv = run if stage else [*cli, "run", "trial", "plan.json", "--brief"]
            # Only the client created here is terminated. The supervisor and workers continue.
            with (root / f"client{stage}.log").open("xb") as out, subprocess.Popen(
                    argv, **options, stdout=out, stderr=subprocess.STDOUT) as client:
                try:
                    deadline = time.monotonic() + 1000
                    while not all((root / (k + ".start")).exists() for k in pair):
                        if client.poll() is not None or time.monotonic() >= deadline:
                            raise RuntimeError("stage did not start while the client was connected")
                        time.sleep(.2)
                    if client.poll() is not None:
                        raise RuntimeError("client returned before forced disconnect")
                finally:
                    if client.poll() is None:
                        client.kill()
                    client.wait(timeout=15)
            raw = subprocess.check_output([*cli, "recover", "trial", *pair], **options, timeout=30)
            (root / f"workers{stage}.json").write_bytes(raw)
            workers = json.loads(raw)["tasks"]
            if {t["id"] for t in workers if t["state"] == "running"
                    and winjob.identity(t["pid"]) == t["born"]} != set(pair):
                raise RuntimeError("no live pair after disconnect, increase shard size")
            identities.update({t["id"]: (t["pid"], t["born"]) for t in workers})

        response = subprocess.check_output(run, **options, timeout=1200)
    (root / "joined.json").write_bytes(response)
    report = json.loads(response)
    receipt = json.loads((root / "state/b-trial/receipt.json").read_bytes())
    final = {t["id"]: (t["pid"], t["born"]) for t in receipt["tasks"]}
    if not identities.items() <= final.items() or report["collected_now"] != len(tasks):
        raise RuntimeError("identity or collection mismatch")
    audit = json.loads(subprocess.check_output([*cli, "audit", "trial"], **options, timeout=120))["batches"][0]
    result = verify(root, "publish", "ltr", report, 0, tasks, shard_rows=args.shard_rows)
    if not result["work_ok"] or not audit["complete"] or audit["workers"] != {"exited": len(tasks)}:
        raise RuntimeError("independent checks or evidence audit failed")
    result.update(rows=2 * args.shard_rows, disconnects=2, identities_preserved=len(identities),
                  verified=report["verified"], files_checked=audit["files_checked"])
    (root / "result.json").write_text(json.dumps(result))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
