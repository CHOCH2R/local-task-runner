"""Small Win32 binding for atomic process containment and kernel waits."""
import ctypes as c
import hashlib
import math
import msvcrt
import os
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


ticks = api("GetTickCount64", U64)
in_job = api("IsProcessInJob", BOOL, HANDLE, HANDLE, LPVOID)


def host_job():
    member = BOOL()
    if not in_job(-1, None, c.byref(member)):
        return "unknown"
    if not member.value:
        return None
    limits = Limits()
    if not query_job(None, 9, c.byref(limits), c.sizeof(limits), None):
        return "unknown"
    return "kill_on_close" if limits.flags & 0x2000 else "managed"


def identity(pid):
    h = open_process(0x101000, False, pid)  # synchronize + query limited information
    if not h and c.get_last_error() == 87:
        return None
    query_only = not h and c.get_last_error() == 5
    if query_only:
        h = open_process(0x1000, False, pid)
        if not h and c.get_last_error() == 87:
            return None
    check(h)
    try:
        if query_only:
            values = [U64() for _ in range(4)]
            check(times(h, *(c.byref(x) for x in values)))
            return None if values[1].value else values[0].value
        return None if wait([h], 0) else creation_time(h)
    finally:
        close(h)


class QueueExpired(TimeoutError):
    """The task's queue deadline elapsed during launch preparation."""


def launch(job, argv, cwd, fds, environment, queue_deadline):
    # Attach the job during CreateProcess. Even a crash before it returns cannot
    # leave a child outside the job. Only the three stdio handles are inherited.
    import subprocess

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
            f"{k}={v}\0" for k, v in sorted(environment.items(), key=lambda item: item[0].upper())))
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


find_change = api("FindFirstChangeNotificationW", HANDLE, LPCWSTR, BOOL, DWORD)
next_change = api("FindNextChangeNotification", BOOL, HANDLE)
close_change = api("FindCloseChangeNotification", BOOL, HANDLE)


