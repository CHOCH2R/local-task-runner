---
name: local-task-runner
description: Run authorized Windows builds, simulations and local experiment workflows through ltr. Batch dependencies, wait through completion, validate artifacts and recover interrupted clients. Skip isolated quick commands, interactive programs and remote jobs.
---

Use only trusted, authorized commands with the caller's permissions, sandbox and working directory. Keep state and temporary files on the approved drive. Never submit secrets or raw model-generated plans without checking paths and arguments.

## Entry point

Use `ltr` in the commands below. In a source checkout without a global installation substitute `python -B "runner.py"` with the absolute runner path three directories above this skill. Read README.md there for plan fields. Keep the same state directory (`ltr --home`) across calls.

## Execution

1. Identify the next decision that needs judgment. Group predictable steps up to it into one workflow. Combine short related operations in a local script when separate process control has no benefit. Use a unique project-prefixed lowercase batch ID. Keep that ID and the original plan for recovery.
2. Write UTF-8 JSON. Declare prerequisites first and independent branches side by side. Example with a pilot and a dependent check in an authorized fresh working directory.

```json
{"tasks":[
  {"id":"pilot","argv":["python","pilot.py"],"artifacts":{"sample.json":null},"decision_exit":42},
  {"id":"check","argv":["python","verify.py"],"after":["pilot"],"result":"result.json"}
]}
```

   Prefer absolute interpreters. Set cwd, parallelism, memory_mb, reserve_mb, timeout and environment for the work. Use artifacts for nonempty files or SHA-256 checks. A pilot must exit nonzero on a failed gate. Optional result paths must be fresh and unique. A minimal result is `{"status":"success","metrics":{"rows":20},"checks":{"complete":true}}`. Artifact names in a result must be declared in that task's artifacts. Keep evidence outside managed temporary directories.
3. Prefer `ltr run BATCH FILE`. It waits for all independent branches and collects terminal results. Check the JSON state, counts, truncation, failures and required evidence. Acknowledgement records delivery only. Use `ltr summary BATCH` for a compact snapshot without collecting. Only request `--results` when all returned fields are approved for this context. Never send sensitive results or raw logs across a disclosure boundary.
4. Keep the full wait in one tool invocation. With functions.exec, adapt the following to the authorized shell, paths and host limits.

```js
// @exec: {"yield_time_ms": 900000}
let r = await tools.exec_command({cmd: "ltr run project-trial plan.json", yield_time_ms: 30000})
let output = r.output
while (r.session_id != null) {
  r = await tools.write_stdin({session_id: r.session_id, chars: "", yield_time_ms: 300000})
  output += r.output
}
text({exit: r.exit_code, output})
```

   If the outer cell yields, wait on it with a long deadline. Avoid model polling, periodic log tails and timer prompts. A closed client cannot wake an idle conversation.
5. On timeout or disconnection, check `ltr summary BATCH` or `ltr recover BATCH` in the original state directory. Use `ltr run BATCH` without a plan to rejoin and collect, including after partial collection. Exit 3 means run returned with active work. Check owner_unverified before proceeding. A completed run exits 0 only if all tasks succeeded. Inspect failed IDs with `ltr recover BATCH ID` before reading selected log ranges. Do not retry automatically. For needs_input, interrupted, cleanup_error, owner_unverified or uncertain side effects resolve the cause and reconcile completed work first.
6. If useful independent work can proceed, submit once with `ltr submit BATCH FILE` and join later with `ltr run BATCH`. Use `submit --wait`, `wait_any` and `collect` only for decision-relevant intermediate events. In that mode acknowledge handled IDs explicitly, check new and continue until drained. Do not mix competing consumers. Cancel only authorized tasks using `ltr cancel BATCH ID` (or `ltr cancel BATCH --all`) and verify terminal states.
