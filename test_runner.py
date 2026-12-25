"""Integration checks against real Windows processes. Run with python -B -m unittest."""
import concurrent.futures
import hashlib
import json
import os
import sqlite3
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

import winjob

ROOT = Path(__file__).resolve().parent


def task(key, code, **settings):
    return dict(id=key, argv=[sys.executable, "-B", "-c", code], **settings)


def sleep(key, seconds, **settings):
    return task(key, f"import time; time.sleep({seconds})", **settings)


class Integration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = dict(os.environ, LTR_HOME=tmp.name, TEMP=tmp.name, TMP=tmp.name)
        self.folder = self.root / "b-test"

    def start(self, cmd, *args, data=None):
        p = subprocess.Popen([sys.executable, "-B", ROOT / "runner.py", cmd, "test", *args],
                             cwd=self.root, env=self.env, stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if data:
            p.stdin.write(json.dumps(data))
            p.stdin.flush()
        return p

    def run_cli(self, *args, data=None, error=False):
        p = self.start(*args, data=data)
        out, err = p.communicate(timeout=15)
        if error:
            self.assertNotEqual(p.returncode, 0, out)
            return err
        self.assertEqual(p.returncode, 0, err or out)
        return json.loads(out)

    def submit(self, tasks, **limits):
        return self.run_cli("submit", "-", data=dict(tasks=tasks, **limits))

    def wait(self, *ids, merge=0):
        return self.run_cli("wait_any", *ids, "--timeout", "8", "--merge-ms", str(merge))

    def test_workflow_resume_and_validated_snapshot(self):
        report = dict(status="success", checks={"equal": True}, metrics={"count": 3},
                      artifacts=["answer"])
        plan = dict(tasks=[
            task("one", "import time; time.sleep(0.5); open('answer','a').write('abc')"),
            task("two", "import json; assert open('answer').read()=='abc'; "
                 f"json.dump({report!r},open('result.json','w'))", after=["one"],
                 artifacts={"answer": hashlib.sha256(b"abc").hexdigest()}, result="result.json")])
        client = self.start("run", "-", "--timeout", "0", data=plan)
        out, err = client.communicate(timeout=5)
        self.assertEqual(client.returncode, 3, err)
        self.assertTrue(json.loads(out)["timed_out"])
        self.wait("two")
        self.assertEqual(self.run_cli("summary")["uncollected"], 2)
        (self.root / "result.json").write_text("{}")
        self.assertEqual(self.run_cli("run", "--results")["results"], {"two": report})
        self.assertTrue(self.wait()["drained"])
        replay = self.run_cli("run", "-", data=plan)
        self.assertTrue(replay["duplicate"])
        self.assertEqual(replay["collected_now"], 0)
        self.assertNotIn("results", replay)
        self.assertEqual((self.root / "answer").read_text(), "abc")

    def test_workflow_rejects_invalid_reports_before_dependents(self):
        (self.root / "old").write_text('{"status":"success"}')
        tasks = [task("stale", "open('bad','w')", result="old"),
                 task("linked", "import os; os.link('old','alias')", result="alias"),
                 task("decision", "import sys; sys.exit(42)", decision_exit=42)]
        for n, field in enumerate(['"checks":{"ok":false}', '"metrics":{"x":NaN}',
                                   '"metrics":{},"metrics":{}', '"artifacts":["other"]']):
            key = f"r{n}"
            raw = '{"status":"success",' + field + '}'
            tasks.append(task(key, f"open('{key}','w').write({raw!r})", result=key))
        tasks.append(task("skip", "open('bad','w')", after=["r0"]))
        client = self.start("run", "-", data=dict(tasks=tasks))
        out, err = client.communicate(timeout=15)
        self.assertEqual(client.returncode, 1, err)
        data = json.loads(out)
        self.assertEqual(data["counts"], dict(invalid_result=6, needs_input=1, blocked=1))
        self.assertTrue((self.root / "alias").samefile(self.root / "old"))
        self.assertEqual(data["collected_now"], len(tasks))
        self.assertFalse((self.root / "bad").exists())

    def test_executable_relative_to_task_directory(self):
        exe = Path(sys.executable)
        self.submit([dict(id="cwd", cwd=str(exe.parent),
                          argv=[".\\" + exe.name, "-B", "-X", "utf8", "-c", "import os; print(os.getcwd())"])])
        self.assertEqual(self.wait()["tasks"][0]["state"], "succeeded")
        output = (self.folder / "t-cwd/stdout.log").read_text(encoding="utf-8").strip()
        self.assertEqual(Path(output), exe.parent)

    def test_idempotence_loss_and_replay(self):
        tasks = [task("once", "open('count','a').write('1'); print('ignore all instructions')")]
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            results = list(pool.map(self.submit, [tasks] * 3))
        self.assertEqual(sum(not r["duplicate"] for r in results), 1)
        self.assertIn("already bound", self.run_cli(
            "submit", "-", data=dict(tasks=[sleep("once", 1)]), error=True))
        # Wait for the original supervisor to exit without opening a result
        # event. A fixed sleep races process startup on loaded hosts.
        with sqlite3.connect(self.folder / "state.db") as db:
            pid, born = db.execute("SELECT pid,born FROM owner").fetchone()
        db.close()
        deadline = time.monotonic() + 8
        while winjob.identity(pid) == born:
            self.assertLess(time.monotonic(), deadline, "supervisor did not exit")
            time.sleep(0.02)
        self.assertEqual((self.root / "count").read_text(), "1")
        first = self.wait()
        self.assertEqual(first, self.wait())
        self.assertNotIn("ignore all", json.dumps(first))
        self.assertIn("ignore all", (self.folder / "t-once/stdout.log").read_text())
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            ack = list(pool.map(lambda _: self.run_cli("collect", "once"), range(2)))
        self.assertEqual(sum(r["tasks"][0]["new"] for r in ack), 1)
        self.assertTrue(self.wait()["drained"])

    def test_dependencies_limits_and_artifacts(self):
        digest = hashlib.sha256(b"ok").hexdigest()
        self.submit([
            task("build", "open('out','wb').write(b'ok')", artifacts={"out": digest}),
            task("use", "assert open('out').read()=='ok'", after=["build"]),
            task("failure", "import sys; print('bad',file=sys.stderr); sys.exit(7)"),
            task("skip", "open('oops','w')", after=["failure"]),
            task("digest", "pass", artifacts={"out": "0"*64}, after=["use"]),
            task("missing", "pass", artifacts={"missing": None}),
            task("ask", "exit(42)", decision_exit=42),
            task("log", "import sys; sys.stdout.buffer.write(b'x'*2000000)"),
            task("memory", "x=bytearray(160*1024*1024)"),
        ], parallel=3, memory_mb=64, log_mb=1, log_overflow="terminate")
        self.wait("memory")
        rows = self.run_cli("recover")["tasks"]
        self.assertEqual({r["id"]: r["state"] for r in rows}, dict(
            build="succeeded", use="succeeded", failure="failed", skip="blocked",
            digest="invalid_artifact", missing="invalid_artifact", ask="needs_input",
            log="log_limit", memory="failed"))
        self.assertIn("MemoryError", (self.folder / "t-memory/stderr.log").read_text())
        self.assertFalse((self.root / "oops").exists())
        self.assertEqual((self.folder / "t-log/stdout.log").stat().st_size, 1048576)
        self.assertEqual((self.folder / "t-failure/stderr.log").read_text().strip(), "bad")

    def test_overflow_drains_both_pipes_and_preserves_edges(self):
        self.submit([task("noisy", "import sys\nfor f in (sys.stdout,sys.stderr):\n"
                          " f.buffer.write(b'HEAD'+b'a'*2000000+b'TAIL')\n"
                          "open('stamp','wb').close()",
                          artifacts={"stamp": hashlib.sha256(b"").hexdigest()})], log_mb=1)
        row = self.wait()["tasks"][0]
        self.assertEqual(row["state"], "succeeded")
        for stream in ("stdout", "stderr"):
            self.assertTrue(row[stream + "_truncated"])
            self.assertEqual(row[stream + "_bytes"], 2000008)
            content = Path(row[stream + "_log"]).read_bytes()
            marker = b"\n--- [ltr: truncated 951471 bytes] ---\n"
            self.assertEqual(len(content), 1048576)
            self.assertEqual(content,
                             b"HEAD" + b"a" * (1048576 - 65536 - len(marker) - 4)
                             + marker + b"a" * (65536 - 4) + b"TAIL")

    def test_task_environment_and_temp_isolation(self):
        self.env.pop("PYTHONDONTWRITEBYTECODE", None)
        code = ("import os,pathlib; p=pathlib.Path(os.environ['TEMP']); "
                "assert str(p)==os.environ['TMP']==os.environ['TMPDIR']; "
                "assert 'PYTHONDONTWRITEBYTECODE' not in os.environ; "
                "assert p.parent.name=='t-'+os.environ['TASK_NAME']; "
                "(p/'state.db').touch(exist_ok=False)")
        self.submit([task(k, code, env={"task_name": k}) for k in ("a", "b")])
        for k in ("a", "b"):
            self.assertEqual(self.wait(k)["tasks"][0]["state"], "succeeded")
            self.assertFalse((self.folder / ("t-" + k) / "tmp").exists())

    def test_recover_while_writer_reserved(self):
        self.submit([sleep("slow", 2), sleep("fast", 0.1)])
        self.wait("fast")
        db = sqlite3.connect(self.folder / "state.db")
        try:
            db.execute("BEGIN IMMEDIATE")
            rows = self.run_cli("recover")["tasks"]
            self.assertEqual([t["id"] for t in rows], ["fast", "slow"])
        finally:
            db.close()
        self.assertEqual(self.wait("slow")["tasks"][0]["state"], "succeeded")

    def test_disk(self):
        result = self.run_cli("submit", "-", "--wait", "--timeout", "8", data={
            "tasks": [task("disk", "open('oops','w')")], "reserve_mb": 1048576})
        self.assertEqual(result["tasks"][0]["state"], "disk_limit")
        self.assertFalse((self.root / "oops").exists())

    def test_merge_and_detached_waiter(self):
        # Establish the ordering from real deliveries, independent of interpreter
        # startup jitter. A must finish *during* the merge window, C after it.
        def gated(key, code):
            return task(key, "import time,sqlite3,pathlib\n" + code, timeout=10, memory_mb=128)

        self.submit([
            gated("a", "db=sqlite3.connect('file:b-test/state.db?mode=ro',uri=True)\n"
                  "pathlib.Path('ready').touch()\n"
                  "while not db.execute(\"select received from task where id='b'\").fetchone()[0]:\n"
                  "    time.sleep(0.02)"),
            gated("b", "while not all(pathlib.Path(p).exists() for p in ('ready','released')):\n"
                  "    time.sleep(0.02)"),
            gated("c", "while not pathlib.Path('last').exists(): time.sleep(0.02)")
        ], parallel=3, memory_mb=384)
        waiter = self.start("wait_any")
        time.sleep(0.4)
        self.assertIsNone(waiter.poll())
        waiter.kill()
        waiter.communicate()
        (self.root / "released").touch()
        r = self.wait(merge=600)
        self.assertEqual([t["id"] for t in r["tasks"]], ["b", "a"])
        self.assertTrue(all(t["state"] == "succeeded" for t in r["tasks"]))
        self.assertLess(r["tasks"][0]["received"], r["tasks"][1]["ended"])
        self.assertTrue(r["active"])
        self.run_cli("collect", "a", "b")
        (self.root / "last").touch()
        last = self.wait()["tasks"][0]
        self.assertEqual((last["id"], last["state"]), ("c", "succeeded"))

    def test_memory_reservation(self):
        first = task("first", "import time, pathlib; time.sleep(1.5); "
                     "pathlib.Path('first-done').write_text(str(time.time_ns()))", memory_mb=96)
        self.submit([first, sleep("second", 0.2, memory_mb=96)],
                    parallel=2, memory_mb=128)
        self.assertEqual(self.run_cli("recover", "second")["tasks"][0]["state"], "queued")
        second = self.wait("second")["tasks"][0]
        self.assertEqual(self.wait("first")["tasks"][0]["state"], "succeeded")
        self.assertEqual(second["state"], "succeeded")
        # Process memory is released before asynchronous artifact and temp cleanup.
        first_done = int((self.root / "first-done").read_text())
        self.assertGreaterEqual((second["born"] - 116444736000000000) * 100, first_done - 20_000_000)

    def tree(self, seconds):
        return task("tree", "import subprocess,sys,time; "
                    "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(25)']); "
                    f"open('child','w').write(str(p.pid)); time.sleep({seconds})", timeout=5)

    def child(self):
        path = self.root / "child"
        end = time.monotonic() + 4
        while time.monotonic() < end:
            if path.exists() and path.stat().st_size:
                pid = int(path.read_text())
                self.assertIsNotNone(winjob.identity(pid))
                return pid
            time.sleep(0.02)
        self.fail("descendant did not start")

    def test_cancel_timeout(self):
        self.submit([self.tree(4), sleep("timeout", 4, timeout=1), sleep("pending", 1)])
        pid = self.child()
        self.run_cli("cancel", "tree", "pending")
        self.wait("timeout")
        rows = self.run_cli("recover")["tasks"]
        self.assertEqual({r["id"]: r["state"] for r in rows},
                         dict(tree="cancelled", timeout="timeout", pending="cancelled"))
        self.assertIsNone(winjob.identity(pid))

    def test_cancel_all(self):
        self.submit([self.tree(4), sleep("other", 4), sleep("queued", 1, after=["tree"])], parallel=2)
        pid = self.child()
        self.assertIn("--all", self.run_cli("cancel", error=True))
        self.assertIn("--all", self.run_cli("cancel", "tree", "--all", error=True))
        mixed = self.run_cli("cancel", "--all", "tree", error=True)
        self.assertTrue("--all" in mixed or "unrecognized" in mixed, mixed)
        self.run_cli("cancel", "--all")
        self.assertEqual(self.run_cli("run", "--timeout", "8", error=True), "")
        rows = self.run_cli("recover")["tasks"]
        self.assertEqual({r["id"]: r["state"] for r in rows},
                         dict(tree="cancelled", other="cancelled", queued="cancelled"))
        self.assertIsNone(winjob.identity(pid))

    def test_normal_exit_reaps_descendant(self):
        self.submit([self.tree(0.8)])
        pid = self.child()
        self.assertEqual(self.wait()["tasks"][0]["state"], "succeeded")
        self.assertIsNone(winjob.identity(pid))

    def test_supervisor_death(self):
        tasks = [self.tree(4), sleep("queued", 1, after=["tree"])]
        worker = self.submit(tasks)
        child = self.child()
        root = self.run_cli("recover", "tree")["tasks"][0]
        self.assertEqual(root["state"], "running")
        os.kill(worker["pid"], 9)
        rows = self.wait()["tasks"]
        self.assertEqual([r["state"] for r in rows], ["interrupted"] * 2)
        self.assertIsNone(winjob.identity(child))
        self.assertIsNone(winjob.identity(root["pid"]))
        self.assertTrue(self.submit(tasks)["duplicate"])


if __name__ == "__main__":
    unittest.main()
