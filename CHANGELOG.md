# Changelog

## [1.4.2] - 2027-01-02

### Execution and recovery

- Use `go --process-audit` for optional Windows Job identity and lifecycle evidence. The receipt distinguishes observed process identities, event coverage and tree exit.
- Inspect build and contract versions, read current and historical receipts with `ltr.load_receipt`, or submit and recover batches through the Python API.
- Resume completion events with `events --after-seq`. Follow worker logs via `--log-paths`, `logs --stdout` and `logs --stream both`. Track checkpoint activity with `--watch-dir`.
- Windows measurements cover the host process tree. WSL and container workloads can report guest metrics separately. Silence warnings alone cannot establish guest inactivity.

### Scheduling and accounting

- Use soft memory reservations, host memory and disk admission thresholds, priority and deadline-aware dispatch. A launch cutoff leaves running workers alone.
- Inspect shared capacity, aggregate statistics across explicitly listed roots and estimate queue and runtime percentiles by workload. Compare wall-clock coverage with cumulative task time.
- Group short checks with `--stages` or the Python API. Use `--light` to skip usage metering on new batches while retaining supervision and receipts.

### Client and installation

- Reuse a client with `session` for trusted requests. For offline read-only reports use `query --status --batch-size 32`. Interactive queries still reply one at a time by default.
- Use a native launcher when existing x64 MSVC and Windows SDK tools are available. The .NET launcher remains available on systems without them.
- Reuse your existing installation root and host selection. Add `--session-start` to opt into Antigravity's directory-specific activity reminder. Remove it with `--no-session-start`.
- Use a new batch ID for a retest. After a lost response, inspect the original ID before taking further action.

## [1.4.1] - 2026-12-30

### Added

- Start local experiments with `go`, optional automatic IDs, a cooperative GPU lock and advisory silence warnings. Use `ps` for current work and `events` for independent JSON Lines subscribers.
- Validate, run and verify receipts in one call with `--audit`. Record the execution kernel digest and contract versions.
- Resume verified worker shards under a fresh batch ID. Recompute missing or changed shards and their dependents.
- Check project closure with `seal` and verify the saved file manifest later. Usage counters live outside new batch directories. Queries leave existing batch files unchanged.
- Use `exec --exclusive`, `--resource` and `--queue-timeout` to share capacity across projects. Inspect contention with `resources` and defer launches with `min_free_mb`.
- Reserve estimated memory with `--reserve-memory-mb` and opt out of runtime deadlines with `--no-task-timeout`. A separate `inspect --notify-after` observer can finish without stopping or collecting the worker.
- Reuse plans with `--param` and `--matrix`. Bind SHA256SUMS manifests and their members with `input_manifests`.
- Check recorded outcomes, runtime versions and input changes with `inspect`. Compare metrics from successful and failed experiments with `compare` and export ranked rows to CSV.
- Measure project storage, archive verified logs and snapshots, preview project-scoped log retention and verify relocated evidence with `--map-root`.

### Changed

- A valid negative report now yields `check_failed`. Missing fields and malformed reports remain `invalid_result`. Preserve bounded rejected bytes, failure reasons and recorded metrics.
- Resume pending strict audits and silence monitoring on rejoin. Observe future events with `events --live --once` and select a task with `--task`.
- Seal selected batches, extend verified manifests and explicitly document a failed attempt with its repair. Compare fixed experimental conditions and baseline input identities.
- Protect generated inputs during consumption, preserve queue priority across changing bottlenecks and reject overlapping matrix outputs. Apply Windows path aliases consistently during relocation.
- Begin bounded cleanup on worker timeout and preserve confirmed root exit evidence even when tree cleanup fails.
- Summaries distinguish business acceptance from process exit and artifact checks. A single task can report failed checks and numeric metrics directly.
- Reuse shared static input bindings within one submission and skip unrelated task data when scanning project history. Every worker still checks its inputs at launch.
- Host skills load experiment and recovery details on demand.

### Upgrade

