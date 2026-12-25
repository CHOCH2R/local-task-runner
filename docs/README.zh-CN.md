# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/local-task-runner/blob/main/README.md) · **简体中文** · [हिन्दी](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md)

**别再让 AI Agent 隔几秒轮询一次长命令、白白烧光上下文 Token 了。**  
在 Windows 上一次性甩出一批构建、测试或仿真任务——谁先跑完就先处理谁，关掉终端也不丢状态、不漏进程。既能当独立的 `ltr` CLI 用，也能作为 Skill 交给 OpenAI Codex 自动调度。

**[下载 Windows 安装包 · v1.2.1](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.2.1/local-task-runner-1.2.1-windows.zip)** · [![CI](https://github.com/CHOCH2R/local-task-runner/actions/workflows/ci.yml/badge.svg)](https://github.com/CHOCH2R/local-task-runner/actions/workflows/ci.yml) · [发行说明](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [实测与对照记录](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [MIT 许可](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![两项任务同时启动，quick 约一秒后完成，slow 继续运行到第五秒](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

## 为什么要造这个轮子？

只要你在 Windows 上用 AI 编程助手跑过耗时的编译、FPGA 综合布线、大规模单测或仿真实验，大概率都踩过这两个坑：

1. **轮询税太重。** 终端超时时间一到就把控制权交还模型，模型为了问一句“跑完没？”反复重发整段上下文，Token 蹭蹭掉。
2. **终端一断全变黑盒。** 会话断连或者误关窗口后，根本不知道哪个子任务跑完了、后台还有没有僵尸进程、重跑会不会把产物搞乱。

`ltr` 用的是最朴素但最稳的方案：**每个批次起一个跑完即退的轻量 Python 监督进程，靠 Windows Job Object 锁死整棵进程树，靠 SQLite 持久化状态。** 无常驻服务、无网络端口、零第三方依赖、不需要管理员权限，也不用任何额外 API Key。

> **说句实在话：** 如果你只想死等单个进程，原生 PowerShell 也能做到——在我们的[本机对照实验](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md)里，两者跑同一套 14 项测试，等待期间都录得 0 次模型计量响应。`ltr` 真正值回票价的地方在于**多任务依赖编排、`wait_any` 先到先得、换个终端直接续命、防重复提交，以及干干净净的进程树回收**。另外也要明确边界：Skill 能在宿主允许时把等待收敛进一次长工具调用，但一轮对话结束后，它无法隔空唤醒闲置的 Codex 线程。

## 30 秒安装（仅当前用户）

需要 **64 位 Windows 10/11**、**64 位 CPython 3.11+**（`py -3` 或 `python.exe`）以及本地 NTFS 目录。推荐用常驻的 Python 安装，具体任务仍然可以跑各自的虚拟环境。

1. 下载并解压 [v1.2.1 Windows ZIP](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.2.1/local-task-runner-1.2.1-windows.zip)，在普通用户账户下双击 **`install.cmd`**。
2. 彻底重启终端和 Codex，新开一个 PowerShell 验一下：
   ```powershell
   ltr --version
   ltr --home
   ```
3. 打开任意受信任的项目，在 Codex 里敲 `$local-task-runner`（或者让 Codex 按场景自动触发 [Skill](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md)）。

习惯用 Git？一条 PowerShell 命令搞定：

```powershell
git clone --depth 1 --branch v1.2.1 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

默认装在 `%LOCALAPPDATA%\local-task-runner`，只往当前用户的 `PATH` 追加专用 `bin` 目录，并在 [Codex 用户 Skill 目录](https://developers.openai.com/codex/skills/) 创建一个 NTFS 目录联接。绝不碰系统 `PATH`、`AGENTS.md` 或 `config.toml`；遇到同名 Skill、已有 `ltr` 命令或非本工具托管目录也会主动停下，绝不硬覆盖。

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

每条命令都返回单行紧凑 JSON，方便脚本和 Agent 直接解析。如果直接从源码目录跑，把 `ltr` 换成 `python -B runner.py`（注意源码版默认状态库在仓库 `.ltr`，安装版在安装目录的 `state`）。


### 一条龙整批运行与续接

大多数时候，直接用 `ltr run` 就够了：

```powershell
ltr run demo-3 example.json
ltr summary demo-3
ltr run demo-3
```

第一条一次提交、等所有分支跑完、原子收单并打印汇总 JSON；客户端断了就用 `ltr summary` 看一眼全局进度，再跑不带计划文件的 `ltr run demo-3` 接回原批次（不传计划文件绝不会误启动新任务）。每批只留一个消费者来收单。

| 命令 | 说明 |
|---|---|
| `ltr run BATCH [FILE] [--timeout 秒] [--results]` | 提交或接回原批次，跑完并统一收单。全部成功退出码为 `0`；存在终态失败或请求出错为 `1`；等待超时或无法核实监督进程且仍有在途任务为 `3`（后台继续跑）。 |
| `ltr summary BATCH [--results]` | 只读拍快照，不消费结果；同样会检测监督进程是否意外死亡。 |

摘要包含各状态计数、最多各 8 条在途/失败任务线索、日志路径、截断与临时目录残留计数，以及总 CPU 时间、单作业峰值内存和从批次登记算起的墙上时间（旧版批次墙时为 `null`）。`collected_now` 记录本次新确认的条数（包含失败项）。想看全量字段随时 `ltr recover`。

### 可选的结构化结果校验（`result`）

如果任务本身会产出一份机器可读的 JSON 报告，在任务配置里加上 `"result": "result.json"`，`ltr` 会在任务退出后自动做严格校验并固化快照。比如任务同时声明了 `"artifacts": {"out/report.json": null}`，报告可以长这样：

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

- 只有 `status`（`"success"`）是必填项。路径必须是 `cwd` 内唯一、无链接、启动前不存在的相对路径（已有旧文件会直接拦住启动）。
- 上限 64 KiB，`metrics`（有限数值）和 `checks`（必须全为 `true`）各最多 128 项，键名限 1–64 个字母、数字、`_`、`.` 或 `-`。重复键、未知字段、检查失败或未在 `artifacts` 里声明的产物名都会判 `invalid_result` 并阻断下游。
- 计划里声明的 `artifacts` 依然单独校验。校验通过的快照只会在显式加 `--results` 时随 `run` / `summary` 返回，仅在允许披露的上下文中开启。

### 逐事件精细控制

需要“每完一个就做一次决策”时，用下面这组底层原语：

| 命令 | 说明 |
|---|---|
| `ltr submit BATCH FILE [--wait]` | 启动批次并返回监督器 PID；加 `--wait` 阻塞到首组结果。批次 ID 与规范化计划强绑定，同名异参直接拒绝。 |
| `ltr wait_any BATCH [ID ...]` | 等待指定任务里的任意一个完成；不填 ID 则等整个批次。 |
| `ltr collect BATCH ID [ID ...]` | 原子确认已结束的任务。同一个 ID 只有首次确认得到 `new:true`，重复调用仍可查看结果。 |
| `ltr cancel BATCH (ID ... \| --all)` | 请求取消排队或运行中的任务（`--all` 取消整批在途任务）；继续等待以确认最终状态。 |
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
- **超时与进程树回收：** 默认超时 `86400` 秒。根进程退出、超时或取消时，Windows 会一锅端掉所有子孙进程——请确保根进程自己等完需要的子进程，如果程序需要写检查点，优先走应用自带的优雅停机。
- **产物校验（`artifacts`）：** 键为 `cwd` 内相对路径。填 `null` 要求非空普通文件；填 64 位小写 SHA-256 则精确校验内容（允许显式校验 0 字节标记文件）。失败记 `invalid_artifact`。尽量用新路径，避免把旧文件当成本轮产物。
- **日志管理（`log_mb` / `log_overflow`）：** 每路日志默认上限 `16` MiB。默认 `truncate` 模式下会继续抽干管道不阻塞程序，在上限内保留开头、标注省略字节数的拼接分隔行和最后 64 KiB，终态附带 `stdout_log`、`stdout_bytes`、`stdout_truncated`（`stderr` 同理）。若希望日志一超标就立刻杀掉任务，把 `log_overflow` 设为 `terminate`（终态为 `log_limit`）。
- **磁盘保护：** 约每秒检查一次状态盘和工作盘剩余空间，低于 `reserve_mb`（默认 `256` MiB）即停止受影响任务。

## 崩溃恢复与安全边界

每个批次的监督进程都会**先把结果写进 SQLite 提交事务，再触发本地 Win32 事件**；等待端同时每 2 秒在本地复核一次，不怕丢信号也不怕监督器暴毙。运行 `ltr --home` 可查看状态根目录（可用 `$env:LTR_HOME='D:\TaskState'` 指定其他私有绝对路径），日志放在 `b-BATCH/t-ID/stdout.log` 和 `stderr.log`。

| 你看到的信号 | 它能证明什么 |
|---|---|
| 退出码 + 资源统计 | 根进程已退且进程树清理完成（未启动的任务无退出码）。 |
| 终态 + `ended` | 完成记录已落盘提交（时间戳包含清理和产物校验）。 |
| Win32 事件 | 只是一次非持久化的本地提醒。 |
| `received` / `consumed` | 分别记录等待端首次读取和 `collect` 提交确认；不代表外部业务动作已完成。 |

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
