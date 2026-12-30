"""Optional local token counts. Never import tiktoken in the supervisor."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys

# SHA-256 of the public vocabularies used by tiktoken_ext.openai_public.
ENCODINGS = {
    "o200k_base": "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d",
    "cl100k_base": "223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7",
}
MAX_BYTES = 4 * 1024 * 1024


def database_uri(path, mode="ro"):
    # SQLite requires an empty authority. Keep UNC and extended Windows
    # prefixes in the path, including the escaped '?' in a device path.
    uri = path.as_uri()
    if not uri.startswith("file:///"):
        uri = uri.replace("file://", "file:////", 1)
    return uri + "?mode=" + mode


def measure(root, encoding, line, pending):
    """Stream the reply first, then complete task counts. Never persist text."""
    import subprocess
    import threading

    if encoding not in ENCODINGS:
        yield None, None, None, "unknown_encoding"
        return
    if line is not None and len(line.encode("utf-8")) > MAX_BYTES:
        yield "reply", None, None, "reply_too_large"
        line = None
    if line is None and not pending:
        return
    payload = json.dumps([line, pending]).encode()
    # Launch the real interpreter. Killing a Windows venv redirector would
    # leave its Python child holding both pipes beyond the timer.
    packages = os.getenv("LTR_TOKENIZER_SITE")
    if packages and (not Path(packages).is_absolute() or not Path(packages).is_dir()):
        yield None, None, None, "invalid_tokenizer_site"
        return
    timed_out = threading.Event()
    try:
        with subprocess.Popen(
            [sys._base_executable, "-E", "-P", "-B", str(Path(__file__).resolve()), encoding, str(root)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        ) as child:
            # Bound stdin writes as well as counting. A timeout keeps all
            # complete JSON lines already delivered by this worker.
            def abort():
                timed_out.set()
                try:
                    child.kill()
                except OSError:
                    pass

            guard = threading.Timer(10, abort)
            try:
                guard.start()
                with child.stdin:
                    child.stdin.write(payload)
                for row in child.stdout:
                    if row.endswith(b"\n"):
                        yield json.loads(row)
                if child.wait() == 0:
                    return
            finally:
                guard.cancel()
                if child.poll() is None:
                    abort()
                if guard.ident is not None:
                    guard.join()
    except (OSError, RuntimeError, ValueError):
        pass
    yield None, None, None, "tokenizer_timeout" if timed_out.is_set() else "tokenizer_error"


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


def worker(encoding, root):
    line, pending = json.load(sys.stdin)
    if not cached(encoding):
        yield None, None, None, "cache_missing_or_invalid"
        return
    if packages := os.getenv("LTR_TOKENIZER_SITE"):
        sys.path.insert(0, packages)
    import tiktoken

    encoder = tiktoken.get_encoding(encoding)
    if line is not None:
        yield "reply", None, len(encoder.encode_ordinary(line)), None
    for batch, keys in pending.items():
        if not re.fullmatch(r"b-[a-z0-9][a-z0-9_-]{0,63}", batch):
            raise ValueError("invalid batch")
        for key, value, issue in count_finished(root / batch, set(keys), encoder):
            yield batch, key, value, issue


def count_finished(folder, pending, encoder):
    db_path = folder / "state.db"
    try:
        finfo, dinfo = folder.lstat(), db_path.lstat()
        if (not stat.S_ISREG(dinfo.st_mode) or dinfo.st_nlink != 1 or
                (finfo.st_file_attributes | dinfo.st_file_attributes)
                & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise OSError("linked state database")
        uri = database_uri(db_path)
        with closing(sqlite3.connect(uri, uri=True, timeout=3)) as db:
            marks = ",".join("?" for _ in pending)
            rows = list(db.execute(f"SELECT id,detail FROM task WHERE ended IS NOT NULL AND id IN ({marks})",
                                   tuple(pending)))
    except (OSError, sqlite3.Error):
        yield None, None, "state_unavailable"
        return
    used = 0
    for key, detail in rows:
        info = json.loads(detail)
        if "stdout_bytes" not in info or "stderr_bytes" not in info:
            continue
        size = info["stdout_bytes"] + info["stderr_bytes"]
        # Inline metering only takes the first packet. Keep each task intact.
        if used and used + size > MAX_BYTES:
            break
        used += size
        try:
            value, issue = count_streams(folder, key, info, encoder)
        except UnicodeDecodeError:
            value, issue = None, "invalid_utf8"
        except OSError:
            value, issue = None, "log_unavailable"
        yield key, value, issue


if __name__ == "__main__":
    for result in worker(sys.argv[1], Path(sys.argv[2])):
        print(json.dumps(result), flush=True)
