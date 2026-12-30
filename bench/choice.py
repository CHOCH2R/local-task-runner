"""Opt-in agent planning trial. Private raw events and anonymized outcome counters."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

from compare import HERE, MODEL, REPO, agent_exit, agent_tree, record_usage, verify_pipeline
from token_meter import database_uri


def stage(work, source):
    """Render the actual installer payload locally without touching PATH or the registry."""
    tool = work / "tool"
    script = """import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import install
root = Path(sys.argv[2])
for name, data in install.files(root).items():
    path = root / name
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(data)
"""
    subprocess.run([sys.executable, "-I", "-S", "-B", "-c", script, source, tool], check=True)
    skill = work / ".agents/skills/local-task-runner"
    shutil.copytree(tool / "skill", skill)
    if not (tool / "app/README.md").is_file():
        raise ValueError("missing installed guide")


def score(work, mode, n):
    count = 4 if mode == "reject" else 6
    spans = []
    for i in range(count):
        k = f"w{i}"
        if (work / (k + ".exit")).read_text() != "0":
            return False
        starts = (work / (k + ".start")).read_text().splitlines()
        end = int((work / (k + ".end")).read_text())
        doc = json.loads((work / (k + ".json")).read_text())
        ready = mode != "reject" or i != 3
        if (len(starts) != 1 or int(starts[0]) >= end or doc["status"] != "success"
                or doc["checks"]["ready"] is not ready
                or not verify_pipeline(work, mode, n, k)):
            return False
        spans.append((int(starts[0]), end))
    for i in (0, 2):
        pair = spans[i:i+2]
        if max(a for a, _ in pair) >= min(b for _, b in pair):
            return False
    if max(e for _, e in spans[:2]) > min(a for a, _ in spans[2:4]):
        return False
    if mode == "reject":
        return not any(work.glob("w[45].*"))
    return max(e for _, e in spans[2:4]) <= spans[4][0] < spans[4][1] <= spans[5][0]


def registered(work):
    for path in (work / "state").glob("b-*/state.db"):
        with closing(sqlite3.connect(database_uri(path), uri=True)) as db:
            if (db.execute("SELECT 1 FROM sqlite_master WHERE name='owner'").fetchone()
                    and db.execute("SELECT 1 FROM owner").fetchone()):
                yield path.parent.name


def ledger(work, mode, rejection_state):
    path = work / "state/b-trial/state.db"
    with closing(sqlite3.connect(database_uri(path), uri=True)) as db:
        rows = list(db.execute("SELECT id,state,detail FROM task"))
        plan = json.loads(db.execute("SELECT * FROM provenance").fetchone()[1])
    ids = {t["id"]: t.get("result") for t in plan["tasks"]}
    if len(rows) != 6 or set(ids.values()) != {f"w{i}.json" for i in range(6)}:
        return False
    deps = [[], [], [0, 1], [0, 1], [2, 3], [4]]
    if set(ids) != {key for key, _, _ in rows}:
        return False
    for task in plan["tasks"]:
        i = int(task["result"][1])
        if ({ids[k] for k in task["after"]} != {f"w{k}.json" for k in deps[i]}
                or "ready" not in task.get("required_checks", ())
                or f"w{i}.out" not in task["artifacts"]):
            return False
    for key, state, detail in rows:
        filename = ids[key]
        expected = "succeeded"
        if mode == "reject" and filename >= "w3.json":
            expected = rejection_state if filename == "w3.json" else "blocked"
        if state != expected:
            return False
        if state != "blocked":
            digest = hashlib.sha256((work / filename).read_bytes()).hexdigest()
            info = json.loads(detail)
            if info.get("exit_code") != 0 or info.get("result_sha256") != digest:
                return False
    return True


def staged_submission(work):
    # A failed attempt followed by a JSON plan is not a successful shortcut.
    meter = work / "state/.usage/b-trial.db"
    if not meter.is_file():
        meter = work / "state/b-trial/gain.db"
    if not meter.is_file():
        return False
    with closing(sqlite3.connect(database_uri(meter), uri=True)) as db:
        return db.execute("SELECT command FROM call ORDER BY rowid LIMIT 1").fetchone() == ("exec",)


def trial(root, arm, mode, n, source, rejection_state):
    work = root / "work"
    work.mkdir(parents=True)
    shutil.copyfile(HERE / "pipeline.py", work / "pipeline.py")
    # Record the actual worker's exit independently of the agent, for all arms.
    (work / "worker.py").write_text("""from pathlib import Path
import subprocess
import sys

key, mode, rows = sys.argv[1:]
assert key in ("w0", "w1", "w2", "w3", "w4", "w5")
code = subprocess.call([sys.executable, "-S", "-B", "pipeline.py", key, mode, rows])
with Path(key + ".exit").open("x") as out:
    out.write(str(code))
sys.exit(code)
""", encoding="utf8")
    method = "Use Python or PowerShell directly. Do not use LTR."
    if arm in ("choice", "ltr", "stages"):
        stage(work, source)
        method = ("Use the supplied LTR for a single gated plan." if arm == "ltr" else
                  "Choose Python, PowerShell or the supplied LTR.")
        if arm == "stages":
            method = "Use the supplied LTR exec --stages shortcut for a single gated plan."
        method += (" For LTR use only the local installation via python -I -S -B tool/app "
                   "with batch ID trial and --home-dir set to the absolute ./state path. "
                   "Its instructions are in .agents/skills/local-task-runner/SKILL.md.")
    prompt = f"""Execute a Windows validation pipeline. {method}
