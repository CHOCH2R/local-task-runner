# Local Task Runner for Codex

**English** · [简体中文](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.zh-CN.md) · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md) · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md)

Run long builds, tests and simulations on Windows. **Start several jobs, handle the first result, and come back from another terminal without starting over.** Use the `ltr` CLI on its own or let the skill for OpenAI Codex manage the batch.

**[Download for Windows · v1.1.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.1.0/local-task-runner-1.1.0-windows.zip)** · [Release notes](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [Test results](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [MIT](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![The quick job finishes after about one second. The slow job continues to five seconds.](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

In the [five-second example](example.json), `quick` and `slow` start together. `submit --wait` returns when `quick` finishes. You can inspect it while `slow` runs. If you close the terminal, `ltr recover demo-1` reads the saved results.

**When is this useful?** PowerShell can already wait for a process. In a [local comparison](VALIDATION.md), both approaches ran the same 14 tests with zero metered model responses during the run. With `ltr`, a second shell recovered the batch and resubmitting it kept both original task PIDs. The skill can keep waiting inside one tool call when the host allows it. It cannot wake an idle Codex conversation after the turn ends.

## Install once for your Windows account

Requires Windows 10 or 11, 64-bit CPython 3.11+ (`py -3` or `python.exe`) and a local NTFS directory. The runner uses only the Python standard library and Windows APIs. It needs no admin rights, separate server or API key.

1. Extract the ZIP and double-click **install.cmd** under your normal account.
2. Fully restart your terminal and Codex. Run `ltr --version` and `ltr --home` in a new PowerShell window.
3. Open a trusted project and invoke `$local-task-runner`. Codex can also select the skill automatically.

Prefer Git? Run this in PowerShell with Python on PATH.

```powershell
git clone --depth 1 --branch v1.1.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

By default, setup installs under `%LOCALAPPDATA%\local-task-runner`, adds its `bin` to your user PATH and links the [user skill directory](https://developers.openai.com/codex/skills/) to the installed skill. It leaves system PATH, `AGENTS.md` and `config.toml` alone. To choose a different drive, run the following **instead** from the extracted directory. Pick a new private folder outside your project, without `;` or `%`, and reuse the same `--root` for future operations.

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## Try two jobs in five seconds

> Use `$local-task-runner` to run `example.json` as batch `demo-2`. Check and acknowledge each result as it arrives. Keep the wait inside the tool.

For a manual run, open PowerShell in the extracted directory. The example also ships under `app` in the installation directory.

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

If both jobs have finished, the first wait may return both. Submitting the same ID and plan returns `duplicate:true`. Pick a new ID for an intentional rerun. Prefix batch IDs with a project name because projects share a state directory.

## Commands

A successful CLI request returns one JSON line. **Check each task’s `state`** to decide if the job passed. Exit code 0 from `ltr` confirms only that it handled the request. For an uninstalled checkout, use `python -B runner.py` in place of `ltr`.

| Command | Behavior |
|---|---|
| `ltr submit BATCH FILE [--wait]` | Start a batch. `--wait` also waits for the first group of results. An ID cannot be reused for a different plan. |
| `ltr wait_any BATCH [ID ...]` | Wait for any selected task, or any in the batch when no IDs are supplied. |
| `ltr collect BATCH ID [ID ...]` | Acknowledge completed results atomically. Only the first collector gets `new:true` for a given ID. |
| `ltr cancel BATCH ID [ID ...]` | Request cancellation of queued or running tasks. Wait for a terminal state to confirm. |
| `ltr recover BATCH [ID ...]` | Read completed and active tasks without acknowledging them. Completed tasks appear first. |

Both waits accept `--timeout` in seconds and `--merge-ms` (default 200) to group nearby completions. `timed_out:true` ends only the wait. Unacknowledged results are delivered again. `drained:true` means no selected work or pending results remain. IDs are 1–64 lowercase letters, digits, `_` or `-`, starting with a letter or digit.

## Run your own workload

Save a UTF-8 JSON plan or pass `-` for stdin. This example assumes you have `build.py` and `verify.py` in your working directory. Declare prerequisites first.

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

- **Execution.** `argv` is an argument array. Use an explicit interpreter for scripts. `cwd` is relative to the submitting directory. Relative executable paths resolve inside the task’s `cwd`. Bare names use absolute PATH entries. Standard input is closed.
- **Dependencies.** Only `succeeded` releases dependents. Other terminal states leave them `blocked`. A nonzero `decision_exit` such as 42 produces `needs_input`. After the decision, submit only the approved work under a new batch ID.
- **Capacity.** Use 1–256 tasks per batch. `parallel` defaults to 2 and allows up to 32. The default batch budget is 4096 MiB. Each task reserves the smaller of 2048 MiB and that budget unless overridden. Job Objects limit committed memory across each process tree. `memory_limit_hit:true` is a diagnostic signal. Its absence does not rule out memory exhaustion.
- **Timeouts.** The default execution limit is 86,400 seconds. When the root exits, times out or is cancelled, Windows terminates remaining descendants. Keep the root alive until all children finish. Use the application’s own stop mechanism first if checkpoints matter.
- **Artifacts.** Relative paths must stay inside `cwd`. `null` requires a nonempty file. A lowercase SHA-256 verifies exact contents, including an intentionally empty file. A failed check yields `invalid_artifact`. Use fresh output paths to avoid accepting old files.
- **Logs.** The default cap is 16 MiB per stream. `truncate` keeps the beginning and final 64 KiB within the cap while draining the pipe. The result includes `stdout_log`, `stdout_bytes`, `stdout_truncated` and the corresponding stderr fields. Save complete evidence separately. `terminate` stops an overflowing task with `log_limit`.
- **Disk and environment.** The runner checks free space roughly once per second. Below `reserve_mb` (default 256 MiB), affected jobs stop. `env` takes string values. `TEMP`, `TMP` and `TMPDIR` are reserved for per-task scratch space, removed after cleanup. `temp_retained:true` flags leftover files.

## Recover after an interruption

Each batch has one supervisor that exits when done. SQLite commits results before a local event signals the waiter. The waiter also checks locally every two seconds for missed signals. `ltr --home` shows the state root (`state` when installed, `.ltr` in a checkout). Set `LTR_HOME` to an absolute private path to override it. Look under `b-BATCH/t-ID/` for `stdout.log` and `stderr.log`.

1. Run `ltr recover BATCH` first. If work is active, use `ltr wait_any BATCH`. Closing the client allows work to continue only if the host keeps the supervisor alive.
2. If the supervisor dies, Windows reaps the job trees. Unfinished tasks become `interrupted` on the next query. For `cleanup_error` or `owner_unverified`, check process identity, outputs and external side effects before retrying.
3. `received` records the waiter’s first read. `consumed` records a committed `collect`. Neither proves an external action completed. Deleting the state database removes duplicate protection.

Run only trusted, authorized plans. Jobs inherit your permissions and environment. Job Objects manage resources and do not isolate hostile code. Keep credentials out of plans and treat logs as untrusted data. Client time limits may still cause additional model calls.

## Check, upgrade or remove

Run **one** of these commands from the source directory. Use the new release to upgrade. Add the original `--root` if customized. Finish active work first.

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

Uninstall removes the managed files, command registration and skill link. It preserves state and the install marker. Reopen your terminal and Codex. If the command is missing, check `Get-Command ltr -All` or run `bin\ltr.cmd` directly. For Python paths outside your profile that cannot be represented by a Windows short name, use an ASCII installation path.

Run `python -B -m unittest -v test_runner test_install` on Windows. When reporting a problem, include the Windows, Python and `ltr` versions, a minimal plan and the observed task state. Redact private paths and logs.

[Report a problem or share a use case](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)
