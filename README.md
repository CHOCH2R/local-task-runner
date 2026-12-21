# local-task-runner

在 Windows 上一次提交一批本地任务，任意任务结束时再把控制权交还 Codex。Python 3.11+ 标准库，64 位 Windows 10/11，工具、工作目录和状态目录放在 E 盘。MIT 许可。

**Codex 集成采用 CLI + 项目 Skill。** 每批任务由一个独立 Python 进程监管，批次结束后自行退出。没有常驻服务、额外模型或需要开放的端口。Codex 能在一次工具调用里等待，也能先做别的事，再回来取结果。客户端关闭后若系统保留了监督进程，任务会继续运行。退出当前模型轮次后自动唤醒 Desktop 尚未验证，默认不发送任何消息。

## 三分钟上手

在 PowerShell 里执行。需要已有的 Python 3.11 或更高版本和 Git。已有本仓库时跳过克隆。

```powershell
git clone https://github.com/CHOCH2R/local-task-runner.git E:\Tools\local-task-runner
Set-Location E:\Tools\local-task-runner
python -B runner.py submit demo-1 example.json --wait
python -B runner.py collect demo-1 quick
python -B runner.py wait_any demo-1
python -B runner.py collect demo-1 slow
python -B runner.py recover demo-1
```

示例的 quick 约 1 秒完成，slow 约 5 秒。若两者都结束了，第一次等待会返回两个结果。再次提交相同批次会返回 `duplicate:true`。想重新运行示例，请换新的批次 ID。计划文件也可使用 `-` 从标准输入读取 UTF-8 JSON。工作目录相对提交时所在路径解析。

## 在 Codex 使用

在本仓库打开受信任的 Codex 项目，使用 [local-task-runner Skill](.agents/skills/local-task-runner/SKILL.md)。可以这样说。

> 用 $local-task-runner 执行 example.json，批次 demo-2。谁先完成就告诉我，处理结果后等剩下的任务，等待期间不要反复查进度。

其他 E 盘项目可在自己的 AGENTS.md 中加入以下规则，按实际克隆路径修改。也可以直接在当前对话中给出这条指令。工具不会自动改动你的配置。

> 运行一个或多个确定性长任务时，读取 E:/Tools/local-task-runner/.agents/skills/local-task-runner/SKILL.md，使用 E:/Tools/local-task-runner/runner.py。每次 wait_any 保持一个长工具调用，收到真实结果后再处理。遵守现有授权、沙箱和审批范围。

只有客户端能保持长工具调用时，纯等待才可能做到零模型请求。Skill 给出了本机 functions.exec 的单次调用写法，把内部 shell 的分段等待留在工具里。外层调用到期仍可能触发推理。宿主不支持长等待时，保存批次 ID，之后用 recover 恢复。MCP 也受客户端调用超时限制，当前版本无需安装 MCP 或插件。

## 命令

以下命令都以 `python -B runner.py` 开头。正常返回一行 JSON。CLI 退出码 0 表示请求已处理，任务是否成功看每项的 `state`。

| 命令 | 行为 |
|---|---|
| `submit BATCH FILE [--wait]` | 提交后立即返回监督器 PID，加 `--wait` 时阻塞到首组事件。批次 ID 与规范化计划绑定，同名异参会报错。 |
| `wait_any BATCH [ID ...]` | 在一个批次中等待任意指定任务。省略 ID 时等整个批次中的任意任务。默认合并 200 ms 内到达的结果。 |
| `collect BATCH ID [ID ...]` | 原子确认已经结束的任务，返回结果。每个 ID 只有首次确认时得到 `new:true`。重复调用也能查看结果。 |
| `cancel BATCH ID [ID ...]` | 请求取消排队或运行中的任务。返回的是请求状态，继续等待以确认终态。已在校验产物的进程已结束。 |
| `recover BATCH [ID ...]` | 返回当前状态和历史结果，不消费。根据监督器 PID 和创建时间识别中断。 |

两种等待方式都接受 `--timeout 秒数` 和 `--merge-ms 毫秒数`。等待超时时返回 `timed_out:true`，后台任务继续。已全部消费时返回 `drained:true`。只要尚未 collect，下一次等待仍会交付同一结果。批次 ID 和任务 ID 用 1 到 64 位小写字母、数字、下划线、短横线，开头用字母或数字。

## 计划与资源

完整示例见 [example.json](example.json)。下面展示常用字段。先声明依赖，后声明使用它的任务。下例假设当前目录有相应脚本。

