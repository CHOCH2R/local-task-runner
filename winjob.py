"""Small Win32 binding for atomic process containment and kernel waits."""
import ctypes as c
import math
import msvcrt
import os
import subprocess
import threading
import time
from contextlib import ExitStack
from ctypes.wintypes import BOOL, DWORD, HANDLE, LPCWSTR, LPVOID, WORD

kernel = c.WinDLL("kernel32", use_last_error=True)
SIZE = c.c_size_t
U64 = c.c_ulonglong
INFINITE = 0xffffffff
MIB = 1024 * 1024


def api(name, result, *args):
    fn = getattr(kernel, name)
    fn.restype = result
    fn.argtypes = args
    return fn


def check(value):
    if not value:
        raise c.WinError(c.get_last_error())
    return value


class Limits(c.Structure):
    _fields_ = [
        ("process_time", U64), ("job_time", U64), ("flags", DWORD),
        ("minimum", SIZE), ("maximum", SIZE), ("processes", DWORD),
        ("affinity", SIZE), ("priority", DWORD), ("scheduling", DWORD),
        ("io", U64 * 6), ("process_memory", SIZE), ("job_memory", SIZE),
        ("peak_process", SIZE), ("peak_job", SIZE),
    ]


class Accounting(c.Structure):
    _fields_ = [
        ("user", U64), ("system", U64), ("period", U64 * 2),
        ("faults", DWORD), ("total", DWORD), ("active", DWORD), ("terminated", DWORD),
    ]


class Startup(c.Structure):
    _fields_ = [
        ("cb", DWORD), ("reserved", LPVOID), ("desktop", LPVOID), ("title", LPVOID),
        ("geometry", DWORD * 7), ("flags", DWORD), ("show", WORD), ("count", WORD),
        ("reserved2", LPVOID), ("stdin", HANDLE), ("stdout", HANDLE), ("stderr", HANDLE),
        ("attributes", LPVOID),
    ]


class ProcessInfo(c.Structure):
    _fields_ = [("process", HANDLE), ("thread", HANDLE), ("pid", DWORD), ("tid", DWORD)]


class CompletionPort(c.Structure):
    _fields_ = [("key", LPVOID), ("port", HANDLE)]


create_port = api("CreateIoCompletionPort", HANDLE, HANDLE, HANDLE, SIZE, DWORD)
dequeue = api("GetQueuedCompletionStatus", BOOL, HANDLE, LPVOID, LPVOID, LPVOID, DWORD)
close = api("CloseHandle", BOOL, HANDLE)
create_event = api("CreateEventW", HANDLE, LPVOID, BOOL, BOOL, LPCWSTR)
signal = api("SetEvent", BOOL, HANDLE)
wait_many = api("WaitForMultipleObjects", DWORD, DWORD, LPVOID, BOOL, DWORD)
open_process = api("OpenProcess", HANDLE, DWORD, BOOL, DWORD)
times = api("GetProcessTimes", BOOL, HANDLE, LPVOID, LPVOID, LPVOID, LPVOID)
exit_code = api("GetExitCodeProcess", BOOL, HANDLE, LPVOID)
create_job = api("CreateJobObjectW", HANDLE, LPVOID, LPCWSTR)
set_job = api("SetInformationJobObject", BOOL, HANDLE, DWORD, LPVOID, DWORD)
query_job = api("QueryInformationJobObject", BOOL, HANDLE, DWORD, LPVOID, DWORD, LPVOID)
terminate = api("TerminateJobObject", BOOL, HANDLE, DWORD)
init = api("InitializeProcThreadAttributeList", BOOL, LPVOID, DWORD, DWORD, LPVOID)
update = api("UpdateProcThreadAttribute", BOOL, LPVOID, DWORD, SIZE, LPVOID, SIZE, LPVOID, LPVOID)
delete = api("DeleteProcThreadAttributeList", None, LPVOID)
create = api("CreateProcessW", BOOL, LPCWSTR, LPVOID, LPVOID, LPVOID, BOOL, DWORD,
             LPVOID, LPCWSTR, LPVOID, LPVOID)


def wait(handles, ms):
    result = wait_many(len(handles), (HANDLE * len(handles))(*handles), False, ms)
    if result == INFINITE:
        raise c.WinError(c.get_last_error())
    return result != 258  # WAIT_TIMEOUT


def creation_time(handle):
    values = [U64() for _ in range(4)]
    check(times(handle, *(c.byref(x) for x in values)))
    return values[0].value


