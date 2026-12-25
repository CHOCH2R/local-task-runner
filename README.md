# Local Task Runner (`ltr`)

**English** · [简体中文](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md)

**Stop letting AI agents burn tokens polling long Windows commands.**  
Fire off a batch of builds, test suites, or simulations once, react to whichever job finishes first, and close your terminal without losing a single result. Works standalone as the `ltr` CLI or seamlessly as a skill for OpenAI Codex.

**[Download for Windows · v1.2.1](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.2.1/local-task-runner-1.2.1-windows.zip)** · [![CI](https://github.com/CHOCH2R/local-task-runner/actions/workflows/ci.yml/badge.svg)](https://github.com/CHOCH2R/local-task-runner/actions/workflows/ci.yml) · [Release notes](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [Benchmarks & Validation](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [MIT License](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![The quick job finishes after about one second. The slow job continues to five seconds.](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

## Why this exists

If you run slow local workloads—compilers, FPGA synthesis, test matrices, simulations—through an AI coding agent, two things get old fast:

1. **Polling tax.** Short shell timeouts bounce control back to the model every few seconds, re-sending your entire context just to ask *"done yet?"*
2. **Fragile terminal state.** Close a pane or lose a session mid-run, and you're left guessing what finished, what leaked orphan processes, and whether retrying is safe.

`ltr` fixes that with boring, rock-solid primitives: **one self-terminating Python supervisor per batch, Windows Job Objects for ironclad process-tree containment, and SQLite for durable state.** No background daemon, no open ports, no third-party packages, no admin rights, and no API keys.

> **Honest scope check:** If you just want to wait on a single process, plain PowerShell can do that too—in our [local comparison](VALIDATION.md), both ran the same 14 tests with zero metered model responses during the wait. Where `ltr` earns its keep is **dependency DAGs, `wait_any` streaming, cross-terminal recovery, duplicate-submission protection, and guaranteed process-tree cleanup**. Note also that the skill keeps waiting inside one long tool call when the host supports it, but it cannot magically wake an idle Codex thread after a turn has already ended.

## Install in 30 seconds

Requires **Windows 10/11 (x64)**, **64-bit CPython 3.11+** (`py -3` or `python.exe`), and a local NTFS folder.

1. Download and unzip the release, then double-click **`install.cmd`** (regular user account—no elevation needed).
2. Restart your terminal and Codex completely, then verify in a fresh PowerShell window:
   ```powershell
   ltr --version
   ltr --home
   ```
3. In any trusted workspace, invoke `$local-task-runner` in Codex (or let Codex pick up the skill automatically).

Prefer Git? One-liner from PowerShell:

```powershell
git clone --depth 1 --branch v1.2.1 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

By default, `install.py` installs into `%LOCALAPPDATA%\local-task-runner`, appends `bin` to your **user** `PATH`, and creates an NTFS junction in your [Codex user skills directory](https://developers.openai.com/codex/skills/). It never touches system `PATH`, `AGENTS.md`, or `config.toml`.

Want it on another drive (e.g. `D:` or `E:`)? Run this **instead** from the extracted folder—pick a fresh private directory outside your repos (no `;` or `%`) and pass the same `--root` whenever you check, upgrade, or uninstall:

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## Five-second test drive

In the [bundled example](example.json), `quick` (~1s) and `slow` (~5s) launch together. `submit --wait` hands control back as soon as `quick` finishes while `slow` keeps humming along. Even if you close the shell, `ltr recover demo-1` picks up right where you left off.

**Ask Codex directly:**

> Use `$local-task-runner` to run `example.json` as batch `demo-2`. Check and acknowledge each result as it arrives, and keep the wait inside the tool.

**Or drive it by hand in PowerShell** (a copy of `example.json` also lives under `app/` in your install directory):

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

If both tasks finish before you look, the first wait returns both at once. Resubmitting the exact same batch ID + plan is idempotent (`duplicate:true`, same PIDs); for an intentional rerun, pick a new ID. Since projects share one state root, prefixing batch IDs with your project name keeps things tidy.

## Command reference

Every command prints a single compact JSON line. Running straight from a source checkout? Swap `ltr` for `python -B runner.py` (note that source checkouts default to `.ltr` instead of the installed `state` folder).


Want the simplest end-to-end flow? `ltr run demo-3 example.json` submits a batch, waits for every branch to finish, acknowledges terminal tasks atomically, and emits one crisp JSON summary. Lost your terminal mid-run? Check `ltr summary demo-3` and rejoin with `ltr run demo-3` (omitting the plan file never launches new work). Stick to one consumer per batch.

| Command | What it does |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEC] [--results]` | Submit or rejoin, wait for all tasks, and collect. Exits `0` if all succeeded, `1` on terminal failure or bad input, `3` if work is still running after `--timeout` or ownership is unverifiable. |
| `ltr summary BATCH [--results]` | Compact snapshot of the whole batch without consuming results (includes supervisor-death checks). |
| `ltr submit BATCH FILE [--wait]` | Launch a batch. Add `--wait` to block until the first completion group. Each ID is locked to its normalized plan. |
| `ltr wait_any BATCH [ID ...]` | Block until any listed task (or any task in the batch) finishes. |
| `ltr collect BATCH ID [ID ...]` | Atomically acknowledge completed tasks. Only the first acknowledgement gets `new:true`. |
| `ltr cancel BATCH (ID ... \| --all)` | Signal queued or running tasks to stop (`--all` targets the whole batch). Follow up with a wait to confirm terminal states. |
| `ltr recover BATCH [ID ...]` | Read full state and history without acknowledging. Finished tasks appear first. |

- For every command except `run`, exit code `0` means the CLI handled your request—always check each task's `state`.
- `submit --wait` and `wait_any` support `--merge-ms` (default `200`) to coalesce rapid-fire completions. All waits accept `--timeout` in seconds (`timed_out:true` only stops the client wait; background jobs keep running).
- Uncollected results stay replayable on the next wait. `drained:true` means nothing active or unacknowledged remains.
- Batch and task IDs: 1–64 chars of `a-z`, `0-9`, `_`, `-`, starting with a letter or digit.
- `summary` gives you state counts, up to 8 pending/failed IDs, log pointers, truncation/temp-retention counts, CPU totals, largest single-job peak memory, and wall time from batch registration (`null` on older batches). `collected_now` counts newly acknowledged items (including failures).

### Optional structured results (`result`)

If a task writes a machine-readable JSON report (say `result.json`), declare `"result": "result.json"` on that task so `ltr` can validate and snapshot it at completion. Example report for a task declaring `"artifacts": {"out/report.json": null}`:

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

- Only `status` (`"success"`) is required. Paths must be distinct, relative, link-free, inside `cwd`, and must not exist before launch (stale files block execution).
- Caps: 64 KiB max, up to 128 finite numeric `metrics` and 128 boolean `checks` (all `true`), keys 1–64 chars (`a-z`, `A-Z`, `0-9`, `_`, `.`, `-`). Duplicate keys, unknown fields, failed checks, or undeclared artifact names trigger `invalid_result` and block downstream tasks.
- All plan `artifacts` are still verified independently. Validated snapshots are only returned when you explicitly pass `--results` to `run` or `summary`—only request them where disclosure is appropriate.

## Writing your own plan

Save a UTF-8 JSON file (or pipe JSON with `-`). List prerequisites before dependents.

```json
{
  "parallel": 2,
  "memory_mb": 4096,
  "reserve_mb": 256,
  "log_mb": 16,
  "log_overflow": "truncate",
  "tasks": [
    {
      "id": "build",
      "argv": ["python", "build.py"],
      "timeout": 3600,
      "env": {"OMP_NUM_THREADS": "2"},
      "memory_mb": 2048,
      "artifacts": {"out/report.json": null}
    },
    {
      "id": "check",
      "argv": ["python", "verify.py"],
      "after": ["build"],
      "decision_exit": 42
    }
  ]
}
```

- **Execution (`argv`, `cwd`, `env`):** `argv` runs the executable directly with no shell injection layer (pass an explicit interpreter like `python` or `pwsh.exe -NoProfile -File ...` for scripts). Relative `cwd` resolves against the submitting directory; relative executable paths resolve inside `cwd`; bare names search absolute `PATH` entries only. `stdin` is closed. `env` accepts string key-value overrides; `TEMP`, `TMP`, and `TMPDIR` are managed per task (`t-ID/tmp`) and cleaned up on exit (`temp_retained:true` flags anything left behind).
- **Dependencies & human gates:** Downstream tasks only run when all `after` dependencies finish `succeeded` (otherwise `blocked`). Configure a nonzero `decision_exit` (like `42`) to yield `needs_input`; once a human decides, submit the next approved stage under a fresh batch ID.
- **Concurrency & memory budgets:** 1–256 tasks per batch, `parallel` defaults to `2` (max `32`). Default batch memory budget is `4096` MiB (`2048` MiB per task or batch budget, whichever is smaller). Each task runs inside a Windows Job Object capping committed memory across its whole process tree. `memory_limit_hit:true` is a diagnostic hint when Windows delivers the limit event (its absence doesn't guarantee OOM didn't happen).
- **Timeouts & process-tree cleanup:** Default `timeout` is `86400`s. On exit, timeout, or cancel, Windows reaps the entire Job Object tree—make sure your root process waits for any children it needs, and use app-native graceful shutdown first if checkpoints matter.
- **Artifacts:** Relative paths inside `cwd`. `null` requires a non-empty regular file; a 64-char lowercase SHA-256 checks exact bytes (including intentionally empty 0-byte sentinel files). Failures become `invalid_artifact`. Use fresh output paths so stale files can't masquerade as new ones.
- **Logs:** Default `16` MiB cap per stream (`stdout` / `stderr`). With `log_overflow: "truncate"` (default), `ltr` keeps draining the pipe and preserves the head, a splice marker showing omitted bytes, and the final 64 KiB without killing your job, returning `stdout_log`, `stdout_bytes`, `stdout_truncated` (and `stderr_*`). Switch to `"terminate"` if you want runaway logging to kill the task with `log_limit`.
- **Disk safety:** Free space on both state and task drives is checked roughly once a second; dipping below `reserve_mb` (default `256` MiB) halts affected tasks.

## Crash recovery & security model

Each batch spawns one local supervisor that commits terminal state to SQLite **before** firing a Win32 event. Waiters also fall back to a local check every 2 seconds so missed signals or supervisor crashes never hang forever. Run `ltr --home` to find your state directory (`LTR_HOME` overrides it with any private absolute path); logs live in `b-BATCH/t-ID/stdout.log` and `stderr.log`.

1. **Lost terminal?** Run `ltr recover BATCH`, then `ltr wait_any BATCH` (or `ltr run BATCH`) if tasks are still running.
2. **Supervisor killed?** Windows immediately reaps all job trees via `KILL_ON_JOB_CLOSE`. The next query marks unfinished tasks `interrupted`. If you ever see `cleanup_error` or `owner_unverified`, inspect processes and side effects before retrying.
3. **Delivery vs. reality:** `received` timestamps the first read; `consumed` timestamps `collect`. Deleting the SQLite database deletes duplicate-run protection.

> **Security boundaries:** `ltr` inherits your account's permissions and environment. Windows Job Objects enforce resource limits and lifecycle cleanup—they are **not** a security sandbox for untrusted code. Only run authorized plans, keep secrets out of plan JSON, and treat task logs as untrusted data (never paste raw logs straight into prompt instructions).

## Check, upgrade, or uninstall

Finish or cancel active batches first, then run **one** of these from the source folder (pass the same `--root` if you installed to a custom path; use the new release's folder to upgrade):

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

Uninstalling removes the managed files, `ltr` launcher, user `PATH` entry, and skill junction while keeping your state history and install marker intact. Restart your terminal and Codex afterward. If `ltr` isn't picked up in a new shell, check `Get-Command ltr -All` or invoke `bin\ltr.cmd` directly. (If Python lives in a non-ASCII path outside your user profile without a Windows short name, install using an ASCII Python path.)

Run the real-process test suite anytime on Windows:

```powershell
python -B -m unittest -v test_runner test_install
```

Filing a bug? Include your Windows, Python, and `ltr` versions, a minimal plan, and the observed task state (scrub private paths and logs first).

[Open an issue or share a workflow](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)