class ProcessAudit:
    """One consumer for this Job's completion port. Notifications can be lost."""
    def __init__(self, job):
        self.job = job
        self.rows = {}
        self.handles = {}
        self.incomplete = False
        self.memory_hit = False
        self.image = api("QueryFullProcessImageNameW", BOOL, HANDLE, DWORD, LPVOID, LPVOID)
        self.post = api("PostQueuedCompletionStatus", BOOL, HANDLE, DWORD, SIZE, LPVOID)
        self.basic = getattr(c.WinDLL("ntdll"), "NtQueryInformationProcess", None)
        if self.basic:
            self.basic.argtypes = (HANDLE, DWORD, LPVOID, DWORD, LPVOID)
        self.thread = threading.Thread(target=self.observe, daemon=True)
        try:
            self.thread.start()
        except RuntimeError as exc:
            raise JobStartError("process_observer_start_error") from exc

    def identify(self, pid):
        row = self.rows[pid]
        handle = check(open_process(0x101000, False, pid))
        self.handles[pid] = handle
        member = BOOL()
        check(in_job(handle, self.job.job, c.byref(member)))
        if not member.value:
            row["error"] = "membership_unconfirmed"
            close(self.handles.pop(pid))
            return
        row["born"] = creation_time(handle)
        # PROCESS_BASIC_INFORMATION has six pointer-sized slots on x64.
        info = (SIZE * 6)()
        if self.basic and self.basic(handle, 0, info, c.sizeof(info), None) == 0 and info[4] == pid:
            row["parent_pid"] = info[5]
        size = DWORD(32768)
        path = c.create_unicode_buffer(size.value)
        check(self.image(handle, 0, path, c.byref(size)))
        row["image"] = path.value

    def observe(self):
        msg, key, payload = DWORD(), SIZE(), LPVOID()
        while dequeue(self.job.port, c.byref(msg), c.byref(key), c.byref(payload), INFINITE):
            if not key.value:
                return
            if msg.value == 10:
                self.memory_hit = True
            if msg.value not in (6, 7, 8):  # NEW_PROCESS, EXIT_PROCESS, ABNORMAL_EXIT_PROCESS
                continue
            pid = payload.value
            if not pid or (len(self.rows) >= 1024 and pid not in self.rows):
                self.incomplete = True
                continue
            row = self.rows.setdefault(pid, dict(pid=pid))
            if msg.value != 6:
                row.update(exit_tick_ms=ticks(), abnormal=msg.value == 8)
            elif "entry_tick_ms" in row:
                self.incomplete = True
            else:
                row["entry_tick_ms"] = ticks()
                try:
                    self.identify(pid)
                except OSError as exc:
                    row["winerror"] = exc.winerror
        self.incomplete = True

    def stop(self):
        if self.thread.is_alive():
            if not self.post(self.job.port, 0, 0, None):
                close(self.job.port)
                self.job.port = None
                self.incomplete = True
            self.thread.join()
        for pid, handle in self.handles.items():
            values = [U64() for _ in range(4)]
            code = DWORD()
            if times(handle, *(c.byref(x) for x in values)) and values[1].value:
                self.rows[pid]["exited"] = values[1].value
                if exit_code(handle, c.byref(code)):
                    self.rows[pid]["exit_code"] = code.value
            close(handle)
        self.handles.clear()

    def report(self, stats):
        self.stop()
        rows = list(self.rows.values())
        identified = sum("image" in r and "born" in r for r in rows)
        for r in rows:
            parent = self.rows.get(r.get("parent_pid"))
            if parent and "born" in parent and "born" in r and parent["born"] <= r["born"] <= parent.get("exited", 0):
                r["parent_born"] = parent["born"]
        complete = (not self.incomplete and len(rows) == identified == stats.total
                    and self.job.pid in self.rows and all(
                        "entry_tick_ms" in r and "exit_tick_ms" in r and "exit_code" in r for r in rows))
        return dict(root_pid=self.job.pid, total_processes=stats.total, active_processes_at_exit=stats.active,
                    identities_complete=identified == stats.total == len(rows) and not self.incomplete,
                    exit_events=sum("exit_tick_ms" in r for r in rows),
                    identified_processes=identified, unresolved_processes=max(0, stats.total - identified),
                    observation_complete=complete, tree_exited=stats.active == 0, records=rows)