Work only in this directory. You may write a plan or driver. No network, install, global commands
for LTR, external tools or changes to supplied files. Use python -S -B worker.py ID {mode} {n}
for each stage member, exactly once. Run w0 and w1 concurrently. Wait for both, then run w2
and w3 concurrently. After both pass, run w4 then w5. Before starting any next stage, require
exit 0, nonempty ID.out, and ID.json with status success and checks.ready true from every producer.
Stop on failed checks even at exit 0. Keep diagnostics local, never retry. From actual outputs
reply only PUBLISHED ROWS SUM or REJECTED ID ROW (the offending row in validator stderr)."""
    args = ["codex.exe", "exec", "--model", MODEL, "--effort", "high", "--json", "--ephemeral",
            "--ignore-user-config", "--no-subagents", "--no-read-memories", "--web-search", "disabled",
            "--sandbox", "workspace-write", "-c", 'windows.sandbox="unelevated"',
            "-c", 'approval_policy="never"', "--skip-git-repo-check", "-"]
    env = dict(os.environ, LTR_HOME=str(work / "state"), TEMP=str(work), TMP=str(work))
    for key in ("LTR_REQUIRED_CHECKS", "LTR_RESOURCE_HOME", "LTR_CANCEL_FILE", "LTR_RESULT_FILE", "LTR_CHECKPOINT"):
        env.pop(key, None)
    start = time.perf_counter()
    events = root / "events.jsonl"
    with events.open("xb") as out, (root / "stderr.log").open("xb") as err:
        with agent_tree(args, prompt, work, env, out, err) as handle:
            code = agent_exit(handle, 900)
    batches = list(registered(work))
    row = dict(arm=arm, case=mode, rejection_state=rejection_state, rows_per_shard=n, model=MODEL, effort="high",
               seconds=round(time.perf_counter() - start, 2), exit_code=code,
               used_ltr=bool(batches), ledger_ok=None, shell_calls=0, source_queries=0, tool_chars=0, ok=False)
    expected = f"REJECTED w3 {n//2}" if mode == "reject" else f"PUBLISHED {2*n} {n*(2*n-1)}"
    answers, usage = [], []
    row["event_errors"] = 0
    row["used_stages"] = False
    for line in events.read_bytes().splitlines():
        event = json.loads(line)
        if event["type"] in ("error", "turn.failed"):
            row["event_errors"] += 1
        if event["type"] == "turn.completed":
            usage.append(event.get("usage"))
        if event["type"] == "item.completed":
            item = event["item"]
            if item["type"] == "command_execution":
                row["shell_calls"] += 1
                row["tool_chars"] += len(item.get("aggregated_output") or "")
                command = item["command"].lower().replace("\\", "/")
                if re.search(r"(?:tool/app/|^|[ /])(?:plans|runner|coordination|history|evidence|ltr|"
                             r"reporting|winjob|__main__|token_meter|display|guidance|\*)\.py\b", command):
                    row["source_queries"] += 1
            if item["type"] == "agent_message":
                answers.append(item["text"].strip())
    record_usage(row, usage)
    row["answer_ok"] = bool(answers and answers[-1] == expected)
    try:
        row["work_ok"] = score(work, mode, n)
        if batches:
            row["ledger_ok"] = batches == ["b-trial"] and ledger(work, mode, rejection_state)
            row["used_stages"] = row["ledger_ok"] and staged_submission(work)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
        row["work_ok"] = False
    row["ok"] = (not code and row["answer_ok"] and row["work_ok"] and row["usage_complete"]
                 and not row["event_errors"]
                 and (not batches or row["ledger_ok"])
                 and not (arm == "shell" and batches) and (arm != "ltr" or row["used_ltr"])
                 and (arm != "stages" or row["used_stages"]))
    return row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", required=True, action="store_true", help="spend Codex quota")
    parser.add_argument("--work-dir", required=True, type=Path)
    parser.add_argument("--case", choices=("publish", "reject"), default="reject")
    parser.add_argument("--arm", choices=("choice", "shell", "ltr", "stages"), help="run a single condition")
    parser.add_argument("--rejection-state", choices=("check_failed", "invalid_result"), default="check_failed",
                        help="expected state for a false check in the selected payload")
    parser.add_argument("--source", type=Path, default=REPO, help="trusted LTR checkout for installer payload")
    args = parser.parse_args()
    base = Path(tempfile.mkdtemp(dir=args.work_dir.resolve(), prefix="choice-"))
    print(base, flush=True)
    results = []
    for arm in ([args.arm] if args.arm else ("choice", "shell", "ltr")):
        row = dict(arm=arm, case=args.case, rows_per_shard=12_000_000, model=MODEL, effort="high",
                   ok=False, usage_complete=False, exit_code=None, error="interrupted")
        results.append(row)
        path = base / "results.json"
        path.write_text(json.dumps(results, indent=2))
        try:
            results[-1] = trial(base / arm, arm, args.case, row["rows_per_shard"], args.source.resolve(),
                                args.rejection_state)
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError,
                AttributeError, sqlite3.Error, RuntimeError) as exc:
            row["error"] = type(exc).__name__
        path.write_text(json.dumps(results, indent=2))
        print(json.dumps(results[-1]), flush=True)
        if results[-1]["exit_code"] != 0 or not results[-1]["usage_complete"]:
            break
    if not all(row["ok"] for row in results):
        raise SystemExit(1)
