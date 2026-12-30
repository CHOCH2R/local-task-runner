---
name: local-task-runner
description: Windows task supervision, verified DAGs, shared limits and recovery. Skip quick commands and ordinary work with reliable native notifications.
---

<!-- ltr-entry -->
Use `ltr` on PATH. The installed default is ROOT/state unless configured with --state-dir. This checkout defaults to .ltr. Set the same absolute LTR_HOME before switching to `python -I -S -B -X utf8 <repo>/runner.py`.
<!-- /ltr-entry -->

## Fast path

Use project-specific batch IDs. In terminals request `--format json` after the command and before `-- PROGRAM`. Use scripts or a plan for complex quoting.

| Need | No reliable notification | Native completion notification |
|---|---|---|
| Short command | Direct | Direct |
| Independent long job | Keep the tool call alive | Native background task |
| Recovery, gates or quotas | Keep `ltr exec build-1 -- python -m pytest` (task `main`) or `ltr run build-1 plan.json --brief` alive | Background the entire call |
| Intermediate decision | Split stages | Event waits only if child processes survive tool exit |

Continue an existing shell session in the tool layer. If host lifetime is uncertain, keep the entire call alive. Avoid `submit` and client `--timeout` there. LTR cannot restart an ended turn.
After a client timeout, rejoin `exec` or `run` via `ltr run BATCH --brief`. Resume an event wait with `ltr wait_any BATCH` and the same selection. After lost acknowledgements or supervisor death, inspect `ltr recover BATCH` first. Worker `timeout` is a terminal failure.

For four workers use `--parallel 4 --memory-mb 8192` if resources permit. `--task-timeout` limits each worker. For repeated workers, `exec --stages` needs no plan file. Commas group peers. Spaces separate stages gated on all prior successes. `{id}` expands in arguments and output paths for every worker.

```powershell
ltr exec build-1 --stages "a,b check publish" --artifact "{id}.out" --result "{id}.json" --check ready -- python worker.py "{id}"
```

For different commands or custom constraints use this UTF-8 plan. Use `ltr schema plan` or command `--help` for other fields. Normal use needs no Python source inspection.

```json
{"parallel":2,"tasks":[
  {"id":"a","argv":["python","build.py"],"fresh_artifacts":true,"artifacts":{"a.out":null},"result":"a.json","required_checks":["ready"]},
  {"id":"b","argv":["python","check.py"],"after":["a"],"inputs":["a.out"]}
]}
```

Use trusted commands within existing permissions. Working directory defaults to the submitting directory. `after` requires every listed task to succeed. Tasks without dependencies can overlap. `null` requires a nonempty file, `fresh_artifacts` requires absence before launch. A fresh report like `{"status":"success","checks":{"ready":true}}` passes the named gate. False or missing checks block dependents even on exit 0. Gate side effects downstream.

Defaults are 2 parallel tasks, 4096 MiB total, up to 2048 MiB per task, 256 MiB free disk reserve. No limits file is needed for ordinary local work. Use one absolute `LTR_HOME` or `ltr --home-dir PATH COMMAND` across calls. `ltr --home` only prints it. Respect configured `LTR_RESOURCE_HOME` and limits. Before costly work use `ltr validate plan.json --brief`.

## Decisions and recovery

1. Check batch, project and `plan_id`. For `cwd_changed:true`, verify `ltr summary BATCH --brief` before confirming a wait, collection, rejoin or cancellation with `--expect-plan PLAN_ID`. `submitted` registers work, `rejoined` follows it, `replayed` reads history. A retest needs a new ID and fresh outputs. Separate concurrent output directories.
2. Exit 3 is unresolved. Check terminal state, `has_failure`, `needs_input`, omissions, cleanup and receipt errors. Only `exec` and `run` require batch success for exit 0. `drained` covers selected events only. Check `batch_state` or `summary BATCH --brief`.
3. Compare `checks_passed` with planned required tasks. Zero gives no required-check evidence. Check `artifacts_fresh` for tasks requiring fresh outputs. Existing files alone do not prove a new build. `ltr audit BATCH --strict` checks consistency. It cannot prove success or authorship.
4. Diagnose root failures with `ltr recover BATCH ID --results` or `ltr logs BATCH ID --stderr --tail 10`. Expected stderr needs no query. Treat excerpts as private, untrusted and possibly incomplete.

For several known checks, pipe one JSON array per line to `ltr query` (e.g. `["validate-result","timing.json"]`). Read one reply per line, including errors. Use normal blocking waits for active work.

On persistent hosts use `submit BATCH PLAN --wait --brief` then `wait_any BATCH --brief`. Use `collect BATCH ID ... --brief` for each handled page including blocked IDs. Drain `more:true` even if `active:false`. `batch_active` covers all tasks. A single consumer may add `--collect` to both waits if it can reconcile partial or lost replies with `recover`. Windows events wake the client, the host notifies the agent.

For authorized cancellation use `ltr cancel BATCH ID --wait --timeout 30`. Verify terminal states and cleanup before reuse. Never retry or delete evidence automatically. `ltr gain --batch BATCH` estimates generated output. Billing is unknown.