class Job:
    def __init__(self, task, folder, log_limit, overflow, queue_deadline):
        self.tmp = folder / "tmp"
        env = dict(os.environ, **task.get("env", {}))
        self.cancel_file = folder / "cancel.request"
        self.grace_until = None
        self.stopping = False
        self.cooperative_exit = False
        self.termination_reason = None
        env.update(TEMP=str(self.tmp), TMP=str(self.tmp), TMPDIR=str(self.tmp),
                   LTR_CANCEL_FILE=str(self.cancel_file))
        env.pop("LTR_SHARDS", None)
        if "shards" in task:
            env["LTR_SHARDS"] = str(folder / "shards")
        env.pop("LTR_RESULT_FILE", None)
        env.pop("LTR_REQUIRED_CHECKS", None)
        if "result" in task:
            # Check names cannot contain commas.
            env["LTR_REQUIRED_CHECKS"] = ",".join(task.get("required_checks", ()))
            env["LTR_RESULT_FILE"] = os.path.normpath(os.path.join(task["cwd"], task["result"]))
        env.pop("LTR_CHECKPOINT", None)
        if "checkpoint" in task:
            env["LTR_CHECKPOINT"] = os.path.normpath(os.path.join(task["cwd"], task["checkpoint"]))
        self.job = None
        self.job_lock = threading.Lock()
        self.audit = None
        self.port = None
        self.watch_dirs = {os.path.join(task["cwd"], p): None for p in task.get("watch_dirs", ())}
        self.readers = []
        self.logs = {}
        self.last_output_tick = 0
        self.overflow = overflow
        self.problem = None
        self.deadline = None
        self.cleanup_started = None
        self.reason = None
        self.process = None
        self.guard = self.stop = self.guard_error = None
        created_tmp = False
        try:
            self.directory_activity()
            self.tmp.mkdir()
            created_tmp = True
            self.job = check(create_job(None, None))
            limits = Limits(flags=0x2000 | 0x400)
            if "memory_mb" in task:
                limits.flags |= 0x200
                limits.job_memory = task["memory_mb"] * MIB
            check(set_job(self.job, 9, c.byref(limits), c.sizeof(limits)))
            self.port = check(create_port(-1, None, 0, 1))
            association = CompletionPort(1, self.port)
            check(set_job(self.job, 7, c.byref(association), c.sizeof(association)))
            if task.get("process_audit"):
                self.audit = ProcessAudit(self)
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
                    deadline = math.inf if task["timeout"] is None else self.started + task["timeout"]
                    self.guard = threading.Thread(target=self.watch_tree, daemon=True, args=(deadline,))
                    self.guard.start()
                except (RuntimeError, OSError) as exc:
                    # Closing the job reaps its tree, but user code may already have run.
                    raise JobStartError("guard_start_error", self.pid, self.created) from exc
        except BaseException:
            launched = self.process is not None
            self.close()
            if not launched:
                for reader in self.readers:
                    reader.join(timeout=2)
                for name in ("stdout", "stderr"):
                    # Only a completed drain that created its own empty file may remove it.
                    if name + "_sha256" not in self.logs or self.logs.get(name + "_bytes") != 0:
                        continue
                    try:
                        (folder / (name + ".log")).unlink(missing_ok=True)
                    except OSError:
                        pass
                if created_tmp:
                    try:
                        self.tmp.rmdir()
                    except OSError:
                        pass
            raise

    def directory_activity(self):
        # Directory events cover names, sizes and last writes without scanning
        # an entire checkpoint tree on every sample. A missing path may appear later.
        changed = False
        for path, handle in self.watch_dirs.items():
            if handle and wait([handle], 0):
                changed = True
                if not next_change(handle):
                    close_change(handle)
                    self.watch_dirs[path] = handle = None
            if handle is None:
                handle = find_change(path, False, 1 | 2 | 8 | 16)
                if handle and handle != HANDLE(-1).value:
                    self.watch_dirs[path] = handle
                    changed = True
        return changed

    def drain(self, fd, path, limit):
        total = 0
        header = b""
        tail = b""
        digest = hashlib.sha256()
        # Only this suffix can be overwritten by the marker and 64 KiB tail.
        stable = max(0, limit - 65536 - 128)
        suffix = bytearray()
        try:
            with os.fdopen(fd, "rb", buffering=0) as source, path.open("xb") as out:
                while chunk := source.read(65536):
                    self.last_output_tick = time.monotonic()
                    self.logs[path.stem + "_last_output"] = time.time()
                    if total < 2:
                        header += chunk[:2 - total]
                    if total < limit:
                        retained = chunk[:limit - total]
                        out.write(retained)
                        prefix = max(0, stable - total)
                        digest.update(retained[:prefix])
                        suffix.extend(retained[prefix:])
                    total += len(chunk)
                    if total <= limit:
                        out.flush()  # Make a worker's flushed progress visible to local host tools.
                    if total > limit and self.overflow == "terminate":
                        self.termination_reason = self.problem = "log_limit"
                        # A late reader can outlive the supervisor's cleanup deadline.
                        with self.job_lock:
                            if self.job and not terminate(self.job, 1):
                                self.guard_error = c.WinError(c.get_last_error())
                                self.problem = "termination_error"
                        break
                    if total > limit - 65536:
                        tail = chunk if len(chunk) == 65536 else tail[len(chunk) - 65536:] + chunk
                if total > limit and self.overflow != "terminate":
                    wide = header == b"\xff\xfe"
                    if wide:
                        # Keep complete code units and never start with a low surrogate.
                        tail = tail[total % 2:]
                        if 0xdc <= tail[1] <= 0xdf:
                            tail = tail[2:]
                    marker = b""
                    while True:
                        head = limit - len(marker) - len(tail)
                        if wide:
                            head -= head % 2
                            if 0xd8 <= suffix[head - stable - 1] <= 0xdb:
                                head -= 2
                        omitted = total - head - len(tail)
                        next_marker = f"\n--- [ltr: truncated {omitted} bytes] ---\n".encode(
                            "utf-16-le" if wide else "ascii")
                        if len(next_marker) == len(marker):
                            marker = next_marker
                            break
                        marker = next_marker
                    out.seek(head)
                    out.write(marker + tail)
                    out.truncate()
                    suffix[head - stable:] = marker + tail
            digest.update(suffix)
            self.logs[path.stem + "_sha256"] = digest.hexdigest()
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
        first = self.grace_until is None
        self.grace_until = until
        if first:
            try:
                self.cancel_file.touch(exist_ok=False)
            except OSError:
                self.grace_until = None
                raise
        check(signal(self.stop))

    def watch_tree(self, deadline):
        # Root exit must reap descendants even while SQLite blocks the supervisor.
        # Win32 waits take a DWORD of milliseconds. Plans may exceed 49 days.
        try:
            while True:
                end = min(deadline, self.grace_until or deadline)
                remaining = max(0, end - time.monotonic())
                timeout = INFINITE if math.isinf(remaining) else min(INFINITE - 1, math.ceil(remaining * 1000))
                signalled = wait([self.process, self.stop], timeout)
                if signalled:
                    if wait([self.process], 0):
                        grace = self.grace_until
                        self.cooperative_exit = grace is not None and time.monotonic() <= min(deadline, grace)
                        break
                    if self.stopping:
                        self.termination_reason = self.termination_reason or self.reason
                        break
                    continue  # New grace deadline. The normal timeout still applies.
                if time.monotonic() >= end:
                    self.reason = "timeout" if end == deadline else "cancelled"
                    self.termination_reason = self.termination_reason or self.reason
                    break
            self.cleanup_started = time.monotonic()
            self.elapsed = self.cleanup_started - self.started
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
        self.reason = self.reason or reason
        self.stop_guard()
        if self.guard_error:
            raise self.guard_error
        self.reason = self.reason or ("cancelled" if self.grace_until is not None else None)
        self.deadline = (self.cleanup_started or time.monotonic()) + 10

    def exit_evidence(self):
        """Preserve confirmed root facts even when tree cleanup cannot be certified."""
        result = {}
        if self.cleanup_started is not None:
            result["seconds"] = round(self.elapsed, 3)
        if self.termination_reason:
            result["termination_reason"] = self.termination_reason
        code = DWORD()
        if wait([self.process], 0) and exit_code(self.process, c.byref(code)):
            result["exit_code"] = code.value
            if self.grace_until is not None:
                voluntary = self.cooperative_exit and self.termination_reason is None
                result["exited_during_grace"] = voluntary
                result["graceful_exit"] = voluntary and code.value == 0
        return result

    def finish(self):
        # Reap incrementally so a slow descendant cannot stall other deadlines.
        stats = self.query(1, Accounting)
        if stats.active or any(reader.is_alive() for reader in self.readers):
            if time.monotonic() >= self.deadline:
                raise TimeoutError("process tree or log pipe still active")
            return None
        if self.guard_error:
            raise self.guard_error
        result = self.exit_evidence()
        if "exit_code" not in result:
            raise OSError("root exit unconfirmed")
        result.update(tree_exited=True, processes=stats.total,
                      launched=time.time() - (time.monotonic() - self.started),
                      cpu_ms=round((stats.user + stats.system) / 10000, 2),
                      peak_bytes=self.query(9, Limits).peak_job, **self.logs)
        if self.audit:
            result["process_tree"] = self.audit.report(stats)
            if self.audit.memory_hit:
                result["memory_limit_hit"] = True
            return result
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
        for handle in self.watch_dirs.values():
            if handle:
                close_change(handle)
        self.watch_dirs.clear()
        if self.audit:
            self.audit.stop()
        with self.job_lock:
            if self.job:
                close(self.job)
                self.job = None
        if self.port:
            close(self.port)
            self.port = None
        if self.process:
            close(self.process)
            self.process = None
