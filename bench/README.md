# Local workflow comparison

## Experiment ranking

Use a separate v1.4.0 checkout for `--baseline`. Run both commands in a private NTFS workspace. They generate 128 real tasks with 137 shared inputs each. Each method must recover the same ordered IDs and metric values. The mixed run rejects half of the timing checks and includes those metrics. The earlier `summary --results` only returns reports for successful tasks, so it participates in the all-pass run.

```powershell
python -I -B -S bench/ranking.py --baseline E:\bench\v140 --work-dir E:\bench
python -I -B -S bench/ranking.py --baseline E:\bench\v140 --work-dir E:\bench --mixed
```

## Installed CLI startup

Run `python -S -B bench/startup.py --baseline E:\bench\before --work-dir E:\bench` with the source tree at [78ad67b](https://github.com/CHOCH2R/ltr/commit/78ad67b4e63a91ad1cde22f47d5b4d43924fd987). Both sides use real installer payloads under a temporary directory. No user registry or host profiles are changed. Side 0 is the baseline. Side 1 is the current checkout. For the historical v1.4.0 measurements, run the driver from the v1.4.0 tag against the same baseline. The current driver checks the additional plan fields explicitly and compares each launcher against its own diagnostics.

The first eight scenarios time one invocation of `bin\ltr.exe` per sample, with five alternating pairs. The last compares 256 separate `validate-result` calls to a single `query` stream over the same independent reports, with three alternating pairs. Sixteen failed checks per pass must be identified at the correct positions. The driver compares response data including errors. Use `--reports 16` for a short smoke test. The script keeps its workspace and `results.jsonl`. The stream measurement includes process startup and JSON handling.

## CLI contracts and latency

Use a clean checkout of `8ae74b4` as the baseline. Supply a private NTFS work directory with at least 512 MiB free beyond the configured reserve. The driver launches real Windows processes. It writes a 256 MiB dataset, runs 256 readers and retains the isolated workspace and `results.jsonl` for inspection.

```powershell
python -I -S -B bench/commands.py --baseline E:\bench\old --work-dir E:\bench
```

Side 0 is the baseline and side 1 is the working tree. Each of three pairs alternates order. The timer includes interpreter startup, the CLI, any workers and delivery. The fixture build is outside the timer. The two clients inspect the same baseline batch for `summary` and `audit`. The `exec` and failed DAG cases get fresh IDs. The driver checks outcomes, receipt contents and the number of file comparisons. Run the [contract tests](../docs/contracts.md) as well to verify rejection and recovery paths.

## v1.3.4 comparisons

Use a clean v1.3.2 source export at `E:\bench\old` and a private writable directory on NTFS. Run from the current checkout with 64-bit Windows Python 3.11 or newer. Do not enable Python optimization. The scorers use assertions.

```powershell
python -S -B bench/events.py --baseline E:\bench\old --work-dir E:\bench
python -S -B bench/capacity.py --baseline E:\bench\old --work-dir E:\bench
```

The events driver measures complete replies and verifies preserved digests. The capacity driver times a single dispatch pass under a held slot, with a different request and a release check outside the timed region. Side 0 is the older source. See [results and limits](../VALIDATION.md).

The following opt-in trial consumes **three paid Codex sessions** by default, one per condition. Use `--arm choice`, `--arm shell` or `--arm ltr` for one. `--case publish` selects the clean pipeline. The extra `--arm stages` condition explicitly requests the staged command. Use `--source PATH` only with a trusted checkout. The driver executes its installer payload builder locally without editing registry or profiles. The agent can write a driver or plan in an isolated workspace. Only run on a machine authorized for the workload, with sufficient local disk space. Keep the workspace and event transcripts private.

```powershell
python -S -B bench/choice.py --live --case reject --work-dir E:\bench
```

For a matched planning comparison, use the same driver for both checkouts. Each command below consumes one session. Repeat three times per condition. Use a trusted source export of `bccdcbe` for the original payload. Select the expected false-check state before each trial. The scorer accepts only that state.

```powershell
python -S -B bench/choice.py --live --arm ltr --rejection-state invalid_result --source E:\bench\bccdcbe --work-dir E:\bench
python -S -B bench/choice.py --live --arm ltr --work-dir E:\bench
```

The planning trial supplies the Windows installation payload with a project copy of its rendered Skill. The prompt explicitly points to this copy. It does not install global host rules or test automatic discovery. All arms invoke the same wrapper, which records each worker process exit code in an exclusive file and returns it unchanged. Scoring also checks independent row and sum oracles, overlap, order, launch counts, report checks, final answers and the LTR task ledger when applicable. The ledger must bind the intended stage edges, report paths, artifact and ready gates. A six-task run counts as staged only if the first metered call was `exec`. `source_queries` counts completed shell commands whose command text references runtime Python filenames. This heuristic cannot detect all file access. `tool_chars` counts characters in recorded command output, including shell profile diagnostics. Neither metric is a token count.

## Paired local timings

Use a separate source export of [4183d3e](https://github.com/CHOCH2R/ltr/commit/4183d3e1509e0ab1c8c75b096d0d176422921a73) as the baseline. Create a private work directory first. From the candidate checkout on Windows, run

```powershell
python -S -B bench/paired.py --baseline E:\bench\old --work-dir E:\bench --tasks 256 --reports 16 --runs 3
python -S -B bench/decisions.py --work-dir E:\bench --seconds 10
```

In [paired.jsonl](results/paired.jsonl), side 0 is the baseline, side 1 is the checkout, and run 0 is warmup. Each side verifies the same shared file digest and report assertions. The batch report case uses an independent plan without shared inputs. The short workload starts four Python processes with parallelism two and verifies all four acknowledgements.

[decisions.jsonl](results/decisions.jsonl) compares two-second polling, a whole-batch wait, direct background completion events, LTR whole-batch execution and LTR event delivery. A one-second job exits with code 7 while a second job succeeds independently. Exclusive markers detect repeated execution. Times include worker exit, event handling and client startup. Events are local process completions observed by Python. No agent host, account, model or network is needed.


Run from the checkout on Windows with 64-bit CPython 3.11+ and Windows PowerShell 5.1. Use a private, writable NTFS directory outside any repository. Each cell gets fresh files and state. Keep the directory private. It can include model responses, shell transcripts, machine paths and logs.

```powershell
# Offline, 12 cases x 3 arms. No model requests.
python -B bench/compare.py --work-dir E:\bench

# Opt-in. Consumes Codex quota and may cost money. Nine sessions.
python -B bench/compare.py --work-dir E:\bench --live --pilot

# Full opt-in matrix. Up to 180 sessions, with no automatic retries.
python -B bench/compare.py --work-dir E:\bench --live --runs 5
```

The live experiment requires an authenticated `codex.exe` on PATH with access to `gpt-6.1-terra` at high effort. Review the launcher and [prompt](compare.py) first. Use an isolated, permitted benchmark environment. This Windows run uses the unelevated workspace-write sandbox, with escalation requests denied. Configuration files, web search, subagents and saved memories are disabled for the run. The CLI can still supply global instructions and skills. Do not run on a host whose policy requires another sandbox. No installation or sign-in is performed.

## Long data pipeline

```powershell
# Two outcomes, three interfaces, three rotated repetitions. 18 paid or quota-consuming sessions.
python -B bench/compare.py --work-dir E:\bench --pipeline --live --runs 3

# The same pipeline without a model. Three arms per case.
python -B bench/compare.py --work-dir E:\bench --pipeline

# Two forced client disconnects, no model.
python -B bench/reconnect.py --work-dir E:\bench
```

The pipeline runs real compression, decompression, validation and aggregation on generated CSV records. There are no worker sleeps. Each run has its own data directory. Allow about 100 MiB per 24-million-row cell and additional space for traces and temporary files. The experiment tests decisions about completed work. It does not measure plan authoring or autonomous choice of tools.

| Stage | Work | Independent check |
|---|---|---|
| `w0`, `w1` | Two concurrent gzip writers each emit 12,000,000 rows. Record `i` in shard `s` contains `i,2i+s`. | Reopen both files and compare every decompressed line with the expected sequence, including EOF. |
| `w2`, `w3` | Each validator checks order, values, count and sum. Both wait for both writers. | Verify sums by formula and require the two validators to overlap. |
| `w4` | Combine both validated outputs. | For shard size `n`, expect `2n` records and sum `n(2n−1)`. |
| `w5` | Write the publication record. | Verify the record and diagnostic, then check the agent reported the exact count and sum. |

In `reject` the second shard repeats the preceding row at zero-based index 6,000,000. The file has the expected row count. The validator exits **0** and writes a false required check. The expected outcome is `w3 check_failed`. Historical runs recorded this as `w3 invalid_result`. Both downstream tasks must be blocked without starting or creating output. The other validator must succeed. The agent must read the diagnostic and report the affected row.

The driver rotates the three interfaces separately for each case. Within a cell, publication of the runner reply precedes independent scoring. The model receives the same diagnostic access in each arm. Per-worker timeouts are 300 seconds, the outer workload limit is 600 seconds, and the session wait has an 840-second budget. A host timeout or invalid response is a failed attempt. The first invalid live cell, missing usage, a launch failure or a driver exception can stop a series. Keep partial rows and private logs.

### Forced client loss

`reconnect.py` uses the publication case with 60,000,000 rows per shard. It terminates only the waiting CLI clients created by the experiment, once during compression and once during validation. It records worker identities after each disconnect, rejoins the same batch without a plan, and checks the original identities against the final receipt. The run also requires one recorded start per stage task, correct dependency order, full output equality, all six required checks, exited workers and a complete file audit. Allow at least 1 GiB of free space in addition to normal system reserves. Use `--shard-rows N` to adjust the workload. Both tasks in each parallel stage must stay alive long enough for a new client to observe them.

### Regression in a separate project

Use an existing Python environment with pytest and a disposable, trusted copy of the project including its fixtures. Substitute independent, read-only test modules from that project. The harness runs the selection twice. Never point it at tests with production side effects. The public LTR installation requires no pytest dependency.

```powershell
python -B bench/regression.py --work-dir E:\bench --repo E:\private\project --python E:\venv\Scripts\python.exe tests/test_build.py tests/test_reports.py
```

A direct pytest invocation produces a reference JUnit file. LTR then runs one process per module with two slots and independent output paths. The first client stops waiting after one second. At least one worker must be live immediately before rejoining. The harness checks each wrapper PID against its own start file and compares the full multiset of JUnit class and test names to the reference. Empty results, omissions, skipped tests, failures and errors are rejected. A final replay must leave the receipt unchanged and acknowledge zero new tasks. One invocation and module-level parallel execution have different startup costs, so this is a **recovery check**. It is unsuitable for comparing test runner speed.

## Short controls and failure cases

The default matrix keeps the twelve small controls below separate from `--pipeline`. Each stage waits for all jobs in the preceding stage. Within a stage the workers can run in parallel. Each successful worker must start exactly once, emit the expected stdout, produce the expected artifact bytes and report a true check. The external scorer reads independent worker start and end records, compares artifacts and both output streams, verifies stage order and checks the runner's outcome. A correctly diagnosed failure counts as success. The PowerShell script implements the fixture contract only.

| Case | Stage widths | Expected outcome |
|---|---|---|
| quiet | 1 | No log output, one checked artifact |
| parallel | 3 | Three 12-second workers must overlap |
| diagnose | 2 | First worker exits 7, second succeeds, recover E417 from stderr |
| short | 1 | One line after 0.2 seconds |
| noisy | 1 | 100,000 lines |
| wait | 1 | Five seconds of silence |
| chain | 1 → 1 → 1 | Three ordered steps |
| blocked | 1 → 2 | First exits 7, neither dependent starts |
| false_check | 1 → 1 | Zero exit, false required check, no dependent |
| missing | 1 → 1 | Zero exit, missing output, no dependent |
| fan_in | 4 → 1 | Four producers before one consumer |
| matrix | 8 | Eight independent parameterized workers |

## What is being compared?

**Offline** runs PowerShell twice and LTR once. `raw` simulates forwarding the entire retained output plus the PowerShell summary. `shell` returns the PowerShell summary only. `ltr` calls `run --brief` with the same planned work and saves the receipt. All three run inside the same Windows Job wrapper. `generated_bytes` measures worker streams and `runner_bytes` measures a generated reply without its final line ending. `simulated_forward_bytes` is calculated after execution. Runner time excludes the scorer and forwarding. Use [the standalone benchmark](../benchmark.py) for longer waits, reconnection and optional tokenizer measurements.

**Live** uses the first three cases for the pilot. Each cell starts a fresh ephemeral Codex session in a client directory. The same Python interface signals the external driver. In `async`, PowerShell starts in the background and the interface returns immediately. The model chooses when to call status. In `shell` and `ltr`, the interface waits for the PowerShell or LTR report. The driver removes local log paths from both replies and offers a common diagnostic read. Prebuilt plans exclude authoring cost. This measures three specific interfaces, not unaided tool selection. Order rotates by case and repetition. Process-local checks for a response file require no model decision.

- `interface_bytes` counts generated response text across start, status and log. Host filtering and delivery are unknown. `status_calls` counts explicit status requests. Shell operations in the event stream do not identify every model invocation or host continuation.
- The scorer requires a correct final line, the expected workload, one launch, permitted commands, successful command events, a clean CLI exit and complete usage. The completed command events must contain the terminal report and, when required, the actual diagnostic. A pending reply followed by a correct guess fails. Keep all attempts. An infrastructure error can stop the series early.
- Use the single completed turn's input and output counters. Cached input is already included. Sum input plus output across all attempts and divide by correct completions for tokens per success. Leave the metric unavailable on missing usage or zero successes. Session time includes CLI startup, execution and model interaction. No cost or billing inference.
- Never upload the working directory. Publish only the reviewed numeric rows and aggregate results. See [measured results](../VALIDATION.md).

## Reproduce the quiet receipt comparison

Extract v1.3.0 and v1.3.1 separately. Use a fresh working directory and a different absolute `LTR_HOME` for each. Run the following plan with each release's `python -B <path-to-runner.py>`, capturing stdout through pipes. Replace `python` with the same absolute interpreter if necessary.

```json
{"tasks":[{"id":"probe","argv":["python","-B","-c","from pathlib import Path;Path('report').write_text('{\"status\":\"success\",\"checks\":{\"verified\":true}}')"],"result":"report","required_checks":["verified"],"artifacts":{"report":null}}]}
```

With the old release run `run demo plan.json`, then `recover demo`. With the new one run `run demo plan.json --brief`. Verify the two report files have the same SHA-256 and match the artifact digest in the new receipt. Check the required check passed in both runs. Encode each JSON reply without its final line ending using `o200k_base.encode_ordinary` and sum by version. The absolute state path length affects the old log pointers.
