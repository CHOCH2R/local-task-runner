"""Replay a trusted, isolated pytest selection after a client disconnect on Windows."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from xml.etree import ElementTree

from compare import private_batch, winjob


RUNNER = Path(__file__).resolve().parents[1] / "runner.py"


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def cases(path):
    """Reject skipped, missing, failed or inconsistent JUnit reports."""
    suites = ElementTree.parse(path).findall("testsuite")
    names = Counter()
    for suite in suites:
        entries = suite.findall("testcase")
        check(len(entries) == int(suite.attrib["tests"]) and
              all(int(suite.attrib[k]) == 0 for k in ("errors", "failures", "skipped")),
              "incomplete test suite")
        for entry in entries:
            check(not any(entry.find(k) is not None for k in ("skipped", "failure", "error")),
                  "test did not pass")
            names[entry.attrib["classname"], entry.attrib["name"]] += 1
    check(names, "no test cases")
    return names


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, required=True, help="existing pytest interpreter")
    parser.add_argument("--repo", type=Path, required=True, help="disposable trusted project copy")
    parser.add_argument("--work-dir", type=Path, required=True, help="private evidence directory")
    parser.add_argument("files", nargs="+", help="independent test modules relative to the project")
    args = parser.parse_args()
    repo = args.repo.resolve(strict=True)
    files = [(repo / path).resolve(strict=True) for path in args.files]
    check(len(set(files)) == len(files) and all(p.is_relative_to(repo) and p.is_file()
                                                and p.suffix == ".py" for p in files),
          "expected distinct local Python test files")
    base = Path(tempfile.mkdtemp(dir=args.work_dir.resolve(strict=True), prefix="pytest-"))
    print("Private evidence", base, flush=True)
    env = dict(os.environ, LTR_HOME=str(base / "state"))
    env.pop("LTR_RESOURCE_HOME", None)
    python = str(args.python.absolute())
    prefix = [python, "-B", "-m", "pytest", "-p", "no:cacheprovider", "-v"]
    reference = base / "reference.xml"
    with (base / "reference.log").open("xb") as out:
        subprocess.run([*prefix, *files, "--junitxml", reference], cwd=repo, env=env,
                       stdout=out, stderr=subprocess.STDOUT, check=True, timeout=1800)
    expected = cases(reference)

    tasks = []
    for i, path in enumerate(files):
        key = f"suite{i}"
        output = key + ".xml"
        # Each invocation appends its own witness, outside LTR's ledger.
        code = ("import os,sys,subprocess; "
                f"open('{key}.starts','a').write(str(os.getpid())+'\\n'); "
                "sys.exit(subprocess.call(sys.argv[2:],cwd=sys.argv[1]))")
        argv = [sys._base_executable, "-B", "-c", code, str(repo), *prefix, str(path), "--junitxml", str(base / output)]
        tasks.append(dict(id=key, argv=argv, artifacts={output: None}, fresh_artifacts=True, timeout=600))
    plan = base / "plan.json"
    plan.write_text(json.dumps(dict(tasks=tasks, parallel=2, project="regression")))

    def call(label, *args, code=0):
        cmd = [sys.executable, "-B", RUNNER, *args, "--format", "json"]
        proc = subprocess.run(cmd, cwd=base, env=env, capture_output=True, timeout=1800)
        (base / (label + ".json")).write_bytes(proc.stdout)
        (base / (label + ".stderr")).write_bytes(proc.stderr)
        check(proc.returncode == code and not proc.stderr, f"inspect {label} output")
        return json.loads(proc.stdout)

    with private_batch(base, env):
        first = call("initial", "run", "trial", plan, "--brief", "--timeout", "1", code=3)
        check(first.get("timed_out") and first["active"], "client did not disconnect during execution")
        before = call("before", "recover", "trial")
        running = {t["id"]: (t["pid"], t["born"]) for t in before["tasks"]
                   if t["state"] == "running" and winjob.identity(t["pid"]) == t["born"]}
        done = call("joined", "run", "trial", "--brief")
    check(running, "no live identities before rejoin")
    check(done["collected_now"] == len(files) and not done.get("truncated"), "incomplete collection")
    receipt = base / "state/b-trial/receipt.json"
    digest = hashlib.sha256(receipt.read_bytes()).digest()
    replay = call("replay", "run", "trial", "--brief")
    check(replay["collected_now"] == 0 and hashlib.sha256(receipt.read_bytes()).digest() == digest,
          "replay changed evidence")
    audit = call("audit", "audit", "trial")["batches"][0]
    check(audit["complete"] and audit["workers"] == {"exited": len(files)}, "incomplete audit")
    actual = Counter()
    for task in json.loads(receipt.read_bytes())["tasks"]:
        key = task["id"]
        if key in running:
            check(running[key] == (task["pid"], task["born"]), "worker changed on rejoin")
        check((base / (key + ".starts")).read_text().splitlines() == [str(task["pid"])],
              "start count or PID mismatch")
        actual.update(cases(base / (key + ".xml")))
    check(actual == expected, "case identities or multiplicities changed")
    result = dict(modules=len(files), passed=actual.total(), running_before_rejoin=len(running),
                  worker_exits=audit["workers"]["exited"], files_checked=audit["files_checked"],
                  seconds=done["seconds"], replay_collected=replay["collected_now"], same_cases=True)
    (base / "result.json").write_text(json.dumps(result))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
