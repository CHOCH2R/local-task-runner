---
name: local-task-runner
description: Windows local GPU jobs, shared quotas, long training/builds/simulations, verified pipelines and recovery.
---

<!-- ltr-entry -->
Use `ltr` on PATH. The installed default is ROOT/state unless configured with --state-dir. This checkout defaults to .ltr. Set the same absolute LTR_HOME before switching to `python -I -S -B -X utf8 <repo>/runner.py`.
<!-- /ltr-entry -->

Skip trivial commands and remote compute. For local work choose one pattern.

```powershell
ltr go app-r1 --audit -- python experiment.py
ltr go train-r1 --gpu --stall-warn 15m -- python train.py
ltr go chip-r1 --stages "build test report" --artifact "{id}.out" -- python step.py "{id}"
```

`go` returns JSON. Use a project-specific ID for recovery. Omitting it creates new work every time. Defaults are a soft memory estimate and no execution deadline. For custom DAGs use `ltr run app-r1 plan.json --brief --audit --format json` (plan limits apply).

Keep the whole call alive. In Antigravity use one native background task with completion notification. In Codex continue the same shell session. Silence warnings only log. For early host notification run `ltr events BATCH --live --once` separately.

`ltr ps` shows active and recent batches. Lost reply → `ltr inspect BATCH` first. Resume whole batches with `ltr run BATCH --brief` (required audits persist), event waits with `wait_any`. Verify cleanup before retrying. Retest with a new ID and fresh outputs. Cancel only when authorized with `ltr cancel BATCH --all --wait`.

Check state and acceptance. Exit zero alone cannot establish business acceptance. See [workflows](workflows.md) for gates, limits and sharding or [recovery](recovery.md) for events and failures. Use command help and `ltr schema plan` without reading source.
