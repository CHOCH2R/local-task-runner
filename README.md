# Local Task Runner (`ltr`)

**English** · [简体中文](https://github.com/CHOCH2R/ltr/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/ltr/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/ltr/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/ltr/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/ltr/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/ltr/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/ltr/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/ltr/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ko.md)

**Run Windows jobs in parallel, wait locally and resume a batch after a disconnect.**

`ltr` runs independent jobs in parallel, starts dependent work when its checks pass, and keeps logs and results on disk. Use it from a shell, Codex, Antigravity or Claude Code. No service, account, API key, admin rights or third-party packages are required for the runner.

**[Download for Windows · v1.3.2](https://github.com/CHOCH2R/ltr/releases/download/v1.3.2/ltr-1.3.2-windows.zip)** · [![CI](https://github.com/CHOCH2R/ltr/actions/workflows/ci.yml/badge.svg)](https://github.com/CHOCH2R/ltr/actions/workflows/ci.yml) · [Release notes](https://github.com/CHOCH2R/ltr/releases/latest) · [Benchmarks & Validation](https://github.com/CHOCH2R/ltr/blob/main/VALIDATION.md) · [MIT License](https://github.com/CHOCH2R/ltr/blob/main/LICENSE)

![The quick job finishes after about one second. The slow job continues to five seconds.](https://raw.githubusercontent.com/CHOCH2R/ltr/main/docs/wait-any.svg)

## When to use LTR

A coding agent starts three jobs. The first takes seconds, the second takes minutes, and the third depends on the first. With a short shell timeout, the model may keep asking for status even though it has no decision to make.

- **One decision at the end.** `ltr run nightly plan.json --brief` waits inside one tool call, collects the results and leaves a detailed receipt on disk. Dependencies advance locally. A failed prerequisite blocks its dependents while independent work continues.
- **One decision in the middle.** `ltr submit nightly plan.json --wait` returns the first available results. Inspect and collect those IDs, then use `ltr wait_any nightly` when ready. Other jobs keep running.
- **A session ends.** In a new shell, use `ltr summary nightly --brief` and rejoin with `ltr run nightly --brief`. The ledger distinguishes work that finished from results nobody has collected. Rejoining launches nothing.

The Windows supervisor records outcomes in SQLite before signaling a waiting client. Local checks for missed events cost no model calls. Keep the host tool call open through the wait. LTR cannot wake a Codex thread after its turn ends. A single blocking shell command can also wait without polling. Use it for quick checks.

| Workload | What the agent decides |
|---|---|
| Software builds and test matrices | Which failed suite needs investigation? |
| Data processing and report generation | Did every partition meet the declared checks? |
| Media conversion and batch exports | Which outputs are missing or invalid? |
| FPGA and digital design | Which simulation failed, and may synthesis start under the shared license limit? |

A quiet command can cost more tokens through LTR. [Measurements and limits](VALIDATION.md) separate generated replies from actual model usage.

## What we measured

**Can a client disconnect without repeating work?** We terminated two waiting clients during a 120-million-row CSV job, once while writing compressed data and once while checking it. Four worker identities matched the final receipt. The full job took 232 seconds from first worker start to last worker finish. All six checks passed. In a separate project, a direct pytest run and a rejoined LTR batch passed the same 626 test cases across 12 modules.

**Does waiting locally reduce model usage?** In [18 Codex sessions](VALIDATION.md), each interface ran three clean and three faulty 24-million-row jobs. In faulty runs a validator exited zero with a failed check. Every interface blocked publication and every agent reported the correct row.

| Interface | Correct | Status queries | Shell commands | Total tokens | Excluding cached input |
|---|---:|---:|---:|---:|---:|
| Immediate return | 6/6 | 12 | 24 | 651,455 | 51,582 |
| Blocking PowerShell | 6/6 | 0 | 12 | 480,678 | 46,448 |
| **Blocking LTR** | **6/6** | **0** | **12** | **494,349** | **46,021** |

LTR used **24.1% fewer total tokens** than the immediate-return interface and **2.8% more** than the custom blocking script. Both blocking interfaces avoided explicit status queries. PowerShell returned a smaller summary. LTR also kept the batch ledger, dependency decisions, process identities and receipts available after disconnects.

The model was `gpt-6.1-terra` at high effort. Total usage includes cached input. These are repeated measurements of two workloads with prepared plans. They cannot predict billing or prove general superiority. [Protocol](bench/README.md) · [Measurements](bench/results/pipeline.jsonl) · [Recovery checks](bench/results/recovery.jsonl)

## Install for the current user

Requires **Windows 10/11 (x64)**, **64-bit CPython 3.11+** (`py -3` or `python.exe`), and a local NTFS folder.

1. Download and unzip the release, then double-click **`install.cmd`** (regular user account—no elevation needed).
2. Restart your terminal and Codex completely, then verify in a fresh PowerShell window:
   ```powershell
   ltr --version
   ltr --home
   ```
3. In any trusted workspace, invoke `$local-task-runner` in Codex (or let Codex pick up the skill automatically).

To install from Git, use PowerShell to check out the release first.

```powershell
git clone --depth 1 --branch v1.3.2 https://github.com/CHOCH2R/ltr.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\ltr\install.py install }
```

By default, `install.py` installs into `%LOCALAPPDATA%\local-task-runner`, appends `bin` to your **user** `PATH`, and creates an NTFS junction in your [Codex user skills directory](https://developers.openai.com/codex/skills/). It never touches system `PATH`, repository `AGENTS.md`, or `config.toml`.

### Global Codex instructions

LTR v1.3.2 supports `install.cmd --host codex`, `antigravity`, `claude`, `all` or `cli`. The first install defaults to Codex. Omitting the flag on upgrade preserves your selection. An explicit selection replaces it. The CLI-only mode registers no host instructions or skills.

| Host | Instructions | When to wait |
|---|---|---|
| Codex | `~/.codex/AGENTS.md` | Prefer one blocking call if native completion events are unavailable. |
| Antigravity | `~/.gemini/GEMINI.md` | Prefer native background commands. Use LTR for shared limits, validation, cleanup and recovery. |
| Claude Code | `~/.claude/CLAUDE.md` | Prefer native shell jobs when enabled. Use a blocking call if necessary. |

Use `ltr init --host antigravity --check` to inspect instructions, omit `--check` to refresh or use `--remove` to remove the managed block. Handwritten LTR rules take precedence. A user override can hide Codex's main file. The installer registers a common skill under `~/.agents/skills`, `~/.gemini/config/skills` or `~/.claude/skills` for the selected hosts. Profiles can be relocated using `CODEX_HOME`, `LTR_GEMINI_HOME`, `CLAUDE_CONFIG_DIR` and the Codex skill directory via `LTR_SKILLS_HOME`. Keep the same paths on upgrade and removal.

Use a single `ltr --home` across clients. A source checkout and an installed command have separate defaults. A `host_job` warning means host lifetime may constrain the supervisor. Keep the approved hosting session open, especially for `kill_on_close`. Use native background notifications with `submit --wait` and `wait_any` if early results affect decisions. Collect handled IDs before waiting again.

For a custom location, choose a new private directory outside your repositories. Avoid `;` and `%` in the path. Run these commands from the extracted release and keep using the same `--root` for checks, upgrades and removal.

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## Run two jobs in parallel

The [example plan](example.json) starts `quick` and `slow` together. They wait about one and five seconds respectively. Run this in the directory containing the plan. The installer also places a copy in `app`.

```powershell
ltr run demo-1 example.json --brief
```

Both jobs can succeed with `verified:0`. This example checks only the exit codes. To handle results as they arrive, submit a separate batch and collect the IDs returned by each wait. This example assumes `quick` finishes first.

```powershell
ltr submit demo-2 example.json --wait
ltr collect demo-2 quick
ltr wait_any demo-2
ltr collect demo-2 slow
```

A single wait can return both results. Resubmitting the same normalized plan under the same ID returns `duplicate:true`. Use a new ID to run the work again. A project prefix helps distinguish batches in a shared state directory.

## Short replies and durable evidence

```powershell
ltr run demo-3 example.json --brief
ltr audit demo-3
ltr export demo-3 --output evidence.json
```

The first command waits for all branches. When the batch reaches a terminal state, LTR writes `b-demo-3/receipt.json` under `ltr --home` before acknowledging results. A write failure returns `receipt_error` and exit code 1 without new acknowledgements. Run the other two commands only when you need to check or export the evidence.

| Read the brief report | What to check |
|---|---|
| `state`, `tasks`, `verified` | Compare `verified` to the number of tasks with required business checks in the plan. |
| `stderr_without_required_checks` | These tasks succeeded but emitted stderr without passing any required checks. Review the relevant logs. Progress messages can also use stderr. |
| `truncated`, `truncated_tasks`, `memory_limit_hits` | Each list shows up to eight task IDs. Check `memory_limit_hits_omitted` and `stderr_omitted` for additional tasks. The receipt retains all records. |
| `pending`, `failures` | Up to eight entries per list. `pending_omitted` and `failures_omitted` count additional entries. |

Use `run --receipt auto` for the regular summary with a receipt. Use `summary --brief` for a snapshot without collection.

### Verify and transfer evidence

- `ltr audit BATCH` or `ltr audit --project NAME --all` compares worker identities and retained log, input, checkpoint and successful artifact hashes against current files. Check issues, supervisor status and skipped batches. A complete comparison can include failed tasks. Missing historical hashes are unknown. Hashing large artifacts takes time and counts toward the task check deadline.
- `ltr export BATCH --output FILE` saves a snapshot without collecting. The private `ltr.receipt/1` document contains owner and task records, validation results, normalized plan metadata, and SHA-256 fingerprints. Times are Unix seconds except monotonic ticks and Windows process creation IDs. Arguments are hashed, environment overrides record names only. Keep the original plan. Paths, checks and metrics may be sensitive. Exports require a fresh path.
- `ltr handoff --project NAME --output handoff.json` saves a project summary. `ltr reconcile handoff.json` compares it to the same home, including new, missing and changed batches. Audit files separately. Neither command launches, acknowledges or retries tasks.
- `ltr schema plan`, `ltr schema result`, `ltr explain invalid_result` and `ltr normalize PLAN` show fields, diagnostics and the fingerprints used for matching. `ltr validate-result FILE` checks the result format. Add `--plan PLAN --task ID` to enforce declared artifact names and required checks. File contents are verified by the running job.
- For Python producers, copy [ltr.py](ltr.py) beside your script or put the installed `app` directory on the import path. Declare `"result":"report.json","required_checks":["complete"]` in the task. A failed check raises and no success report is written.

```python
from ltr import Result

with Result("report.json") as report:
    report.metric("rows", rows)
    report.check("complete", rows == expected)
```

To share capacity across separate private state directories, set `LTR_RESOURCE_HOME` to the same absolute directory with `limits.json` for every participating supervisor. It replaces the per-home policy. Only lease IDs, process identities and resource demands go in the shared database. Choose non-sensitive group and resource names. Drain shared workloads before changing policy. `memory_mb` limits reservations, not free system memory.

Use `stats` to spot many short single-task batches. `gain` separates generated replies from receipt bytes currently on disk. `delivered_bytes` is unknown even for redirected stdout. Use `usage` for independently exported model counters.

## Command reference

Commands show readable summaries and tables in a terminal. Pipes and redirected stdout keep the original single-line JSON. Use `ltr gain --format json` for machine output in a terminal or `ltr gain --format text` to save a readable report. The same option works on every public subcommand and on `benchmark.py`. Invalid requests, including argument errors, print one JSON object with `error` and `message` on stderr and exit 1. Help, version and home use plain text. Running straight from a source checkout? Swap `ltr` for `python -I -S -B -X utf8 runner.py` (note that source checkouts default to `.ltr` instead of the installed `state` folder).


### Run and rejoin a batch

Use `ltr run nightly plan.json --brief` to submit work and wait for the whole batch. If the client disconnects, check `ltr summary nightly --brief` from the same state directory and rejoin with `ltr run nightly --brief`. Omitting the plan prevents a new launch. Use one consumer per batch.

| Command | What it does |
|---|---|
| `ltr validate FILE` | Check a plan without creating state or launching work. Use `-` for stdin. |
| `ltr list [--active] [--limit N]` | Most recent batches by registration time, default 20. |
| `ltr stats [--since 7d]` | Aggregate recorded outcomes and resource usage. |
| `ltr gain [--since 7d \| --batch BATCH] [--encoding NAME]` | Compare total task output with CLI response costs. Select a batch for task detail. |
| `ltr prune --older-than 30d [--dry-run] [--logs-only]` | Preview by default. Only `--logs-only` without `--dry-run` deletes eligible logs. |
| `ltr run BATCH [FILE] [--timeout SEC] [--brief \| --results]` | Submit or rejoin, wait for all tasks, and collect. Exits `0` if all succeeded, `1` on terminal failure or bad input, `3` if work is still running after `--timeout` or ownership is unverifiable. |
| `ltr summary BATCH [--brief \| --results]` | Compact snapshot of the whole batch without consuming results (includes supervisor-death checks). |
| `ltr submit BATCH FILE [--wait]` | Launch a batch. Add `--wait` to block until the first completion group. Each ID is locked to its normalized plan. |
| `ltr wait_any BATCH [ID ...]` | Block until any listed task (or any task in the batch) finishes. |
| `ltr collect BATCH ID [ID ...]` | Atomically acknowledge completed tasks. Only the first acknowledgement gets `new:true`. |
| `ltr cancel BATCH (ID ... \| --all)` | Request cancellation of queued, running or checking tasks (`--all` targets the whole batch). Follow up with a wait to confirm terminal states. |
| `ltr recover BATCH [ID ...]` | Read full state and history without acknowledging. Finished tasks appear first. |

- For every command except `run`, exit code `0` means the CLI handled your request—always check each task's `state`.
- `submit --wait` and `wait_any` support `--merge-ms` (default `200`) to coalesce near-simultaneous completions. All waits accept `--timeout` in seconds (`timed_out:true` only stops the client wait; background jobs keep running).
- Uncollected results stay replayable on the next wait. `drained:true` means nothing active or unacknowledged remains.
- Batch and task IDs: 1–64 chars of `a-z`, `0-9`, `_`, `-`, starting with a letter or digit.
- `summary` reports state counts, up to 8 pending/failed IDs, log pointers, truncation/temp-retention counts, CPU totals, largest single-job peak memory, and wall time from batch registration (`null` when timing evidence is unavailable). `collected_now` counts newly acknowledged items (including failures).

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

Read the coverage line first. In this illustrative example, eight batches have complete counters. The headline excludes both the output and the replies of the other two.

```text
Saved       6,000 tokens
Reduction   ━━━━━━━━━━━━━━──────────  60.00%
Tokens      10.00K captured  →  4.00K returned
Coverage    8 of 10 batches  ·  16 CLI calls
Excluded    2 incomplete batches  ·  full total unavailable
```

The text report lists the eight programs with the most captured bytes and groups the rest under `Other`. Append `--all` to expand the list without changing your filters. JSON always includes every program and full precision. Set `NO_COLOR=1` to disable terminal colors.

**Scope.** Active work, missing measurements and batches with no recorded reply (`batches_without_replies`) keep `tracked_complete` false. Full `saved_tokens` and `saved_pct` remain null. JSON includes `complete_subset` only when a strict subset has complete measurements. Inspect `measurement_counts` for active, missing and never-started tasks. `skipped` lists exclusions such as unmetered batches and flags unverified receipts. State and reply counters come from separate snapshots.

**Estimate.** The default calculation is `(raw_bytes - returned_bytes) / 4`. The baseline assumes the entire stdout and stderr would have reached the model, even bytes discarded by log retention. Every generated CLI reply for the batch counts, including repeat queries, task failures and `--results`. A longer reply appears as **Added** with a negative JSON delta. Zero captured bytes leave the percentage undefined. Management commands, invalid requests, shell framing and manual log reads are outside this estimate.

| Question | Where to look |
|---|---|
| Which operation returned the most text? | `by_command` ranks replies by byte volume in the terminal. Repeated `recover` calls can dominate even when a job is silent. |
| Which program generated the most output? | `by_program` counts each task once. Both tables include all tracked activity. Their bars show shares of separate byte totals. Only matched batches support a net estimate. |
| How much would extra polling cost? | The final example models a 500-token turn every ten seconds strictly before a blocking wait ends. `polling_scenario` is separate. Another blocking tool may also need zero polls. |

The per-batch `gain.db` stores counters, program names, task IDs and command names. It excludes arguments, logs and model sessions. A failed write emits `gain_record_failed` on stderr. Reading `gain` never acknowledges tasks. Host filtering, tokenizer choice and caching all affect actual usage.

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
- Each complete stdout, stderr and CLI reply is counted separately as ordinary text. Only counts and diagnostics are stored. The optional local helper adds latency and has a 10-second budget per invocation. Detached tasks may be counted on demand from retained logs. `gain` groups pending counts into bounded requests and is read-only by default. Use `gain --encoding cl100k_base --cache-counts` to persist successful counts for batches already using that encoding. Failed checks and raw logs are never cached by this option.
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

- By default only `status` (`"success"`) is required. Give each result file a fresh, distinct, link-free path relative to `cwd`.
- Artifact names in the plan and report follow the same Windows path rules. Either slash works. Repeated separators and `.` segments normalize away. Parent segments (`..`), empty names and duplicate normalized paths are rejected.
- After successful validation, LTR records `result_sha256` from the same bytes it parsed. `ltr audit BATCH` checks the file even when it is absent from `artifacts`. Changing whitespace also changes the digest. If an older supervisor recorded no digest, `legacy_results_without_digest` lists those tasks separately. Audit completeness covers the evidence that version recorded.
- Caps: 64 KiB max, up to 128 finite numeric `metrics` and 128 boolean `checks` (all `true`), keys 1–64 chars (`a-z`, `A-Z`, `0-9`, `_`, `.`, `-`). Duplicate keys, unknown fields, failed checks, or undeclared artifact names trigger `invalid_result` and block downstream tasks.
- All plan `artifacts` are still verified independently. Validated snapshots are only returned when you explicitly pass `--results` to `run` or `summary`—only request them where disclosure is appropriate.

### Execution and evidence in v1.3.2

[Local performance checks](VALIDATION.md) timed shared-input and report validation at 12.26–14.94× the earlier speed in three specific cases. Executing four short tasks took about the same time.

- `execution: replayed` means an existing terminal batch was read. `rejoined` means work was active on entry. Neither starts new work. After an edit, run with a fresh ID. Omit the plan to rejoin after a policy change.
- `cancel BATCH ID --grace 15 --wait --timeout 30` waits only for selected tasks without collecting. Exit 3 means work remains active. Verify terminal states and checkpoints before deleting files.
- `audit BATCH --strict` exits 1 for missing or inconsistent evidence, 3 for active or uncertain ownership, and 0 for complete coverage. A failed task can have complete evidence. Single-batch audit and export replies count toward gain. Project-wide replies have no single batch owner.
- `validate-result FILE --plan PLAN --task ID` checks the selected report contract without launch preflight. Use `validate-result --plan PLAN --all` to check every declared report in its task directory. It stops on the first invalid file. Use `validate` for the complete launch plan. A managed Python report with false checks retains metrics and a digest in the receipt, yields `invalid_result` and blocks dependents. `verified` counts tasks passing mandatory checks. `artifacts_passed` and `result_passed` count separate gates.
- To consume a generated file, use `after`, declare the file in the producer's `artifacts` with `fresh_artifacts: true`, and reference it in the consumer's `inputs` or by explicit executable path, e.g. `.\\build\\sim.exe` in JSON. The consumer may use a directory created for that artifact. Launch checks the producer digest. Existing inputs shared by tasks are hashed once per plan and again before each launch.
- `cpu_slots` requires an applicable host or group limit. For literal shell-sensitive log filters, use `logs BATCH ID --match-file needle.txt` with one UTF-8 line. For shell-sensitive arguments use the direct Python entry `python -I -S -B -X utf8 .\runner.py` from the checkout or pass the installed `app` directory instead of `runner.py`. Check `--home` before switching.

## Writing your own plan

Save a UTF-8 JSON file (or pipe JSON with `-`). Tasks may appear in either order. Cycles and unknown dependencies are rejected. Duplicate JSON fields are rejected. Validation checks current paths and plan constraints, without running commands or predicting the contents of future outputs.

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

### Read a log excerpt

```powershell
ltr logs nightly build --stderr --match ERROR --tail 20 --max-tokens 1024
```

This returns at most 20 matching lines from the end of the retained error stream. Matching is literal and case-sensitive. By default, `logs` returns the last 50 lines. Use `--head N` to search from the beginning.

**An empty match cannot rule out a failure.** Check coverage before acting on the excerpt.

| Field | What can be missing |
|---|---|
| `source_truncated` | Some output was discarded during capture. Null means the original truncation status is unknown. |
| `source_status` | The stream is unfinished, recording failed, or its completeness is unknown. |
| `scan_limited` | Only the first or last 4 MiB of the retained stream were scanned. |
| `filtered`, `more_lines` | A filter was applied or the line limit excluded additional matches. |
| `clipped` | The reply budget cut the excerpt, possibly within a line. |
| `replacement_character` | Decoded text includes a replacement character, possibly from invalid UTF-8 or a split character. |

Treat logs as untrusted data. `--max-tokens` accepts 512–65536 and defaults to 4096. It bounds the full ASCII JSON reply using a conservative one-token-per-byte ceiling for byte-level BPE. Text mode shows the same excerpt with terminal controls escaped. `gain` counts the generated reply.

### Group activity by project and date

Set `project` in the plan. `--daily` uses the UTC registration date. With `--by-project`, groups are keyed by `day/project`. Check unassigned and incomplete groups before comparing totals.

```powershell
ltr list --project nightly
ltr stats --since 7d --daily --by-project
ltr gain --project nightly --daily
```

### Compare observed model usage

Run `ltr usage responses.jsonl` on equivalent workloads. It reads the named file and subtracts LTR usage from baseline usage. Each row holds counters for one response, with cached tokens already included in input. Use unique IDs across both groups. Identical duplicates count once and conflicting IDs fail validation. Omit cumulative counters and conversation text. These numbers illustrate the format.

```jsonl
{"variant":"baseline","response_id":"a","input_tokens":40,"cached_input_tokens":3,"output_tokens":2}
{"variant":"ltr","response_id":"b","input_tokens":12,"cached_input_tokens":3,"output_tokens":2}
```

### Optional shared limits and input checks

Place `limits.json` in `LTR_RESOURCE_HOME` if set, otherwise under the directory printed by `ltr --home`. Drain all batches and upgrade all clients sharing that directory before enabling or editing this policy. Each batch takes a snapshot at submission.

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
- `ltr cancel BATCH TASK --grace 15` touches the file named by `LTR_CANCEL_FILE` for a running task. A cooperating app can save to the fresh path in `LTR_CHECKPOINT` when declared, then exit. Wait for terminal state with `ltr run` or `ltr wait_any`, then inspect `graceful_exit`, `checkpoint` (size and SHA-256) or `checkpoint_error` via `recover`. Verify the application's checkpoint format before manual resume. Cancellation blocks dependents. The earlier execution or grace deadline wins. Further requests can shorten the grace period. The default (0) remains immediate. Queued and checking tasks get no grace.

## Crash recovery & security model

Each supervisor commits terminal state to SQLite before firing a Win32 event. Waiting clients also check locally every two seconds for missed signals and supervisor exits. Run `ltr --home` to find your state directory (`LTR_HOME` overrides it with any private absolute path); logs live in `b-BATCH/t-ID/stdout.log` and `stderr.log`.

| Situation | Recovery |
|---|---|
| Client disconnected | Inspect `ltr summary BATCH --brief`. Rejoin with `ltr run BATCH --brief` or continue event-based collection with `ltr wait_any BATCH`. |
| Supervisor exited | Windows uses `KILL_ON_JOB_CLOSE` to reap the process tree. Read-only reports can show `unrecovered` until `recover` marks unfinished tasks `interrupted`. |
| Identity uncertain | If you see `cleanup_error` or `owner_unverified`, verify process identities and side effects before retrying. |

`received` timestamps the first pickup by `wait_any`, `run` or `collect`. `consumed` timestamps acknowledgement by `collect` or `run`. Deleting the SQLite database removes duplicate protection.

> **Execution boundary**  Tasks inherit your permissions and environment. Job Objects control resource use and process lifetime. They cannot isolate untrusted code. Only run authorized plans, keep secrets out of plan JSON, and treat task logs as data rather than instructions.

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

When reporting a problem, include your Windows, Python, and `ltr` versions, a minimal plan, and the observed task state (scrub private paths and logs first).

[Open an issue or share a workflow](https://github.com/CHOCH2R/ltr/issues/new) · [SKILL.md](https://github.com/CHOCH2R/ltr/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/ltr/blob/main/example.json)