Run `.\install.cmd` from the new release with your existing installation root. Keep all supervisors sharing a resource directory on the same version for queue ordering. Existing batches retain their original identity and receipts.

## [1.4.0] - 2026-12-30

### Added

- Pipe UTF-8 JSON argument arrays into `ltr query` to run multiple independent checks in one process. Each nonblank line gets a reply, including invalid requests. Add `--status` for line numbers and per-request exit codes.
- Use `cancel --brief` for selection counts and `schema plan` for field constraints, defaults and units.
- Project handoffs distinguish decisions, blocked tasks, failed checks and missing reports. `reconcile` reads both versions of the handoff format.
- Document [execution and delivery contracts](docs/contracts.md) with regression cases for cancellation, replay, evidence and event acknowledgement.

### Changed

- Load command-specific modules and argument parsers on demand. See the [installed CLI measurements](VALIDATION.md) for individual launches and streamed requests.
- Commit newly blocked descendants with the failing prerequisite. Preserve pending cancellations, queue deadlines and independent branches.
- Reuse shared input reads within a single audit while checking every binding. Bound parallel log verification and reduce repeated work in history reports.

### Fixed

- Reject `exec` without a batch ID before starting a worker. Use extended Windows paths consistently across submission, receipts, audits and token counting.
- Report registration details after a failed response and exit 3 when supervisor identity is uncertain. Return a full event page without waiting out the merge window.
- Reject conflicting file and directory declarations and Windows device names. Identify failed and missing checks by name.
- Keep incomplete multibyte lines out of log searches. Reconcile interrupted log cleanup and protect files that reappear.
- Handle console interrupts and missing Python installations in the Windows launcher. Preserve manual host instructions when updating or removing managed blocks.

## [1.3.4] - 2026-12-29

### Added

- Confirm cross-directory delivery with `--expect-plan`. Record partial artifact failures independently of path order and keep failed checks visible alongside decisions.
- Replace batch forwarding with a locally built Windows console launcher. Set a persistent default via `install.cmd --state-dir PATH`.
- Configure staged work with `--parallel`, `--memory-mb`, `--project`, `--cwd` and `--task-timeout`. Acknowledge multiple pages with `collect --counts-only`.
- Signal waiting supervisors on shared capacity release. Surface log decoding loss before filtering and support explicit GBK and GB18030 decoding.
- Run a single command with `ltr exec BATCH -- PROGRAM ARGS` or repeat one worker using `--stages`. Both expand into regular supervised tasks with durable receipts.
- Bound brief event replies to 4 KiB of JSON. Check `more` even after the last worker exits. Use `--limit` to set a smaller page. Auto-collection only acknowledges returned tasks.
- Request one task's saved report and file hashes with `recover BATCH ID --results`.
- Inspect host constraints with `ltr host` and select state with `--home-dir`. Active replies retain the submitting Job Object status across reconnects.
- Use `--brief` on event waits, collection and plan validation. A single consumer can add `--collect` to a wait for atomic acknowledgement. Use `recover BATCH ID --results` for stored report evidence.
- Inspect required and passed task counts separately, audit published receipts, and distinguish deliberately pruned logs from missing files.

### Changed

- **CLI compatibility** · Timed-out event waits now exit 3. Check selection and batch activity separately. Managed Python reports with false checks use `status: failed` and retain diagnostics. Use `require_passed()` after the block to stop the producer locally.
- Read large batch listings with four independent readers. Coalesce capacity denials for a shared constraint even across different output paths within a dispatch pass and retry waiting capacity independently of database lock contention. Skip input hash lists in history listings.
- Preserve host instructions in place and report manual or shadowed profiles. The installer probes Python versions and architecture before choosing a runtime.
- Return UTF-8 log excerpts within a byte budget, detect BOM-marked UTF-16LE, and avoid splitting boundary lines when complete lines are available.

### Fixed

