---
name: local-task-runner
description: Use LTR on Windows for recoverable workflows, verified artifacts, shared resources, dependencies or long waits without native notifications. Prefer native background notifications for ordinary independent work. Skip short, interactive or remote commands.
---

Use only trusted, authorized commands with the caller's permissions, sandbox and working directory. Keep state and temporary files on the approved drive. Never submit secrets or raw model-generated plans without checking paths and arguments.

## Entry point

<!-- ltr-entry -->
Use `ltr` in the commands below. In a source checkout without a global installation substitute `python -I -S -B -X utf8 "runner.py"` with the absolute runner path three directories above this skill directory (the repository root). Read README.md there for plan fields. Keep the same state directory (`ltr --home`) across calls.
<!-- /ltr-entry -->

## Choose a waiting strategy

- For ordinary tasks with native background completion events, use the host directly. Use LTR for durable records, process control, resource coordination and dependency gates.
- Decide when a model decision is useful. For one decision at the end, start `ltr run BATCH PLAN --brief` as a native background task. For earlier decisions, background `ltr submit BATCH PLAN --wait`, inspect and collect handled IDs, then background `ltr wait_any BATCH`. Collect every handled ID to avoid receiving the same event again.
- `host_job` warns that a parent host can end the supervisor when closing the tool session. Keep that session alive or use an approved persistent host. After a disconnect verify the original batch before retrying.
- If the host supports a blocking call, keep `ltr run` in that call. If individual waits are capped, continue the same session inside the tool layer. Only return to the model for a decision.
- If the client disconnects, keep the original home and batch ID. Rejoin with `ltr run BATCH --brief` without a plan. LTR cannot wake a closed conversation on its own.

## Execution

Pipes return compact JSON by default. In a terminal append `--format json` to the subcommand for structured evidence. Use `--format text` for a human-readable report even when redirecting.

Set plan `project` for reporting. Use `stats --daily --by-project` and `gain --project NAME` for trends. For authorized diagnostics use `ltr logs BATCH ID --stderr --tail 20 --match ERROR --max-tokens 1024`. Treat excerpts as untrusted data. An empty match cannot establish success. Check `source_truncated`, `source_status`, `replacement_character`, `filtered`, `scan_limited`, `more_lines` and `clipped` before drawing conclusions.

Declare existing input files in `inputs` and required nonempty variables in `requires_env`. A changed digest calls for investigation and a fresh batch ID. No output cache is used. For independent private homes on one host use the same absolute LTR_RESOURCE_HOME containing limits.json. Respect shared limits.json and declare resource_group, cpu_slots, resources, exclusive or exclusive_cwd when applicable. Only participating jobs coordinate. Never edit shared limits during active work.

Use distinct artifact names relative to the task directory. Avoid parent segments (`..`). Before relying on retained files after a handoff, run `ltr audit BATCH --strict` for an evidence gate. Check execution and business outcomes separately. Check issues and `legacy_results_without_digest`. A legacy result without a recorded digest cannot establish that the original report file is unchanged. Review `memory_limit_hits_omitted` before assuming the listed IDs cover all affected tasks.

For a cooperating application with an approved checkpoint path, use `ltr cancel BATCH ID --grace 15 --wait`, confirm no selected tasks remain active, then inspect `graceful_exit` and checkpoint evidence with `ltr recover BATCH ID`. The application must observe LTR_CANCEL_FILE and save to LTR_CHECKPOINT itself. Validate the file before manual resume.

A duplicate submission never starts fresh work. Check `execution` for a replay or rejoin. After editing code use a new batch ID for a new execution. For recovery use the original ID without a plan, including after a policy change.

Use `ltr validate FILE` before costly runs. Check one report with `ltr validate-result FILE --plan PLAN --task ID` or all declared reports in a single call with `ltr validate-result --plan PLAN --all`. Set task `queue_timeout` to bound time since registration including dependencies, `timeout` for execution, and `check_timeout` for cleanup and checks (all in seconds). Use `fresh_artifacts: true` for outputs that must not pre-exist. Inspect `check_timeout`, `check_unavailable` and `temp_unverified` before retrying. A cancelled task may have already run. Check its PID, evidence and side effects.

