# Local validation · 本机验证记录

[English guide](README.md) · [中文指南](docs/README.zh-CN.md) · [v1.1.0](https://github.com/CHOCH2R/ltr/releases/tag/v1.1.0)

## Ranking saved results on Windows

[Reproduction](bench/README.md#experiment-ranking) · [21 measurements](bench/results/ranking.jsonl). Median seconds over three runs on Windows with Python 3.11.9, including source CLI startup, JSON decoding and ranking. Each row recovers all 128 metric values in the same order. The ledger holds one project and one batch. Worker execution is excluded.

| Workflow | 128 passing | 64 passing, 64 rejected |
|---|---:|---:|
| v1.4.0 individual `recover --results` calls | 31.346 | 31.111 |
| v1.4.0 `query` stream of recoveries | 2.321 | 2.166 |
| v1.4.0 `summary --results` | 0.245 | Omits rejected reports |
| v1.4.1 `compare` | 0.255 | 0.218 |

For the mixed batch, ranking was about 143× faster than 128 separate recoveries and about 10× faster than streaming them. The JSON response was 19,069 bytes versus 1,533,215 bytes for the detailed recoveries. For an all-pass batch, one summary was slightly faster and smaller than the ranking report. The detailed commands include file hashes that ranking does not need. Project scans also depend on the number of local ledgers.

## Shared slot admission

The [capacity driver](bench/capacity.py) submits 32, 128 or 256 identical requests in one pass against a busy slot. The first denial now persists a queue ticket to give earlier waiters precedence. At 256 requests, the median pass took 12.63 ms with tickets versus 1.27 ms on v1.4.0. Unchanged tickets need no new write on subsequent passes. [Three alternating pairs](bench/results/admission141.jsonl) per width, with side 0 denoting v1.4.0.

## Installed CLI startup and streamed queries

On Windows x64 with CPython 3.11.9, we compared [78ad67b](https://github.com/CHOCH2R/ltr/commit/78ad67b4e63a91ad1cde22f47d5b4d43924fd987) and [39c4ad1](https://github.com/CHOCH2R/ltr/commit/39c4ad1dc0ccfe0561d126b32192ba2c6d9490b4) using separate installations of `bin\ltr.exe`. [Driver](bench/startup.py) · [Reproduction steps](bench/README.md) · [86 observations](bench/results/startup.jsonl)

Each sample starts a fresh process and includes command handling, output and shutdown. The table shows medians from five pairs, alternating which version ran first. Filesystem caching was enabled. Each `exec` call used a new batch ID and launched a short worker.

| Installed command | Before (ms) | After (ms) | Ratio |
|---|---:|---:|---:|
| `--version` | 184.63 | 162.48 | 1.14× |
| `--home` | 249.17 | 213.02 | 1.17× |
| `host` | 463.37 | 369.05 | 1.26× |
| `schema plan` | 601.66 | 441.82 | 1.36× |
| `validate plan.json --brief` | 550.89 | 559.85 | 0.98× |
| `summary fixture --brief` | 725.56 | 611.22 | 1.19× |
| `logs fixture main` | 671.46 | 486.09 | 1.38× |
| `exec` | 1233.05 | 1019.17 | 1.21× |

### Validating 256 independent reports

| Method | CLI launches | Median elapsed time |
|---|---:|---:|
| One `validate-result` call per file | 256 | 104.05658 s |
| One `query` stream | 1 | 0.54903 s |

Both methods returned the same 240 passes and 16 failed checks in order. Reusing one process reduced elapsed time by a factor of 189.53. The three paired runs alternated execution order and included input serialization, startup, validation and output parsing.

For reports declared in a single plan, use `ltr validate-result --plan PLAN --all`.

## Core contracts and command latency

The following measurements compare [8ae74b4](https://github.com/CHOCH2R/ltr/commit/8ae74b40e08e5097785268ddd4ab3e10ab142d5d) with [78ad67b](https://github.com/CHOCH2R/ltr/commit/78ad67b4e63a91ad1cde22f47d5b4d43924fd987) on Windows x64 with CPython 3.11.9. Each sample starts `python -I -S -B runner.py` directly and includes command handling and reply delivery. The tables show medians from three alternating pairs. Integration tests ran concurrently during part of the measurement.

| CLI scenario | 8ae74b4 (s) | 78ad67b (s) | Ratio |
|---|---:|---:|---:|
| Single empty Python worker via `exec` | 0.82876 | 0.83438 | 0.99× |
| Root failure with 255 descendants | 3.95199 | 1.01115 | 3.91× |
| `summary --brief` for 256 tasks | 0.31867 | 0.30581 | 1.04× |
| Shared-input `audit --strict` | 42.77140 | 0.63668 | 67.18× |

[Driver](bench/commands.py) · [Paired observations](bench/results/commands.jsonl) · [Regression contracts](docs/contracts.md)

The audit fixture has 256 real readers of one 256 MiB file. The measured command rechecks 512 logs and 256 input bindings. Within one audit it now reads the shared file once, reducing input hashing from 64 GiB to 256 MiB. The workload setup and launch-time digest checks are outside the audit timing. After timing, changing one input byte and one log produced all 257 expected findings and exit 1 on both versions. The ratio depends on how much input data tasks share.

In the 256-task DAG, only the failing root ran. Both versions acknowledged all 256 terminal results. LTR now commits the root and newly blocked descendants in one transaction. In a separate run with 255 related tasks and an independent peer, a SQLite reader observed the terminal count jump from 0 to 255, or from 1 to 255 when one leaf had already been cancelled. The independent task succeeded in both runs.

### Read-only command sample

| CLI scenario | 8ae74b4 (s) | 78ad67b (s) | Ratio |
|---|---:|---:|---:|
| `list --limit 5` | 0.74854 | 0.75685 | 0.99× |
| `stats` | 1.68542 | 0.85228 | 1.98× |
| `gain` | 2.92470 | 1.30986 | 2.23× |
| `--home` | 0.28935 | 0.13418 | 2.16× |
| `stats --daily --by-project` | 1.70656 | 0.90971 | 1.88× |
| `gain --since 7d` | 3.01366 | 1.33898 | 2.25× |

[Timing records](bench/results/history.jsonl) cover one local history with 1,576 batch directories. Both source clients read the same state directory, using default JSON through a pipe. All six replies for each command matched byte for byte. The records omit paths, digests and reply content. To repeat on your own stable history, alternate the two clients with the same absolute `LTR_HOME`, compare stdout and time the entire process. History sizes, storage and time windows vary. The reports still scan the directories. No permanent index or service was added.

## v1.3.4 rebuild · agent planning cost

Can an agent set up a gated batch without reading LTR source? We ran the same rejection workload with the [original v1.3.4 payload](https://github.com/CHOCH2R/ltr/commit/bccdcbe44e1e840691f4722f7be54b9ba5371140) and the revised candidate. Both used a local copy of the real installer payload, a matching project Skill, and a prompt explicitly naming the tool and Skill location. The agent chose its own invocation. Each session used gpt-6.1-terra high to process two 12-million-row shards, find the invalid row in a validator with exit code zero, and prevent publication.

| Median of three sessions per version | Original | Revised |
|---|---:|---:|
| Input plus output tokens | 190,662 | 133,552 |
| Tokens excluding cached input | 20,278 | 11,171 |
| Recorded shell output in characters | 53,655 | 10,692 |
| Shell calls | 7 | 6 |
| Session elapsed seconds | 66.51 | 55.27 |

All six reported the correct row, ran each eligible worker once and blocked both downstream tasks. Two of three revised sessions used `exec --stages` without generating a plan file. One still chose JSON. None of the six shell transcripts showed a direct LTR implementation query. All three original sessions consulted the README, compared with zero revised sessions. The older trial below had exposed the source tree in a different layout and omitted the README. Its source-reading behavior cannot be attributed to the CLI alone.

These are small, exploratory samples. Pair numbers group comparable sessions, not randomized simultaneous trials. Some runs overlapped local verification. Cache effects, shell startup diagnostics and model decisions vary. The revised median used about 30% fewer total tokens and 45% fewer excluding cached input. One direct Python/PowerShell observation used 111,412 total tokens. In the free-choice observation, the agent chose Python and wrote `--B` instead of `-B`. It failed before worker startup. The failure remains in the dataset.

[All eleven observations](bench/results/planning.jsonl) include the six above, two earlier Skill iterations (`short_skill` and `first_stages`), one explicitly requested shortcut (`explicit_stages`), one shell trial and one free choice. The explicit shortcut used five shell calls. The first two iterations preceded the final advice to use stages for repeated workers. All trials were checked against the final ledger rules and original worker witnesses. Source queries are inferred from command text. The trial did not test automatic Skill discovery or third-party agent hosts. See [reproduction details](bench/README.md).

A separate 256-task failure fan-out test delivered one failure and 255 blocked tasks over 17 compact JSON pages with a 32-task limit and long IDs. The largest body was 3,636 bytes. The ledger's acknowledgement set matched the cumulative returned IDs after every page. Oversized explicit collection rolled back.

## Original v1.3.4 · event delivery, capacity and planning

On Windows x64 with CPython 3.11.9 we compared [81d0a86](https://github.com/CHOCH2R/ltr/commit/81d0a8644f5b6ee162b2dbf98b3a30461a456a02) with a v1.3.4 candidate. Three trials per side alternated starting order. Values are medians. [Reproduction commands](bench/README.md) and raw [events](bench/results/events.jsonl), [capacity](bench/results/capacity.jsonl) and [offline checks](bench/results/offline134.jsonl) are available.

| Workload | Baseline | Candidate | Ratio |
|---|---:|---:|---:|
| Successful event, 1 input | 1,756 B | 283 B | 6.20× |
| Successful event, 128 inputs | 23,094 B | 283 B | 81.60× |
| Rejected event, 128 inputs | 23,168 B | 318 B | 72.86× |
| 32 identical requests for a busy slot | 40.72 ms | 1.15 ms | 35.5× |
| 128 requests | 127.42 ms | 1.38 ms | 92.6× |
| 256 requests | 272.27 ms | 1.32 ms | 206.1× |

Events compare the JSON bodies of `submit --wait` plus `collect` with one `submit --wait --brief --collect`. Both paths require a matching report, input hashes and one acknowledgement. The candidate acknowledges before delivery. Use explicit collection if acknowledgement must follow processing. Capacity measures one dispatch pass with two pool objects in one process and real SQLite leases. It measures repeated denials while a license is held. Other demands and the next dispatch pass must still be admitted when eligible.

Median elapsed time, including Windows process startup, changed from 1.93 s to 4.15 s for one input, from 2.43 s to 3.75 s for 128 inputs and from 2.36 s to 2.08 s for a rejected event. The fixture wrote reports directly. The recorded replies predate the paging flag. All 36 offline checks passed.

### Original agent planning trial

This original fixture used a relocated source Skill and lacked independent exit-code files for the shell arms. In [three individual Codex sessions](bench/results/choice.jsonl) using gpt-6.1-terra high, the model received the goal and a worker script without a prepared plan. Each processed two 12-million-row gzip shards, ran concurrent validators, identified the incorrect row despite exit zero, and withheld consolidation and publication. The scorer rereads every row and verifies launch counts, order, overlap, reports and the final answer. The directed LTR run was also checked against its committed task ledger and report digests.

| Condition | Used LTR | Shell calls | Input + output tokens | Excluding cached input |
|---|---|---:|---:|---:|
| Free choice | No | 3 | 111,199 | 9,529 |
| Shell or Python | No | 2 | 111,192 | 17,233 |
| LTR required | Yes | 8 | 246,300 | 27,805 |

The free-choice agent wrote a Python driver. The directed run read implementation files and one search command failed before the agent completed its plan. These are whole-session counters with different cache hits, one observation each. They include planning and diagnosis. The directed session cost more under both measures. Do not infer host-wide behavior, billing or a stable ranking. This trial preceded the compact plan schema example and subsequent guidance changes.

## v1.3.2 · paired performance checks

We timed Windows x64 with Python 3.11.9 against [4183d3e](https://github.com/CHOCH2R/ltr/commit/4183d3e1509e0ab1c8c75b096d0d176422921a73). Both checkouts used the same interpreter and flags. Each row shows median elapsed seconds across three runs after one warmup, alternating baseline and candidate order. The measurements preceded the final case-spelling correction for generated paths. These fixtures have no generated paths.

| Local operation | v1.3.1 | v1.3.2 candidate | Speedup |
|---|---:|---:|---:|
| Validate 256 tasks sharing one 32 MiB input | 10.2983 | 0.7708 | 13.36× |
| Check one report in that plan | 10.4992 | 0.8567 | 12.26× |
| Check 16 reports, separate invocations vs one batch | 12.0821 | 0.8088 | 14.94× |
| Print CLI version | 0.6670 | 0.1854 | 3.60× |
| Run four short processes including receipt and collection | 3.0160 | 3.0568 | 0.99× |

Shared input validation now reads one snapshot per plan. Every launch still rechecks its own inputs. The single-report comparison measures a change in scope. The new command checks report requirements without checking unrelated launch conditions. The 16-report comparison includes avoided process starts. Four short tasks were slightly slower. Results depend on input reuse, process startup and machine load. [Raw timings](bench/results/paired.jsonl) · [Reproduction](bench/README.md#paired-local-timings)

A separate [notification probe](bench/results/decisions.jsonl) ran one failing task and one independent ten-second task. From the worker's failure timestamp to observation, the LTR event client took 0.183 s and the whole-batch client took 9.172 s. Direct local process events took 0.028 s. Total time including collection was 13.968 s for LTR events and 11.913 s for the LTR batch. Use early notifications when the next decision can change the work. This single local probe does not measure host-specific agent behavior, billing or model calls.

## v1.3.1 · Windows workflow comparison

The question was whether an agent needs to keep asking for status. We also wanted to know what a durable receipt costs once a shell script already handles waiting well. We ran the [public harness](bench/README.md) on Windows x64 with Python 3.11.9, Windows PowerShell 5.1 and Codex CLI 0.180.0-alpha.5.1. The model requested for every session was `gpt-6.1-terra` with high effort.

### Two data pipelines · 18 Codex sessions

Each session ran one 24-million-row job with two parallel gzip writers, two validators, aggregation and publication. The rejection case has a duplicate in place of one expected record. The row count stays constant and the affected validator exits zero. Its failed `ready` check must block aggregation and publication. The agent must read the diagnostic and identify the affected row. On clean data it must read and report the published count and sum.

[Reproduce the experiment](bench/README.md#long-data-pipeline) · [All 18 sessions](bench/results/pipeline.jsonl) · [Workload](bench/pipeline.py) · [PowerShell baseline](bench/baseline.ps1)

| Interface | Correct | Explicit status | Shell calls | Input | Cached input | Output | Total | Uncached input + output | Median session s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Immediate return | 6/6 | 12 | 24 | 649,330 | 599,873 | 2,125 | 651,455 | 51,582 | 88.922 |
| Blocking PowerShell | 6/6 | 0 | 12 | 479,018 | 434,230 | 1,660 | 480,678 | 46,448 | 68.820 |
| Blocking LTR | 6/6 | 0 | 12 | 492,495 | 448,328 | 1,854 | 494,349 | 46,021 | 71.703 |

| Workload | Interface | Status queries by repetition | Total tokens | Uncached input + output |
|---|---|---|---:|---:|
| Publish | Immediate return | 2, 2, 3 | 379,966 | 24,023 |
| Publish | Blocking PowerShell | 0, 0, 0 | 240,821 | 23,120 |
| Publish | Blocking LTR | 0, 0, 0 | 240,752 | 23,107 |
| Reject | Immediate return | 2, 1, 2 | 271,489 | 27,559 |
| Reject | Blocking PowerShell | 0, 0, 0 | 239,857 | 23,328 |
| Reject | Blocking LTR | 0, 0, 0 | 253,597 | 22,914 |

The immediate-return and blocking PowerShell arms used the same script. The agent chose when to request status. Both blocking interfaces avoided explicit status queries. Relative to immediate return, LTR used 24.1% fewer total tokens and 10.8% fewer after excluding cached input. Relative to blocking PowerShell it used 2.8% more total tokens and 0.9% fewer excluding cached input. The sign of a small difference depends on the metric. The earlier pilot below also illustrates run-to-run variation.

**What the counters capture.** Each session used one completed turn. Input already includes cached tokens. The three arms generated 987, 903 and 2,091 bytes respectively through the action interface, including diagnostics. The raw worker streams totaled only 240 bytes per arm. The PowerShell summary was smaller. In this workload the potential benefit comes from avoiding extra turns through the host, even when `gain` reports negative output savings. Shell events do not count every host continuation or model decision.

**Checks and limits.** We rotated interface order across three repetitions per case, retaining all attempts. The full worker span ranged from 36.891 to 56.437 seconds. Independent scoring reread every decompressed row after the session. We checked the final answers, actual completed command outputs, exit codes, required checks, branch order, overlap, expected files and blocked steps. Each expected worker had one recorded start. During this run the pipeline used exclusive creation for its start marker. The published harness records every launch, including duplicate attempts. Recorded starts alone cannot exclude a second launch that failed before writing its marker.

The same prepared commands, prompt and diagnostic interface were used for each arm within a case. The model did not design the plan or select the execution method. A PowerShell profile emitted extra startup text in command events. Host overhead and cache hits are included in session usage. Other local work overlapped these tests. Durations are descriptive. These two related cases cannot establish general cost savings, execution speed or accuracy on other projects.

### Recovery under load

[Numeric evidence](bench/results/recovery.jsonl) records separate local runs without model calls.

| Workload | Interruption | Observation |
|---|---|---|
| 120,000,000 CSV rows | Forced exit of one waiting client during compression and a second during validation | 232.281 s worker span. Four PID and creation-time pairs retained across reconnects. Six checks passed, 18 files verified and all rows compared. |
| 4,000,000 CSV rows | Same two disconnects, with a direct OS identity check after each | Four live identities confirmed. Six checks passed and 18 files verified. |
| Independent project regression | First client wait expired after one second, then a new client joined the same batch | 12 modules, 626 passing cases in both the direct and LTR runs. Two live identities verified before rejoin, 12 wrapper exits, 36 files checked and zero new acknowledgements on replay. LTR batch duration 89.656 s. |

The long run matched the recorded identities in intermediate snapshots against the final receipt. The shorter rerun also queried Windows for liveness. The disconnects targeted waiting clients only. No supervisor crash, power loss or automatic agent wakeup was simulated in these measurements.

The external project was a private, frozen Windows development checkout. It exercised report parsing, evidence processing, failure classification, timing workflows and patch review. Two early reference runs stopped on missing snapshot inputs, first a fingerprinted source component, then frozen evaluation data. After restoring those files from the same revision, both the initial comparison and the repeated comparison with OS liveness checks passed. The direct and rejoined runs matched every JUnit class, test name and multiplicity, with no failures or skips. This checks the project's offline Python regressions, without invoking physical implementation or synthesis. The project is private. The [harness](bench/regression.py) can be used on other trusted pytest selections. Raw traces, source and logs stay local.

### 本轮结果

18 次会话均通过工作负载、终态、诊断和回答核验。两种阻塞接口均未发起显式状态查询。LTR 相比提交后立即返回的接口少用 24.1% 的总 token，相比阻塞 PowerShell 多用 2.8%。扣除缓存输入后分别少用 10.8% 和 0.9%。使用量包含宿主上下文，不能直接换算成费用。独立的 1.2 亿行任务在两次客户端强制退出后完成，外部项目回归两组均通过相同的 626 项测试。详见[中文指南](docs/README.zh-CN.md)。

### Earlier pilot · nine completed Codex sessions

We rotated the three interfaces across the three cases. Each session had a fresh workspace, the same prompt, an authorized launcher and a common diagnostic read. The driver supplied the plans. The asynchronous interface returned immediately, leaving status checks to the model. The two blocking interfaces waited locally. The checks covered actual process starts, output bytes, files, order, reported outcomes and the final answer. In the error case, the answer had to identify the failed step and its diagnostic. [Per-session measurements](bench/results/live.jsonl) include the protocol checks.

| Task | Interface | Explicit status | Shell commands | Input | Cached within input | Output | Session s |
|---|---|---:|---:|---:|---:|---:|---:|
| quiet | async | 1 | 2 | 44,303 | 37,289 | 137 | 24.485 |
| quiet | shell | 0 | 1 | 29,396 | 22,440 | 113 | 22.687 |
| quiet | ltr | 0 | 1 | 29,390 | 22,448 | 67 | 23.390 |
| parallel | shell | 0 | 1 | 44,411 | 37,319 | 177 | 36.735 |
| parallel | ltr | 0 | 1 | 44,133 | 32,901 | 141 | 43.672 |
| parallel | async | 2 | 3 | 59,177 | 51,931 | 295 | 41.843 |
| diagnose | ltr | 0 | 2 | 44,495 | 37,397 | 144 | 22.422 |
| diagnose | async | 1 | 3 | 59,343 | 52,248 | 162 | 27.610 |
| diagnose | shell | 0 | 2 | 44,422 | 37,359 | 170 | 23.500 |

| Interface | Correct | Total input + output | Tokens per success | Uncached input + output | Session s, sum |
|---|---:|---:|---:|---:|---:|
| Async PowerShell | 3/3 | 163,417 | 54,472.3 | 21,949 | 93.938 |
| Blocking PowerShell | 3/3 | 118,689 | 39,563.0 | 21,571 | 82.922 |
| Blocking LTR | 3/3 | 118,370 | 39,456.7 | 25,624 | 89.484 |

Both blocking interfaces eliminated explicit status queries in this pilot. LTR used 27.6% fewer total tokens than the immediate-return interface and 0.27% fewer than blocking PowerShell. The parallel LTR session had fewer cache hits. **Excluding cached input reversed the ordering.** The PowerShell summary also used fewer bytes. The value of LTR here is getting a recoverable batch, dependency checks and a durable receipt with one call. No universal saving, timing advantage or price comparison is established.

These are three paired observations, one per task, with no significance test. Session tokens include the host context. Calls internal to the host, including any session continuations, cannot be counted as separate model decisions from this data. Local waits were never counted as model requests. Prompts and fixtures were fixed, so this does not measure the cost of planning, autonomous tool selection, real production incidents or recovery from platform outages. The separate receipt microcheck overlapped the live run. Do not compare small timing differences.

**Setup failures and cost accounting.** Before the complete matrix, the noninteractive client rejected the shell approval request in three setup sessions. None started a worker. Their observed input plus output was 100,622 tokens. A fourth session was cancelled before a usage event. Its cost is unknown. [Setup records](bench/results/initial.jsonl) are separate because the launcher configuration changed. There were 13 session attempts overall, 9 successful workload executions and 9 correct answers. A tokens-per-success number across all 13 attempts is unavailable. The completed matrix used a restricted Windows workspace with no approval escalation and no retries. All raw sessions remain local.

### Offline workloads

The [36 offline measurements](bench/results/offline.jsonl) passed across 12 scenarios. Each arm ran once per case. The simulated full-forwarding count adds worker bytes to a PowerShell summary. Timing excludes that calculation. The other columns count generated runner replies. Only LTR persists its own ledger and full receipt. PowerShell has a purpose-built script for these fixtures.

| Case | Worker bytes | Simulated full forwarding | Shell summary | LTR brief |
|---|---:|---:|---:|---:|
| quiet | 0 | 58 | 58 | 152 |
| parallel | 42 | 100 | 58 | 153 |
| diagnose | 224023 | 224145 | 122 | 564 |
| short | 14 | 72 | 58 | 151 |
| noisy | 1400000 | 1400058 | 58 | 152 |
| wait | 0 | 58 | 58 | 152 |
| chain | 42 | 100 | 58 | 152 |
| blocked | 23 | 205 | 182 | 610 |
| false_check | 14 | 174 | 160 | 645 |
| missing | 14 | 176 | 162 | 653 |
| fan_in | 3500 | 3558 | 58 | 152 |
| matrix | 560 | 618 | 58 | 152 |
| **Total** | **1,628,232** | **1,629,322** | **1,090** | **3,688** |

Large logs dominate these sums. Do not interpret the fraction of bytes withheld from a hypothetical full transcript as a saving on a model bill.

### One quiet task with a required check

A single Python worker wrote a fresh `report` with `{"status":"success","checks":{"verified":true}}`, declared as both the result and a nonempty artifact. The plan required `verified`. We ran it under the same Python in separate fresh homes. Both versions passed the check. The new receipt contained the correct report and the same artifact SHA-256. We encoded each captured JSON body independently with `o200k_base`, excluding final line endings.

| Invocation | Reply bytes | Local tokens |
|---|---:|---:|
| v1.3.0 run | 471 | 139 |
| v1.3.0 recover | 651 | 204 |
| v1.3.1 run --brief | 151 | 43 |

The combined old workflow generated 343 tokens. The new workflow generated 87.5% fewer. A regular v1.3.0 run already gave a summary without requiring recovery. The extra read represents a real usage pattern, not a required cost. A reader who fetches full details later pays for that output. Counts vary with paths, process IDs and timings.

### 早期小样本与短任务

三组各跑三个任务，每个组合一次。两种阻塞方案都避免了模型显式查询状态。相对提交后查询的接口，LTR 总 token 少 27.6%，与优化 PowerShell 接近。未缓存输入加输出则是 LTR 较高，不能据此推算费用。首次配置中有三次审批失败、一次中断，未启动工作负载，另行列出。36 项离线对照全部通过。静默任务使用简报把旧流程两次回复的 343 个 token 降至 43 个，这项测量只计算命令正文。

## v1.3.0 repeatable checks · 可复现实验

Run from an extracted release or a source checkout on Windows. Keep scratch data on a private drive with sufficient free space. The benchmark creates a unique evidence directory and retains raw logs, plans and ledgers. Its optional encoding requires the prepared local cache described in the README.

```powershell
python -B -m unittest -v test_runner test_install
python -B benchmark.py --profile short --warmup 1 --runs 10
python -B benchmark.py --profile noisy --warmup 0 --runs 1
python -B benchmark.py --profile recovery --warmup 1 --runs 5
```

- Profiles include `short` (1 s), `wait` (30 s), `long` (600 s), `noisy` (one million lines), `parallel` (32 tasks), `dag` (four stages) and `recovery` (submit then reconnect). Add `--encoding o200k_base` to include a local tokenizer run. The first four compare LTR to a blocking PowerShell invocation and a local timed wait on the same work. The last three exercise runner semantics only.
- Check raw output SHA-256 and task completion before interpreting times. Samples rotate mode order. The report uses nearest-rank P50/P95/P99 after warmup. Small samples are smoke tests. CPU and peak memory measure the outer job. Recovery measures the rejoining client separately from submission, records the state immediately before rejoining and reports cumulative batch counters. Response file sizes include line endings. Metered JSON excludes them. `client_timeouts` counts local waits that expired. These runs make no model requests.
- Local smoke run on Windows with other work in progress, one measured run per profile except two short samples after one warmup. The short lower median was 2.344 s for PowerShell and 2.969 s for LTR. The noisy job produced 4,000,000 bytes and a 492-byte LTR JSON payload. The 30 s job produced only 4 bytes and a 491-byte payload, a **negative** estimate of −121.75 tokens using bytes/4. Output checks also passed for 32 simultaneous submissions, the four-stage chain and reconnecting to a queued task. These observations cannot predict billing or another machine's latency.
- 本地补充验证覆盖两个大文件预检同时取消后独立任务继续、失败预检释放内存、共享库写锁争用、监督器退出后回收配额、输入变化阻止启动、协作保存检查点与强制取消。用构造的逐响应计数核对去重和差值，未读取用户会话。真实用量请使用同口径的两组导出数据运行 `ltr usage`。

## What does the runner add to PowerShell?

On one Windows machine, we ran the same two test suites twice. Both approaches returned the first result while the other suite was running. Both kept the wait inside one tool invocation. **The extra behavior tested with Local Task Runner was recovery across shells and duplicate submission handling.**

| Run | Matching tests passed | Elapsed | Metered model responses during run |
|---|---:|---:|---:|
| PowerShell with `Start-Process` and `Wait-Process -Any` | 14 | 26.13 s | 0 |
| `ltr` with a shell change, recovery, resubmission and acknowledgements | 14 | 31.53 s | 0 |

This was a single functional comparison, with PowerShell first. The second run included extra shell launches and checks. The time difference does not isolate the cost of the runner. The baseline did not implement its own recovery ledger.

### Reproduce the comparison

Use a disposable working directory and the [v1.1.0 Windows ZIP](https://github.com/CHOCH2R/ltr/releases/download/v1.1.0/local-task-runner-1.1.0-windows.zip). The SHA-256 we checked was `4d25bd07c41ef28d50dedcb5798da6736480c80d219ab889237390122f88bd5a`. The installed supervisor and the one in the archive matched after normalizing line endings. The tests use real child processes. Installation tests use a separate registry key and skill directory.

1. In PowerShell 7.7 on Windows x64 with CPython 3.11.9, run `python -B -m unittest -v test_runner` and `python -B -m unittest -v test_install` in parallel. Use `Start-Process -PassThru` with separate logs, `Wait-Process -Any` for the first exit and then wait for both processes. Check the exit codes and test names.
2. In the extracted source directory, save the following plan as `trial.json`. Replace both Python paths with the same absolute path you used above. Keep the same working directory and state location in both terminals.

```json
{
  "parallel": 2,
  "tasks": [
    {"id": "test_runner", "argv": ["C:/Python311/python.exe", "-B", "-m", "unittest", "-v", "test_runner"], "memory_mb": 1024, "timeout": 120},
    {"id": "test_install", "argv": ["C:/Python311/python.exe", "-B", "-m", "unittest", "-v", "test_install"], "memory_mb": 1024, "timeout": 120}
  ]
}
```

3. In a fresh shell, run `ltr submit trial trial.json --wait`. Note the supervisor PID. Close that shell after the first result. Use a new batch ID if you have already run this example.
4. In a second shell, run `ltr recover trial`. In our run, the two installation tests had passed and the other 12 tests were still running. Save both task PIDs. Run `ltr submit trial trial.json` again and check that `duplicate` is true and the supervisor PID matches. Completion order and timing can vary.
5. For each completed task, verify its exit code and the test names in `stderr_log`, then run `ltr collect trial ID`. Use `ltr wait_any trial` to get any remaining results. A final `ltr recover trial` showed the same two task PIDs, both results acknowledged and the same 14 passing test names as the baseline. A subsequent wait returned `drained:true`.

We counted unique `response_id` values in the current Codex session's `token_usage_record` entries between the start and end of each run. The log contained records on both sides of the measurement window. This counts recorded responses, not transport retries, subscription charges or the model turns before and after execution. Without equivalent logs, the count is unknown. No conversation logs are included here.

## PowerShell 与任务监督器的对照

在同一台 Windows 机器上先用 PowerShell 原生进程等待，再用已发布的 v1.1.0 跑相同的两组测试。两组都能先返回最早完成的结果，14 个通过的测试名称完全一致，运行期间都没有记录到模型计量响应。

PowerShell 用时 26.13 秒。工具这轮用时 31.53 秒，额外包含新开终端、恢复、重提和确认结果。第一个终端退出后，第二个终端读到了已完成的安装测试和仍在运行的其余测试。重复提交后，监督器与两个任务的 PID 都保持不变。最后确认了两项结果，再等时返回 `drained:true`。

这次验证的是跨终端恢复和防止重复启动。两轮操作不同，各执行一次，无法由此推算工具的性能开销或普遍节省的额度。以下为先前各阶段的详细记录。

2026-12-21，Windows x64，Python 3.11.9，Codex CLI 0.178.0，Desktop 26.1215.5372.0。以下是一次本机实测，不能直接外推到其他版本、主机或订阅额度。

## v1.1.0 审查后复测

执行 `python -B -m unittest -v test_runner test_install`，12 项运行器测试和 2 项安装器测试全部通过。安装器测试使用独立的 HKCU 子键及临时 Skill 目录，覆盖旧版清单升级、缺失入口摘要拒绝、重复安装、路径大小写变化、卸载和注册表写入拒绝后的回滚。

- 在同一批次并发执行测试和大输出任务。后者向每路管道各写入 20,971,528 字节，退出码为 0。两份文件各保留 16,777,216 字节，分别验证头尾及截断标志。另测显式终止策略仍返回 `log_limit`。本次从提交到收完事件的 37.05 秒窗口未观察到模型计量响应。
- 在隔离数据库中，使用实际返回拒绝访问的 PID 与真实文件锁分别验证三种情况。无锁协议的旧记录标记为无法核验，持锁时维持运行状态，释放锁后标记中断。没有等待 Windows 自然复用 PID。
- 用事务暂缓完成写入，在测试进程已退出后写入取消请求，实际退出码与成功状态均保留。另测持有 SQLite 写预约锁期间的只读恢复。
- 64 MiB 预算下申请 200 MiB，本机观察到 Windows Job 内存限制事件。该事件只能作为诊断证据，不保证每次送达。
- 任务级临时目录、环境变量、空文件显式 SHA-256、超时取消及监督器死亡均有真实子进程覆盖。尚未在真实设备驱动上复现内核 I/O 卡滞超过 10 秒的场景。

## v1.0.0 用户级安装和实跑

本机执行了以下检查。未测试其他操作系统、企业管控策略、所有 Python 版本或所有应用程序。日志与私人项目文件保留在本地。

| 项目 | 观察结果 |
|---|---|
| 用户级安装 | 安装、重复安装、检查、卸载和重装成功。中文及空格路径可用。卸载后用户 PATH 原文哈希与安装前一致，重装可读取旧结果。 |
| 故障回滚 | 使用真实注册表的只读句柄触发写入拒绝，连续两次在同一路径安装，两次失败均清理了程序和联接，PATH 未变。 |
| Codex 发现 | 使用隔离 app-server 的 skills/list 从两个不同盘符的目录查询，均识别为启用的 user 级 Skill。未向工作线程发消息。 |
| 跨目录与解释器 | 从 C 盘提交，在 C、D、E 三个盘符执行，任务临时目录位于指定的 E 盘状态目录。Windows venv 提交原有的 PID 不匹配问题已复现并修正。 |
| 实际 Python 工作负载 | 两组时序报告测试分别通过 17 和 2 项。第三项任务在前两项完成后检查 JUnit 文件，确认无失败、错误或跳过。重复提交返回已消费状态。 |
| 真实进程集成测试 | 安装后的 ltr 执行 9 项测试，全部通过，包含相对程序路径解析、超时、取消、监督器中断、进程树清理和并发去重。 |
| Vivado 2023.2 | 独立小型设计完成综合、优化、布局和布线，用时 69.203 秒，峰值提交内存 2,178,908,160 字节。需布线的 60 条网络全部完成，布线错误 0。等待窗口约 69.99 秒，观察到 0 次计量响应。 |

同一份 RTL 与 Tcl 脱离监督器直接运行，路由统计和最差建立裕量（7.301 ns）与监督运行一致。两次 stderr 均有同一条系统路径提示，原始字节哈希相同。未定位 Vivado 内部哪一步打印了提示。验收依据同时包含退出码、实际产物、路由统计和时序报告。本次不涉及生产设计的性能结论。

## 初版等待机制的模型调用记录

在当前 Desktop 工作线程中，只统计发起本地提交前与收到命令结果后的两个 UTC 时间戳之间的 `token_usage_record`，按 `response_id` 去重。各窗口前后均有用量记录。排除了生成工具调用和读取最终结果的推理。普通输入等于 input_tokens 减 cached_input_tokens。延迟上报的 `token_count` 未用来定位请求。

| 等待方式 | 窗口秒数 | 有用量记录的响应数 | 普通输入 | 缓存输入 | 输出 | 等效 API 美元 |
|---|---:|---:|---:|---:|---:|---:|
| 30 秒任务，10 秒时交还模型续等 | 30.57 | 1 | 342 | 68,169 | 34 | 0.03136 |
| 同一 30 秒任务，工具内续等 | 30.58 | 0 | 0 | 0 | 0 | 0 |
| 180 秒任务，工具内续等 | 180.57 | 0 | 0 | 0 | 0 | 0 |
| 360 秒任务，submit --wait | 360.71 | 0 | 0 | 0 | 0 | 0 |

对照任务均为 Python time.sleep。30 秒及 180 秒窗口在同一 shell 内先提交再运行 wait_any。360 秒使用合并命令。底层 shell 单次等待约 30 秒后会返回进程会话，随后工具内部继续等待。对照组只让模型多续等一次。普通 shell 也可使用同样的长调用技巧，本工具额外提供多任务调度、进程树监管和可恢复结果。

费用按 [GPT-6.3 Astra 标准短上下文 API 单价](https://developers.openai.com/api/docs/models/gpt-6.3-astra)估算，每百万普通输入、缓存输入和输出分别为 8、0.40 和 40 美元，本次缓存写入为零。实际订阅扣量和网络层重试无法从这些记录确定。零表示等待窗口内未观察到计量响应，整个工作流仍有提交和处理结果的推理成本。

复测时给每个窗口使用新的批次 ID。用 `[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()` 在提交前和完成后各记一次时间，以相同计划分别做一次短调用返回和一次 [Skill](.agents/skills/local-task-runner/SKILL.md) 中的长调用。仅在自己授权的该次会话日志中按以上口径筛选记录。缺少对应日志或窗口边界时应标为未知。请勿上传会话原文。

## 进程与通知

下表来自独立的一次并发运行。按 360、180、30 的顺序提交，parallel 为 3，每项限制 128 MiB。计量覆盖各 Job Object 内的进程，不含监督器与客户端。延迟取 received 减 ended，未加上客户端输出和默认 200 ms 合并窗口。

| 完成顺序 | 运行秒数 | CPU 毫秒 | 峰值提交字节 | 首次本地读取延迟 |
|---|---:|---:|---:|---:|
| 30 秒 | 30.094 | 78.12 | 6,975,488 | 39.7 ms |
| 180 秒 | 180.094 | 93.75 | 6,983,680 | 18.7 ms |
| 360 秒 | 360.093 | 78.12 | 7,012,352 | 10.5 ms |

三个独立完成记录，各首次消费一次，漏消费 0，重复确认 0。并行开发期间的模型调用不计入上方纯等待窗口。另一次提交命令退出后，从独立 shell 成功取回 12 秒任务的结果。

初版 8 项集成测试全部通过，涵盖并发重复提交、异参冲突、无监听者时完成、重复交付和并发确认、等待端被终止、监督器被终止、超时取消、子孙清理、依赖失败、产物缺失和摘要不符、人工决策、磁盘和日志限制、内存硬限制与排队、乱序和短时合并。

## 原生唤醒边界

使用独立 E 盘 CODEX_HOME 和 CODEX_SQLITE_HOME。仅向通过官方 app-server 新建的测试线程发送固定测试文本，未接入生产会话。隔离环境未登录，首轮请求收到 HTTP 401，未获得成功的模型响应。首轮结束并关闭该测试服务器后，使用该线程的 UUID 调用 `codex queue --resume`。

- 入队命令退出码 0，有消息 ID，同时明确警告缺少可用的本地 daemon 或指定服务器。
- 测试会话只有最初一次任务启动记录。没有证据证明目标端接收消息、恢复新一轮或消费结果。
- 尚未验证已登录且具备守护进程时的端到端唤醒，也没有假定 Desktop 与 CLI 共享服务。发布版保留阻塞等待，未内置自动发信或 UI 驱动。

参考 [Codex CLI 命令说明](https://learn.chatgpt.com/docs/developer-commands?surface=cli#cli-codex-queue)、[MCP 超时设置](https://developers.openai.com/codex/mcp/)、[Windows 创建进程属性](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-updateprocthreadattribute)和 [codex-long-jobs](https://github.com/zycdev/codex-long-jobs)。相关上游讨论涵盖[后台事件](https://github.com/openai/codex/issues/32188)、[用量问题](https://github.com/openai/codex/issues/45974)、[空闲线程](https://github.com/openai/codex/issues/33712)、[事件监视](https://github.com/openai/codex/issues/29922)、[消息来源](https://github.com/openai/codex/issues/54991)和 [TUI 占用线程](https://github.com/openai/codex/issues/63991)。
