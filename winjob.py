"""Small Win32 binding for atomic process containment and kernel waits."""
import ctypes as c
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


def birth(handle):
    values = [U64() for _ in range(4)]
    check(times(handle, *(c.byref(x) for x in values)))
    return values[0].value


def identity(pid):
    h = open_process(0x101000, False, pid)  # synchronize + query limited information
    if not h and c.get_last_error() == 87:
        return None
    check(h)
    try:
        return None if wait([h], 0) else birth(h)
    finally:
        close(h)


def launch(job, argv, cwd, fds):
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
        check(create(argv[0], command, None, None, True,
                     subprocess.CREATE_NO_WINDOW | 0x80000, None, cwd,
                     c.byref(si), c.byref(pi)))
        close(pi.thread)
        return pi
    finally:
        delete(attrs)


class Job:
    def __init__(self, task, folder, log_limit):
        self.job = check(create_job(None, None))
        self.readers = []
        self.problem = None
        self.process = None
        self.start = time.monotonic()
        try:
            limits = Limits(flags=0x2000 | 0x200, job_memory=task["memory_mb"] * MIB)
            check(set_job(self.job, 9, c.byref(limits), c.sizeof(limits)))
            with ExitStack() as writers:
                stdin = writers.enter_context(open(os.devnull, "rb"))
                fds = [stdin.fileno()]
                for name in ("stdout", "stderr"):
                    read, write = os.pipe()
                    writers.callback(os.close, write)
                    fds.append(write)
                    reader = threading.Thread(target=self.drain, args=(
                        read, folder / (name + ".log"), log_limit))
                    reader.start()
                    self.readers.append(reader)
                pi = launch(self.job, task["argv"], task["cwd"], fds)
                self.process = pi.process
                self.pid = pi.pid
                self.created = birth(pi.process)
        except BaseException:
            self.close()
            raise

    def drain(self, fd, path, remaining):
        try:
            with os.fdopen(fd, "rb", buffering=0) as source, path.open("xb") as out:
                while chunk := source.read(65536):
                    out.write(chunk[:remaining])
                    remaining -= len(chunk)
                    if remaining < 0:
                        self.problem = "log_limit"
                        return
        except OSError as exc:
            self.problem = f"log_error:{exc.errno}"

    def query(self, kind, cls):
        info = cls()
        check(query_job(self.job, kind, c.byref(info), c.sizeof(info), None))
        return info

    def finish(self):
        # The root defines completion. No detached descendants survive it.
        check(terminate(self.job, 1))
        deadline = time.monotonic() + 10
        while (stats := self.query(1, Accounting)).active:
            if time.monotonic() >= deadline:
                raise TimeoutError("process tree still active")
            time.sleep(0.01)
        for reader in self.readers:
            reader.join()
        code = DWORD()
        check(exit_code(self.process, c.byref(code)))
        return dict(exit_code=code.value, seconds=round(time.monotonic() - self.start, 3),
                    cpu_ms=round((stats.user + stats.system) / 10000, 2),
                    peak_bytes=self.query(9, Limits).peak_job)

    def close(self):
        close(self.job)
        if self.process:
            close(self.process)
        for reader in self.readers:
            reader.join()
