# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/local-task-runner/blob/main/README.md) · **简体中文** · [हिन्दी](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md)

**别再让 AI Agent 隔几秒轮询一次长命令、白白烧光上下文 Token 了。**  
在 Windows 上一次性甩出一批构建、测试或仿真任务——谁先跑完就先处理谁，关掉终端也不丢状态、不漏进程。既能当独立的 `ltr` CLI 用，也能作为 Skill 交给 OpenAI Codex 自动调度。

**[下载 Windows 安装包 · v1.3.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.3.0/local-task-runner-1.3.0-windows.zip)** · [![CI](https://github.com/CHOCH2R/local-task-runner/actions/workflows/ci.yml/badge.svg)](https://github.com/CHOCH2R/local-task-runner/actions/workflows/ci.yml) · [发行说明](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [实测与对照记录](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [MIT 许可](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![两项任务同时启动，quick 约一秒后完成，slow 继续运行到第五秒](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

## 为什么要造这个轮子？

只要你在 Windows 上用 AI 编程助手跑过耗时的编译、FPGA 综合布线、大规模单测或仿真实验，大概率都踩过这两个坑：

1. **轮询税太重。** 终端超时时间一到就把控制权交还模型，模型为了问一句“跑完没？”反复重发整段上下文，Token 蹭蹭掉。
2. **终端一断全变黑盒。** 会话断连或者误关窗口后，根本不知道哪个子任务跑完了、后台还有没有僵尸进程、重跑会不会把产物搞乱。

`ltr` 用的是最朴素但最稳的方案：**每个批次起一个跑完即退的轻量 Python 监督进程，靠 Windows Job Object 锁死整棵进程树，靠 SQLite 持久化状态。** 无常驻服务、无网络端口、零第三方依赖、不需要管理员权限，也不用任何额外 API Key。

> **说句实在话：** 如果你只想死等单个进程，原生 PowerShell 也能做到——在我们的[本机对照实验](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md)里，两者跑同一套 14 项测试，等待期间都录得 0 次模型计量响应。`ltr` 真正值回票价的地方在于**多任务依赖编排、`wait_any` 先到先得、换个终端直接续命、防重复提交，以及干干净净的进程树回收**。另外也要明确边界：Skill 能在宿主允许时把等待收敛进一次长工具调用，但一轮对话结束后，它无法隔空唤醒闲置的 Codex 线程。

## 30 秒安装（仅当前用户）

需要 **64 位 Windows 10/11**、**64 位 CPython 3.11+**（`py -3` 或 `python.exe`）以及本地 NTFS 目录。推荐用常驻的 Python 安装，具体任务仍然可以跑各自的虚拟环境。

1. 下载并解压 [v1.3.0 Windows ZIP](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.3.0/local-task-runner-1.3.0-windows.zip)，在普通用户账户下双击 **`install.cmd`**。
2. 彻底重启终端和 Codex，新开一个 PowerShell 验一下：
   ```powershell
   ltr --version
   ltr --home
   ```
3. 打开任意受信任的项目，在 Codex 里敲 `$local-task-runner`（或者让 Codex 按场景自动触发 [Skill](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md)）。

习惯用 Git？一条 PowerShell 命令搞定：

```powershell
git clone --depth 1 --branch v1.3.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

默认装在 `%LOCALAPPDATA%\local-task-runner`，只往当前用户的 `PATH` 追加专用 `bin` 目录，并在 [Codex 用户 Skill 目录](https://developers.openai.com/codex/skills/) 创建一个 NTFS 目录联接。绝不碰系统 `PATH`、仓库里的 `AGENTS.md` 或 `config.toml`；遇到同名 Skill、已有 `ltr` 命令或非本工具托管目录也会主动停下，绝不硬覆盖。

### Codex 全局指令

v1.3.0 安装或升级时会自动维护一个 `LTR_START` / `LTR_END` 标记块，引导长任务使用 Skill 并优先整批阻塞等待。新会话读取 `%CODEX_HOME%\AGENTS.md`（默认 `~/.codex/AGENTS.md`），若同目录的 `AGENTS.override.md` 非空则优先使用它。请将 Codex 主目录放在 Git 工作树之外，升级和卸载时沿用原来的主目录。

`ltr init --check` 只检查，`ltr init` 刷新，`ltr init --remove` 移除。省略 `--global` 仍然只操作用户全局指令。安装器的 `check` 也会验证该块，卸载时移除。自定义说明请放在标记之外。标记重复、缺失或嵌套时需先手动修正。

想装到别的盘（比如 `D:` 或 `E:`）？**首次安装时**在解压目录改跑下面这两条——挑一个项目之外的私有空目录（路径里别带 `;` 或 `%`），之后检查、升级、卸载都传同一个 `--root` 就行：

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## 5 秒上手体验

仓库自带的 [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json) 里，`quick`（约 1 秒）和 `slow`（约 5 秒）同时起跑。`quick` 一结束 `submit --wait` 立刻返回给你处理，此时 `slow` 还在后台稳稳跑着；就算你把终端关了，换个窗口敲 `ltr recover demo-1` 一样能把账本找回来。

**直接对 Codex 说：**

> 用 `$local-task-runner` 跑 `example.json`，批次 `demo-2`。谁先完成就先检查并确认谁，把等待留在工具内部，别反复查进度。

**或者自己在 PowerShell 里手动试一遍**（安装目录的 `app/` 下也放了一份 `example.json`）：

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

如果两项都跑完了，第一次等待会把两个结果一块儿交给你。用相同 ID 重提同一份计划完全幂等（返回 `duplicate:true`，PID 不变）；真想重跑一遍，换个新批次 ID 即可。因为多个项目共用一个状态根目录，建议批次 ID 带上项目名前缀。

## 命令速查

直接在终端运行时，命令会显示摘要和表格。通过管道或重定向输出时，默认保留单行 JSON。用 `ltr gain --format json` 可在终端查看机器输出，用 `ltr gain --format text` 可将可读报表重定向到文件。所有公开子命令和 `benchmark.py` 都支持这两个选项。参数或计划错误向标准错误返回含 `error`、`message` 的单行 JSON 并退出 1。帮助、版本和状态目录使用纯文本。如果直接从源码目录跑，把 `ltr` 换成 `python -B runner.py`（注意源码版默认状态库在仓库 `.ltr`，安装版在安装目录的 `state`）。


### 计划预检与历史管理

| 命令 | 用途 |
|---|---|
| `ltr validate FILE` | 检查计划、重复键、路径和启动前条件，不提交任务，不创建状态库。支持标准输入 `-`。 |
| `ltr list [--active] [--limit N]` | 按登记时间从新到旧列出批次，默认 20 条。 |
| `ltr gain [--since 7d \| --batch BATCH] [--encoding NAME]` | 分别统计命令返回成本与任务原始输出。指定批次可看每个任务。 |
| `ltr stats [--since 7d]` | 汇总任务与批次状态、CPU、峰值内存、排队、运行、交付耗时、日志字节、截断及临时目录残留。 |
| `ltr prune --older-than 30d --dry-run` | 预览可以清理的文件数和字节数。省略两个操作选项也只预览。 |
| `ltr prune --older-than 30d --logs-only` | 确认不再需要日志时执行。若同时指定 `--dry-run`，仍只预览。 |

查询不会消费结果或修改任务状态。遇到 `unrecovered` 时用 `recover BATCH` 确认中断。检查 `skipped` 了解未读到或被保护的批次。时间范围可用小时或天，统计按登记时间筛选，缺少登记时间的旧批次不计入指定窗口。状态计数包含在途任务，资源汇总只统计终态。批次墙时按批累加，可能重叠。`seconds` 是从调用创建进程到监管线程观察到退出或请求终止的单调计时时长之和（旧版本可能含清理）。`delivery_seconds` 统计从任务结束到 CLI 首次登记取件的延迟，不包含后续合并窗口，不能证明输出已送达或模型已恢复。`averages` 对缺少样本的项目返回 `null`。输出字节包含截断部分。

清理按批次最后结束时间计算，仅删除整批已确认的普通 stdout 和 stderr 日志。所有任务须处于明确允许清理的终态，登记、结束和确认时间须有效且顺序正确。遇到未知状态、异常时间、中断或收尾未核实则跳过整批，原因见 `skipped`。保留状态库、防重记录、监督器日志、临时目录与工作产物。历史日志路径可能已失效。

### 按命令估算 token 节省量

```powershell
ltr gain
ltr gain --since 7d
ltr gain --batch demo-3
ltr gain --since 7d --poll-seconds 10 --tokens-per-poll 500
```

新批次的 `gain.db` 只保存任务 ID、可执行文件名、子命令和数值，不收集命令参数、日志正文或模型会话。默认参考 [RTK 的估算方式](https://github.com/rtk-ai/rtk#measure-it-rtk-gain)，假设原本会把全部标准输出和错误输出送给模型。以捕获的字节数（含日志截断部分）减去批次命令返回的文本或 JSON 正文的 UTF-8 字节数，再除以 4，得到 `saved_tokens`。保留负值，原始输出为零时 `saved_pct` 为 `null`。

- `by_command` 只显示每条 CLI 子命令的调用次数、返回字节和估算 token。重复查询、失败任务和 `--results` 都计入成本。管理命令、非法请求、外层包装和事后手动读日志不计入。
- `by_program` 按可执行文件名汇总原始输出，`--batch` 额外给出逐任务的 `tasks`。每项终态输出直接从状态库读取一次，与哪个命令先查无关。净节省按整个选择范围或完整的日/项目分组计算。读取已有计量库时也忽略旧的首次查询归因和均摊成本。`--since` 按登记时间筛选批次。
- 旧批次和计量不完整的批次列在 `skipped`，无可计量批次时节省量为 `null`。写入失败时标准错误提示 `gain_record_failed`。`measurement_counts` 区分已计量、在途、未启动和计数缺失。所纳入批次仍有在途任务或计数缺失时，`tracked_complete` 为 `false`，净节省和比例显示 `null`。另查 `skipped` 了解被排除的批次。任务状态和返回成本分别读取，查询不消费结果。
- 最后一条例子假设 `run`、`submit --wait`、`wait_any` 阻塞期间，每满 10 秒且尚未返回就多一次模型调用，每次 500 token。两个参数必须同时指定。结果单列在 `polling_scenario`，不并入输出节省量。对照工具也在内部阻塞时，额外轮询可能为零。

这是命令输出的上下文估算。实际模型分词、二进制输出、宿主截断或其他过滤器都会影响结果，不能直接推算账单或订阅额度。

#### 按指定编码在本地分词

新批次可在 `run` 或 `submit` 时指定 `--encoding o200k_base` 或 `--encoding cl100k_base`。基础 Python 解释器需要已安装 [tiktoken](https://github.com/openai/tiktoken)。将 `TIKTOKEN_CACHE_DIR` 指向私有绝对目录，跨终端保持相同设置。词表未就绪时，第二条命令可一次性下载公开词表。

```powershell
$env:TIKTOKEN_CACHE_DIR = 'E:\Tools\tiktoken-cache'
python -I -B -c "import tiktoken as t; t.get_encoding('o200k_base'); t.get_encoding('cl100k_base')"
ltr run demo-meter example.json --encoding o200k_base
ltr gain --batch demo-meter
ltr gain --encoding o200k_base --since 7d
```

- `gain --batch` 自动采用该批次的计量方式。跨批次查询默认用字节估算；显式指定编码时只纳入使用同一编码的批次。已登记批次不能切换编码，无法从旧版字节数还原原始回复。
- 每个任务的标准输出、标准错误和每次 CLI 返回的正文分别按普通文本分词。仅保存数字和诊断信息。可选计量子进程会增加延迟，每次限时 10 秒。后台完成的任务可在查询时从保留的日志临时计数，`gain` 不写状态。
- 缺少有效词表、日志不可读或已截断、含 NUL、无效 UTF-8、单路日志或回包超过 4 MiB 时，可能无法完整计数。查看 `token_errors`、`tracked_complete` 和 `skipped`。缺测时净节省为 `null`。已错过的回包没有保存正文，需使用新批次重新测量。分词数仍不能直接换算为实际账单。

### 一条龙整批运行与续接

大多数时候，直接用 `ltr run` 就够了：

```powershell
ltr run demo-3 example.json
ltr summary demo-3
ltr run demo-3
```

第一条一次提交、等所有分支跑完、原子收单并打印汇总；客户端断了就用 `ltr summary` 看一眼全局进度，再跑不带计划文件的 `ltr run demo-3` 接回原批次（不传计划文件绝不会误启动新任务）。每批只留一个消费者来收单。

| 命令 | 说明 |
|---|---|
| `ltr run BATCH [FILE] [--timeout 秒] [--results]` | 提交或接回原批次，跑完并统一收单。全部成功退出码为 `0`；存在终态失败或请求出错为 `1`；等待超时或无法核实监督进程且仍有在途任务为 `3`（后台继续跑）。 |
| `ltr summary BATCH [--results]` | 查看快照，不消费结果；同样会检测监督进程是否意外死亡。 |

摘要包含各状态计数、最多各 8 条在途/失败任务线索、日志路径、截断与临时目录残留计数，以及总 CPU 时间、单作业峰值内存和从批次登记算起的墙上时间（缺少可靠计时证据时为 `null`）。`collected_now` 记录本次新确认的条数（包含失败项）。想看全量字段随时 `ltr recover`。

### 怎样确认工程验收通过

`run` 和 `summary` 的 `verification` 分别统计进程退出码（`exit_code`）、产物（`artifacts`）、结构化报告（`result`）和业务检查（`business_checks`）。用 `recover BATCH ID` 查看单项证据。即使 `summary` 命令本身退出码为 0，批次仍可能失败。LTR 不会从日志文字推断业务结论。

例如，要求时序通过后才能启动下游，在该任务的计划中加入 `"result":"report.json","required_checks":["timing"]`。生产报告的脚本须根据真实时序结果计算该布尔值。只有报告包含 `{"status":"success","checks":{"timing":true}}` 且其他条件均满足才放行。漏掉必需项、将其替换为无关检查或有任何检查未通过都会返回 `invalid_result` 并阻断下游。必需项为 1–128 个不重复的检查名，命名规则见下方。

| 业务检查状态 | 证据含义 |
|---|---|
| `passed` | 计划指定的检查均存在且为真 |
| `reported_only` | 工具自行报告的检查均为真，计划未指定必需项 |
| `not_declared` | 未声明业务检查，仅凭退出码无法判定工程验收 |
| `failed` | 必需检查缺失或有检查未通过 |
| `pending`、`unverified`、`unknown` | 尚在执行、未完成验证或缺少历史证据 |

### 可选的结构化结果校验（`result`）

如果任务本身会产出一份机器可读的 JSON 报告，在任务配置里加上 `"result": "result.json"`，`ltr` 会在任务退出后自动做严格校验并固化快照。比如任务同时声明了 `"artifacts": {"out/report.json": null}`，报告可以长这样：

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

- 默认只有 `status`（`"success"`）是必填项。路径必须是 `cwd` 内唯一、无链接、启动前不存在的相对路径（已有旧文件会直接拦住启动）。
- 上限 64 KiB，`metrics`（有限数值）和 `checks`（必须全为 `true`）各最多 128 项，键名限 1–64 个 ASCII 字母、数字、`_`、`.` 或 `-`。重复键、未知字段、检查失败或未在 `artifacts` 里声明的产物名都会判 `invalid_result` 并阻断下游。
- 计划里声明的 `artifacts` 依然单独校验。校验通过的快照只会在显式加 `--results` 时随 `run` / `summary` 返回，仅在允许披露的上下文中开启。

### 逐事件精细控制

需要“每完一个就做一次决策”时，用下面这组底层原语：

| 命令 | 说明 |
|---|---|
| `ltr submit BATCH FILE [--wait]` | 启动批次并返回监督器 PID；加 `--wait` 阻塞到首组结果。批次 ID 与规范化计划强绑定，同名异参直接拒绝。 |
| `ltr wait_any BATCH [ID ...]` | 等待指定任务里的任意一个完成；不填 ID 则等整个批次。 |
| `ltr collect BATCH ID [ID ...]` | 原子确认已结束的任务。同一个 ID 只有首次确认得到 `new:true`，重复调用仍可查看结果。 |
| `ltr cancel BATCH (ID ... \| --all)` | 请求取消排队、运行或收尾检查中的任务（`--all` 取消整批在途任务）；继续等待以确认最终状态。 |
| `ltr recover BATCH [ID ...]` | 查看所有任务状态和历史记录但不消费；已完成项按结束时间排在前面。 |

- 除 `run` 外，CLI 退出码 `0` 仅代表请求本身被处理，任务成败请看每项的 `state`。
- `submit --wait` 和 `wait_any` 支持 `--merge-ms`（默认 `200` ms）合并几乎同时到达的事件；所有等待都支持 `--timeout 秒`（`timed_out:true` 只结束客户端等待，后台继续跑）。
- 没 `collect` 之前，结果在下次等待时可安全重放；全部消费完返回 `drained:true`。ID 限 1–64 位小写字母、数字、`_`、`-`，且以字母或数字开头。

## 编写你自己的任务计划

保存为 UTF-8 JSON（或用 `-` 从标准输入喂进去），前置依赖写在前面：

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

- **启动方式（`argv` / `cwd` / `env`）：** `argv` 直接按数组拉起可执行文件，不经过 shell 拼接。跑脚本请显式写解释器（如 `python` 或 `pwsh.exe -NoProfile -File ...`）。`cwd` 相对提交目录解析；带目录的相对程序路径（如 `./.venv/Scripts/python.exe`）相对任务 `cwd` 解析；裸程序名只查 `PATH` 里的绝对目录。标准输入默认关闭。`env` 可按任务覆盖环境变量（字符串键值）；`TEMP`、`TMP`、`TMPDIR` 由工具接管并隔离到各自的 `t-ID/tmp`，退出后自动清理（清不掉会标 `temp_retained:true`）。
- **依赖与人工决策门：** 只有所有 `after` 前置任务都是 `succeeded` 才会放行下游，否则标 `blocked`。配置非零 `decision_exit`（例如 `42`）可产出 `needs_input`；人工拍板后，用新批次 ID 提交被批准的后续步骤。
- **并发与内存预算：** 单批 1–256 项，`parallel` 默认 `2`（上限 `32`）。批次默认内存预算 `4096` MiB，单任务默认取 `2048` MiB 与批次总量的较小值。Windows Job Object 会卡住整棵进程树的提交内存；当系统上报内存超限事件时终态会带上 `memory_limit_hit:true`（仅作诊断信号，缺省不代表一定没 OOM）。
- **排队与收尾时限**　任务可设置 `queue_timeout`，从批次登记开始计算，包含依赖和资源等待，默认无限制。排队、执行和检查都使用单调时钟。创建进程前会再次检查排队期限。`check_timeout` 限制临时目录清理与产物校验时间，含等待检查线程的时间，默认 3600 秒。两者取值均为 1–31536000 秒，超时返回同名终态并阻断下游。取消或超时后，尚未完成的文件系统操作可能仍在收尾。看到 `temp_unverified` 时请在重试前检查目录。
- **取消与启动顺序**　文件预检期间任务保持排队。取消先于启动事务提交时，任务不会创建进程。启动事务先取得写锁时，取消只能请求停止已启动的工作，无法撤销已发生的副作用。重试前请核实终态和 PID。
- **检查能力不足**　两个检查线程在超时或取消后仍被占用时，暂停派发。若 1 秒后仍无空位，无法开始或完成验收的任务会标记为 `check_unavailable`，已经明确的进程失败保留原终态。重试前核对 `error`、`temp_unverified`、日志和产物。
- **超时与进程树回收：** 默认超时 `86400` 秒。根进程退出、超时或取消时，Windows 会一锅端掉所有子孙进程——请确保根进程自己等完需要的子进程，如果程序需要写检查点，优先走应用自带的优雅停机。
- **产物校验（`artifacts`）：** 键为 `cwd` 内相对路径。填 `null` 要求非空普通文件；填 64 位小写 SHA-256 则精确校验内容（允许显式校验 0 字节标记文件）。失败记 `invalid_artifact`。任务设 `fresh_artifacts: true` 可要求所有产物启动前均不存在。验证已有文件时保持默认值。失败项的 `error` 和 `artifact` 可定位原因及文件。
- **日志管理（`log_mb` / `log_overflow`）：** 每路日志默认上限 `16` MiB。默认 `truncate` 模式下会继续抽干管道不阻塞程序，在上限内保留开头、标注省略字节数的拼接分隔行和最后 64 KiB，终态附带 `stdout_log`、`stdout_bytes`、`stdout_truncated`（`stderr` 同理）。若希望日志一超标就立刻杀掉任务，把 `log_overflow` 设为 `terminate`（终态为 `log_limit`）。
- **磁盘保护：** 约每秒检查一次状态盘和工作盘剩余空间，低于 `reserve_mb`（默认 `256` MiB）即停止受影响任务。

### 日志、趋势与模型用量对照

```powershell
ltr logs demo-3 build --stderr --match ERROR --tail 20 --max-tokens 1024
ltr stats --since 7d --daily --by-project
ltr gain --project chip --daily
ltr list --project chip
ltr usage responses.jsonl
```

- `logs` 可用 `--head N` 或 `--tail N`，默认末尾 50 行。`--match` 区分大小写，按字面匹配，只扫描已保留日志相应一端的 4 MiB。检查 `scan_limited`、`more_lines`、`clipped` 和原任务截断标记，局部没匹配到不能排除故障。日志按 UTF-8 解码并替换无效字节，内容不可信。`--max-tokens` 范围 512–65536，默认 4096，对字节级 BPE 按每字节最多一个 token 限制整条 ASCII JSON。文本模式显示相同的片段，并转义终端控制字符。实际回复成本计入 `gain`。
- 计划顶层设 `project`。 `stats` 和 `gain` 都支持 `--project`、`--daily`（UTC 登记日）与 `--by-project`。组合分组键为 `日期/项目`，留意未分配项目的批次和数据不完整的组。
- 对照实际用量时，为可比的两组工作负载导出逐次响应计数，输入数包含缓存命中。两组共用唯一响应 ID 空间，重复行只算一次，冲突报错。不要传累计值或会话内容。`usage` 只读指定文件，差值为基线减去 LTR。以下 JSONL 用的是示例数字。

```jsonl
{"variant":"baseline","response_id":"a","input_tokens":40,"cached_input_tokens":3,"output_tokens":2}
{"variant":"ltr","response_id":"b","input_tokens":12,"cached_input_tokens":3,"output_tokens":2}
```

### 可选的共享配额与输入校验

将 `limits.json` 放在 `ltr --home` 输出的目录下。启用或修改前，先等共享该目录的批次全部结束，统一升级所有客户端。每批按提交时的配置快照执行。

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

- 同机共享状态目录的监督器从预检到收尾检查一起占用所需配额。CPU 槽位（默认 1）和许可证均按声明数量调度，不绑定核心，也不代替厂商授权。只有都声明同一规范化工作目录互斥或同名互斥锁的任务才相互排斥。原有批内限制仍生效。等待计入排队时限，不保证先到先执行。
- `requires_env` 要求继承或任务指定的环境变量非空。`inputs` 声明 `cwd` 内已存在的相对文件路径列表，也可指定路径到小写 SHA-256 的映射。`validate` 返回指纹，指纹参与批次去重，启动前再次校验。排队期间输入变化会得到 `input_changed`。用 `recover` 查看登记的指纹，改动后用新批次 ID。预检单独受 `check_timeout` 及排队期限限制。第一阶段只记录和校验输入，不冻结文件、不缓存结果、不跳过执行。
- `ltr cancel BATCH TASK --grace 15` 为运行中的任务创建 `LTR_CANCEL_FILE` 指向的文件。应用检测到后可向声明的全新 `LTR_CHECKPOINT` 路径保存进度并退出。用 `recover` 查看 `graceful_exit`、`checkpoint` 的大小和 SHA-256 或 `checkpoint_error`。手动恢复前仍要验证应用格式。取消会阻止下游启动。宽限期与执行超时取较早者，后续取消可缩短宽限期。默认 0 立即取消，排队中和检查中的任务没有宽限期。

## 崩溃恢复与安全边界

每个批次的监督进程都会**先把结果写进 SQLite 提交事务，再触发本地 Win32 事件**；等待端同时每 2 秒在本地复核一次，不怕丢信号也不怕监督器暴毙。运行 `ltr --home` 可查看状态根目录（可用 `$env:LTR_HOME='D:\TaskState'` 指定其他私有绝对路径），日志放在 `b-BATCH/t-ID/stdout.log` 和 `stderr.log`。

| 你看到的信号 | 它能证明什么 |
|---|---|
| 退出码 + 资源统计 | 根进程已退且进程树清理完成（未启动的任务无退出码）。 |
| 终态 + `ended` | 完成记录已落盘提交（时间戳包含清理和产物校验）。 |
| Win32 事件 | 只是一次非持久化的本地提醒。 |
| `received` / `consumed` | 分别记录首次通过 `wait_any`、`run` 或 `collect` 登记取件和通过 `collect` 或 `run` 提交确认；不代表外部业务动作已完成。 |

1. **客户端断了？** 先 `ltr recover BATCH`，还在跑就接着 `ltr wait_any BATCH`（或 `ltr run BATCH`）。
2. **监督器意外退了？** Windows 会通过 `KILL_ON_JOB_CLOSE` 自动回收进程树，下次查询把未完成项标成 `interrupted`。如果 PID 查询被拒，新版会用监督器持有的文件锁独立核验；旧版无锁证据时标 `owner_unverified`。碰到 `cleanup_error` 或 `owner_unverified`，务必先核对进程和外部副作用再决定是否重试。
3. **删库注意：** 删除状态库会连带删掉防重记录。

> **安全边界：** `ltr` 直接继承你当前账户的权限和环境变量。Job Object 管的是资源与进程生命周期，**不是**恶意代码沙箱。请只运行你信任并授权的计划，别把明文密钥写进 JSON，也永远把任务日志当成不可信数据——不要把原始日志直接拼进给 AI 的指令里。

## 检查、升级与卸载

先结束或取消在途批次，再在源码目录按需跑**其中一条**（自定义过安装路径就带上原来的 `--root`；升级时在新版本源码目录运行 `install`）：

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

卸载会清掉受管程序、`ltr` 入口、用户 `PATH` 项和 Skill 联接，同时**保留你的任务状态记录和安装标记**，完全干净、没有计划任务也没有系统服务。操作完重启终端和 Codex 即可。如果新终端找不到 `ltr`，检查 `Get-Command ltr -All` 或直接调用 `bin\ltr.cmd`。（若 Python 装在用户目录外的非 ASCII 路径且没有 Windows 短路径，请改用纯 ASCII 路径下的 Python 安装。）

在仓库目录随时可以跑真进程测试套件：

```powershell
python -B -m unittest -v test_runner test_install
```

反馈问题时请附上 Windows、Python、Codex 与 `ltr` 版本、最小复现计划和观察到的任务状态（记得脱敏私人路径和日志）。

[提 Issue 或分享你的用法](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)
