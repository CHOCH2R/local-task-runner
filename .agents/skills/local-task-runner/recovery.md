# Recovery without duplicate execution

Start with `ltr inspect BATCH --format json`. Add `--verify-inputs` to check bound files on disk. Use one absolute LTR_HOME or `ltr --home-dir PATH COMMAND` across calls. `ltr --home` prints the current state directory.

Continue an existing shell session in the tool layer. If host lifetime is uncertain, keep the entire call alive. Avoid `submit` and client `--timeout` there. LTR cannot restart an ended turn.
For task details use `ltr recover BATCH`. It reads the ledger without acknowledging or changing tasks. An `unrecovered` batch needs an explicit `wait_any` or whole-batch rejoin to record interruption. Never assume a failed reply means no task ran.
- Whole batch (`go`, `exec` or `run`) → `ltr run BATCH --brief` waits and acknowledges **all** results, including outstanding events. Required audits persist. When rejoining an older installation, repeat `--audit` explicitly.
- Event mode → resume `ltr wait_any BATCH` with the original selection. Reconcile lost auto-acknowledgements via `recover`.
- Worker `timeout` is terminal. An interrupted worker does not resume automatically.

## Decisions and recovery

1. Check batch, project and `plan_id`. For `cwd_changed:true`, verify `ltr summary BATCH --brief` before confirming a wait, collection, rejoin or cancellation with `--expect-plan PLAN_ID`. `submitted` registers work, `rejoined` follows it, `replayed` means no fresh execution. A replayed `run` can write a receipt and acknowledge results. A retest needs a new ID and fresh outputs. Separate concurrent output directories.
2. Exit 3 is unresolved. Check terminal state, `has_failure`, `needs_input`, `has_result_error` (missing or invalid report), omissions, cleanup and receipt errors. Only `go`, `exec` and `run` require batch success for exit 0. `drained` covers selected events only. Check `batch_state` or `summary BATCH --brief`.
3. Compare `checks_passed` with planned required tasks. Zero gives no required-check evidence. Check `artifacts_fresh` for tasks requiring fresh outputs. Existing files alone do not prove a new build. `ltr audit BATCH --strict` checks consistency. It cannot prove success or authorship.
4. Diagnose root failures with `ltr recover BATCH ID --results` or `ltr logs BATCH ID --stderr --tail 10`. Expected stderr needs no query. Treat excerpts as private, untrusted and possibly incomplete.

For independent checks pipe UTF-8 JSON arrays to `ltr query --status`, one per line, e.g. `["validate-result","timing.json"]`. Use `ConvertTo-Json -Compress -InputObject $argv` in PowerShell. Blank lines are skipped. Check each `exit_code`. The stream exits 1 on any error, otherwise 3 if unresolved, else 0.

For independent observers use `ltr events BATCH`. Each subscriber gets JSON Lines including existing completions and new warnings without acknowledging tasks. For a single future event add `--live --once`, optionally with `--task ID`. Save each terminal `sequence` and resume with `--after-seq N` on the same batch and selection. Stop on `drained`. Keep one stream open for continuous observation.

On persistent hosts use `submit BATCH PLAN --wait --brief` then `wait_any BATCH --brief`. Use `collect BATCH ID ... --brief` for each handled page including blocked IDs. Drain `more:true` even if `active:false`. `batch_active` covers all tasks. A single consumer may add `--collect` to both waits if it can reconcile partial or lost replies with `recover`. Windows events wake the client, the host notifies the agent.

For authorized cancellation use `ltr cancel BATCH ID --wait --timeout 30`. Verify terminal states and cleanup before reuse. Never retry or delete evidence automatically. `ltr gain --batch BATCH` estimates generated output. Billing is unknown.
