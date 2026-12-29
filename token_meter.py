"""Optional local token counts. Never import tiktoken in the supervisor."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
import sys
import threading

# SHA-256 of the public vocabularies used by tiktoken_ext.openai_public.
ENCODINGS = {
    "o200k_base": "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d",
    "cl100k_base": "223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7",
}
MAX_BYTES = 4 * 1024 * 1024


def measure(folder, encoding, line, pending):
    """Bound optional work and keep the response out of command lines and files."""
    if encoding not in ENCODINGS:
        return None, {}, "unknown_encoding"
    if line is not None and len(line.encode("utf-8")) > MAX_BYTES:
        line = None
    payload = json.dumps([line, pending]).encode()
    try:
        with subprocess.Popen(
            [sys._base_executable, "-I", "-B", str(Path(__file__).resolve()), encoding, str(folder)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        ) as child:
            # On Windows communicate(timeout=...) can block writing stdin before
            # it starts its timed wait. Cover both the write and the computation.
            timed_out = threading.Event()
            def abort():
                timed_out.set()
                try:
                    child.kill()
                except OSError:
                    pass
            guard = threading.Timer(10, abort)
            try:
                guard.start()
                output, _ = child.communicate(payload)
            finally:
                guard.cancel()
                if child.poll() is None:
                    try:
                        child.kill()
                    except OSError:
                        pass
                if guard.ident is not None:
                    guard.join()
            if isinstance(pending, dict):
                completed = {}
                for row in output.splitlines(keepends=True):
                    if not row.endswith(b"\n"):
                        break  # Incomplete line from a timed-out worker.
                    key, value = json.loads(row)
                    if key is None:
                        return None, completed, value
                    completed[key] = value
                return None, completed, "tokenizer_timeout" if timed_out.is_set() else "tokenizer_error"
            if timed_out.is_set() and child.returncode != 0:
                return None, {}, "tokenizer_timeout"
            if child.returncode == 0:
                return json.loads(output)
    except (OSError, RuntimeError, ValueError):
        return None, {}, "tokenizer_error"
    return None, {}, "tokenizer_unavailable"


def cached(encoding):
    cache = Path(os.getenv("TIKTOKEN_CACHE_DIR", ""))
    if not cache.is_absolute():
        return False
    url = f"https://openaipublic.blob.core.windows.net/encodings/{encoding}.tiktoken"
    path = cache / hashlib.sha1(url.encode()).hexdigest()
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == ENCODINGS[encoding]


def count_streams(folder, key, info, encoder):
    """Count complete UTF-8 streams independently. Never count a splice marker."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", key):
        return None, "invalid_task"
    directory = folder / ("t-" + key)
    total = 0
    for stream in ("stdout", "stderr"):
        size = info[stream + "_bytes"]
        if stream + "_log_error" in info:
            return None, "log_error"
        if info.get(stream + "_truncated"):
            return None, "truncated"
        if size > MAX_BYTES:
            return None, "too_large"
        path = directory / (stream + ".log")
        entry = path.lstat()
        if (not stat.S_ISREG(entry.st_mode) or entry.st_nlink != 1 or
                (directory.lstat().st_file_attributes | entry.st_file_attributes)
                & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            return None, "invalid_log"
        with path.open("rb") as source:
            finfo = os.fstat(source.fileno())
            if not stat.S_ISREG(finfo.st_mode) or finfo.st_nlink != 1 or not os.path.samestat(entry, finfo):
                return None, "invalid_log"
            raw = source.read(size + 1)
        if len(raw) != size:
            return None, "size_mismatch"
        digest = info.get(stream + "_sha256")
        if digest and hashlib.sha256(raw).hexdigest() != digest:
            return None, "digest_mismatch"
        if b"\0" in raw:
            return None, "binary"
        total += len(encoder.encode_ordinary(raw.decode("utf-8")))
    return total, None


def worker(encoding, folder):
    line, pending = json.load(sys.stdin)
    if not cached(encoding):
        if isinstance(pending, dict):
            return None, "cache_missing_or_invalid"
        return None, {}, "cache_missing_or_invalid"
    import tiktoken

    encoder = tiktoken.get_encoding(encoding)
    reply = len(encoder.encode_ordinary(line)) if line is not None else None
    if isinstance(pending, dict):
        for batch, keys in pending.items():
            if not re.fullmatch(r"b-[a-z0-9][a-z0-9_-]{0,63}", batch):
                raise ValueError("invalid batch")
            print(json.dumps([batch, count_finished(folder / batch, keys, encoder)]), flush=True)
        return None, None
    counts, error = count_finished(folder, pending, encoder)
    return reply, counts, ("reply_too_large" if reply is None else error)


def count_finished(folder, pending, encoder):
    counts = {}
    if pending:
        db_path = folder / "state.db"
        state_error = None
        try:
            finfo, dinfo = folder.lstat(), db_path.lstat()
            if (not stat.S_ISREG(dinfo.st_mode) or dinfo.st_nlink != 1 or
                    (finfo.st_file_attributes | dinfo.st_file_attributes)
                    & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                raise OSError("linked state database")
            uri = db_path.as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
                rows = list(db.execute("SELECT id,detail FROM task WHERE ended IS NOT NULL"))
        except (OSError, sqlite3.Error):
            state_error = "state_unavailable"
            rows = []
        for key, detail in rows:
            if key not in pending:
                continue
            info = json.loads(detail)
            if "stdout_bytes" not in info or "stderr_bytes" not in info:
                continue
            try:
                counts[key] = count_streams(folder, key, info, encoder)
            except UnicodeDecodeError:
                counts[key] = None, "invalid_utf8"
            except OSError:
                counts[key] = None, "log_unavailable"
    else:
        state_error = None
    return counts, state_error


if __name__ == "__main__":
    print(json.dumps(worker(sys.argv[1], Path(sys.argv[2]))))
