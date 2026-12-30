# Changelog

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

[1.4.0]: https://github.com/CHOCH2R/ltr/compare/v1.3.4...v1.4.0
[1.3.4]: https://github.com/CHOCH2R/ltr/compare/v1.3.2...v1.3.4
[1.3.2]: https://github.com/CHOCH2R/ltr/compare/v1.3.1...v1.3.2