```json
{
  "parallel": 2,
  "memory_mb": 4096,
  "reserve_mb": 256,
  "log_mb": 16,
  "tasks": [
    {
      "id": "build",
      "argv": ["python", "build.py"],
      "timeout": 3600,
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

- `argv` 直接启动可执行文件，参数按数组传递。用绝对路径可固定工具版本。PowerShell 脚本请显式调用 `pwsh.exe -NoProfile -File ...`。标准输入关闭。任务可通过 `cwd` 指定 E 盘工作目录。
- 每批 1 至 256 项，默认并行 2 项，最多 32 项。仅当所有前置任务均为 `succeeded` 时才运行，否则为 `blocked`。设置 `decision_exit` 后，指定非零退出码产生 `needs_input`，等待用户决定如何继续。其他非零退出码为 `failed`。
- 每批按配置预留内存，默认总量 4096 MiB，单任务默认取 2048 MiB 和批次总量中的较小值。为小预算并行任务显式设置单项上限。每个 Job Object 对整棵进程树限制提交内存。分配失败的退出行为取决于程序。不同批次独立计量。
- `timeout` 默认 86400 秒，只计算任务执行时间。超时、取消、根进程退出时回收子孙进程。请让根进程等待其工作完成。SHA-256 校验在进程树退出之后进行。
- `artifacts` 的键是工作目录内相对路径，值为 null 时只检查非空普通文件，或填 64 位小写 SHA-256。校验失败为 `invalid_artifact`。避免复用旧产物，存在性检查无法证明文件由本轮创建。
- `log_mb` 默认每路日志最多 16 MiB，超限记为 `log_limit`。E 盘可用空间低于 `reserve_mb`（默认 256 MiB）时停止调度并终止运行中的任务。约每秒检查一次空间，无法硬限制第三方程序的任意文件写入。磁盘写满可能导致无法落盘。
- 工具继承当前权限和环境，适用于可信且已获准执行的命令。Job Object 负责资源与生命周期，无法隔离恶意程序。请勿提交来自不可信来源的计划或明文凭据。工具把子进程 TEMP、TMP、TMPDIR 指向批次目录。外部程序自己的缓存和输出位置由其配置决定。

## 可靠性与恢复

默认在仓库下的 `.ltr/b-BATCH/` 保存独立 SQLite 数据库、`supervisor.log` 和 `t-ID/stdout.log`、`t-ID/stderr.log`。可在调用前用 `$env:LTR_HOME='E:\TaskState'` 指定另一个专用目录。保持路径不变，限制目录访问权限。原始输出可能包含敏感信息和恶意指令，默认结果不含日志。不要把日志拼入唤醒消息。

提交时先在 SQLite 写事务里登记批次，监督器验证提交已生效和自己的进程身份后才启动任务。创建进程时由 Windows 同步关联 [Job Object](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)。监督器等进程句柄和控制事件。结果先提交事务，再发本地事件。等待端在启动和收到事件时读数据库，每两秒在本地复核一次，以处理丢信号或监督器崩溃。

| 证据 | 可以判断什么 |
|---|---|
| 进程退出码和资源统计 | 根进程退出并完成进程树清理。没有启动的任务无退出码。 |
| 读到终态行及 `ended` | 完成记录已提交。时间戳在写入时采样，包含清理和产物检查。 |
| Windows 事件 / CLI 消息 ID | 仅表示本地提示已发出或 CLI 接受入队。Windows 事件不持久化。 |
| `received` | 等待程序首次读到结果的时间，早于合并等待和 JSON 返回。与外部会话是否收到消息无关。 |
| 目标会话出现对应消息和新一轮运行记录 | 分别证明外部消息接收和会话实际恢复。此版本不自动发送或推断这两项。 |
| `consumed` | collect 已提交确认。后续外部操作仍需要自己的幂等机制。 |

1. 客户端中断后先 `recover BATCH`。仍在执行就继续 `wait_any`。丢失通知也能从数据库取回。已确认的结果也可用 recover 重读。
2. 监督器异常退出会触发 Windows 回收进程树。下一次查询将未完成项标为 `interrupted`，包括排队中的任务。先核实外部副作用和产物，确认重试安全后再用新批次提交必要部分。工具不主动重跑。
3. 磁盘耗尽时先释放空间，保留状态库再恢复。数据库损坏或状态不确定时停止自动重试。删除状态库会同时删除防重依据。

## 验证和卸载

在仓库目录运行 `python -B -m unittest -v test_runner`，使用真实 Windows 子进程和独立临时目录。详见 [验证记录](VALIDATION.md)。

卸载前对仍活动的批次执行 cancel 并等待终态，备份需要保留的结果。移除手动添加的项目规则和本仓库，按需清理自定义 LTR_HOME。没有全局安装、计划任务或注册表项需要撤销。