def identity(pid):
    h = open_process(0x101000, False, pid)  # synchronize + query limited information
    if not h and c.get_last_error() == 87:
        return None
    check(h)
    try:
        return None if wait([h], 0) else creation_time(h)
    finally:
        close(h)


class QueueExpired(TimeoutError):
    """The task's queue deadline elapsed during launch preparation."""


def launch(job, argv, cwd, fds, environment, queue_deadline):
    # Attach the job during CreateProcess. Even a crash before it returns cannot
    # leave a child outside the job. Only the three stdio handles are inherited.
    handles = (HANDLE * 3)(*(msvcrt.get_osfhandle(fd) for fd in fds))
    jobs = (HANDLE * 1)(job)
    size = SIZE()
    init(None, 2, 0, c.byref(size))
    attrs = c.create_string_buffer(size.value)
    check(init(attrs, 2, 0, c.byref(size)))
    try:
        for key, array in [(0x20002, handles), (0x2000D, jobs)]:
            check(update(attrs, 0, key, array, c.sizeof(array), None, None))
        for fd in fds:
            os.set_inheritable(fd, True)
        si = Startup(cb=c.sizeof(Startup), flags=0x100, stdin=handles[0],
                     stdout=handles[1], stderr=handles[2], attributes=c.addressof(attrs))
        pi = ProcessInfo()
        command = c.create_unicode_buffer(subprocess.list2cmdline(argv))
        block = c.create_unicode_buffer("".join(
            f"{k}={v}\0" for k, v in sorted(environment.items())))
        started = time.monotonic()
        if started >= queue_deadline:
            raise QueueExpired()
        check(create(argv[0], command, None, None, True,
                     subprocess.CREATE_NO_WINDOW | 0x80000 | 0x400, block, cwd,
                     c.byref(si), c.byref(pi)))
        close(pi.thread)
        return pi, started
    finally:
        delete(attrs)


class JobStartError(RuntimeError):
    def __init__(self, stage, pid=None, born=None):
        super().__init__(stage)
        self.pid = pid
        self.born = born