- Honor cancellations committed before terminal state, including zero exits. Coordinate ordinary and extended Windows directory names and bind generated files using the same identity. Reject conflicting result owners and audit hard-linked generated inputs by path and digest.
- Mark new submissions, changed caller directories, simultaneous failures and decision requests. Include the batch outcome on terminal drained waits. Brief summaries omit `duplicate:false` for new work. Prefer `execution` and `checks_passed` when consuming new reports.
- Fetch event details on demand. Sample disk space on a timer with additional launch checks. Commit tokenizer reply counts first, then process complete tasks in bounded groups.
- Check registry and process PATH entries together. Verify translated report examples, worker exits, acknowledgements and planning-trial usage.
- Reserve declared output paths across cooperating batches through final validation. Reject path components ending in a dot or space. Check completed preflights before enforcing the timeout and distinguish forced termination during grace.
- Size event pages for explicit acknowledgement. Record pickup only for the final page. Bound batch brief JSON to 4096 bytes and keep diagnostic flags visible in text.
- Recognize handwritten command rules and literal dollar signs in installation paths. Isolate benchmark resource settings.
- Check plan-required names in managed `Result.require_passed()`. Keep valid failure reports and hashes when the process exits nonzero. Strict audit checks those files.
- Separate pending registrations from unreadable batches and date filters. Preserve UTF-16LE marker encoding on truncated logs.
- Align both installation checks on manual host guidance. Use the actual installation layout and independently recorded worker exit codes in agent planning trials.
- Reject duplicate result paths, missing reports for required checks and invalid declarations during report validation, without requiring the original runtime environment.
- Retain known process failures after check timeouts, distinguish voluntary exit from clean cancellation, and meter blocking cancellation.
- Avoid publishing empty registration databases and protect pending token counts during retention. Check disk capacity at task directories and handle read-only temporary files.

See [measured outcomes and limitations](VALIDATION.md) including the agent planning trial.

## [1.3.2] - 2026-12-29

### Added

- Select Codex, Antigravity, Claude Code, all three hosts or CLI only at installation. Each host gets its own guidance on waiting for results. Existing handwritten rules take precedence.
- Describe dependencies in any order. Consumers can run executables or read inputs produced by an earlier task with fresh artifacts. The runner checks the producer's digest before launch.
- Use `cancel --wait` for selected tasks, `audit --strict` for evidence gates, `validate-result --plan PLAN --all` for a batch of reports and `logs --match-file` for shell-sensitive filters.
- Distinguish a joined batch from a replay, surface host lifetime constraints and show artifact and report checks separately in brief replies.

### Changed

- Reuse input digests during plan validation and recheck each input at launch. Validating a single report no longer requires unrelated tasks' executables, inputs or environment.
- Count single-batch audit and export replies. Group pending tokenizer work and persist successful counts only when requested with `gain --cache-counts`.
- Keep structurally valid reports and metrics when a managed Python check fails. The task still blocks its dependents.

### Fixed

- Preserve replay across input path aliases and Windows case changes when generated files appear.
- Bound shared reservation lock waits per scheduler pass, record process-tree exit and distinguish transient disk pressure from failed prerequisites.
- Preserve configuration formatting, move legacy instruction blocks below front matter and support unattended installation.

### Upgrade notes

- Reuse your installation root and profile directories. Omitting `--host` keeps the existing selection. Explicit selection replaces it.
- Declare a matching host or group limit for `cpu_slots`. Previously this request could have no effect. Remove duplicate input aliases and resolve collisions between artifacts, reports and checkpoints before submitting.
- Rejoin existing work without the plan file. A fresh execution needs a fresh batch ID. Use strict audit for evidence coverage and check task outcomes separately.

[1.4.2]: https://github.com/CHOCH2R/ltr/compare/v1.4.1...v1.4.2
[1.4.1]: https://github.com/CHOCH2R/ltr/compare/v1.4.0...v1.4.1
[1.4.0]: https://github.com/CHOCH2R/ltr/compare/v1.3.4...v1.4.0
[1.3.4]: https://github.com/CHOCH2R/ltr/compare/v1.3.2...v1.3.4
[1.3.2]: https://github.com/CHOCH2R/ltr/compare/v1.3.1...v1.3.2
