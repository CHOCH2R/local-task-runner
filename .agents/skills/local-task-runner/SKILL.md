---
name: local-task-runner
description: Windows local GPU jobs, shared quotas, process supervision, verified pipelines and recovery.
---

<!-- ltr-entry -->
Use `ltr` on PATH. The installed default is ROOT/state unless configured with --state-dir. This checkout defaults to .ltr. Set the same absolute LTR_HOME before switching to `python -I -S -B -X utf8 <repo>/runner.py`.
<!-- /ltr-entry -->

Use LTR for shared local resources, process supervision, recovery, durable receipts or gates. Use the shell for simple checks. Prefer native background execution for self-managed scripts and single WSL jobs when those needs are already covered. Do not invent approvals or audit requirements.

```powershell
ltr go app-r1 --log-paths -- python experiment.py
ltr inspect app-r1
ltr logs app-r1 main --stream both --tail 10
```

Use a fresh ID for each new run. By default `go` has no hard memory or runtime limit. Keep the original call alive. In Codex continue the shell session. In Antigravity run the full call as one native background task. Read the announced log paths directly when possible.

After a lost reply inspect first. Rejoin a whole batch with `ltr run app-r1 --brief`. This acknowledges all results. Use `ltr ps` to find batches and `ltr cancel ID --all --wait` to stop one. Verify uncertain cleanup before retrying.

Check `execution_started`, state and acceptance separately. Windows counters cannot measure WSL or container workloads. See [workflows](workflows.md) for shared limits, grouping short checks and gates, or [recovery](recovery.md) for cancellation, events and audit.
