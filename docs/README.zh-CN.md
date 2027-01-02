# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/ltr/blob/main/README.md) · **简体中文** · [हिन्दी](https://github.com/CHOCH2R/ltr/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/ltr/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/ltr/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/ltr/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/ltr/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/ltr/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/ltr/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ko.md)

**LTR 在 Windows 上调度本地任务，记录执行过程，并在任务结束后返回结果。**

构建、回归测试、数据处理和仿真通常要等几分钟甚至几小时。执行顺序和验收条件确定后，LTR 可以在本地完成调度和等待，Agent 只需在结果影响下一步决策时介入。运行器可单独使用，也可由 Codex、Antigravity 和 Claude Code 调用，无需常驻服务、管理员权限、第三方依赖或 API 密钥。

**[下载 Windows 安装包 · v1.4.2](https://github.com/CHOCH2R/ltr/releases/download/v1.4.2/ltr-1.4.2-windows.zip)** · [![CI](https://github.com/CHOCH2R/ltr/actions/workflows/ci.yml/badge.svg)](https://github.com/CHOCH2R/ltr/actions/workflows/ci.yml) · [发行说明](https://github.com/CHOCH2R/ltr/releases/latest) · [实测与对照记录](https://github.com/CHOCH2R/ltr/blob/main/VALIDATION.md) · [MIT 许可](https://github.com/CHOCH2R/ltr/blob/main/LICENSE)

**v1.4.2**　支持按需采集进程身份、资源准入和截止时间、跨工作根统计、Python 客户端与回执读取。详见[使用说明](../README.md#managed-workloads)。

Antigravity 可在安装时添加 `--session-start`，移除用 `--no-session-start`。新会话只显示当前提交目录的在途任务和最近 24 小时结束的批号与状态。无匹配时静默。手动查询用 `ltr ps --active-or-recent`。复杂引号可用 `ltr go ID --argv-file args.json` 传入 UTF-8 JSON 参数数组。

简单检查直接运行。宿主已托管且自带断点与日志的 WSL 单脚本，在没有配额、门禁等需求时直接用宿主后台任务。相关短检查可合为一批。

```powershell
ltr go checks-r1 --light --stages "parse,lint,test" -- python check.py "{id}"
ltr go route-r1 --workload route --exclusive vivado --memory 17GiB --min-host-free 8GiB --disk-free 75GiB --queue-timeout 2h --log-paths -- python route.py
ltr go sim-r1 --process-audit --stall-warn 15m --watch-dir checkpoints -- python sim.py
ltr logs sim-r1 main --stream both --tail 10
ltr stats --roots public.json --audit --format json
```

`--light` 跳过新批次的调用计量，保留进程监督与回执。用 `--log-paths` 可从标准错误取得日志绝对路径。默认读取标准输出，也可显式传 `--stdout` 或 `--stderr`。产物任务数看 `artifacts_passed`，文件数看 `artifact_files_passed` 和 `artifact_files_declared`。

Windows 侧只能观测宿主进程树。静默告警反映可见日志和监视路径的变化，WSL 或 Docker 内部进度、资源和清理需在客体中确认。进程总数、身份采集完整性、事件完整性和进程树退出分别记录。

`--deadline 2027-02-03T09:20:00+08:00 --estimate 75m` 在 08:05 停止派发，已运行任务继续。用 `--workload` 标注同类样本。跨目录汇总的 `public.json` 仅列出已授权的状态根，例如 `{"lab":"E:/lab/state"}`。只汇总成本和状态，访问权限由操作系统控制。

## 本地长任务

```powershell
ltr go train-r1 --gpu --stall-warn 15m --watch progress.json -- python train.py
ltr go chip-r1 --exclusive vivado --reserve-memory-mb 17000 --audit -- python route.py
ltr ps --format json
```

`go` 默认返回精简 JSON。同一批号和同一计划可接续或重放，省略批号会每次生成新 ID。自动生成的批号随最终结果返回，运行中可用 `ps` 查找。回复丢失先查 `ltr inspect 批号`，重测要换新批号和输出路径。

`go` 默认按最多 2048 MiB 预估单任务调度需求，不设内存硬上限和执行期限。按实际需求填写 `--reserve-memory-mb`。只有明确要限制时才用 `--hard-memory-mb` 和 `--task-timeout`。`exec` 与 JSON 计划沿用原有默认限制。`--gpu` 等价于 `--exclusive gpu`，参与方需要共享资源目录和锁名。`--slots N` 申请已配置的 CPU 槽，显式指定 `--threads N` 才设置 OMP、MKL、OpenBLAS 和 NumExpr 线程数。

让宿主保持整条调用。任务没有新增标准输出或错误输出，且监测文件或声明输出的大小和修改时间没有变化时，`--stall-warn` 会向标准错误流报告静默时长、累计 CPU 时间和 Job 内存峰值。安静的计算也可能正常，预警不会终止任务。可另起 `ltr events 批号` 订阅已有终态、后续预警和结果，每行一条 JSON，不签收结果。加 `--once` 在首条事件后返回。唤醒 Agent 取决于宿主。`ps` 只显示当前状态目录和共享资源池，不能据此判断整机可重启。

定时提醒可用宿主计时器。静默告警只写入标准错误流，原调用继续等待。若要用宿主的完成通知唤醒 Agent，登记后可另开一个后台任务执行 `ltr events 批号 --live --once`。它跳过已有终态和当前告警，可用 `--task ID` 限定任务。收到 `drained` 后停止。连续观察应保持订阅打开，需逐条确认时用 `wait_any`。命令行时长支持秒数及 `30s`、`15m`、`2h`，计划中继续使用秒数。

## 分片恢复与封卷

Python 任务可在计划里声明 `"inputs":["worker.py","data.csv"]` 和 `"shards":{"a":[],"b":[],"merge":["a","b"]}`。绑定会影响复用的代码与数据，让工作进程能导入配套的 `ltr.py`。

```python
from ltr import Shards

parts = Shards()
for key in parts.pending:
    data = compute(key, parts)  # 用 parts.directory(上游分片名) 读取依赖
    (parts.directory(key) / "data").write_bytes(data)
    parts.commit(key, ["data"])
```

确认旧进程已退出，在原项目、原目录用新批号执行 `ltr run trial-2 plan.json --resume-from trial-1 --brief --audit`。新批次只复制通过验证的分片，缺失、损坏和依赖这些分片的工作都需重算。可增加分片。绑定变化时新批次将全量重算，并记录 `reuse_skipped:shard_contract_changed`。要求新鲜的输出需改用新路径，其他任务仍照常执行。提交前由工作程序验证业务内容。

`ltr run trial-1 plan.json --brief --audit` 一次完成输出预检、执行、生成回执和严格核验。核验失败不会签收。实验失败也可能有完整证据，应分别检查 `state` 和 `audit`。用 `inspect` 核对执行内核摘要。

项目静止且完成签收后，在状态目录外运行 `ltr seal --project chip --output chip.seal.json`，以后用 `ltr seal --project chip --verify chip.seal.json` 复核。封卷清单包括批次目录内的回执、日志和已提交分片。封卷还核对绑定的输入和输出、拒绝未签收批次及未知文件，单列实验结果。请把摘要清单保存在可信位置。它只记录检查时的状态，不锁定文件，也不提供数字签名。显式签收、等待时的中断登记和日志清理都可能改变账本。

可以重复指定 `--batch ID` 只封存一个实验轮次，其他任务可继续运行。用 `--extend` 复核旧清单并加入新批次，写入新文件。复核选定批次时忽略其他批次。整项目封卷要求批次集合一致，无法识别归属的目录仍会阻止封卷。

```powershell
ltr seal --project chip --batch r1 --output first.json
ltr seal --project chip --extend first.json --batch r2 --output both.json
ltr seal --project chip --verify both.json
```

安全读入且不超过 64 KiB 的错误报告会原样保存在 `t-ID/rejected.result`，回执绑定摘要和拒收原因。请妥善保管该文件及其归档。合规报告中的负结果保留指标。严格审计看 `strict_complete`，实验结论看任务状态和验收结果。

旧批次可在人工核对后用 `ltr seal --project chip --record-failure bad=repair --output failures.json` 显式登记失败。可省略修复批号，若提供则必须属于同一清单且成功。清单记录失败原因、未签收数和未提交分片文件摘要。旧版未记录原摘要时，`observed_at_seal` 只代表封卷时读到的字节，不能证明最初内容。登记不会代签、改写状态或豁免摘要冲突、清理不确定及证据丢失。

## 多轮实验

任务可用 `"conditions":{"target":"board-a","strategy":"default"}` 标注固定条件，内容会进入回执。比较时用 `--baseline ID` 查看基线输入、`same_inputs`（未知时为 null）及 `changed_conditions`。输入不一致时仍可计算差值，解读前请核对固定条件。参数化模板用 `$${name}` 表示字面量 `${name}`。不同矩阵点的输出路径必须独立。

```powershell
ltr exec chip-r83 --project chip --exclusive synth --reserve-memory-mb 17000 --no-task-timeout --input-manifest snapshot.sha256 --artifact timing.rpt --result report.json --check timing -- python route.py
ltr inspect chip-r83 --verify-inputs
ltr compare --project chip --sort WNS --where "IPC>=0.90"
```

示例按 17000 MiB 估算调度需求，不对进程树设置内存上限或运行截止时间。保持原调用运行，注册后另开一个支持完成通知的宿主任务执行 `ltr inspect chip-r83 --notify-after 7200`。从工作进程启动时计时，到两小时或提前完成时返回。多任务批次需指定 `--task ID`。观察命令不会终止任务或确认结果。唤醒 Agent 需要宿主提供通知。

- `--task-memory-mb` 是进程树硬上限，默认最多 2048 MiB。只想调度时使用 `--reserve-memory-mb`，计划中写任务级 `reserve_memory_mb`。两者互斥。`--memory-mb` 设置批次总预算。未指定总预算时，exec 会确保至少容纳一个显式请求。
- `--task-timeout` 到期终止进程树，默认 86400 秒。用 `--no-task-timeout` 或计划中的 `"timeout":null` 取消运行截止时间。`--queue-timeout` 控制注册到启动的时长。
- 同一资源目录下使用相同 `--exclusive` 锁名可跨项目互斥。`ltr resources` 显示占用和排队凭据，序号只覆盖已登记的竞争者。可用 `--process vivado.exe` 辅助观察外部进程。limits.json 的 `min_free_mb` 可在可用物理内存不足时推迟启动。
- `--input-manifest` 同时绑定清单和成员。每行是 SHA-256、两个空格和相对任务工作目录的路径。清单使用 UTF-8，单份最多 8 MiB。任务启动前重新核对。执行期间仍应保持快照稳定。
- 在计划声明 `"parameters":["round","freq"]`，字符串使用 `${round}`、`${freq}`。执行 `ltr run chip-grid83 flow.json --param round=r83 --matrix freq=225,250 --brief` 展开两个独立 DAG。每个点使用独立输出路径。单点用 `--param freq=250`。仅使用可信参数。
- `ltr capabilities` 查询版本和资源策略。`inspect` 只读检查执行、产物、验收和未确认任务。`acceptance:not_configured` 表示未配置业务门控。指标比较支持 `--baseline BATCH`、`--task ID`、`--limit N` 和 `--csv FILE`。
- 用 `storage --project NAME` 统计空间，`archive --project NAME --output FILE.zip` 导出证据和校验过的日志。工程产物需自行保存。迁移后可用 `inspect --verify-inputs` 或 `audit` 加 `--map-root OLD=NEW` 映射绝对路径。用 `prune --project NAME --successful-only --older-than 30d --details` 预览后加 `--logs-only` 执行。

![两项任务同时启动，quick 约一秒后完成，slow 继续运行到第五秒](https://raw.githubusercontent.com/CHOCH2R/ltr/main/docs/wait-any.svg)

## 哪些工作适合交给 LTR

以构建和回归测试为例。两组测试可以并行执行，发布前还要确认构建产物存在、测试结果有效。如果每条命令都单独提交，客户端等待超时后，Agent 往往需要再次查询状态。LTR 将这些依赖和检查写入同一份计划，由本地监督进程推进各阶段。

| 何时需要判断 | 操作 |
|---|---|
| 整批结束后再分析 | `ltr run nightly plan.json --brief` 等待所有分支结束。前置任务失败时，只阻断依赖该任务的分支。 |
| 先根据部分结果决定下一步 | `ltr submit nightly plan.json --wait` 返回首组完成的任务。核对并确认后，用 `ltr wait_any nightly` 等待下一组。 |
| 终端或会话中断 | 先用 `ltr summary nightly --brief` 和 `ltr recover nightly` 核对进度，两者都不会确认结果。逐项处理时用原来的任务范围继续 `ltr wait_any nightly`。整批等待才用 `ltr run nightly --brief`，它会确认全部结果，包括尚未处理的事件。 |

提交报错或回复丢失时，先核对原批次。`registered:true` 表示批次已经登记。监督进程仍在运行时可以继续等待，已中断的任务不会自动从断点恢复。

Windows 监督进程先将结果写入 SQLite，再通知正在等待的客户端。宿主需保持工具调用有效，LTR 无法主动唤醒已经结束的 Codex 对话。对于一条可以直接等待的命令，PowerShell 也能避免反复查询。

| 工作场景 | 需要 Agent 判断的事情 |
|---|---|
| 软件构建和测试矩阵 | 哪组失败值得排查？ |
| 数据处理和报表生成 | 每个分片都满足验收条件了吗？ |
| 媒体转换和批量导出 | 哪些文件缺失或异常？ |
| FPGA 和数字设计 | 哪条仿真失败了？在共享许可证限制下能否启动综合？ |

当命令几乎没有输出时，回执本身可能增加 token 用量。[实测记录](https://github.com/CHOCH2R/ltr/blob/main/VALIDATION.md) 分开说明命令输出和模型用量。

## 实测结果

**客户端断开后，原任务能否继续执行？** 在一次处理 1.2 亿行 CSV 的任务中，我们分别在压缩和校验阶段强制结束等待客户端。两次重新接入后，四个在途进程的身份均与最终回执一致。从首个任务启动到最后一个任务结束共 232 秒，六项必需检查全部通过。在另一个项目的回归测试中，直接执行 pytest 与通过 LTR 续接的 12 个模块均通过了相同的 626 项测试。

**减少状态查询，能节省多少 token？** [18 次 Codex 会话](../VALIDATION.md)分别使用三种接口，每组执行三次正常发布和三次异常拦截。每次处理 2,400 万行。异常组替换了其中一条记录，文件行数不变，校验进程也以 0 退出。三种接口都识别了未通过的业务检查，阻断后续发布，Agent 也都指出了出错的行号。

| 接口 | 正确完成 | 状态查询 | Shell 命令 | 总 token | 扣除缓存输入后 |
|---|---:|---:|---:|---:|---:|
| 提交后立即返回 | 6/6 | 12 | 24 | 651,455 | 51,582 |
| 阻塞 PowerShell | 6/6 | 0 | 12 | 480,678 | 46,448 |
| **阻塞 LTR** | **6/6** | **0** | **12** | **494,349** | **46,021** |

与提交后立即返回的接口相比，LTR 总 token 减少 **24.1%**。与专门编写的阻塞 PowerShell 脚本相比，LTR 总量增加 **2.8%**，扣除缓存输入后减少 **0.9%**。两种阻塞方式都避免了显式轮询。对于已有完善脚本的项目，选择 LTR 更值得考虑的因素是中断后能否接续、依赖条件能否复核，以及是否需要统一保存进程与产物记录。

模型为 `gpt-6.1-terra`，推理强度 high。总量为输入（含缓存命中）与输出之和。测试使用预先编写的计划，每种接口在两个场景下各运行三次。[测试方案](../bench/README.md) · [逐次测量](../bench/results/pipeline.jsonl) · [恢复记录](../bench/results/recovery.jsonl)

## 安装到当前用户

需要 **64 位 Windows 10/11**、**64 位 CPython 3.11+**（`py -3` 或 `python.exe`）以及本地 NTFS 目录。建议使用长期保留的 Python 解释器安装。各任务可继续使用独立的虚拟环境。

1. 下载并解压 [v1.4.2 Windows ZIP](https://github.com/CHOCH2R/ltr/releases/download/v1.4.2/ltr-1.4.2-windows.zip)。在解压目录打开 PowerShell，以普通用户身份执行 `.\install.cmd`。
2. 重启终端和 Codex，在新的 PowerShell 窗口中检查版本与状态目录。
   ```powershell
   ltr --version
   ltr --home
   ```
3. 打开任意受信任的项目，在 Codex 中输入 `$local-task-runner`（或者让 Codex 按场景自动触发 [Skill](https://github.com/CHOCH2R/ltr/blob/main/.agents/skills/local-task-runner/SKILL.md)）。

也可以通过 Git 获取指定版本，下载成功后再执行安装程序。

```powershell
git clone --depth 1 --branch v1.4.2 https://github.com/CHOCH2R/ltr.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\ltr\install.py install }
```

默认安装目录为 `%LOCALAPPDATA%\local-task-runner`。安装器将专用的 `bin` 目录追加到当前用户的 `PATH`，并在 [Codex 技能目录](https://developers.openai.com/codex/skills/) 创建 NTFS 目录联接。仅更新选中的宿主配置，请将配置目录与项目分开。系统 `PATH` 和 `config.toml` 保持不变。若已有同名命令、技能或非托管目录，安装器会报告冲突。

### 按宿主安装与等待

安装时优先用已有的 x64 MSVC 和 Windows SDK，否则用 Windows 自带的 .NET Framework 编译器生成 `bin\ltr.exe`，替换旧的批处理入口。参数直接交给 Python，调用方 Shell 仍会解析引号，复杂脚本建议存成文件。缺少编译器时可直接运行源码。用 `.\install.cmd --state-dir E:\jobs\state` 可以保存默认目录。它不会迁移旧批次。`--home-dir` 优先于 `LTR_HOME`，再按安装时的设置选择。

首次安装默认选择 Codex。升级时省略 `--host` 会沿用原配置，明确指定则替换原选择。

| 安装命令 | 指令文件 | 等待策略 |
|---|---|---|
| `.\install.cmd --host codex` | `~/.codex/AGENTS.md` | 缺少完成通知时，在一次工具调用内等待 |
| `.\install.cmd --host antigravity` | `~/.gemini/GEMINI.md` | 普通任务优先用原生后台通知，需要限额、回收、验收或恢复时使用 LTR |
| `.\install.cmd --host claude` | `~/.claude/CLAUDE.md` | 优先用原生后台命令，当前会话禁用后台任务时使用阻塞等待 |
| `.\install.cmd --host all` | 上述三处 | 各宿主独立选择 |
| `.\install.cmd --host cli` | 无 | 仅安装命令行程序 |

使用 `ltr init --host antigravity --check` 检查指令，去掉 `--check` 可刷新，改成 `--remove` 可移除托管内容。已有的托管块原地更新，保留块外备注。只有手写规则而没有托管块时，安装器保留手写规则。非空的 Codex 覆盖文件可能遮蔽主文件。可用 `CODEX_HOME`、`LTR_GEMINI_HOME`、`CLAUDE_CONFIG_DIR` 指定用户目录，用 `LTR_SKILLS_HOME` 指定 Codex 技能目录，升级和卸载时沿用原路径。

先运行 `ltr host` 查看当前 Windows Job。`host_job` 描述提交时的直接宿主，旧批次可能显示 `unknown`。重连时若当前环境不同，另列 `client_job`。这些信息无法证明任务能在工具调用结束后继续运行。

普通并行命令优先使用宿主的原生后台通知。需要依赖、限额、取证或恢复时，让宿主在后台保持完整的 `ltr run BATCH PLAN --brief` 调用。缺少通知时，保持同一次阻塞调用。只有确认宿主会保留后台进程时，才分步等待中间事件。否则按决策点拆批。Windows 事件负责唤醒本地客户端，模型何时收到通知由宿主决定。

`ltr --home` 只显示目录。要指定位置，在 PowerShell 设置 `$env:LTR_HOME = 'E:\jobs\state'`，或始终使用 `ltr --home-dir E:\jobs\state 命令`。源码与安装版默认目录不同。安装版的 `init` 仅管理已登记宿主的指令。`managed` 表示存在托管块，`manual` 表示保留手写规则，`shadowed` 表示 Codex 覆盖文件遮蔽了主规则。后两种状态下 `init --check` 与 `install.py check` 均返回 1，手写规则会保留。

如需安装到其他磁盘，首次安装时可在解压目录中执行以下命令。请选择项目目录之外、尚未创建的私有目录，路径中不能包含 `;` 或 `%`。检查、升级与卸载时沿用相同的 `--root`。

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## 无需计划文件的任务

短命令直接执行即可。单个命令需要中断恢复、日志留存或进程树管理时，使用 `exec`。默认等待终态并保存回执，任务 ID 为 `main`。

```powershell
ltr exec regression-1 -- python -m pytest
ltr run regression-1 --brief
```

第二行只在重连时使用。相同的批次 ID 不会重新执行命令。`--timeout` 限制客户端等待时间。`--` 后面的内容作为程序和参数传递，注意调用方 Shell 自身的引号和变量展开规则。

若宿主会在命令结束时回收整个进程树，请把完整的 `go`、`exec` 或 `run` 放进同一个工具调用，避免用 `submit` 或客户端 `--timeout` 拆开等待。客户端超时后，整批等待用 `run BATCH --brief` 接回。新登记和待签收任务会记住审计要求。跨旧版本接续请显式使用 `ltr run BATCH --brief --audit`。事件等待沿用原选择范围调用 `wait_any`。自动确认后丢失回复时先 `recover`。终端内的 Agent 可显式添加 `--format json`，放在 `-- PROGRAM` 前面。

`exec` 也接受 `--cwd`、`--project` 和每项任务的 `--task-timeout`。四个默认内存的分片可用 `--parallel 4 --memory-mb 8192`。`validate` 在内存不足以达到指定并行度时给出 `memory_parallel_upper_bound`，依赖或共享配额还可能进一步限制并发。

同一个程序分阶段运行时，可以直接指定任务分组。下面的 `a` 和 `b` 可以并发执行，两者都通过后才会启动 `check`，最后运行 `publish`。

```powershell
ltr exec batch-1 --stages "a,b check publish" --artifact "{id}.out" --result "{id}.json" --check ready -- python worker.py "{id}"
```

逗号分隔同组任务，空格分隔阶段。只有使用 `--stages` 时才会替换 `{id}`。每个任务都必须生成全新的非空产物和报告，报告中的 `checks.ready` 必须为真。`--artifact` 和 `--check` 可以重复指定。默认并行上限为 2。各阶段命令不同、需要绑定输入摘要、指定资源配额或为各任务设置不同时限时，请使用 JSON 计划。一般使用只需查看 `ltr schema plan` 或子命令的 `--help`。

## 示例：并行执行两个任务

[example.json](https://github.com/CHOCH2R/ltr/blob/main/example.json) 也随安装包保存在 `app` 目录下。两个任务并行启动，`quick` 约需 1 秒，`slow` 约需 5 秒。若只关心最终结果，可以在计划文件所在目录执行以下命令。

```powershell
ltr run demo-1 example.json --brief
```

示例没有声明业务检查，所以即使两个进程均成功退出，`verified` 仍为 0。若需要在第一个任务结束时先查看结果，可用另一个批次演示分步处理。

```powershell
ltr submit demo-2 example.json --wait --brief
ltr collect demo-2 quick
ltr wait_any demo-2 --brief
ltr collect demo-2 slow
```

以上示例假定 `quick` 先结束。实际使用时按返回的任务 ID 确认结果，若两项都已完成，第一次等待就可能同时返回两项。相同批次 ID 和相同规范化计划只会登记一次，重复提交返回 `duplicate:true`。需要重新执行时请更换批次 ID。多个项目共用状态目录时，建议加上项目前缀。

## 简短回复与持久证据

[核心契约与组合回归](https://github.com/CHOCH2R/ltr/blob/main/docs/contracts.md)列出了每个状态能证明什么，以及对应的回归用例。一次审计中，同批任务若以相同路径和规则引用同一输入，只读取一次内容，逐项比对预期摘要。`files_checked` 统计核对通过的项数。下次审计会重新读取，启动前也仍会逐任务复查。

```powershell
ltr run demo-3 example.json --brief
ltr audit demo-3
ltr export demo-3 --output evidence.json
```

第一条命令完成批次执行。任务全部进入终态后，LTR 先向 `ltr --home` 下的 `b-demo-3/receipt.json` 写入回执，再确认结果。写入失败时，命令以退出码 1 返回 `receipt_error`，本次不确认任何任务。后两条命令分别用于复核和导出，按需执行即可。

| 简报字段 | 判读方法 |
|---|---|
| `state`、`tasks`、`succeeded` | 先核对终态和成功任务数。`checks_required` 与 `checks_passed` 都按任务计数。历史批次的前者可能为 `null`，`verified` 是后者的兼容字段。 |
| `stderr_without_required_checks` | 如果工具习惯向标准错误流写进度，无需逐项调取日志。存在异常信号或验收疑问时再查对应任务。 |
| `truncated`、`truncated_tasks`、`memory_limit_hits` | 每类提示最多列出 8 个任务 ID。`memory_limit_hits_omitted` 和 `stderr_omitted` 分别给出未列出的任务数。完整记录保存在回执中。 |
| `pending`、`failures` | 各列出最多 8 项。若还有其他任务，`pending_omitted` 或 `failures_omitted` 给出省略数量。 |

整批简报的 JSON 正文上限也是 4096 字节。失败列表优先展示直接失败的任务，随后列出受阻的下游。若为满足预算进一步省略了细节，会标记 `details_omitted`。按任务 ID 运行 `ltr recover BATCH ID --results` 查看证据，或用 `ltr logs BATCH ID --stderr` 查看错误日志。

如需保留常规汇总并保存回执，使用 `run --receipt auto`。若只需查看进度，使用 `summary --brief`。

### 复核、导出与交接

- `ltr audit BATCH` 或 `ltr audit --project NAME --all` 核对进程身份、保留的日志、输入、检查点及成功任务的产物摘要。检查异常项、监督进程状态与跳过的批次。核验完整不代表任务成功。旧记录缺失的摘要保留未知状态。大型产物计算哈希的时间计入校验期限。
- `ltr export BATCH --output FILE` 导出私有快照，不确认结果。版本化的 `ltr.receipt/1` 包含任务及监督进程记录、验收结果、规范化计划元数据和 SHA-256 指纹。时间使用 Unix 秒，单调时钟和 Windows 进程创建标识除外。命令参数只保留摘要，环境变量只保留名称。请另存原计划，注意路径、检查和指标也可能敏感。导出文件须不存在。
- `ltr handoff --project NAME --output handoff.json` 保存项目状态。第二版交接文件分列待决策、失败、阻塞和未确认任务。`has_failed_checks` 表示业务检查未通过，`has_result_error` 表示报告缺失或无效，两者都可能与 `needs_input` 同时出现。旧交接文件仍按原字段比较。新会话运行 `ltr reconcile handoff.json` 可核对同一状态目录中新增、缺失和变化的批次。文件变化用审计命令核对。两条命令均不会确认结果或重跑任务。
- `ltr schema plan`、`ltr schema result`、`ltr explain invalid_result`、`ltr normalize PLAN` 分别提供字段说明、错误解释与计划指纹。`ltr validate-result FILE` 检查结果格式，加上 `--plan PLAN --task ID` 后还核对声明的产物名和必需检查。产物内容在正式执行时校验。
- Python 作业可以将 [ltr.py](https://github.com/CHOCH2R/ltr/blob/main/ltr.py) 放在脚本旁，或把安装目录的 `app` 加入导入路径。计划中声明 `"result":"report.json","required_checks":["complete"]`。托管的 `Result` 在正常退出代码块时保存报告，即使检查为假也会保留指标。新版本的辅助类遇到失败项时写入 `status: failed`。旧脚本即使写入 `success`，只要检查为假仍会拒收。报告合规但检查为假时，LTR 会判为 `check_failed` 并阻断下游。当前脚本仍会继续执行。在 `with` 之后调用 `report.require_passed()` 可读取已保存的报告，核对所有已报项以及托管计划的必需项。`LTR_REQUIRED_CHECKS` 由监督器提供，请勿覆盖。若此时异常未捕获，进程以非零状态退出，已保存的报告仍可核验。若异常从 `with` 块内部直接抛出，辅助类不会写出未完成的报告。此方法不替代产物与进程树核验。独立运行时，失败检查会在写入报告后抛出异常。发布等操作应放在受检查约束的下游任务。

```python
from ltr import Result

with Result("report.json") as report:
    report.metric("rows", rows)
    report.check("complete", rows == expected)
```

多 Agent 可分别设置私有 `LTR_HOME`，将 `LTR_RESOURCE_HOME` 指向同一个含 `limits.json` 的绝对目录。此时以共享配置为准。共享库只记录租约标识、进程身份和资源需求，资源名与组名请避开敏感信息。更改配额前先排空任务。`memory_mb` 限制参与任务的预留总量。

用 `stats` 查看短批次和单任务比例。`gain` 区分生成的回复和当前落盘的回执字节数。即使重定向，模型实际收到的 `delivered_bytes` 也保持未知。对照真实模型计数请使用 `usage`。

## 命令速查

直接在终端运行时，多数命令会显示摘要和表格。`go` 和 `events` 默认输出 JSON。通过管道或重定向输出时，默认保留单行 JSON。用 `ltr gain --format json` 可在终端查看机器输出，用 `ltr gain --format text` 可将可读报表重定向到文件。单次报告和 `benchmark.py` 支持这两个选项。除 `query` 和 `session` 的逐行请求外，参数或计划错误向标准错误返回含 `error`、`message` 的单行 JSON 并退出 1。帮助、版本和状态目录使用纯文本。从源码目录执行时，把 `ltr` 换成 `python -I -S -B -X utf8 runner.py`（注意源码版默认状态库在仓库 `.ltr`，安装版在安装目录的 `state`）。

### 多条查询只启动一次

如果已经确定要看几份报告，用 `ltr query` 可以省去反复启动的时间。每行传入一个 UTF-8 JSON 参数数组，按顺序取回单条命令原本会输出的 JSON。只查一项时照常使用原命令即可。

```powershell
'["summary","nightly","--brief"]',
'["logs","nightly","compile","--stderr","--tail","10"]',
'["validate-result","reports/timing.json"]' | ltr query
```

需要逐项判断时用 `ltr query --status`。每条回复带原始行号 `line`、退出码 `exit_code` 和 `result`。请求被拒绝时给出 `error` 和 `message`。空行会跳过。PowerShell 可用 `ConvertTo-Json -Compress -InputObject $argv` 生成单行参数数组。手写 JSON 路径时可用正斜杠，反斜杠需要转义。

默认每处理一行就立即输出结果。某一行格式不对或请求被拒绝时，标准输出会给出 `line`、`error` 和 `message`，后面的请求继续处理。输入结束后进程退出。只要有一项失败，退出码为 1。没有失败但有一项返回 3，整体返回 3。其余情况返回 0。任务成败和证据完整性仍要看各行的 `state` 和 `complete`。

离线生成报告时，`ltr query --status --batch-size 32` 可合并提交同一批次的回复计量。回复超过 65,536 字符时会立即提交整组。一次送完所有输入并关闭标准输入。最多缓存 64 条回复，交互式一问一答请保留默认值 1。

`ltr session` 仅接收**可信**参数数组。它能启动程序、改变状态和写文件，按顺序执行并逐行返回状态。某行失败后仍会继续执行后续行。有依赖或需要并行时用同一份计划。请传计划文件路径，事件流单独运行。输入结束后客户端退出，无常驻服务。

`ltr query --help` 列出支持的命令。计划请传文件路径，整组共用的 `--home-dir` 放在 `query` 前。查询不能提交、等待、取消、确认或清理任务，也不能写入 `--cache-counts`。各项查询仍按原规则计量。监督进程退出后，`summary` 和 `recover` 仍保持批次文件不变。各行都重新读取文件与状态，结果可能来自不同时间。等待任务结束请用 `run` 或 `wait_any`。

### 计划预检与历史管理

| 命令 | 用途 |
|---|---|
| `ltr validate FILE [--brief]` | 检查计划和启动条件，不创建批次。`--brief` 分别返回静态输入和生成文件的绑定数。支持标准输入 `-`。 |
| `ltr list [--active] [--limit N]` | 按登记时间从新到旧列出批次，默认 20 条。 |
| `ltr gain [--since 7d \| --batch BATCH] [--encoding NAME]` | 分别统计命令返回成本与任务原始输出。指定批次可查看各任务明细。 |
| `ltr stats [--since 7d]` | 汇总任务与批次状态、CPU、峰值内存、排队、运行、交付耗时、日志字节、截断及临时目录残留。 |
| `ltr prune --older-than 30d --dry-run` | 预览可以清理的文件数和字节数。省略两个操作选项也只预览。 |
| `ltr prune --older-than 30d --logs-only` | 确认不再需要日志时执行。若同时指定 `--dry-run`，仍只预览。 |

查询不会消费结果或修改任务状态。遇到 `unrecovered` 时恢复原等待以登记中断。检查 `skipped` 了解未读到或被保护的批次。时间范围可用小时或天，统计按登记时间筛选，缺少登记时间的旧批次不计入指定窗口。状态计数包含在途任务，资源汇总只统计终态。批次墙时按批累加，可能重叠。`seconds` 是从调用创建进程到监管线程观察到退出或请求终止的单调计时时长之和（旧版本可能含清理）。`delivery_seconds` 统计从任务结束到 CLI 首次登记取件的延迟，不包含后续合并窗口，不能证明输出已送达或模型已恢复。`averages` 对缺少样本的项目返回 `null`。输出字节包含截断部分。

保留期从登记、结束、领取和确认时间中的最晚一项算起，仅删除整批已确认的普通 stdout 和 stderr 日志。所有任务须处于明确允许清理的终态，时间戳须有效，允许相邻记录因校时回退最多一秒。遇到未知状态、异常时间、中断或收尾未核实则跳过整批，原因见 `skipped`。保留状态库、防重记录、监督器日志、临时目录与工作产物。历史日志路径可能已失效。

### 如何解读 token 节省量

```powershell
ltr gain
ltr gain --since 7d
ltr gain --batch demo-3
ltr gain --since 7d --poll-seconds 10 --tokens-per-poll 500
```

`gain` 估算的是命令输出经过 LTR 后减少了多少。默认按每 4 字节约 1 个 token 计算，假设任务的 stdout 和 stderr 原本都会进入上下文。下例用一组示意数据说明计量范围。

```text
Saved       6,000 tokens
Reduction   ━━━━━━━━━━━━━━──────────  60.00%
Tokens      10.00K captured  →  4.00K returned
Coverage    8 of 10 batches  ·  16 CLI calls
Excluded    2 incomplete batches  ·  full total unavailable
```

文本报表默认列出原始输出量最大的 8 个程序，其余合并到 `Other`。在原命令后加 `--all` 可保留筛选条件并展开完整列表。JSON 始终保留全部程序和原始精度。设置 `NO_COLOR=1` 可关闭终端配色。

**先看覆盖范围。** 例中只有 8 个批次具备完整计量。其余 2 个批次的任务输出和 CLI 回复均未参与上方计算。JSON 将这 8 个批次单列为 `complete_subset`，全体跟踪批次的 `tracked_complete` 为 `false`，`saved_tokens` 和 `saved_pct` 仍是 `null`。未记录任何回复的批次也不计入净值，数量见 `batches_without_replies`。若没有完整批次，就没有可报告的净值。

**再看净变化。** 默认公式为 `(raw_bytes - returned_bytes) / 4`。原始输出包括因日志上限而未保留的部分。CLI 回复按实际生成的 UTF-8 正文计量，重复查询、失败结果和 `--results` 都计入。若回复更长，终端显示 `Added`，JSON 保留负值。原始输出为零时，百分比没有定义。

| 要查的问题 | 对应字段 |
|---|---|
| 哪条命令返回的数据最多 | `by_command` 统计所有已跟踪调用的回复字节。可据此判断是否频繁读取完整的 `recover`。 |
| 哪个程序产生的日志最多 | `by_program` 汇总原始输出。每个任务只计算一次。两张表中的占比均按各自的字节总量计算，不能相减得到某条命令的净收益。 |
| 为什么有批次未纳入 | `measurement_counts` 区分已计量、运行中、未启动和缺测的任务。`skipped` 标明未计量或不可读的记录，`unverified_receipt` 表示回执未通过核对。 |
| 轮询可能增加多少用量 | 最后一条命令假设每隔 10 秒仍未返回就多一次调用，每次 500 token。`polling_scenario` 单独报告假设值，基线若也在本地阻塞等待，额外调用可能为零。 |

新计量库 `LTR_HOME/.usage/b-ID.db` 只记录任务 ID、程序名、子命令与计数。查询不会向旧批次内的 `gain.db` 追加记录。显式执行 `gain --cache-counts` 可将待补算的旧库复制到外部再缓存。设置 `LTR_NO_METER=1` 跳过回复计量。封存执行证据时应排除 `.usage`。写入失败时，标准错误流会提示 `gain_record_failed`。任务和回复分别读取快照，查询不会确认结果。管理命令、无效请求、外层封装及手动打开日志的成本未纳入统计。实际分词、宿主过滤和缓存都会影响模型用量，费用需要另行核算。

#### 按指定编码在本地分词

新批次可在 `run` 或 `submit` 时指定 `--encoding o200k_base` 或 `--encoding cl100k_base`。分词子进程支持用户包目录，也可将 `LTR_TOKENIZER_SITE` 指向同版本虚拟环境的 `Lib\site-packages` 绝对路径。需要已安装 [tiktoken](https://github.com/openai/tiktoken)。将 `TIKTOKEN_CACHE_DIR` 指向私有绝对目录，跨终端保持相同设置。词表未就绪时，第二条命令可一次性下载公开词表。

```powershell
$env:TIKTOKEN_CACHE_DIR = 'E:\Tools\tiktoken-cache'
python -E -P -B -c "import tiktoken as t; t.get_encoding('o200k_base'); t.get_encoding('cl100k_base')"
ltr run demo-meter example.json --encoding o200k_base
ltr gain --batch demo-meter
ltr gain --encoding o200k_base --since 7d
```

- `gain --batch` 自动采用该批次的计量方式。跨批次查询默认用字节估算；显式指定编码时只纳入使用同一编码的批次。已登记批次不能切换编码，无法从旧版字节数还原原始回复。
- 每个任务的标准输出、标准错误和每次 CLI 返回的正文分别按普通文本分词。仅保存数字和诊断信息。可选计量子进程会增加延迟，每次限时 10 秒。先保存回复计数，再按任务分组处理日志，每组目标为 4 MiB。单任务两路输出合计最多 8 MiB，保持整项计量。超时前已返回的计数仍可用。`gain` 会继续处理待计量任务，`gain` 默认只读。对已使用相同编码登记的批次，可用 `gain --encoding cl100k_base --cache-counts` 保存成功核验的计数。
- 缺少有效词表、日志不可读或已截断、含 NUL、无效 UTF-8、单路日志或回包超过 4 MiB 时，可能无法完整计数。查看 `token_errors`、`tracked_complete` 和 `skipped`。缺测时净节省为 `null`。已错过的回包没有保存正文，需使用新批次重新测量。分词数仍不能直接换算为实际账单。

### 整批执行与中断恢复

当后续步骤只依赖预先确定的检查结果时，可以一次提交完整计划。

```powershell
ltr run nightly plan.json --brief
```

若客户端中断，在原状态目录中查看进度，再接入同一批次。第二条命令省略了计划文件，因此只等待并确认已有任务。每个批次应由一个客户端负责确认结果。

```powershell
ltr summary nightly --brief
ltr run nightly --brief
```

| 命令 | 说明 |
|---|---|
| `ltr run BATCH [FILE] [--timeout 秒] [--brief \| --results]` | 提交或接回原批次，结束后统一确认结果。全部成功退出码为 `0`；存在终态失败或请求出错为 `1`；等待超时或无法核实监督进程且仍有在途任务为 `3`。 |
| `ltr summary BATCH [--brief \| --results]` | 查看快照，不消费结果；同样会检测监督进程是否意外死亡。 |

摘要包含各状态计数、最多各 8 条在途/失败任务线索、日志路径、截断与临时目录残留计数，以及总 CPU 时间、单作业峰值内存和从批次登记算起的墙上时间（缺少可靠计时证据时为 `null`）。`collected_now` 记录本次新确认的条数（包含失败项）。用 `ltr recover BATCH ID` 查看指定任务。

### 进程退出与业务验收

`run` 和 `summary` 的 `verification` 分别统计进程退出码（`exit_code`）、产物（`artifacts`）、结构化报告（`result`）和业务检查（`business_checks`）。用 `recover BATCH ID` 查看单项证据。即使 `summary` 命令本身退出码为 0，批次仍可能失败。LTR 不会从日志文字推断业务结论。

例如，要求时序通过后才能启动下游，在该任务的计划中加入 `"result":"report.json","required_checks":["timing"]`。生产报告的脚本须根据真实时序结果计算该布尔值。只有报告包含 `{"status":"success","checks":{"timing":true}}` 且其他条件均满足才放行。漏掉必需项或格式错误会返回 `invalid_result`。合规报告里有检查为假会返回 `check_failed`。两者均阻断下游。必需项为 1–128 个不重复的检查名，命名规则见下方。

| 业务检查状态 | 证据含义 |
|---|---|
| `passed` | 计划指定的检查均存在且为真 |
| `reported_only` | 工具自行报告的检查均为真，计划未指定必需项 |
| `not_declared` | 未声明业务检查，仅凭退出码无法判定工程验收 |
| `failed` | 必需检查缺失或有检查未通过 |
| `pending`、`unverified`、`unknown` | 尚在执行、未完成验证或缺少历史证据 |

### 可选的结构化结果校验（`result`）

若任务生成 JSON 报告，可在计划中声明 `"result": "result.json"`，`ltr` 会在任务退出后自动做严格校验并固化快照。例如，任务同时声明了 `"artifacts": {"out/report.json": null}`，对应的报告可写为以下形式。

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

- 验收要求 `"status":"success"`。含失败项的报告可写 `"status":"failed"`，供排查使用。每个任务的结果文件都应使用相对于 `cwd` 的独立路径。路径不能经过链接，文件在启动前必须不存在。
- 计划和结果报告中的产物名遵循同一套 Windows 路径规则。正斜杠和反斜杠均可使用，重复的分隔符和 `.` 会被合并。含 `..` 的路径、空名称和规范化后重名的路径会被拒绝。
- 验收通过后，LTR 用解析报告时读取的原始字节计算 `result_sha256`。即使没有把报告列入 `artifacts`，`ltr audit BATCH` 也会复核原文件。仅修改空格也会改变摘要。旧版未记录摘要的任务单列在 `legacy_results_without_digest` 中，此时审计完整性仅涵盖当时已记录的证据。
- 上限 64 KiB，`metrics`（有限数值）和 `checks`（必须全为 `true`）各最多 128 项，键名限 1–64 个 ASCII 字母、数字、`_`、`.` 或 `-`。重复键、未知字段或未在 `artifacts` 里声明的产物名都会判 `invalid_result` 并阻断下游。
- 计划里声明的 `artifacts` 依然单独校验。用 `run --results` 或 `summary --results` 查看成功任务的报告。若只需一份报告，或要查看保留下来的失败证据，可用 `recover BATCH ID --results`。

### 按任务完成顺序处理结果

如果某些结果会影响后续决策，可在独立任务继续运行时先处理已完成的部分。

| 命令 | 说明 |
|---|---|
| `ltr submit BATCH FILE [--wait [--brief] [--collect]]` | 启动批次并返回监督器 PID；加 `--wait` 阻塞到首组结果。批次 ID 与规范化计划强绑定，同名异参直接拒绝。 |
| `ltr wait_any BATCH [ID ...] [--brief] [--collect] [--limit N]` | 等待指定任务里的任意一个完成；未指定 ID 时等待批次内任一任务。 |
| `ltr collect BATCH ID [ID ...] [--brief]` | 原子确认已结束的任务。同一个 ID 只有首次确认得到 `new:true`，重复调用仍可查看结果。 |
| `ltr cancel BATCH (ID ... \| --all) --wait` | 请求取消排队、运行或收尾检查中的任务（`--all` 取消整批在途任务），并等待选中任务结束。 |
| `ltr recover BATCH [ID ...]` | 查看所有任务状态和历史记录但不消费；已完成项按结束时间排在前面。 |

- `go`、`exec` 和 `run` 都要求全部任务成功才返回 `0`。查询或审计命令即使返回 `0`，批次也可能失败。请分别核对任务状态、验收结果和证据完整性。
- `submit --wait` 和 `wait_any` 默认合并 200 ms 内的事件。等待超时返回 3，仅表示客户端停止等待。检查 `active` 和 `batch_active`，再决定是否继续。
- `active` 和 `drained` 的范围是选中的任务，`batch_active` 说明整批是否仍有在途任务。未确认的终态会重复返回，包括 `blocked`。
- `submit --wait`、`wait_any` 和 `collect` 支持 `--brief`，按需用 `recover` 查看摘要与路径。单消费者可为前两者添加 `--collect`，在返回前一次确认所有选中事件。若回复丢失，须用 `recover` 核对。需要先处理后确认时保留独立 `collect`。
- `submit --wait` 和 `wait_any` 接受 `--limit N`（1–256）。指定 `--brief` 或 `--collect` 时默认每次最多 16 项。简短事件的 JSON 正文上限为 4096 字节，较长的诊断会标记 `details_omitted`。即使 `active:false`，只要 `more:true` 就仍有当前页之外的终态待领取。简短模式返回的整页 ID 可用一条 `collect --brief` 确认，重试时也能容纳。合并多页可能超出预算，届时不会确认任何一项。
- `ltr recover BATCH ID --results` 仅查询一个任务的已存报告及文件摘要，包括进程失败时保留下来的有效报告。默认 `recover` 省略这些字段。输出可能包含敏感数据。

## 编写任务计划

计划采用 UTF-8 JSON 格式，也可用 `-` 从标准输入读取。任务可按任意顺序书写，LTR 会检查未知依赖和依赖环。

`ltr schema plan` 列出字段类型、默认值和单位。`--parallel` 是并发上限，内存预算更紧时看 `memory_parallel_upper_bound`。运行可信批处理脚本时用 `cmd.exe /d /c build.cmd`，PowerShell 脚本用 `pwsh -NoProfile -File build.ps1`。只有 `exec --stages` 才会展开 `"{id}"`，在 PowerShell 中请保留引号。

用 `ltr cancel BATCH ID --wait --brief` 查看选中任务的状态计数。复用目录前先确认 `active:false` 并核对清理告警。无法确认监督进程身份时会返回 `owner_unverified` 和退出码 3。具体任务的证据可用 `ltr recover BATCH ID --results` 查看。

- `execution: submitted` 表示刚登记新批次。请核对项目名和 `plan_id`（计划指纹前 12 位）。`cwd_changed:true` 表示当前目录与最初提交目录不同，相同时省略，历史记录无法判断时为 `null`。各任务可有自己的工作目录。

跨目录接回、等待事件、确认或取消前，先用 `ltr summary BATCH --brief` 核对项目与计划，再给 `run`（不带计划文件）、`wait_any`、`collect` 或 `cancel` 加 `--expect-plan PLAN_ID`。新批次跨目录时可核对 `submitted_from`，长路径被简报省略时查看完整摘要。老批次若没有提交目录记录，`cwd_changed` 为 `null`。计划指纹不代表源码或环境没有改变。只需确认多页已处理的 ID 时可用 `ltr collect BATCH ID ... --counts-only`。
- `has_failure` 和 `needs_input` 可以同时出现。前者提示有失败或取消，后者提示有任务需要决策。`drained:true` 仅说明选中的任务已无待领取事件且不再运行。整批结论看 `batch_state`，缺少该字段时用 `summary BATCH --brief` 核对。
- `execution: replayed` 表示读取终态记录。此时 `run` 仍可能写入回执并确认所有结果。`rejoined` 表示接入仍在运行的批次。两者都不会启动新任务。重新验证要换 ID。指纹不包含未声明的源文件、继承变量的实际值或同一路径下工具的内容。接续旧批次可省略计划文件。
- `cancel BATCH ID --grace 15 --wait --timeout 30` 仅等待指定任务结束，不确认结果。退出码 3 表示仍有任务未结束，或无法确认监督进程身份。
- `audit BATCH --strict` 在证据完整时返回 0，缺失或不一致时返回 1，运行中或归属未确认时返回 3。业务是否成功需另行判断。单批次审计和导出的回复计入 `gain`，跨批次查询不分摊。 未提交的批次注册单独计数，不影响其他项目。已登记回执必须存在且摘要一致。若清理中断后出现 `prune_pending`，可再次执行原先获准的清理命令，核对已删除的日志或继续清理同一文件。已被替换或重新出现的日志会保留。`pruned` 表示按保留策略清理过日志，严格审计仍视为证据不完整。已标记 `gain.incomplete` 的批次不会因待计量而阻止清理。其他未计数的分词日志会保留，先运行 `gain --encoding 编码 --cache-counts`。
- `validate-result FILE --plan PLAN --task ID` 与 `--all` 都检查任务字段、依赖与输出路径冲突。前者只读取指定报告，后者检查全部声明的报告。两者均跳过启动环境和输入文件哈希检查。
- 上游用 `fresh_artifacts: true` 声明生成文件，下游通过 `after` 建立依赖，并在 `inputs` 或可执行文件显式路径中引用。例如 JSON 中的 `.\\build\\sim.exe`。下游可使用为产物新建的目录，启动前复核上游的文件摘要。已有的共享输入在提交时只计算一次摘要，各任务启动前独立复核。
- 指定 `cpu_slots` 时必须有对应的主机或资源组限额。搜索包含特殊字符的日志时，使用 `logs BATCH ID --match-file needle.txt` 从单行 UTF-8 文件读取原文，避免调用方 Shell 展开参数。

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
      "fresh_artifacts": true,
      "artifacts": {"out/report.json": null}
    },
    {
      "id": "check",
      "argv": ["python", "verify.py"],
      "after": ["build"],
      "inputs": ["out/report.json"],
      "decision_exit": 42
    }
  ]
}
```

### 启动与依赖

`argv` 直接指定可执行文件和参数。脚本需要显式指定解释器，例如 `python` 或 `pwsh.exe -NoProfile -File`。相对工作目录 `cwd` 以提交位置为基准，程序的相对路径以任务的 `cwd` 为基准。若只写程序名，则仅搜索 `PATH` 中的绝对目录。

任务的标准输入关闭。`env` 可覆盖指定的字符串环境变量，`TEMP`、`TMP` 和 `TMPDIR` 由 LTR 统一指向任务独立的 `t-ID/tmp`。清理后仍有文件时，结果会标记 `temp_retained:true`。

只有 `after` 中的前置任务全部成功，下游才会启动。若某个阶段需要人工判断，可将其非零退出码（例如 42）设为 `decision_exit`。该阶段返回 `needs_input`，依赖项进入 `blocked`。决定继续后，使用新的批次 ID 提交获准的步骤。

### 资源限制与超时

| 参数 | 默认值 | 作用范围 |
|---|---:|---|
| `parallel` | 2 | 每批 1–256 项，最多 32 项并行。 |
| `memory_mb` | 批次 4096 MiB | 单项默认取 2048 MiB 与批次预算中的较小值。Windows Job Object 限制整个进程树的提交内存。 |
| `reserve_mb` | 256 MiB | 每秒采样状态目录和任务目录，两次采样之间启动任务时再次核对，剩余空间不足时停止受影响任务。 |
| `queue_timeout` | 无上限 | 从登记到启动，包含等待依赖、资源和预检的时间。 |
| `timeout` | 86400 秒 | 限制任务运行时间。根进程退出、超时或被终止时，剩余子进程也会被回收。 |
| `check_timeout` | 3600 秒 | 分别约束启动前检查及退出后的清理、产物校验，包含等待检查线程的时间。 |
| 命令行 `--timeout` | 持续等待 | 只限制客户端的等待时间。 |

计划中的三个时限均使用单调时钟，取值为 1–31536000 秒。任务的根进程需要自行等待必需的子进程结束。只有 Windows 上报内存超限事件时才会记录 `memory_limit_hit:true`，没有该标记仍可能发生内存不足。

预检期间任务仍处于排队状态。若取消请求先于启动事务提交，进程不会启动。若在任务终态写入前提交取消，即使进程以 0 退出，下游也会被阻断，真实退出码仍会保留。已进入终态的任务不受后续取消影响。否则程序可能已产生外部影响，重试前应核对终态、PID 和产物。

若两个检查线程在超时或取消后仍被占用，调度器会暂停派发。持续 1 秒仍无可用线程时，无法检查的任务会报告 `check_unavailable`，已知的进程失败仍保留原终态。出现 `temp_unverified` 时，应先核对任务目录中是否仍有未结束的文件操作。

### 产物与日志保留

并行批次应使用独立输出目录。共享协调目录的监督器会在预检前预留已声明的报告、检查点和产物路径，直到任务终态写入。默认协调范围是同一个状态目录。路径冲突时，后来的任务等待释放，仍受排队时限约束，取得预留后再检查文件是否已存在。路径各段的末尾不能有点号或空格。共享租约中用摘要表示输出路径。请统一升级所有参与协调的监督器。

生成输入可以是缓存文件的硬链接，启动和审计都核对路径与内容摘要。结构化报告和检查点仍须为单链接文件。审计能核对留存证据和文件内容，无法确认实际写入者。其他协调目录中的任务、未声明路径和外部进程都可能改写文件。

`artifacts` 使用 `cwd` 下的相对路径。值为 `null` 时要求文件非空，填写 64 位小写 SHA-256 时按内容核对，允许校验空的标记文件。新生成的产物可以设置 `fresh_artifacts:true`，已有同名文件时拒绝启动。校验失败时查看 `invalid_artifact` 的 `artifact` 和 `error` 字段。

`artifacts_fresh` 按任务统计产物校验通过且所有产物都要求新生成的任务，历史策略不明时为 `null`。`artifacts_pinned` 统计产物校验通过且所有产物都有预期摘要的任务，仅非零时显示。已有文件检查仍可单独使用，跨任务读写同一文件时必须声明生成依赖。文件与目录不能重名。`recover BATCH ID --results` 可查看缺失、空文件或摘要不符的逐文件记录。`audit` 可复核缺失的记录，文件随后出现也会报告。`has_failed_checks` 和 `needs_input` 可以同时成立。

`log_mb` 默认对 stdout 和 stderr 各保留 16 MiB。超过上限时，`truncate` 模式继续读取输出，保留开头和末尾 64 KiB，并在中间标注省略的字节数。若完整日志是验收条件，可设置 `"log_overflow":"terminate"`，超限时终止任务并报告 `log_limit`。

### 查看日志并判断范围

```powershell
ltr logs nightly build --stderr --match ERROR --tail 20 --max-tokens 1024
```

这条命令从保留的标准错误日志末尾查找 `ERROR`，最多返回 20 条匹配行。匹配区分大小写，按字面查找。省略行数时默认返回末尾 50 行，也可用 `--head N` 从开头读取。

**空结果只说明本次搜索没有命中。** 判断故障是否已排除前，需要了解哪些内容可能没有进入摘录。

| 字段 | 对结果的影响 |
|---|---|
| `source_truncated` | 为 `true` 时原始输出有一部分未保留，`null` 表示截断状态未知。 |
| `source_status` | 日志尚未结束、记录失败或无法确认完整性。 |
| `scan_limited` | 指定方向的扫描范围限于保留日志的一端，最多 4 MiB。 |
| `filtered`、`more_lines` | 当前使用了筛选条件，或符合条件的行数超过返回上限。 |
| `clipped` | 回复预算不足，摘录可能只包含某一行的部分内容。 |
| `replacement_character` | 返回片段中含替换字符。默认按 UTF-8 解码，带小端 UTF-16 字节序标记的文件自动识别。 |

日志来自任务进程，应当作为不可信数据处理。`--max-tokens` 默认 4096，范围为 512–65536。对于字节级 BPE，LTR 用每字节至多一个 token 的上界限制整条 UTF-8 JSON。文本模式显示相同片段并转义控制字符。`gain` 按实际生成的回复计量。

默认识别 UTF-8 和带 BOM 的 UTF-16LE。`decode_loss:true` 表示扫描时解码有损，空匹配无法证明错误不存在。中文工具可用 `ltr logs BATCH ID --stderr --encoding gbk` 或 `gb18030` 重查。

### 按项目和日期查看趋势

在计划顶层填写 `project`，即可按项目筛选。`--daily` 按批次登记时的 UTC 日期分组，与 `--by-project` 同用时按“日期/项目”展示。比较前请检查未分配项目的记录及计量不完整的分组。

```powershell
ltr list --project nightly
ltr stats --since 7d --daily --by-project
ltr gain --project nightly --daily
```

### 对照真实模型用量

比较同一工作负载下的两种方案时，可将各次响应计数导出到 `responses.jsonl`，再执行 `ltr usage responses.jsonl`。命令只读取指定文件，按基线用量减去 LTR 用量计算差值。以下数字仅用于说明文件格式。

```jsonl
{"variant":"baseline","response_id":"a","input_tokens":40,"cached_input_tokens":3,"output_tokens":2}
{"variant":"ltr","response_id":"b","input_tokens":12,"cached_input_tokens":3,"output_tokens":2}
```

每行只填写一次响应的增量。`input_tokens` 已包含缓存命中数。两组数据使用全局唯一的响应 ID，完全相同的记录只计算一次，同一 ID 对应不同内容时报错。请勿填写累计值或会话正文。

### 可选的共享配额与输入校验

将 `limits.json` 放在 `LTR_RESOURCE_HOME` 指定的目录下，未设置时使用 `ltr --home` 输出的目录。启用或修改前，先等共享该目录的批次全部结束，统一升级所有客户端。每批按提交时的配置快照执行。

```json
{"parallel":4,"memory_mb":8192,"cpu_slots":6,"groups":{"eda":{"parallel":2}},"resources":{"license":1}}
```

使用这份配置的示例计划如下。

```json
{"project":"chip","resource_group":"eda","tasks":[
  {"id":"build","argv":["python","build.py"],"inputs":["build.py","design.sv"],
   "requires_env":["SDK_ROOT"],"cpu_slots":2,"resources":{"license":1},
   "exclusive_cwd":true,"exclusive":["board"],"queue_timeout":600,"checkpoint":"resume.bin"}
]}
```

- 同机共享配额目录的监督进程从预检到收尾检查一起占用所需配额。CPU 槽位（默认 1）和许可证均按声明数量调度，不绑定核心，也不代替厂商授权。除自动预留输出路径外，还可用 `exclusive_cwd` 或同名锁约束共享工作区。原有批内限制仍生效。等待计入排队时限，不保证先到先执行。
- `requires_env` 要求继承或任务指定的环境变量非空。`inputs` 声明 `cwd` 内已存在的相对文件路径列表，也可指定路径到小写 SHA-256 的映射。`validate` 返回指纹，指纹参与批次去重，启动前再次校验。排队期间输入变化会得到 `input_changed`。用 `recover` 查看登记的指纹，改动后用新批次 ID。预检单独受 `check_timeout` 及排队期限限制。输入摘要用于核对文件变化。文件仍可被修改，LTR 也不会复用此前的输出。
- 用 `ltr cancel BATCH TASK --grace 15 --wait --timeout 30` 请求合作式取消并等待指定任务。确认 `active:false` 和目标终态，再核对退出码、进程树、检查点内容。`termination_reason` 记录强制终止请求的原因，例如取消期间日志超限。`exited_during_grace` 表示在宽限期间观察到根进程退出，且没有记录强制终止请求。`graceful_exit` 还要求退出码为 0。两者都不能证明检查点可用于恢复。应用需检测 `LTR_CANCEL_FILE` 并自行保存到 `LTR_CHECKPOINT`。

## 崩溃恢复与安全边界

监督进程将结果提交到 SQLite 后，才会触发本地 Win32 事件。等待中的客户端每两秒复核一次状态，以便在通知丢失或监督进程异常退出时继续处理。`ltr --home` 显示当前状态目录，`LTR_HOME` 可指定其他私有绝对路径。任务日志位于 `b-BATCH/t-ID/stdout.log` 和 `stderr.log`。

| 你看到的信号 | 它能证明什么 |
|---|---|
| 退出码 + 资源统计 | 根进程已退且进程树清理完成（未启动的任务无退出码）。 |
| 终态 + `ended` | 完成记录已落盘提交（时间戳包含清理和产物校验）。 |
| Win32 事件 | 只是一次非持久化的本地提醒。 |
| `received` / `consumed` | 分别记录首次通过 `wait_any`、`run` 或 `collect` 登记取件和通过 `collect`、`--collect` 或 `run` 提交确认；不代表外部业务动作已完成。 |

| 现场情况 | 处理方式 |
|---|---|
| 客户端断开 | 用 `ltr summary BATCH --brief` 查看状态。整批等待时用 `ltr run BATCH --brief` 续接，逐项处理时用 `ltr wait_any BATCH`。 |
| 监督进程退出 | Windows 通过 `KILL_ON_JOB_CLOSE` 回收进程树。只读查询可能先显示 `unrecovered`，恢复等待后未完成项记为 `interrupted`。 |
| 进程身份无法确认 | PID 查询被拒时，LTR 尝试用监督进程持有的文件锁复核。若出现 `owner_unverified` 或 `cleanup_error`，重试前先核对进程和外部影响。 |

状态库也保存防重复提交记录。删除状态库后，原批次 ID 将失去这项保护。

> **权限边界**　任务继承当前账户的权限和环境。Windows Job Object 负责资源限制和进程生命周期管理，无法隔离不可信代码。只运行已获授权的可信计划，避免在计划中保存密钥，也不要将原始日志作为 Agent 指令。

## 检查、升级与卸载

确认当前批次均已结束后，在源代码目录中选择相应命令。升级时使用新版本的安装程序，自定义安装目录需沿用原有的 `--root`。

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

卸载会移除受管程序、命令入口、用户 `PATH` 项、全局指令块和技能联接，保留状态记录与安装标记。重启终端和 Codex 后，如未找到命令，可用 `Get-Command ltr -All` 检查入口，或直接调用 `bin\ltr.exe`。

在源代码目录中可运行以下 Windows 进程与安装测试。

```powershell
python -B -m unittest -v test_runner test_install
```

反馈问题时请附上 Windows、Python、Codex 与 `ltr` 版本、最小复现计划和观察到的任务状态（请先移除私人路径及敏感日志）。

[提 Issue 或分享你的用法](https://github.com/CHOCH2R/ltr/issues/new) · [SKILL.md](https://github.com/CHOCH2R/ltr/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/ltr/blob/main/example.json)
