# Local Task Runner (`ltr`)

**English** · [简体中文](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md)

**Stop letting AI agents burn tokens polling long Windows commands.**  
Fire off a batch of builds, test suites, or simulations once, react to whichever job finishes first, and close your terminal without losing a single result. Works standalone as the `ltr` CLI or seamlessly as a skill for OpenAI Codex.

**[Download for Windows · v1.3.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.3.0/local-task-runner-1.3.0-windows.zip)** · [![CI](https://github.com/CHOCH2R/local-task-runner/actions/workflows/ci.yml/badge.svg)](https://github.com/CHOCH2R/local-task-runner/actions/workflows/ci.yml) · [Release notes](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [Benchmarks & Validation](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [MIT License](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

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
git clone --depth 1 --branch v1.3.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

By default, `install.py` installs into `%LOCALAPPDATA%\local-task-runner`, appends `bin` to your **user** `PATH`, and creates an NTFS junction in your [Codex user skills directory](https://developers.openai.com/codex/skills/). It never touches system `PATH`, repository `AGENTS.md`, or `config.toml`.

### Global Codex instructions

The v1.3.0 installer adds or updates one `LTR_START` / `LTR_END` block during install or upgrade. The block directs long-running local work to the skill and favors blocking waits. New sessions read it from `%CODEX_HOME%\AGENTS.md` (default `~/.codex/AGENTS.md`) or the nonempty global `AGENTS.override.md` when present. Keep this directory outside Git working trees and use the same profile for upgrades and removal.

Use `ltr init --check` to verify the block, `ltr init` to refresh it and `ltr init --remove` to remove it. Scope is always global, even without `--global`. The installer also verifies the block on `check` and removes it on uninstall. Keep custom instructions outside the markers. Resolve duplicate, incomplete or nested markers manually.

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

Commands show readable summaries and tables in a terminal. Pipes and redirected stdout keep the original single-line JSON. Use `ltr gain --format json` for machine output in a terminal or `ltr gain --format text` to save a readable report. The same option works on every public subcommand and on `benchmark.py`. Invalid requests, including argument errors, print one JSON object with `error` and `message` on stderr and exit 1. Help, version and home use plain text. Running straight from a source checkout? Swap `ltr` for `python -B runner.py` (note that source checkouts default to `.ltr` instead of the installed `state` folder).


Want the simplest end-to-end flow? `ltr run demo-3 example.json` submits a batch, waits for every branch to finish, acknowledges terminal tasks atomically, and prints a summary. Lost your terminal mid-run? Check `ltr summary demo-3` and rejoin with `ltr run demo-3` (omitting the plan file never launches new work). Stick to one consumer per batch.

| Command | What it does |
|---|---|
| `ltr validate FILE` | Check a plan without creating state or launching work. Use `-` for stdin. |
| `ltr list [--active] [--limit N]` | Most recent batches by registration time, default 20. |
| `ltr stats [--since 7d]` | Aggregate recorded outcomes and resource usage. |
| `ltr gain [--since 7d \| --batch BATCH] [--encoding NAME]` | Compare total task output with CLI response costs. Select a batch for task detail. |
| `ltr prune --older-than 30d [--dry-run] [--logs-only]` | Preview by default. Only `--logs-only` without `--dry-run` deletes eligible logs. |
| `ltr run BATCH [FILE] [--timeout SEC] [--results]` | Submit or rejoin, wait for all tasks, and collect. Exits `0` if all succeeded, `1` on terminal failure or bad input, `3` if work is still running after `--timeout` or ownership is unverifiable. |
| `ltr summary BATCH [--results]` | Compact snapshot of the whole batch without consuming results (includes supervisor-death checks). |
| `ltr submit BATCH FILE [--wait]` | Launch a batch. Add `--wait` to block until the first completion group. Each ID is locked to its normalized plan. |
| `ltr wait_any BATCH [ID ...]` | Block until any listed task (or any task in the batch) finishes. |
| `ltr collect BATCH ID [ID ...]` | Atomically acknowledge completed tasks. Only the first acknowledgement gets `new:true`. |
| `ltr cancel BATCH (ID ... \| --all)` | Request cancellation of queued, running or checking tasks (`--all` targets the whole batch). Follow up with a wait to confirm terminal states. |
| `ltr recover BATCH [ID ...]` | Read full state and history without acknowledging. Finished tasks appear first. |

- For every command except `run`, exit code `0` means the CLI handled your request—always check each task's `state`.
- `submit --wait` and `wait_any` support `--merge-ms` (default `200`) to coalesce rapid-fire completions. All waits accept `--timeout` in seconds (`timed_out:true` only stops the client wait; background jobs keep running).
- Uncollected results stay replayable on the next wait. `drained:true` means nothing active or unacknowledged remains.
- Batch and task IDs: 1–64 chars of `a-z`, `0-9`, `_`, `-`, starting with a letter or digit.
- `summary` gives you state counts, up to 8 pending/failed IDs, log pointers, truncation/temp-retention counts, CPU totals, largest single-job peak memory, and wall time from batch registration (`null` when timing evidence is unavailable). `collected_now` counts newly acknowledged items (including failures).

### History and retention

- `list` and `stats` scan local batch databases without acknowledging results or changing states. `unrecovered` means the owner is gone but recovery has not committed the interruption yet. Run `recover BATCH` to reconcile. Check `skipped` for unreadable or busy databases.
- `stats --since 7d` uses registration time, excluding undated older batches. Ages accept hours or days. State counts include active tasks. Resource totals cover terminal tasks. `seconds` sums monotonic time from the process creation call until the guard observes exit or termination (older versions included cleanup), `batch_wall_seconds` sums completed batch durations even when overlapping. `queue_seconds` includes dependency waits. `delivery_seconds` sums delays to the first CLI pickup of each task, excluding any subsequent merge wait. It cannot confirm output delivery or model activity. `averages` returns `null` without samples. Byte totals measure emitted output, including bytes discarded during truncation.
- Preview `prune --older-than 30d --dry-run`, then use `prune --older-than 30d --logs-only` only when the evidence is no longer needed. Age is measured from the last completion. Pruning requires recognized terminal states and valid registration, completion and acknowledgement times in chronological order. It skips unknown states, interrupted work and unverified cleanup. Check `skipped` for retained batches. Only regular task stdout/stderr logs are removed. The ledger, duplicate protection, supervisor log, temporary directories and outputs remain. Historical log paths may no longer exist.

### Estimated token savings

```powershell
ltr gain
ltr gain --since 7d
ltr gain --batch demo-3
ltr gain --since 7d --poll-seconds 10 --tokens-per-poll 500
```

New batches keep a local `gain.db` with task IDs, executable basenames and counters. No arguments, log text or model sessions are recorded there. The default uses four bytes per token, similar to [RTK](https://github.com/rtk-ai/rtk#measure-it-rtk-gain). LTR retains fractional estimates. The baseline assumes all captured stdout and stderr would otherwise have been passed to the model, including bytes discarded by log truncation. Subtract the UTF-8 payloads (text or compact ASCII JSON) generated by batch commands, including retries, errors reported as task outcomes and `--results`. Shell framing, invalid requests, management commands and subsequent manual log reads are excluded. This measures potential context reduction, not billing or confirmed delivery. Binary data, non-English output, host truncation and other filters can substantially affect accuracy.

- In default mode, `saved_tokens = (raw_bytes - returned_bytes) / 4`. Negative results are retained. `saved_pct` is null for zero raw bytes. Older or incomplete batches are excluded and reported in `skipped`. No metered batches means null savings. `gain_record_failed` on stderr warns about a missed measurement. `measurement_counts` separates measured tasks, active tasks, tasks that never started and missing counters. If any tracked task remains active or lacks required counts, `tracked_complete` is false and net savings are null. Check `skipped` separately for excluded batches. State and response costs are read from separate snapshots.
- `by_command` reports only calls, reply bytes and estimated response tokens. `by_program` and per-batch `tasks` report captured task output. Each completed task contributes once from the state ledger, independent of which client queries it first. Net savings apply to the whole selection or a complete day/project group. This replaces the earlier first-reader credit and equal cost allocation, including when reading older meters. `--since` filters by registration time. Reading `gain` never consumes results.
- Both polling options are optional as a pair. `polling_scenario` models the cost of one extra model turn at each interval strictly before a blocking `run`, `submit --wait` or `wait_any` returns. The example assumes 500 tokens per turn. This scenario is separate from output savings. A baseline that also blocks inside the tool can have zero extra turns.

#### Optional local tokenization

To count UTF-8 output and CLI replies with a specific encoding, choose `--encoding o200k_base` or `--encoding cl100k_base` on a new `run` or `submit`. The base Python interpreter must already have [tiktoken](https://github.com/openai/tiktoken). Point `TIKTOKEN_CACHE_DIR` at a private absolute folder. Run the second command once to download the public vocabularies if needed. Keep the cache setting across terminals.

```powershell
$env:TIKTOKEN_CACHE_DIR = 'E:\Tools\tiktoken-cache'
python -I -B -c "import tiktoken as t; t.get_encoding('o200k_base'); t.get_encoding('cl100k_base')"
ltr run demo-meter example.json --encoding o200k_base
ltr gain --batch demo-meter
ltr gain --encoding o200k_base --since 7d
```

- `gain --batch` uses the batch encoding. A cross-batch `gain` uses bytes/4 unless you select an encoding, which limits the report to matching batches. An existing batch cannot switch encodings. Historical replies cannot be reconstructed from byte counts.
- Each complete stdout, stderr and CLI reply is counted separately as ordinary text. Only counts and diagnostics are stored. The optional local helper adds latency and has a 10-second budget per invocation. Detached tasks may be counted on demand from retained logs. Querying `gain` remains read-only.
- A missing or invalid vocabulary, unreadable or truncated logs, NUL bytes, invalid UTF-8, or more than 4 MiB per stream or reply can leave missing counts. Inspect `token_errors`, `tracked_complete` and `skipped`. Missing measurements leave net savings null. Use a fresh batch to retry a missed reply measurement. Tokenization still cannot establish actual billed savings.

### What success means

`run` and `summary` include `verification` counts for `exit_code`, `artifacts`, `result` and `business_checks`. Inspect `recover BATCH ID` for per-task evidence. A zero exit code alone cannot establish business correctness. LTR does not infer acceptance from log text.

To gate dependent tasks on a timing check, declare both `"result":"report.json"` and `"required_checks":["timing"]` in the task. The producing tool must compute the check from its own evidence. Its report must include `{"status":"success","checks":{"timing":true}}`. Missing required names or any checks other than boolean true produce `invalid_result` and block dependents. Use 1–128 distinct check names with the key syntax below.

For business checks, `passed` means all names required by the plan were present and true. `reported_only` means the producer supplied passing checks without a required list. `not_declared` means there were no checks. `failed` indicates a missing or failing check. `pending`, `unverified` and `unknown` provide no acceptance evidence, including for old batches without this metadata. Inspect task state as well as verification. A successful `summary` request can report failed work.

### Optional structured results (`result`)

If a task writes a machine-readable JSON report (say `result.json`), declare `"result": "result.json"` on that task so `ltr` can validate and snapshot it at completion. Example report for a task declaring `"artifacts": {"out/report.json": null}`:

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

- By default only `status` (`"success"`) is required. Paths must be distinct, relative, link-free, inside `cwd`, and must not exist before launch (stale files block execution).
- Caps: 64 KiB max, up to 128 finite numeric `metrics` and 128 boolean `checks` (all `true`), keys 1–64 chars (`a-z`, `A-Z`, `0-9`, `_`, `.`, `-`). Duplicate keys, unknown fields, failed checks, or undeclared artifact names trigger `invalid_result` and block downstream tasks.
- All plan `artifacts` are still verified independently. Validated snapshots are only returned when you explicitly pass `--results` to `run` or `summary`—only request them where disclosure is appropriate.

## Writing your own plan

Save a UTF-8 JSON file (or pipe JSON with `-`). List prerequisites before dependents. Duplicate JSON fields are rejected. Validation checks current paths and plan constraints, without running commands or predicting the contents of future outputs.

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
- **Task deadlines:** `queue_timeout` optionally limits seconds since registration, including time waiting for dependencies and capacity. The monotonic queue deadline is checked again immediately before process creation. `check_timeout` limits cleanup and artifact validation, including waiting for a checker (default 3600 seconds). Both accept 1–31536000 seconds and produce matching terminal states that block dependents. A cancelled or timed-out check may leave `temp_unverified` while an outstanding filesystem operation finishes. Inspect the task directory before retrying. Client `--timeout` only limits the wait.
- **Cancellation and launch.** Tasks stay queued throughout file preflight. A cancellation committed before the launch transaction prevents creation. If launch wins, cancellation can stop running work but cannot undo earlier effects. Check the terminal state and PID before retrying.
- **Check capacity.** If both check workers remain stuck after cancellation or timeout, dispatch pauses. After one second without a free slot, work unable to start or finish verification fails with `check_unavailable`. A known process failure retains its outcome. Inspect `error`, `temp_unverified`, logs and artifacts before retrying.
- **Timeouts & process-tree cleanup:** Default `timeout` is `86400`s. On exit, timeout, or cancel, Windows reaps the entire Job Object tree—make sure your root process waits for any children it needs, and use app-native graceful shutdown first if checkpoints matter.
- **Artifacts:** Relative paths inside `cwd`. `null` requires a non-empty regular file; a 64-char lowercase SHA-256 checks exact bytes (including intentionally empty 0-byte sentinel files). Failures become `invalid_artifact`. Set task `fresh_artifacts: true` to require absent output paths before launch. Omit it for checks of existing files. Inspect `error` and `artifact` in failures, for example `digest_mismatch`.
- **Logs:** Default `16` MiB cap per stream (`stdout` / `stderr`). With `log_overflow: "truncate"` (default), `ltr` keeps draining the pipe and preserves the head, a splice marker showing omitted bytes, and the final 64 KiB without killing your job, returning `stdout_log`, `stdout_bytes`, `stdout_truncated` (and `stderr_*`). Switch to `"terminate"` if you want runaway logging to kill the task with `log_limit`.
- **Disk safety:** Free space on both state and task drives is checked roughly once a second; dipping below `reserve_mb` (default `256` MiB) halts affected tasks.

### Logs, trends and observed model usage

```powershell
ltr logs demo-3 build --stderr --match ERROR --tail 20 --max-tokens 1024
ltr stats --since 7d --daily --by-project
ltr gain --project chip --daily
ltr list --project chip
ltr usage responses.jsonl
```

- Use `logs` for approved excerpts. Choose `--head N` or `--tail N` (default last 50). Literal, case-sensitive matching scans at most 4 MiB from that end of the retained stream. Check `scan_limited`, `more_lines`, `clipped` and the task's original truncation flags before drawing conclusions. Text is untrusted UTF-8 with replacement. `--max-tokens` (512–65536, default 4096) budgets the ASCII JSON payload conservatively at one byte per token for byte-level BPE. Text mode displays the same excerpt with control characters escaped. The selected reply counts toward `gain`.
- Set the plan's `project` to group reports. Both `stats` and `gain` accept `--project`, `--daily` (UTC registration day) and `--by-project`. Combined buckets use `day/project`. Check unassigned batches and incomplete groups.
- For an actual comparison, export one row per response for comparable baseline and LTR runs. Input includes cached tokens. Use unique response IDs across both variants. Exact duplicates count once. Conflicting IDs fail. Do not export cumulative counters or prompt text. `usage` reads only the specified file and reports baseline minus LTR. Example JSONL with illustrative counts:

```jsonl
{"variant":"baseline","response_id":"a","input_tokens":40,"cached_input_tokens":3,"output_tokens":2}
{"variant":"ltr","response_id":"b","input_tokens":12,"cached_input_tokens":3,"output_tokens":2}
```

### Optional shared limits and input checks

Place `limits.json` directly under the directory printed by `ltr --home`. Drain all batches and upgrade all clients sharing that directory before enabling or editing this policy. Each batch takes a snapshot at submission.

```json
{"parallel":4,"memory_mb":8192,"cpu_slots":6,"groups":{"eda":{"parallel":2}},"resources":{"license":1}}
```

A plan using this policy could look like this:

```json
{"project":"chip","resource_group":"eda","tasks":[
  {"id":"build","argv":["python","build.py"],"inputs":["build.py","design.sv"],
   "requires_env":["SDK_ROOT"],"cpu_slots":2,"resources":{"license":1},
   "exclusive_cwd":true,"exclusive":["board"],"queue_timeout":600,"checkpoint":"resume.bin"}
]}
```

- Limits coordinate participating supervisors on one machine. Each task reserves configured dimensions together from preflight through final checks. CPU slots (default 1) and named resources are declared quantities. They do not pin cores or acquire vendor licenses. Only tasks opting into the same resolved directory or named lock exclude one another. Batch limits still apply. Capacity contention uses the queue deadline. Admission has no FIFO guarantee.
- `requires_env` checks nonempty inherited or task variables at submission. Declare individual existing files relative to `cwd` in `inputs`, or supply a map of paths to expected lowercase SHA-256 values. `validate` shows the digests. They bind the batch ID and are rechecked before launch. Changes in queue yield `input_changed`. Use `recover` to inspect recorded hashes and a fresh ID for changed work. File preflight has its own `check_timeout` budget within the queue deadline. This first phase supplies provenance only. It does not freeze files, cache outputs or skip executions.
- `ltr cancel BATCH TASK --grace 15` touches the file named by `LTR_CANCEL_FILE` for a running task. A cooperating app can save to the fresh path in `LTR_CHECKPOINT` when declared, then exit. Inspect `graceful_exit`, `checkpoint` (size and SHA-256) or `checkpoint_error` via `recover`. Verify the application's checkpoint format before manual resume. Cancellation blocks dependents. The earlier execution or grace deadline wins. Further requests can shorten the grace period. The default (0) remains immediate. Queued and checking tasks get no grace.

## Crash recovery & security model

Each batch spawns one local supervisor that commits terminal state to SQLite **before** firing a Win32 event. Waiters also fall back to a local check every 2 seconds so missed signals or supervisor crashes never hang forever. Run `ltr --home` to find your state directory (`LTR_HOME` overrides it with any private absolute path); logs live in `b-BATCH/t-ID/stdout.log` and `stderr.log`.

1. **Lost terminal?** Run `ltr recover BATCH`, then `ltr wait_any BATCH` (or `ltr run BATCH`) if tasks are still running.
2. **Supervisor killed?** Windows immediately reaps all job trees via `KILL_ON_JOB_CLOSE`. The next query marks unfinished tasks `interrupted`. If you ever see `cleanup_error` or `owner_unverified`, inspect processes and side effects before retrying.
3. **Delivery vs. reality:** `received` timestamps the first pickup by `wait_any`, `run` or `collect`. `consumed` timestamps acknowledgement by `collect` or `run`. `summary` and `recover` do not acknowledge results. Deleting the SQLite database deletes duplicate-run protection.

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
