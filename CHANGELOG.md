# Changelog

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

[1.3.2]: https://github.com/CHOCH2R/ltr/compare/v1.3.1...v1.3.2
