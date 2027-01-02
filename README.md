# Local Task Runner (`ltr`)

**English** · [简体中文](https://github.com/CHOCH2R/ltr/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/ltr/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/ltr/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/ltr/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/ltr/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/ltr/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/ltr/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/ltr/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ko.md)

**Run Windows jobs in parallel, wait locally and resume a batch after a disconnect.**

`ltr` runs independent jobs in parallel, starts dependent work when its checks pass, and keeps logs and results on disk. Use it from a shell, Codex, Antigravity or Claude Code. No service, account, API key, admin rights or third-party packages are required for the runner.

**[Download for Windows · v1.4.2](https://github.com/CHOCH2R/ltr/releases/download/v1.4.2/ltr-1.4.2-windows.zip)** · [![CI](https://github.com/CHOCH2R/ltr/actions/workflows/ci.yml/badge.svg)](https://github.com/CHOCH2R/ltr/actions/workflows/ci.yml) · [Release notes](https://github.com/CHOCH2R/ltr/releases/latest) · [Benchmarks & Validation](https://github.com/CHOCH2R/ltr/blob/main/VALIDATION.md) · [MIT License](https://github.com/CHOCH2R/ltr/blob/main/LICENSE)

**New in v1.4.2** · [Track process identities, queue work and measure cost](#managed-workloads). Follow live logs from your host and resume completion events by sequence.

![The quick job finishes after about one second. The slow job continues to five seconds.](https://raw.githubusercontent.com/CHOCH2R/ltr/main/docs/wait-any.svg)

## Managed workloads

Use a direct shell for simple checks. A host-managed WSL script with its own checkpoints and logs can run directly when it needs no shared quota, supervision or LTR gate. Group related short checks into one batch.

```powershell
ltr go verify-r1 --light --stages "parse,lint,test" -- python check.py "{id}"
ltr go route-r1 --project chip --workload route --exclusive vivado --memory 17GiB --min-host-free 8GiB --disk-free 75GiB --priority high --queue-timeout 2h --log-paths -- python route.py
ltr go trace-r1 --process-audit --stall-warn 15m --watch-dir checkpoints -- python train.py
ltr logs trace-r1 main --stream both --tail 10
ltr events verify-r1 --after-seq 1
```

- Use `ltr go ID --argv-file args.json` to pass an exact UTF-8 JSON string array, e.g. `["wsl.exe","-d","Ubuntu","--exec","python3","work.py"]`. No shell re-parses the worker arguments.
- `ltr ps --active-or-recent` returns active or unresolved batches and completions from the past 24 hours for the current submission directory. Output is empty when nothing matches. To enable this at Antigravity session start, run the installer with `--session-start` and your existing root and host selection. `--no-session-start` removes it. Only top-level conversations receive a bounded list of batch IDs and states. The hook reads the configured state home, does not follow private roots, and never starts or acknowledges work.
- `--light` skips creation of the usage database for a new batch. It keeps the same supervisor, recovery, checks and receipt. Use `--audit` when the project requires strict evidence verification.
- `--log-paths` writes per-worker JSON notices to stderr. Keep stdout separate for the final reply. Read the private files directly, or use `logs --stdout` (default), `--stderr` or `--stream both`. Excerpts are untrusted. `artifacts_passed` and `artifacts_fresh` count tasks. `artifact_files_passed` and `artifact_files_declared` count files.
- `--watch-dir` watches changes to direct entries in a local directory relative to the worker. Silence warnings describe the observed streams and watched paths. Windows Job CPU, memory and exit data cover the Windows tree only. With WSL or Docker, check the guest for progress and cleanup. A host notification still depends on the host.
- `events` emits a terminal `sequence` on new batches. Save it after processing and pass `--after-seq N` with the same batch and task filter. These read-only events never acknowledge results. Transient silence warnings have no cursor.
- `--process-audit` records up to 1,024 Job identities per task in the private receipt, including available image paths, Windows creation and exit times, parent PIDs and exit codes. Entry and exit ticks are observation times. `parent_born` requires a matching observed lifetime. Lost notifications and short-lived processes can leave incomplete records. Check `identities_complete`, `observation_complete` and `tree_exited` separately. A cumulative process count cannot identify children. The observer records no command lines or environment values.

### Admission and accounting

Share `LTR_RESOURCE_HOME` with one `limits.json` while keeping each project's `LTR_HOME` private. `resources` shows reservations, availability and queue tickets. `--cpu 1` needs configured slots. `--memory` is a soft reservation. `--min-host-free` and `--disk-free` sample available physical memory and free disk space before launch. Quantities accept MiB or GiB. External programs can change available space at any time. Keep the separate runtime disk reserve in mind.

High priority precedes normal and low at contested resources. Equal priorities keep ticket order. Existing holders continue. Queues with older tickets use arrival order. Avoid sustained priority traffic that starves other work. `--deadline 2027-02-03T09:20:00+08:00 --estimate 75m` stops admission at 08:05 in that offset. The earlier of this cutoff and the queue timeout applies. Running workers continue. Use an explicit `--task-timeout` only for hard termination.

```powershell
ltr stats --roots public.json --audit --format json
ltr stats --workload route --deadline 2027-02-03T09:20:00+08:00 --format json
```

Use a local file such as `{"build":"E:/lab/build-state","test":"E:/lab/test-state"}` listing only authorized roots. It replaces the default search root. The report aggregates counts, timings and resource measurements without task IDs, log excerpts or scores. OS permissions still govern access. Review skipped roots or batches, duplicate supervisor identities and unresolved work before drawing conclusions. Strict audit rechecks files in place and reports aggregate outcomes.

`stats` separates accumulated worker time, measured interval union, peak concurrency, queue time, Windows Job CPU and supervisor CPU through finalization. Use `--retry-of ID` for attributed retries. Label comparable successful samples with `--workload` for nearest-rank p50/p90/p95 estimates. The p90 deadline comparison uses observed queue plus runtime. It cannot guarantee a future slot or completion.

### Python clients and receipt compatibility

Import `ltr.py` from this release or the installed app directory. The client invokes the installed CLI on PATH. Keep the caller alive.

```python
import ltr

job = ltr.submit("sim-r1", ["python", "sim.py"], memory="3GiB", process_audit=True)
print(job.wait().result)
print(job.verify())
print(ltr.recover("sim-r1").inspect())
print(ltr.run_many("checks-r1", {"a": ["python", "a.py"], "b": ["python", "b.py"]}))
```

`recover(name).inspect()` is read-only. Its `wait()` method rejoins and acknowledges the whole batch. Check `cli_exit_code` on each reply. `load_receipt(path, sha256=...)` optionally checks an independently saved digest. It exposes `execution_succeeded` (process exits), `validation_succeeded` (business checks), `tree_exited`, `recovery_required`, `missing_evidence` and the original `raw` data. Unknown facts remain `None`. Revision 2 adds build, scheduler and observer metadata to `ltr.receipt/1`. Historical snapshots retain their original states and optional fields. Use strict audit to verify files on disk.

To report guest measurements, call `report.usage("container", **ltr.cgroup_usage())` inside a Linux container with readable cgroup v2 counters and a fresh, dedicated cgroup. CPU is cumulative and memory peak covers that cgroup's lifetime. For a shared cgroup measure CPU deltas separately. Use `guest_process` or `accelerator` for explicit worker measurements. Stats sum time and take the maximum peak within each reported scope. These values can overlap and are kept separate from Windows Job accounting.

## When to use LTR

A coding agent starts three jobs. The first takes seconds, the second takes minutes, and the third depends on the first. With a short shell timeout, the model may keep asking for status even though it has no decision to make.

- **One decision at the end.** `ltr run nightly plan.json --brief` waits inside one tool call, collects the results and leaves a detailed receipt on disk. Dependencies advance locally. A failed prerequisite blocks its dependents while independent work continues.
- **One decision in the middle.** Only in a persistent host, use `ltr submit nightly plan.json --wait --brief`. Collect handled IDs before the next wait. Otherwise split the work at decision points.
- **A session ends.** Start with `ltr inspect nightly`. It leaves the ledger and outstanding events untouched. Resume event delivery with `ltr wait_any nightly` and the same selection. For whole-batch work, `ltr run nightly --brief` waits and acknowledges **every** result, including outstanding events.

If submission returns an error, inspect the same ID before retrying. `registered:true` means that a batch exists. A lost reply alone cannot tell you whether a worker ran. Rejoining a live supervisor continues the wait. Interrupted workers do not restart automatically.

The Windows supervisor records outcomes in SQLite before signaling a waiting client. Local checks for missed events cost no model calls. Keep the host tool call open through the wait. LTR cannot wake a Codex thread after its turn ends. A single blocking shell command can also wait without polling. Use it for quick checks.

| Workload | What the agent decides |
|---|---|
| Software builds and test matrices | Which failed suite needs investigation? |
| Data processing and report generation | Did every partition meet the declared checks? |
| Media conversion and batch exports | Which outputs are missing or invalid? |
| FPGA and digital design | Which simulation failed, and may synthesis start under the shared license limit? |

A quiet command can cost more tokens through LTR. [Measurements and limits](https://github.com/CHOCH2R/ltr/blob/main/VALIDATION.md) separate generated replies from actual model usage.

## Local experiments

```powershell
ltr go train-r1 --gpu --stall-warn 15m --watch progress.json -- python train.py
ltr go chip-r1 --exclusive vivado --reserve-memory-mb 17000 --audit -- python route.py
ltr ps --format json
```

`go` returns compact JSON. Supply a batch ID to rejoin or replay identical work. Omit it for a new ID on every invocation. Automatic IDs appear in the final reply. Use `ps` to find an in-flight job. If delivery fails, check `inspect BATCH` before retrying. Use a new ID and fresh outputs for retests.

By default `go` reserves up to 2048 MiB for scheduling without imposing a memory cap or a runtime deadline. Choose an estimate that reflects the workload. `--hard-memory-mb` and `--task-timeout` enforce hard limits. Existing `exec` and plan defaults still apply to those interfaces. `--gpu` is shorthand for `--exclusive gpu`. All users must share the same resource root and lock name. `--slots N` requests configured CPU capacity. Only `--threads N` sets OMP, MKL, OpenBLAS and NumExpr thread counts.

Keep the full call alive in one host task. Silence means no new stdout or stderr and no observed change in size or modification time for watched files or declared outputs. `--stall-warn` reports elapsed silence, cumulative CPU time and peak Job memory on stderr without terminating work. Quiet compute can be healthy. An independent `ltr events BATCH` subscriber receives JSON Lines for existing completions and live warnings and outcomes without collecting results. Add `--once` for the first event. Host notifications depend on the host. `ps` covers this state root and its shared pool. It cannot certify the whole machine is idle.

For a timed reminder use the host timer when available. Silence warnings on stderr keep the caller running. For a host completion notification during a long job, start a separate background `ltr events BATCH --live --once` after registration. It skips existing completions and current warnings. Narrow it with `--task ID`. Stop on `drained`. For gap-free observation within one subscription, keep the stream open. Use `wait_any` for durable pending delivery. Durations accept seconds or `30s`, `15m` and `2h`. Plan durations stay in seconds.

## Verified shards

For a cooperative Python worker, declare `"inputs":["worker.py","data.csv"]` and `"shards":{"a":[],"b":[],"merge":["a","b"]}` on its task. Make the supplied `ltr.py` importable and bind all code and data affecting reuse. Write private files for each shard, then commit them after validation.

```python
from ltr import Shards

parts = Shards()
for key in parts.pending:
    data = compute(key, parts)  # Read prerequisites through parts.directory(parent).
    (parts.directory(key) / "data").write_bytes(data)
    parts.commit(key, ["data"])
```

After checking the old worker has stopped, run `ltr run trial-2 plan.json --resume-from trial-1 --brief --audit` from the original directory and project. Use new paths for fresh outputs. The new batch copies verified files, checks parent commits and leaves missing or damaged shards and their dependents pending. The graph can grow. Changed worker bindings trigger full recomputation in the new batch with `reuse_skipped:shard_contract_changed`. Other tasks still run normally. A commit records file integrity. The worker owns scientific validation.

## Auditing and sealing

`ltr run trial-1 plan.json --brief --audit` combines output preflight, execution, receipt publication and a strict evidence check. Failed verification withholds acknowledgement. A failed experiment can have complete evidence. Check both `state` and `audit`. Use `inspect` to compare kernel identity across installations.

With the project idle, run `ltr seal --project chip --output chip.seal.json` outside the state directory. Verify later with `ltr seal --project chip --verify chip.seal.json`. The manifest covers private batch files including receipts, logs and committed shards. The check also audits bound inputs and outputs, rejects unacknowledged work and unexpected files, and reports outcomes separately. Keep the manifest in trusted storage. A seal is a point-in-time digest inventory, not a lock or a digital signature. Explicit collection, recovery via a wait, and pruning can change the ledger.

To freeze one round while other work continues, repeat `--batch ID`. Extend an earlier inventory into a new file with `--extend` and additional IDs. Previous entries are rechecked. Verification of a selection ignores other batches. Whole-project verification checks membership changes and refuses unidentified batch directories.

```powershell
ltr seal --project chip --batch r1 --output first.json
ltr seal --project chip --extend first.json --batch r2 --output both.json
ltr seal --project chip --verify both.json
```

A failed experiment can have complete evidence. For a malformed result that was safely read within the 64 KiB limit, LTR saves the exact rejected bytes privately as `t-ID/rejected.result`, binds the digest to the receipt and retains the reason. Treat this file and archives as sensitive. A valid report with a false check keeps its metrics. Review `strict_complete` for strict audit coverage and `state` for execution outcomes.

For a historical rejection, use `ltr seal --project chip --record-failure bad=repair --output failures.json` after reviewing both batches. The repair ID is optional and must identify a successful member when given. The manifest records failure reasons, outstanding acknowledgements and hashes of uncommitted shard files. For an older unrecorded rejection, it embeds the currently available bytes as `observed_at_seal`. Those bytes cannot prove the original contents. This exception never acknowledges results, changes their status or excuses digest mismatch, unresolved cleanup or missing evidence.

## Repeated experiments

```powershell
ltr exec chip-r83 --project chip --exclusive synth --reserve-memory-mb 17000 --no-task-timeout --input-manifest snapshot.sha256 --artifact timing.rpt --result report.json --check timing -- python route.py
ltr inspect chip-r83 --verify-inputs
ltr compare --project chip --sort WNS --where "IPC>=0.90"
```

The example reserves a scheduling estimate of 17000 MiB. LTR imposes no memory cap or runtime deadline on this worker. The host and operating system may still impose limits. For a reminder, keep the original command alive and run `ltr inspect chip-r83 --notify-after 7200` separately in a host that signals command completion. It returns at completion or after two hours of worker runtime. For a DAG add `--task ID`. A reminder does not terminate work or acknowledge events. The host delivers notifications.

| Option | Scope |
|---|---|
| `--memory-mb` | Batch scheduling budget, default 4096 MiB. An explicit per-task request raises the implicit budget to fit one worker. |
| `--reserve-memory-mb` | Scheduling only. In a plan use task `reserve_memory_mb` instead of task `memory_mb`. |
| `--task-memory-mb` | Reservation and hard Job memory cap. Default cap is the smaller of 2048 MiB and the batch budget. |
| `--task-timeout` | Terminates the process tree at the runtime deadline, default 86400 s. Use `--no-task-timeout` or JSON `"timeout":null` to disable. |
| `--queue-timeout` | Registration to launch, including dependency waits. Omit for unlimited queueing. |
| `--exclusive NAME`, `--exclusive-cwd` | Cooperative mutual exclusion. Named locks work without a policy in a shared state directory. |
| `--resource NAME=N`, `--resource-group`, `--cpu-slots` | Request configured capacity. Use the same policy and resource directory for every participant. |

Use `ltr capabilities` for active limits and protocol support. `ltr resources` shows live reservations and queue tickets by supervisor PID. A ticket gives older contenders precedence on the blocking dimension. Other resources remain available. Positions reflect registered tickets, not every queued task. The optional `min_free_mb` in limits.json defers new workers when available physical memory is low. `resources --process vivado.exe` observes external processes without reserving anything.

Save this plan as `flow.json` and provide a worker that accepts a frequency and writes its report to the second argument.

```json
{"project":"chip","parameters":["round","freq"],"tasks":[
  {"id":"route","argv":["python","route.py","${freq}","${round}-${freq}.json"],
   "reserve_memory_mb":17000,"timeout":null,"exclusive":["synth"],
   "input_manifests":["snapshot.sha256"],"result":"${round}-${freq}.json","required_checks":["timing"]}
],"memory_mb":20000}
```

```powershell
ltr validate flow.json --param round=r83 --matrix freq=225,250 --brief
ltr run chip-grid83 flow.json --param round=r83 --matrix freq=225,250 --brief
```

Parameters substitute strings once in parsed JSON, including path keys. Supply trusted values, especially with command interpreters. `--matrix` expands one axis into independent copies with IDs prefixed by `m0-`, `m1-`, etc. Give each point distinct outputs. Use `--param freq=250` for one point. Inspect expanded plans with `normalize`. Repeating a batch ID checks the normalized fingerprint. Use a new ID for fresh work.

Each UTF-8 SHA256SUMS entry contains a hex digest, two spaces (or space and asterisk), and a path relative to the worker directory. The 8 MiB limit applies to each manifest. LTR binds the list and its members and checks again before launch. Keep snapshots stable during execution. Use repeated `--input` for individual files.

The `acceptance` field summarizes declared checks. `not_configured` means no business gate. `reported_only` means checks were reported without required names. A failed gate can retain verified artifacts and numeric metrics. `inspect` shows process, artifact and check outcomes, pending actions and runner versions. Legacy batches may lack version information. Input mismatches with `--verify-inputs` return 1. To verify relocated files use `inspect --verify-inputs` or `audit` with `--map-root OLD=NEW` and absolute directories. Original records remain unchanged.

Set a task's `"conditions":{"target":"board-a","strategy":"default"}` to describe fixed experimental conditions. These strings are public in the receipt. With `--baseline ID`, compare reports `baseline_input_id`, `same_inputs` (null when unknown) and any `changed_conditions`. Differences are descriptive even when inputs vary. Review the declared conditions before interpreting them. Use `$${name}` to pass a literal `${name}` in a parameterized template. Different matrix points must have distinct output paths.

`compare --project NAME` ranks completed tasks including failures. Check acceptance and input IDs before selecting a result. Use `--task ID`, `--ascending`, repeated numeric `--where`, `--baseline BATCH` for matching task deltas, and `--limit N` (default 20). `--csv FILE` saves the displayed rows to a new file. Input IDs identify recorded bindings only.

`storage --project NAME` totals ledger and log sizes. `archive --project NAME --output FILE.zip` exports private evidence snapshots and digest-checked logs, compressing successful streams. Inspect skipped counts. Project inputs and outputs stay in place. Preview `prune --project NAME --successful-only --older-than 30d --details` before adding `--logs-only`. Archiving never deletes originals.

## What we measured

**Can a client disconnect without repeating work?** We terminated two waiting clients during a 120-million-row CSV job, once while writing compressed data and once while checking it. Four worker identities matched the final receipt. The full job took 232 seconds from first worker start to last worker finish. All six checks passed. In a separate project, a direct pytest run and a rejoined LTR batch passed the same 626 test cases across 12 modules.

**Does waiting locally reduce model usage?** In [18 Codex sessions](https://github.com/CHOCH2R/ltr/blob/main/VALIDATION.md), each interface ran three clean and three faulty 24-million-row jobs. In faulty runs a validator exited zero with a failed check. Every interface blocked publication and every agent reported the correct row.

| Interface | Correct | Status queries | Shell commands | Total tokens | Excluding cached input |
|---|---:|---:|---:|---:|---:|
| Immediate return | 6/6 | 12 | 24 | 651,455 | 51,582 |
| Blocking PowerShell | 6/6 | 0 | 12 | 480,678 | 46,448 |
| **Blocking LTR** | **6/6** | **0** | **12** | **494,349** | **46,021** |

LTR used **24.1% fewer total tokens** than the immediate-return interface and **2.8% more** than the custom blocking script. Both blocking interfaces avoided explicit status queries. PowerShell returned a smaller summary. LTR also kept the batch ledger, dependency decisions, process identities and receipts available after disconnects.

The model was `gpt-6.1-terra` at high effort. Total usage includes cached input. Each interface ran both scenarios three times using prepared plans. [Protocol](https://github.com/CHOCH2R/ltr/blob/v1.4.0/bench/README.md) · [Measurements](https://github.com/CHOCH2R/ltr/blob/v1.4.0/bench/results/pipeline.jsonl) · [Recovery checks](https://github.com/CHOCH2R/ltr/blob/v1.4.0/bench/results/recovery.jsonl)

## Install for the current user

Requires **Windows 10/11 (x64)**, **64-bit CPython 3.11+** (`py -3` or `python.exe`), and a local NTFS folder.

1. Unzip the Windows release. Open PowerShell in that directory and run `.\install.cmd` as a regular user.
2. Restart your terminal and Codex completely, then verify in a fresh PowerShell window:
   ```powershell
   ltr --version
   ltr --home
   ```
3. In any trusted workspace, invoke `$local-task-runner` in Codex (or let Codex pick up the skill automatically).

To install from Git, use PowerShell to check out the release first.

```powershell
git clone --depth 1 --branch v1.4.2 https://github.com/CHOCH2R/ltr.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\ltr\install.py install }
```

By default, `install.py` installs into `%LOCALAPPDATA%\local-task-runner`, appends `bin` to your **user** `PATH`, and creates an NTFS junction in your [Codex user skills directory](https://developers.openai.com/codex/skills/). Only selected host profiles are updated. Keep them separate from projects. System `PATH` and `config.toml` remain untouched.

### Global Codex instructions

The installer builds `bin\ltr.exe` using existing x64 MSVC and Windows SDK tools when available, otherwise the Windows .NET Framework compiler. It downloads no compiler. Arguments pass directly to Python after your shell processes them. Use a file for complex scripts. Without the compiler, use the checkout. `.\install.cmd --state-dir E:\jobs\state` persists a default without moving old batches. `--home-dir` takes precedence over `LTR_HOME`, then the installed default.

LTR v1.4.2 supports `.\install.cmd --host codex`, `antigravity`, `claude`, `all` or `cli`. The first install defaults to Codex. Omitting the flag on upgrade preserves your selection. An explicit selection replaces it. The CLI-only mode registers no host instructions or skills.

| Host | Instructions | When to wait |
|---|---|---|
| Codex | `~/.codex/AGENTS.md` | Prefer one blocking call if native completion events are unavailable. |
| Antigravity | `~/.gemini/GEMINI.md` | Prefer native background commands. Use LTR for shared limits, validation, cleanup and recovery. |
| Claude Code | `~/.claude/CLAUDE.md` | Prefer native shell jobs when enabled. Use a blocking call if necessary. |

Use `ltr init --host antigravity --check` to inspect instructions, omit `--check` to refresh or use `--remove` to remove the managed block. Handwritten LTR rules without markers remain manual. Existing managed blocks update in place, preserving notes outside the markers. A user override can hide Codex's main file. The installer registers a common skill under `~/.agents/skills`, `~/.gemini/config/skills` or `~/.claude/skills` for the selected hosts. Profiles can be relocated using `CODEX_HOME`, `LTR_GEMINI_HOME`, `CLAUDE_CONFIG_DIR` and the Codex skill directory via `LTR_SKILLS_HOME`. Keep the same paths on upgrade and removal.

Run `ltr host` before choosing a wait strategy. `host_job` describes the original immediate Windows job, or `unknown` for older batches. A different client reports `client_job`. Neither can prove survival across command boundaries. If the host may reap descendants, keep a single `run --brief` alive or split the plan at decision points. Windows events wake the local client. The host controls agent notifications.

`ltr --home` prints the effective directory. Set `$env:LTR_HOME = 'E:\jobs\state'` or consistently use `ltr --home-dir E:\jobs\state COMMAND`. Source and installed defaults differ. Installed `init` manages instructions only for registered hosts. `init --check` distinguishes managed rules from manual rules and shadowed Codex guidance. Both `init --check` and `install.py check` exit 1 for manual or shadowed instructions. Manual rules are preserved.

For a custom location, choose a private directory that does not yet exist outside your repositories. Avoid `;` and `%` in the path. Run these commands from the extracted release and keep using the same `--root` for checks, upgrades and removal.

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## Run without a plan file

Use a direct command for quick checks. For one recoverable job, `exec` waits, records logs and saves a receipt by default. The task ID is `main`.

```powershell
ltr exec regression-1 -- python -m pytest
```

Reconnect with `ltr run regression-1 --brief`. Reusing the batch ID never reruns the job. `--timeout` limits client waiting. Arguments following `--` go to the program. Normal shell quoting and variable expansion still apply.

If command exit reaps children, keep the full `go`, `exec` or `run` alive in one host call. Avoid `submit` and client `--timeout` there. After a client timeout rejoin whole batches with `run BATCH --brief`. If the original call required an audit, rejoin with `ltr run BATCH --brief --audit`. LTR remembers required audits for new registrations and pending work. On older installations repeat the flag explicitly. For events, repeat `wait_any` with the same selection. After lost auto-collection replies, inspect `recover` first. In a terminal, agents can request `--format json` before `-- PROGRAM`.

`exec` also supports `--cwd`, `--project` and a per-worker `--task-timeout`. For four workers at the default per-task memory, use `--parallel 4 --memory-mb 8192`. Validation reports `memory_parallel_upper_bound` when memory limits concurrency. Dependencies and shared quotas can reduce it further.

For repeated invocations of the same worker, use stages. Here a and b may overlap, then check and publish run in order.

```powershell
ltr exec batch-1 --stages "a,b check publish" --artifact "{id}.out" --result "{id}.json" --check ready -- python worker.py "{id}"
```

Commas group IDs. Spaces separate stages. With `--stages`, `{id}` expands in arguments and paths. Each task must produce its own fresh nonempty artifact and fresh report with `checks.ready` true. Repeat `--artifact` and `--check` as needed. The default parallel limit is two. Use JSON for different commands, input digests, custom resources or different timeouts per worker. See `ltr schema plan` and command `--help` for normal use.

## Run two jobs in parallel

The [example plan](example.json) starts `quick` and `slow` together. They wait about one and five seconds respectively. Run this in the directory containing the plan. The installer also places a copy in `app`.

```powershell
ltr run demo-1 example.json --brief
```

Both jobs can succeed with `verified:0`. This example checks only the exit codes. To handle results as they arrive, submit a separate batch and collect the IDs returned by each wait. This example assumes `quick` finishes first.

```powershell
ltr submit demo-2 example.json --wait --brief
ltr collect demo-2 quick
ltr wait_any demo-2 --brief
ltr collect demo-2 slow
```

A single wait can return both results. Resubmitting the same normalized plan under the same ID returns `duplicate:true`. Use a new ID to run the work again. A project prefix helps distinguish batches in a shared state directory.

## Short replies and durable evidence

See the [execution and delivery contracts](https://github.com/CHOCH2R/ltr/blob/main/docs/contracts.md) for what each status proves and the regression tests that cover it. An audit reads shared inputs once per identical path and policy within a batch. It checks every expected digest and reads the files again on the next audit.

```powershell
ltr run demo-3 example.json --brief
ltr audit demo-3
ltr export demo-3 --output evidence.json
```

The first command waits for all branches. When the batch reaches a terminal state, LTR writes `b-demo-3/receipt.json` under `ltr --home` before acknowledging results. A write failure returns `receipt_error` and exit code 1 without new acknowledgements. Run the other two commands only when you need to check or export the evidence.

| Read the brief report | What to check |
|---|---|
| `state`, `tasks`, `verified` | Compare `verified` to the number of tasks with required business checks in the plan. |
| `stderr_without_required_checks` | Expected progress on stderr needs no extra query. Investigate unexpected diagnostics or gaps in acceptance evidence. |
| `truncated`, `truncated_tasks`, `memory_limit_hits` | Each list shows up to eight task IDs. Check `memory_limit_hits_omitted` and `stderr_omitted` for additional tasks. The receipt retains all records. |
| `pending`, `failures` | Up to eight entries per list. `pending_omitted` and `failures_omitted` count additional entries. |

Brief batch JSON also fits 4096 bytes. Root failures come before blocked tasks. `details_omitted` flags additional reductions for size. For a failed task use `ltr recover BATCH ID --results` or `ltr logs BATCH ID --stderr` instead of relying on absolute log paths.

Use `run --receipt auto` for the regular summary with a receipt. Use `summary --brief` for a snapshot without collection.

### Verify and transfer evidence

- `ltr audit BATCH` or `ltr audit --project NAME --all` compares worker identities and retained log, input, checkpoint and successful artifact hashes against current files. Check issues, supervisor status and skipped batches. A complete comparison can include failed tasks. Missing historical hashes are unknown. Hashing large artifacts takes time and counts toward the task check deadline.
- `ltr export BATCH --output FILE` saves a snapshot without collecting. The private `ltr.receipt/1` document contains owner and task records, validation results, normalized plan metadata, and SHA-256 fingerprints. Times are Unix seconds except monotonic ticks and Windows process creation IDs. Arguments are hashed, environment overrides record names only. Keep the original plan. Paths, checks and metrics may be sensitive. Exports require a fresh path.
- `ltr handoff --project NAME --output handoff.json` saves a project summary. Version 2 lists decision, failure, blocked and uncollected IDs separately. `has_failed_checks` marks rejected checks. `has_result_error` marks a missing or invalid report. Both can accompany `needs_input`. Version 1 files remain comparable on their original fields. `ltr reconcile handoff.json` compares it to the same home, including new, missing and changed batches. Audit files separately. Neither command launches, acknowledges or retries tasks.
- `ltr schema plan`, `ltr schema result`, `ltr explain invalid_result` and `ltr normalize PLAN` show fields, diagnostics and the fingerprints used for matching. `ltr validate-result FILE` checks the result format. Add `--plan PLAN --task ID` to enforce declared artifact names and required checks. File contents are verified by the running job.
- For Python producers, copy [ltr.py](ltr.py) beside your script or put the installed `app` directory on the import path. Declare `"result":"report.json","required_checks":["complete"]` in the task. Managed `Result` writes metrics and false checks on normal block exit. The producer can continue. A complete report with a false check yields `check_failed` and blocks dependents. The helper writes `status: failed` for false checks. Older producers can still emit `success` with false checks, which also fail acceptance. After the block, `report.require_passed()` reads the saved report and checks all reported and plan-required names. The supervisor supplies `LTR_REQUIRED_CHECKS` to managed producers. Do not override it. If `require_passed()` raises after the block, the saved report survives a nonzero exit. An exception escaping the block itself prevents publication of a partial report. The helper cannot certify artifacts or process cleanup. Standalone checks raise after writing. Place publication in a gated downstream task.

```python
from ltr import Result

with Result("report.json") as report:
    report.metric("rows", rows)
    report.check("complete", rows == expected)
```

To share capacity across separate private state directories, set `LTR_RESOURCE_HOME` to the same absolute directory with `limits.json` for every participating supervisor. It replaces the per-home policy. By default the pool records opaque ticket IDs, priorities, supervisor identities and demands. Set `LTR_SHARE_LABELS=1` on a participating supervisor to disclose its project, batch and task names to everyone with access to the pool. Choose non-sensitive group and resource names. Drain shared workloads before changing policy. `memory_mb` limits reservations, not free system memory.

Use `stats` to spot many short single-task batches. `gain` separates generated replies from receipt bytes currently on disk. `delivered_bytes` is unknown even for redirected stdout. Use `usage` for independently exported model counters.

## Command reference

Commands show readable summaries and tables in a terminal. Pipes and redirected stdout keep the original single-line JSON. Use `ltr gain --format json` for machine output in a terminal or `ltr gain --format text` to save a readable report. The same option works on `benchmark.py` and individual reports. Outside `query` and `session` streams, invalid requests, including argument errors, print one JSON object with `error` and `message` on stderr and exit 1. Help, version and home use plain text. Running straight from a source checkout? Swap `ltr` for `python -I -S -B -X utf8 runner.py` (note that source checkouts default to `.ltr` instead of the installed `state` folder).

### Run several queries with one startup

When you already need multiple reports, pipe one UTF-8 JSON argument array per line to `ltr query`. Each line gets the same JSON result as an individual command. A single request can still use the normal CLI.

```powershell
'["summary","nightly","--brief"]',
'["logs","nightly","compile","--stderr","--tail","10"]',
'["validate-result","reports/timing.json"]' | ltr query
```

Use `ltr query --status` to get the physical `line` number, `exit_code` and `result` for each request. Rejected requests include `error` and `message`. Blank lines produce no reply. PowerShell can serialize an argument array with `ConvertTo-Json -Compress -InputObject $argv`. Use forward slashes in hand-written JSON paths or escape backslashes.

Read replies in order. By default each reply is flushed before the next request. A malformed or rejected line returns `line`, `error` and `message` on stdout. Later requests continue. At EOF the process exits 1 if any request failed, otherwise 3 if any returned 3, otherwise 0. Check each result, including `complete` and `state`.

For offline reports, `ltr query --status --batch-size 32` can commit usage for replies about the same batch together. A reply longer than 65,536 characters flushes the group immediately. Send the whole input and close stdin. Up to 64 replies can be buffered. Keep the default of 1 for interactive request/reply loops.

Use `ltr session` only with **trusted** argument arrays. It accepts commands that launch programs, modify state or write files, runs them sequentially and returns a status envelope for each request. A failed line does not stop later commands. Use a single plan for dependencies or parallel work. Pass file paths instead of stdin for plans. Run event streams separately. The client exits at EOF and leaves no service running.

Use `ltr query --help` for the command list. Use file paths for plans and set `--home-dir` before `query` for the whole stream. No submissions, waits, cancellation, collection, pruning or `--cache-counts`. Normal metering still applies. `summary` and `recover` preserve batch files, including after supervisor exit. Queries reread files and state, so replies can reflect different instants. Use `run` or `wait_any` for waiting.

### Run and rejoin a batch

Use `ltr run nightly plan.json --brief` to submit work and wait for the whole batch. If the client disconnects, check `ltr summary nightly --brief` from the same state directory and rejoin with `ltr run nightly --brief`. Omitting the plan prevents a new launch. Use one consumer per batch.

| Command | What it does |
|---|---|
| `ltr validate FILE [--brief]` | Check a plan without creating state or launching work. `--brief` returns static input and generated binding counts. Use `-` for stdin. |
| `ltr list [--active] [--limit N]` | Most recent batches by registration time, default 20. |
| `ltr stats [--since 7d]` | Aggregate recorded outcomes and resource usage. |
| `ltr gain [--since 7d \| --batch BATCH] [--encoding NAME]` | Compare total task output with CLI response costs. Select a batch for task detail. |
| `ltr prune --older-than 30d [--dry-run] [--logs-only]` | Preview by default. Only `--logs-only` without `--dry-run` deletes eligible logs. |
| `ltr run BATCH [FILE] [--timeout SEC] [--brief \| --results]` | Submit or rejoin, wait for all tasks, and collect. Exits `0` if all succeeded, `1` on terminal failure or bad input, `3` if work is still running after `--timeout` or ownership is unverifiable. |
| `ltr summary BATCH [--brief \| --results]` | Compact snapshot of the whole batch without consuming results (includes supervisor-death checks). |
| `ltr submit BATCH FILE [--wait [--brief] [--collect]]` | Launch a batch. Add `--wait` to block until the first completion group. Each ID is locked to its normalized plan. |
| `ltr wait_any BATCH [ID ...] [--brief] [--collect] [--limit N]` | Block until any listed task (or any task in the batch) finishes. |
| `ltr collect BATCH ID [ID ...] [--brief]` | Atomically acknowledge completed tasks. Only the first acknowledgement gets `new:true`. |
| `ltr cancel BATCH (ID ... \| --all) --wait` | Request cancellation of queued, running or checking tasks (`--all` targets the whole batch). Wait for selected tasks to stop. |
| `ltr recover BATCH [ID ...]` | Read full state and history without acknowledging. Finished tasks appear first. |

- `go`, `exec` and `run` require all tasks to succeed for exit code `0`. Other commands can succeed on failed batches. Check task states separately from report and audit results.
- `submit --wait` and `wait_any` merge nearby completions for `--merge-ms` (default 200). Client wait timeouts exit 3. Check task and host state before retrying.
- `active` and `drained` refer to the selected tasks. Check `batch_active` for the whole batch. Unacknowledged completions repeat, including blocked tasks.
- Add `--brief` to `submit --wait`, `wait_any` or `collect` to omit bulk digests. For a single consumer, `--collect` on either wait acknowledges all returned events before reply. Use `recover` after a lost reply. Keep separate acknowledgement when handling must precede collection.
- `submit --wait` and `wait_any` accept `--limit N` (1–256). With `--brief` or `--collect` the default is 16 events. Brief event JSON bodies are bounded to 4096 bytes. Oversized diagnostic fields set `details_omitted`. Even if `active:false`, consume further pages while `more:true`. One brief page fits a single `collect --brief`, even on retry. Combining pages can exceed the budget. In that case no ID is acknowledged.
- `ltr recover BATCH ID --results` returns a single saved report and file digests, including valid reports retained after a process failure. Plain recovery omits these fields. Only request evidence appropriate for the current audience.
- `checks_required` and `checks_passed` count tasks with required business checks. Prefer `checks_passed` over its compatibility alias `verified`. Older batches can have an unknown requirement count. Compare `succeeded` to all tasks separately.
- Batch and task IDs: 1–64 chars of `a-z`, `0-9`, `_`, `-`, starting with a letter or digit.
- `summary` reports state counts, up to 8 pending/failed IDs, log pointers, truncation/temp-retention counts, CPU totals, largest single-job peak memory, and wall time from batch registration (`null` when timing evidence is unavailable). `collected_now` counts newly acknowledged items (including failures).

### History and retention

- `list` and `stats` scan local batch databases without acknowledging results or changing states. `unrecovered` means the owner is gone but recovery has not committed the interruption yet. Resume the original wait to record the interruption. Check `skipped` for unreadable or busy databases.
- `stats --since 7d` uses registration time, excluding undated older batches. Ages accept hours or days. State counts include active tasks. Resource totals cover terminal tasks. `seconds` sums monotonic time from the process creation call until the guard observes exit or termination (older versions included cleanup), `batch_wall_seconds` sums completed batch durations even when overlapping. `queue_seconds` includes dependency waits. `delivery_seconds` sums delays to the first CLI pickup of each task, excluding any subsequent merge wait. It cannot confirm output delivery or model activity. `averages` returns `null` without samples. Byte totals measure emitted output, including bytes discarded during truncation.
- If audit reports `prune_pending` after an interruption, repeat the same authorized `prune --logs-only` command with its age filter. It reconciles a completed deletion or resumes for the same file. Reappeared or replaced logs are protected.
- Preview `prune --older-than 30d --dry-run`, then use `prune --older-than 30d --logs-only` only when the evidence is no longer needed. Age starts at the latest recorded registration, completion, pickup or acknowledgement. Pruning requires recognized terminal states and valid timestamps. Successive timestamps can differ by up to one second in reverse order to accommodate small clock adjustments. It skips unknown states, interrupted work and unverified cleanup. Check `skipped` for retained batches. Only regular task stdout/stderr logs are removed. The ledger, duplicate protection, supervisor log, temporary directories and outputs remain. Historical log paths may no longer exist.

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

The external meter `LTR_HOME/.usage/b-ID.db` stores counters, program names, task IDs and command names. It excludes arguments, logs and model sessions. Observation never appends to legacy in-batch `gain.db`. Explicit `gain --cache-counts` can copy pending historical counts to the external meter. Set `LTR_NO_METER=1` to skip recording CLI replies. Exclude `.usage` from evidence archives. A failed write emits `gain_record_failed` on stderr. Reading `gain` never acknowledges tasks. Host filtering, tokenizer choice and caching all affect actual usage.

#### Optional local tokenization

To count UTF-8 output and CLI replies with a specific encoding, choose `--encoding o200k_base` or `--encoding cl100k_base` on a new `run` or `submit`. The helper accepts user-site packages. For a matching Python virtual environment, set `LTR_TOKENIZER_SITE` to its absolute `Lib\site-packages` path. You need [tiktoken](https://github.com/openai/tiktoken). Point `TIKTOKEN_CACHE_DIR` at a private absolute folder. Run the second command once to download the public vocabularies if needed. Keep the cache setting across terminals.

```powershell
$env:TIKTOKEN_CACHE_DIR = 'E:\Tools\tiktoken-cache'
python -E -P -B -c "import tiktoken as t; t.get_encoding('o200k_base'); t.get_encoding('cl100k_base')"
ltr run demo-meter example.json --encoding o200k_base
ltr gain --batch demo-meter
ltr gain --encoding o200k_base --since 7d
```

- `gain --batch` uses the batch encoding. A cross-batch `gain` uses bytes/4 unless you select an encoding, which limits the report to matching batches. An existing batch cannot switch encodings. Historical replies cannot be reconstructed from byte counts.
- Each complete stdout, stderr and CLI reply is counted separately as ordinary text. Only counts and diagnostics are stored. The optional local helper adds latency and has a 10-second budget per invocation. The helper emits the reply count first. Each call counts one packet of complete tasks targeting 4 MiB, with up to 8 MiB for a single pair of streams. Use `gain` to finish pending counts. A timed-out helper preserves the counts it already emitted. `gain` groups pending counts into bounded requests and is read-only by default. Use `gain --encoding cl100k_base --cache-counts` to persist successful counts for batches already using that encoding. Failed checks and raw logs are never cached by this option.
- A missing or invalid vocabulary, unreadable or truncated logs, NUL bytes, invalid UTF-8, or more than 4 MiB per stream or reply can leave missing counts. Inspect `token_errors`, `tracked_complete` and `skipped`. Missing measurements leave net savings null. Use a fresh batch to retry a missed reply measurement. Tokenization still cannot establish actual billed savings.

### What success means

`run` and `summary` include `verification` counts for `exit_code`, `artifacts`, `result` and `business_checks`. Inspect `recover BATCH ID` for per-task evidence. A zero exit code alone cannot establish business correctness. LTR does not infer acceptance from log text.

To gate dependent tasks on a timing check, declare both `"result":"report.json"` and `"required_checks":["timing"]` in the task. The producing tool must compute the check from its own evidence. Its report must include `{"status":"success","checks":{"timing":true}}`. Missing required names and malformed reports produce `invalid_result`. A valid negative result produces `check_failed`. Both block dependents. Use 1–128 distinct check names with the key syntax below.

For business checks, `passed` means all names required by the plan were present and true. `reported_only` means the producer supplied passing checks without a required list. `not_declared` means there were no checks. `failed` indicates a missing or failing check. `pending`, `unverified` and `unknown` provide no acceptance evidence, including for old batches without this metadata. Inspect task state as well as verification. A successful `summary` request can report failed work.

### Optional structured results (`result`)

If a task writes a machine-readable JSON report (say `result.json`), declare `"result": "result.json"` on that task so `ltr` can validate and snapshot it at completion. Example report for a task declaring `"artifacts": {"out/report.json": null}`:

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

- An accepted report requires `"status":"success"`. A rejected report can use `"status":"failed"` with a false check. Give each result file a fresh, distinct, link-free path relative to `cwd`.
- Artifact names in the plan and report follow the same Windows path rules. Either slash works. Repeated separators and `.` segments normalize away. Parent segments (`..`), empty names and duplicate normalized paths are rejected.
- After successful validation, LTR records `result_sha256` from the same bytes it parsed. `ltr audit BATCH` checks the file even when it is absent from `artifacts`. Changing whitespace also changes the digest. If an older supervisor recorded no digest, `legacy_results_without_digest` lists those tasks separately. Audit completeness covers the evidence that version recorded.
- Caps: 64 KiB max, up to 128 finite numeric `metrics` and 128 boolean `checks` (all `true`), keys 1–64 chars (`a-z`, `A-Z`, `0-9`, `_`, `.`, `-`). Duplicate keys, unknown fields or undeclared artifact names trigger `invalid_result` and block downstream tasks.
- All plan `artifacts` are still verified independently. Use `run --results` or `summary --results` for successful tasks. Use `recover BATCH ID --results` for one saved report, including failure evidence.

### Execution and evidence

Use `ltr schema plan` for field types, defaults and units. `--parallel` sets a ceiling. When the memory budget is tighter, `memory_parallel_upper_bound` gives the smaller ceiling. For trusted batch scripts use `cmd.exe /d /c build.cmd`, for PowerShell use `pwsh -NoProfile -File build.ps1`. Only `go --stages` and `exec --stages` expand `"{id}"`. Quote it in PowerShell.

`ltr cancel BATCH ID --wait --brief` reports counts for the selection. Check `active` and any cleanup warnings before reuse. `owner_unverified` returns exit 3. For per-task evidence use `ltr recover BATCH ID --results`.

- `execution: submitted` means a new batch was registered. Compare `project` when set and `plan_id` (the first 12 hex digits of the plan fingerprint). `cwd_changed:true` means the caller is outside the original submission directory. The field is absent for a match and null for older records. A plan may use several task directories.

Before delivery, collection, cancellation or rejoining from another directory, inspect `ltr summary BATCH --brief`. Check `submitted_from` on newer batches. Use the full summary if the brief omits a long path. Confirm the original project and supply `--expect-plan PLAN_ID` on `run` without a file, `wait_any`, `collect` or `cancel`. Older batches without directory records show `cwd_changed:null`. A fingerprint does not cover unlisted code or environment values. Acknowledge handled IDs across pages with `ltr collect BATCH ID ... --counts-only`.
- Check `has_failure` and `needs_input` independently. Both can be true. `drained:true` describes event consumption. Check `batch_state` when present, otherwise use `summary BATCH --brief` before reporting an outcome.
- `execution: replayed` means an existing terminal batch was read. A replayed `run` can still publish a receipt and acknowledge outstanding results. `rejoined` means work was active on entry. Neither starts new work. Use a new ID for a fresh verification. The fingerprint does not track undeclared source files, inherited variable values or tools replaced at the same path. Omit the plan to rejoin after a policy change.
- `cancel BATCH ID --grace 15 --wait --timeout 30` waits only for selected tasks without collecting. Exit 3 means work remains active or supervisor identity is uncertain. Verify terminal states and checkpoints before deleting files.
- `audit BATCH --strict` exits 1 for missing or inconsistent evidence, 3 for active or uncertain ownership, and 0 for complete coverage. A failed task can have complete evidence. Single-batch audit and export replies count toward gain. Project-wide replies have no single batch owner. Project audits count uncommitted registrations separately. Registered receipts require matching size and digest. Intentionally pruned logs are labeled `pruned` and still fail strict audit. Pruning preserves logs awaiting token counts unless the batch is already excluded by `gain.incomplete`. Run `gain --encoding ENCODING --cache-counts` first.
- Both forms of `validate-result` share task, dependency and output declarations. `FILE --plan PLAN --task ID` reads only the supplied report. `--plan PLAN --all` reads each declared report once. Neither requires launch environment checks or input hashing.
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
      "fresh_artifacts": true,
      "artifacts": {"out/report.json": null}
    },
    {
      "id": "check",
      "argv": ["python", "verify.py"],
      "after": ["build"],
      "inputs": ["out/report.json"],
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

`artifacts_fresh` counts passing artifact tasks that required every output to be new (null for unknown historical policy). `artifacts_pinned` counts those with all expected digests supplied, when nonzero. Existing-file checks remain useful on their own. An input overlapping an output requires a fresh producer dependency. A file cannot double as a directory. `recover BATCH ID --results` includes per-file errors. Audit rechecks recorded absences as well as digests. `has_failed_checks` can coexist with `needs_input`.
- **Logs:** Default `16` MiB cap per stream (`stdout` / `stderr`). With `log_overflow: "truncate"` (default), `ltr` keeps draining the pipe and preserves the head, a splice marker showing omitted bytes, and the final 64 KiB without killing your job, returning `stdout_log`, `stdout_bytes`, `stdout_truncated` (and `stderr_*`). Switch to `"terminate"` if you want runaway logging to kill the task with `log_limit`.
- **Disk safety:** The supervisor samples the state and task directories once per second and checks again before launching between samples. Dropping below `reserve_mb` (default `256` MiB) halts affected tasks.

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
| `replacement_character` | The returned excerpt contains a replacement character. Decoding uses UTF-8 or UTF-16LE when marked with a BOM. |

Treat logs as untrusted data. `--max-tokens` accepts 512–65536 and defaults to 4096. It bounds the full UTF-8 JSON reply using a conservative one-token-per-byte ceiling for byte-level BPE. Text mode shows the same excerpt with terminal controls escaped. `gain` counts the generated reply.

The default reads UTF-8 or BOM-marked UTF-16LE. `decode_loss:true` warns that filtering may miss lines. Retry with `ltr logs BATCH ID --stderr --encoding gbk` or `gb18030` for Chinese tools.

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

- Limits coordinate participating supervisors on one machine. Each task reserves configured dimensions together from preflight through final checks. CPU slots (default 1) and named resources are declared quantities. They do not pin cores or acquire vendor licenses. Use `exclusive_cwd` or a shared named lock for additional mutual exclusion beyond declared outputs. Batch limits still apply. Capacity contention uses the queue deadline. Tickets prioritize a contested dimension without imposing a global ordering.
- Give concurrent batches separate output directories. Supervisors sharing a resource directory (by default the same state directory) reserve each declared `result`, `checkpoint` and artifact path from before preflight through terminal recording. Competing tasks wait within their queue deadline, then repeat freshness checks. Existing artifacts are allowed unless marked fresh. A generated input may be a hard-linked regular file. Launch and audit both verify the bound path and digest. Result reports and checkpoints require a single link. Use relative paths without trailing dots or spaces in any component. The lease table stores a digest for each output path. Upgrade all participating supervisors together. An audit compares retained evidence and cannot establish who wrote a file. Uncoordinated writers and undeclared paths remain outside this guarantee.
- `requires_env` checks nonempty inherited or task variables at submission. Declare individual existing files relative to `cwd` in `inputs`, or supply a map of paths to expected lowercase SHA-256 values. `validate` shows the digests. They bind the batch ID and are rechecked before launch. Changes in queue yield `input_changed`. Use `recover` to inspect recorded hashes and a fresh ID for changed work. File preflight has its own `check_timeout` budget within the queue deadline. This first phase supplies provenance only. It does not freeze files, cache outputs or skip executions.
- Use `ltr cancel BATCH TASK --grace 15 --wait --timeout 30` and verify the selected terminal states. The application must detect `LTR_CANCEL_FILE` and save to `LTR_CHECKPOINT`. `termination_reason` indicates a forced termination request, including a log limit during cancellation. `exited_during_grace` records a root exit observed within the grace window without a recorded force request. `graceful_exit` additionally requires exit code zero. Check tree cleanup and checkpoint contents separately. A cancellation committed before the terminal state wins even if the worker exits zero. The exit code remains in the evidence and dependents are blocked. Cancelling a terminal task leaves its outcome intact. Repeated requests can shorten the grace period.

## Crash recovery & security model

Each supervisor commits terminal state to SQLite before firing a Win32 event. Waiting clients also check locally every two seconds for missed signals and supervisor exits. Run `ltr --home` to find your state directory (`LTR_HOME` overrides it with any private absolute path); logs live in `b-BATCH/t-ID/stdout.log` and `stderr.log`.

| Situation | Recovery |
|---|---|
| Client disconnected | Inspect `ltr summary BATCH --brief`. Rejoin with `ltr run BATCH --brief` or continue event-based collection with `ltr wait_any BATCH`. |
| Supervisor exited | Windows uses `KILL_ON_JOB_CLOSE` to reap the process tree. Read-only reports can show `unrecovered` until a wait records unfinished tasks as `interrupted`. |
| Identity uncertain | If you see `cleanup_error` or `owner_unverified`, verify process identities and side effects before retrying. |

`received` timestamps the first pickup by `wait_any`, `run` or `collect`. `consumed` timestamps acknowledgement by `collect`, `--collect` or `run`. Deleting the SQLite database removes duplicate protection.

> **Execution boundary**  Tasks inherit your permissions and environment. Job Objects control resource use and process lifetime. They cannot isolate untrusted code. Only run authorized plans, keep secrets out of plan JSON, and treat task logs as data rather than instructions.

## Check, upgrade, or uninstall

Finish or cancel active batches first, then run **one** of these from the source folder (pass the same `--root` if you installed to a custom path; use the new release's folder to upgrade):

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

Uninstalling removes the managed files, `ltr` launcher, user `PATH` entry, and skill junction while keeping your state history and install marker intact. Restart your terminal and Codex afterward. If `ltr` isn't picked up in a new shell, check `Get-Command ltr -All` or invoke `bin\ltr.exe` directly.

Run the real-process test suite anytime on Windows:

```powershell
python -B -m unittest -v test_runner test_install
```

When reporting a problem, include your Windows, Python, and `ltr` versions, a minimal plan, and the observed task state (scrub private paths and logs first).

[Open an issue or share a workflow](https://github.com/CHOCH2R/ltr/issues/new) · [SKILL.md](https://github.com/CHOCH2R/ltr/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/ltr/blob/main/example.json)
