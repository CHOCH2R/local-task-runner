"""Measure one scheduling pass with identical requests for a busy shared slot."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def sample(source, root):
    sys.path.insert(0, str(source))
    from coordination import Pool
    needs = {"resource/license": 1}
    holder, waiting = (Pool(root / key, needs, root) for key in ("holder", "waiting"))
    for width in (32, 128, 256):
        assert holder.acquire("owner", needs)
        if hasattr(waiting, "begin_round"):
            waiting.begin_round()
        start = time.perf_counter()
        for i in range(width):
            assert not waiting.acquire(str(i), needs)
        seconds = time.perf_counter() - start
        # A denial must not starve other dimensions or survive a new round.
        assert waiting.acquire("different", {"lock/device": 1})
        waiting.release("different")
        holder.release("owner")
        if hasattr(waiting, "waiting"):
            later = Pool(root / "later", needs, root)
            assert not later.acquire("new", needs)  # A late arrival tries first after release.
            later.close()
        if hasattr(waiting, "begin_round"):
            waiting.begin_round()
        assert waiting.acquire("0", needs)  # The oldest waiting task has priority.
        waiting.release("0")
        print(json.dumps(dict(width=width, seconds=seconds)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--work-dir", required=True, type=Path)
    parser.add_argument("--sample", action="store_true")
    args = parser.parse_args()
    if args.sample:
        sample(args.baseline.resolve(), args.work_dir)
    else:
        root = Path(tempfile.mkdtemp(dir=args.work_dir.resolve(), prefix="capacity-"))
        print(root, flush=True)
        sources = (args.baseline.resolve(), Path(__file__).resolve().parents[1])
        for run in range(3):
            for side in (run % 2, 1 - run % 2):
                raw = subprocess.check_output([sys.executable, "-I", "-S", "-B", __file__,
                                               "--baseline", sources[side], "--sample", "--work-dir", root])
                with (root / "results.jsonl").open("a") as out:
                    for line in raw.splitlines():
                        print(json.dumps(dict(json.loads(line), side=side, run=run)), file=out)
