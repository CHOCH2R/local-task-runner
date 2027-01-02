# Execution and delivery contracts

Use this checklist when changing the Windows supervisor, command responses or storage. The named tests in [test_runner.py](../test_runner.py) exercise coupled behavior with real processes. Run `python -B -m unittest -v test_runner test_install` on Windows. Include the cases below when measuring an optimization.

## What is safe to conclude?

| Observation | Direct evidence | What to check next |
|---|---|---|
| `execution:submitted` | The batch was registered | Check terminal state. A submission alone does not prove a worker started. |
| `execution:rejoined` or `replayed` | Existing work was selected | For a retest use a fresh batch ID and fresh outputs. |
| `state:succeeded` | Every task passed its declared gates | Match `checks_passed` against the required task count. Check freshness and digest expectations separately. |
| `needs_input:true` | A task returned its decision code | Inspect `has_failure` and `has_failed_checks` even for the same task. |
| `drained:true` | The selected IDs have no active tasks or outstanding events | Check `batch_active` and the final `batch_state`. |
| `check_failed` | The report is valid but a check is false | Keep metrics, block dependents and review the failed checks. |
| `audit --strict` exits 0 | The requested evidence was consistent at inspection time | A failed execution can have complete evidence. Check the actual outcome. |

## Invariants and regression cases

| Boundary | Invariant | Tests |
|---|---|---|
| Evidence and metering | Observation preserves batch bytes. Explicit log retention, acknowledgement and reconciliation change the ledger. Normal seals require quiescent, fully acknowledged, audited batches. Explicit failure records preserve unresolved evidence and never acknowledge work. | `test_observation_preserves_sealed_bytes` |
| Partial work | A shard binds its inputs, parent commits and payloads. Only verified members can be copied to a new batch. | `test_resume_verified_shards` |
| Batch identity and replay | A batch ID binds one normalized plan in one state directory. A different known submission directory requires confirmation before delivery or cancellation. Rejection leaves first pickup and consumption unchanged. | `test_event_acknowledgement`, `test_v1_rejoin`, `test_idempotence_loss_and_replay` |
| Cancellation and completion | A committed cancellation before terminal publication prevents success, even if exit code is zero. Keep the observed exit code and report uncertain cleanup. Never launch descendants of a non-success. | `test_committed_cancel_precedes_exit`, `test_cancel_all`, `test_checkpoint_cancel_blocks_dependents` |
| Dependency propagation | Commit the root outcome and all newly unreachable descendants together. Review that transaction in `supervise.finish`. These tests verify the resulting states. Honor already requested cancellation and expired queue deadlines. Other branches continue. Notify waiters after commit. | `test_paged_events`, `test_decision_failure_replay_and_shared_input` |
| Admission and freshness | Hold declared output reservations from preflight through final checks. For generated inputs bind the producer digest and check it at launch. A finished check keeps its own completion time. | `test_cross_batch_output_reservation`, `test_generated_dag`, `test_completed_preflight_survives_late_pickup` |
| Delivery and replay | Brief event and batch JSON bodies fit 4096 bytes. Only returned events can be auto-acknowledged. A handled page fits explicit brief collection. Duplicate collection never counts as new. Receipt failure prevents whole-batch acknowledgement. | `test_paged_events`, `test_receipt_conflict_does_not_collect`, `test_brief_replay_and_audit` |
| Failure evidence | Preserve valid report evidence even for nonzero exits. Compare each input binding with a fresh observation per audit. Check every missing or changed artifact independently of declaration order. | `test_partial_artifact_evidence`, `test_process_gate_and_failure_evidence`, `test_decision_failure_replay_and_shared_input` |
| Query stream | One argument array yields one ordered JSON response. A rejected request cannot consume an event or the next input. Read fresh task state per request. Offline query batches can share a usage commit before output. Only trusted `session` streams may submit or acknowledge work. | `test_query_stream_preserves_delivery_and_isolates_errors` |
| Reminders and reservation | Soft memory estimates must not install a hard Job limit. A reminder leaves the worker, lease and delivery state intact. | `test_reminder_keeps_worker_and_reservation`, `test_shared_reservations_are_atomic` |
| Repeated experiments | Matrix points have independent IDs and outputs. Verify every manifest member and retain metrics from rejected results. | `test_matrix_manifest_and_project_evidence` |
| History and metering | Registration without a committed owner is pending. Respect project and time filters, count each measured output once and every generated reply separately. Keep incomplete measurements visible. | `test_pending_registration_is_not_a_project`, `test_gain_counts_output_once_and_every_reply`, `test_missing_token_cache_preserves_work_and_withholds_savings` |

An audit is a sequence of file observations. For each batch it reads an identical input path once under the same root and link policy, and compares every task's expected digest independently. `files_checked` counts successful comparisons. Different paths, policies and subsequent audits get separate reads. Keep inputs stable during a scan. The filesystem has no cross-file snapshot here.

## Recovery across versions

A whole-batch `run` acknowledges every terminal result after any requested receipt is saved and required strict audit passes. A pending audit blocks collection across clients. Legacy batches retain their original task states. Use `strict_complete` to include legacy digest coverage. Resume event mode with the original `wait_any` selection. `summary` and `recover` leave acknowledgements unchanged. A client error after registration can include `registered:true`, `batch` and `plan_id`. Check that batch before starting new work.

Version 1 handoffs compare the original state, counts, start time, pending and unsuccessful IDs, and uncollected count. Version 2 separates decisions and blocked tasks, includes the plan ID, and records failed checks and report errors. Receipt replay still requires an exact byte match, including legacy fields when present. A missing historical result digest remains unknown to strict audit.

Timing comparisons use the [command benchmark](../bench/README.md). Keep the original exit codes, output limits, task count, durable commits, receipt checks and negative cases. A speedup for one workload only describes that workload.
