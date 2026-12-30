# Running experiments

Use `go` for new experiments. `--audit` verifies the receipt before acknowledgement. Use `--gpu` for one cooperative GPU lock, `--slots N` with configured CPU capacity and `--threads N` only to set numerical library thread counts. `--stall-warn 15m --watch progress.json` warns on quiet logs and unchanged tracked files. It logs without terminating the process. Use a host timer for a scheduled reminder, or a separate native background `ltr events BATCH --live --once` after registration for a notification on the next event.

Use trusted commands. Place LTR options before `-- PROGRAM`. For Windows scripts use `cmd.exe /d /c npm test` or `pwsh -NoProfile -File script.ps1`. Use a script for complex quoting. Pass only trusted values to an interpreter.

```powershell
ltr exec chip-r83 --project chip --exclusive synth --reserve-memory-mb 17000 --no-task-timeout --input-manifest snapshot.sha256 --artifact timing.rpt --result gate.json --check timing --format json -- python route.py
ltr resources --format json
ltr compare --project chip --sort WNS --where "IPC>=0.9" --format json
```

For a reminder, leave the original call running. Once registered, start `ltr inspect chip-r83 --notify-after 7200 --format json` in a separate host task with completion notification. It returns on completion or when worker runtime reaches two hours. Only the host can notify the agent. Specify `--task ID` for a DAG.

`--reserve-memory-mb` estimates demand without imposing a Job cap. `--no-task-timeout` removes the default 24 h deadline. Use `--task-memory-mb` and `--task-timeout` only for intentional hard limits. Batch defaults are 2 concurrent tasks and 4096 MiB total. Each `go` worker reserves up to 2048 MiB by default without a hard cap or deadline. Legacy `exec` and JSON tasks default to a hard 2048 MiB cap and 24 h deadline. Setting only task memory raises the default batch budget enough for one worker. For four default workers use `--parallel 4 --memory-mb 8192`. A queue deadline includes dependencies. Runtime starts at launch. Named locks need no policy in a shared LTR home. For separate homes use one absolute LTR_RESOURCE_HOME with limits.json. Observe existing policies. Unmanaged launches do not honor reservations.

Bind files via repeated `--input` or a UTF-8 SHA256SUMS file (hex, two spaces, path relative to task cwd). A plain input binds only the named file. Each worker rechecks its own bindings. Keep input snapshots stable during execution. Separate concurrent output directories.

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

Use trusted commands within existing permissions. Working directory defaults to the submitting directory. `after` requires every listed task to succeed. Tasks without dependencies can overlap. `null` requires a nonempty file, `fresh_artifacts` requires absence before launch. A fresh report like `{"status":"success","checks":{"ready":true}}` passes the named gate. Any false check or missing required check blocks dependents even on exit 0. Gate side effects downstream.

Only `--stages` expands `"{id}"` in arguments and output paths. Keep PowerShell quotes. Commas group peers. Spaces separate stages. Use `--result` and `--check` for business gates. Save finite numeric metrics with failed checks too. `check_failed` preserves valid negative results. `invalid_result` means the contract was incomplete or invalid.

For repeated plans declare `"parameters":["round","freq"]` and use `${round}` or `${freq}` in JSON strings. Run `ltr validate flow.json --param round=r83 --matrix freq=225,250 --brief` before expensive work. Then use the same options with `ltr run chip-r83 flow.json --brief`. Use distinct paths per point. For independent checks pipe one compressed JSON argument array per line to `ltr query --status` and check every exit_code.

For interrupted work see [verified shards](https://github.com/CHOCH2R/ltr/blob/main/README.md#verified-shards). After acknowledgement use `ltr seal --project chip --output chip.seal.json` outside the state root. Keep the project idle and verify with `--verify chip.seal.json`. Review task outcomes separately.