class Job:
    def __init__(self, task, folder, log_limit, overflow, queue_deadline):
        self.tmp = folder / "tmp"
        self.tmp.mkdir()
        env = dict(os.environ, **task.get("env", {}))
        self.cancel_file = folder / "cancel.request"
        self.grace_until = None
        self.stopping = False
        self.cooperative_exit = False
        env.update(TEMP=str(self.tmp), TMP=str(self.tmp), TMPDIR=str(self.tmp),
                   LTR_CANCEL_FILE=str(self.cancel_file))
        env.pop("LTR_CHECKPOINT", None)
        if "checkpoint" in task:
            env["LTR_CHECKPOINT"] = os.path.join(task['cwd'], task['checkpoint'])
        self.job = check(create_job(None, None))
        self.port = None
        self.readers = []
        self.logs = {}
        self.overflow = overflow
        self.problem = None
        self.deadline = None
        self.reason = None
        self.process = None
        self.guard = self.stop = self.guard_error = None
        try:
            limits = Limits(flags=0x2000 | 0x200, job_memory=task["memory_mb"] * MIB)
            check(set_job(self.job, 9, c.byref(limits), c.sizeof(limits)))
            self.port = check(create_port(-1, None, 0, 1))
            association = CompletionPort(1, self.port)
            check(set_job(self.job, 7, c.byref(association), c.sizeof(association)))
            with ExitStack() as writers:
                stdin = writers.enter_context(open(os.devnull, "rb"))
                fds = [stdin.fileno()]
                for name in ("stdout", "stderr"):
                    read, write = os.pipe()
                    writers.callback(os.close, write)
                    fds.append(write)
                    reader = threading.Thread(target=self.drain, daemon=True,
                                              args=(read, folder / (name + ".log"), log_limit))
                    try:
                        reader.start()
                    except (RuntimeError, OSError) as exc:
                        os.close(read)
                        raise JobStartError("log_reader_start_error") from exc
                    self.readers.append(reader)
                pi, self.started = launch(self.job, task["argv"], task["cwd"], fds, env,
                                          queue_deadline)
                self.process = pi.process
                self.pid = pi.pid
                self.created = None
                try:
                    self.created = creation_time(pi.process)
                    self.stop = check(create_event(None, False, False, None))
                    self.guard = threading.Thread(target=self.watch_tree, daemon=True,
                                                  args=(self.started + task["timeout"],))
                    self.guard.start()
                except (RuntimeError, OSError) as exc:
                    # Closing the job reaps its tree, but user code may already have run.
                    raise JobStartError("guard_start_error", self.pid, self.created) from exc
        except BaseException:
            self.close()
            raise

    def drain(self, fd, path, limit):
        total = 0
        tail = b""
        try:
            with os.fdopen(fd, "rb", buffering=0) as source, path.open("xb") as out:
                while chunk := source.read(65536):
                    if total < limit:
                        out.write(chunk[:limit - total])
                    total += len(chunk)
                    if total > limit and self.overflow == "terminate":
                        self.problem = "log_limit"
                        return
                    if total > limit - 65536:
                        tail = (tail + chunk)[-65536:]
                if total > limit:
                    tail_len = len(tail)
                    marker = b""
                    while True:
                        omitted = total - (limit - len(marker))
                        next_marker = f"\n--- [ltr: truncated {omitted} bytes] ---\n".encode("ascii")
                        if next_marker == marker:
                            break
                        marker = next_marker
                    if limit > len(marker) + tail_len:
                        out.seek(limit - len(marker) - tail_len)
                        out.write(marker)
                        out.write(tail)
                    else:
                        out.seek(limit - tail_len)
                        out.write(tail)
        except OSError as exc:
            self.logs[path.stem + "_log_error"] = exc.errno
            self.problem = f"log_error:{exc.errno}"
        finally:
            self.logs[path.stem + "_bytes"] = total
            self.logs[path.stem + "_truncated"] = total > limit

    def query(self, kind, cls):
        info = cls()
        check(query_job(self.job, kind, c.byref(info), c.sizeof(info), None))
        return info

    def request_stop(self, until):
        if self.grace_until is None:
            self.cancel_file.touch(exist_ok=False)
        self.grace_until = until
        check(signal(self.stop))

    def watch_tree(self, deadline):
        # Root exit must reap descendants even while SQLite blocks the supervisor.
        # Win32 waits take a DWORD of milliseconds. Plans may exceed 49 days.
        try:
            while True:
                end = min(deadline, self.grace_until or deadline)
                remaining = max(0, end - time.monotonic())
                signalled = wait([self.process, self.stop], min(INFINITE - 1, math.ceil(remaining * 1000)))
                if signalled:
                    if wait([self.process], 0):
                        self.cooperative_exit = self.grace_until is not None
                        break
                    if self.stopping:
                        break
                    continue  # New grace deadline. The normal timeout still applies.
                if time.monotonic() >= end:
                    self.reason = "timeout" if end == deadline else "cancelled"
                    break
            self.elapsed = time.monotonic() - self.started
            check(terminate(self.job, 1))
        except OSError as exc:
            self.problem = "termination_error"
            self.guard_error = exc

    def stop_guard(self):
        if self.stop:
            self.stopping = True
            signal(self.stop)
            if self.guard and self.guard.ident is not None:
                self.guard.join()
            close(self.stop)
            self.stop = None

    def begin_finish(self, reason):
        self.stop_guard()
        if self.guard_error:
            raise self.guard_error
        self.reason = self.reason or reason or ("cancelled" if self.grace_until is not None else None)
        self.deadline = time.monotonic() + 10

    def finish(self):
        # Reap incrementally so a slow descendant cannot stall other deadlines.
        stats = self.query(1, Accounting)
        if stats.active or any(reader.is_alive() for reader in self.readers):
            if time.monotonic() >= self.deadline:
                raise TimeoutError("process tree or log pipe still active")
            return None
        code = DWORD()
        check(exit_code(self.process, c.byref(code)))
        # Measure through the guard's observation, not delayed DB writes or pipe cleanup.
        result = dict(exit_code=code.value, seconds=round(self.elapsed, 3),
                      cpu_ms=round((stats.user + stats.system) / 10000, 2),
                      peak_bytes=self.query(9, Limits).peak_job, **self.logs)
        if self.grace_until is not None:
            result["graceful_exit"] = self.cooperative_exit
        message, key, payload = DWORD(), SIZE(), LPVOID()
        while dequeue(self.port, c.byref(message), c.byref(key), c.byref(payload), 0):
            if message.value == 10:  # JOB_OBJECT_MSG_JOB_MEMORY_LIMIT
                result["memory_limit_hit"] = True
                break
        else:
            if c.get_last_error() != 258:
                raise c.WinError(c.get_last_error())
        return result

    def close(self):
        self.stop_guard()
        close(self.job)
        if self.port:
            close(self.port)
        if self.process:
            close(self.process)