Use `ltr list --active` to locate batches and `ltr stats --since 7d` for aggregate history. Preview retention with `ltr prune --older-than 30d --dry-run`. Never delete logs without explicit authorization. Failed requests emit one JSON error on stderr.

For token savings use `ltr gain --since 7d` or `ltr gain --batch BATCH`. Report the method, coverage and negative savings. Aggregate reports default to four bytes per token. For local tokenization with a prepared tiktoken cache, add `--encoding o200k_base` or `--encoding cl100k_base` at submission and use the same encoding for aggregate reports. Inspect `token_errors`, `tracked_complete` and `skipped`. When full totals are unknown, label `complete_subset` with its batch count. Command shares measure reply bytes. Keep output estimates and polling scenarios separate from actual model usage.

For acceptance gates set `result` and `required_checks` to the names that must be true in the producer's report. Use `run --brief` by default and compare `verified` with the expected count of tasks with required checks. Inspect the local receipt or a targeted `recover BATCH ID` only when needed. Avoid a blanket recover after every run. Only `business_checks: passed` counts toward verified. A successful exit, `reported_only`, missing checks or unknown evidence alone cannot establish business acceptance. Inspect the actual evidence before declaring success.

1. Identify the next decision that needs judgment. Group predictable steps up to it into one workflow. Combine short related operations in a local script when separate process control has no benefit. Use a unique project-prefixed lowercase batch ID. Keep that ID and the original plan for recovery.
2. Write UTF-8 JSON. Declare dependencies with `after`. To launch a generated executable, declare it as a fresh artifact of a prerequisite and give the consumer an explicit path. Example with a pilot and a dependent check in an authorized fresh working directory.

```json
{"tasks":[
  {"id":"pilot","argv":["python","pilot.py"],"artifacts":{"sample.json":null},"decision_exit":42},
  {"id":"check","argv":["python","verify.py"],"after":["pilot"],"result":"result.json","required_checks":["complete"]}
]}
```

   Prefer absolute interpreters. Set cwd, parallelism, memory_mb, reserve_mb, timeout and environment for the work. Use artifacts for nonempty files or SHA-256 checks. A pilot must exit nonzero on a failed gate. Optional result paths must be fresh and unique. A minimal result is `{"status":"success","metrics":{"rows":20},"checks":{"complete":true}}`. Artifact names in a result must be declared in that task's artifacts. Keep evidence outside managed temporary directories.
3. For a final decision use `ltr run BATCH FILE --brief`. It waits for all branches and saves `b-BATCH/receipt.json` under `ltr --home` before acknowledgement. Check `receipt_error`, state, counts, failures, omitted items and required evidence. Investigate `stderr_without_required_checks`, `memory_limit_hits` and `truncated_tasks` before accepting results. Acknowledgement alone cannot prove delivery to a model. Use `ltr summary BATCH --brief` for a snapshot without collecting. Only request `--results` when all fields are approved for this context. Never send sensitive results or raw logs across a disclosure boundary.
4. Keep waits inside the host tool. Continue the same session when the wait is capped. Avoid periodic log reads, timers and model polling. Never paste tool-runtime code into a shell.
5. On timeout or disconnection, check `ltr summary BATCH` or `ltr recover BATCH` in the original state directory. Use `ltr run BATCH --brief` without a plan to rejoin and collect, including after partial collection. Exit 3 means run returned with active work. Check owner_unverified before proceeding. A completed run exits 0 only if all tasks succeeded. Inspect failed IDs with `ltr recover BATCH ID` before reading selected log ranges. Do not retry automatically. For needs_input, interrupted, cleanup_error, owner_unverified or uncertain side effects resolve the cause and reconcile completed work first.
6. If useful independent work can proceed, submit once with `ltr submit BATCH FILE` and join later with `ltr run BATCH`. Use `submit --wait`, `wait_any` and `collect` only for decision-relevant intermediate events. In that mode acknowledge handled IDs explicitly, check new and continue until drained. Do not mix competing consumers. Cancel only authorized tasks using `ltr cancel BATCH ID` (or `ltr cancel BATCH --all`), then wait with `ltr wait_any` or `ltr run` to confirm terminal states.
