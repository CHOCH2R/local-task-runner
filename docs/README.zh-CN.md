# Local Task Runner for Codex

[English](https://github.com/CHOCH2R/local-task-runner/blob/main/README.md) · **简体中文** · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md) · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md)

在 Windows 上让 Codex 等待本地构建、仿真和实验。一次提交多个任务，谁先完成就处理谁。任务的输出和状态保存在磁盘上，关闭等待窗口后也能取回结果。

**[下载 Windows 安装包 · v1.1.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.1.0/local-task-runner-1.1.0-windows.zip)** · [发行说明](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [验证记录](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [MIT](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![两项任务同时启动，quick 约一秒后完成，slow 继续运行到第五秒](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

**什么时候值得用？** 如果只要等一个进程，PowerShell 已经能做到。我们在本机用两种方式跑了同样的 14 个测试，运行期间均未记录到模型计量响应。使用 `ltr` 时，首个终端退出后，第二个终端找回了仍在运行的任务。重提同一批次后，两个任务的 PID 都没有改变。[查看对照过程](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md)。

**每个批次由一个独立 Python 进程监管，结束后自行退出。** 使用 Windows Job Object 和 SQLite，无需额外的模型、服务、网络端口或第三方 Python 包。客户端需要保持工具调用，结束模型轮次后不会自行唤醒闲置对话。

## 一键安装到当前用户

适用于 64 位 Windows 10/11、64 位 CPython 3.11+、本地 NTFS 目录。需要可用的 `py -3` 或 `python.exe`。推荐使用常驻的 Python 安装。任务可以单独使用自己的虚拟环境。

1. 下载 [v1.1.0 Windows ZIP](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.1.0/local-task-runner-1.1.0-windows.zip)，解压到本地，双击 **install.cmd**。请在普通用户账户下执行。
2. 完全退出并重新打开终端和 Codex。新开 PowerShell，执行 `ltr --version` 和 `ltr --home`。可从任意工作目录调用。
3. 在任意受信任的项目中新建 Codex 会话，输入 `$local-task-runner`。也可以让 Codex 按任务自动选择 [Skill](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md)。

已安装 Git 和 Python 的用户也可在 PowerShell 运行一行命令。

```powershell
git clone --depth 1 --branch v1.1.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

默认安装在 `%LOCALAPPDATA%\local-task-runner`。安装器只给当前用户的 PATH 追加专用 bin 目录，在 [Codex 用户 Skill 目录](https://developers.openai.com/codex/skills/) 创建指向安装目录的 NTFS 目录联接。不会修改 AGENTS.md、config.toml、系统 PATH 或其他人的配置。已有同名 Skill、其他 ltr 命令或非本工具管理的目录会阻止安装。

如需指定盘符，**首次安装时**在源码目录使用以下命令，每次检查、升级、卸载时传入相同的 `--root`。选一个新的、仅本人可管理的独立子目录，避开仓库、共享目录和虚拟环境。路径中不要包含分号或百分号。

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## 第一次运行

在解压的源码目录执行。安装版还会在安装目录的 `app` 下放置 `example.json`。运行其他项目时，使用计划文件的绝对路径或相对当前目录的路径。

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

quick 约 1 秒完成，slow 约 5 秒。已同时完成时，第一次等待会返回两项。同一计划重复提交会返回 `duplicate:true`。要重新运行示例，换一个新的批次 ID。不同项目共享一个状态库根目录，请用项目名前缀区分批次。

**在 Codex 里直接说**

> 用 $local-task-runner 跑 example.json，批次 demo-2。谁先完成就处理谁，检查并确认结果后继续等其余任务，不要反复查进度。

普通 shell 也可以保持长调用。Skill 包含 functions.exec 的单次等待示例，在工具内部处理 shell 的分段返回。外层工具到期或客户端强制终止时仍可能需要模型参与。宿主无法持续等待时保留批次 ID，之后用 recover 查看。客户端、工作区权限和沙箱可能限制跨目录访问，工具不会扩大权限。

## 命令

以下命令均以 `ltr` 开头。使用源码时以 `python -B runner.py` 替代，注意源码和安装版默认状态目录不同。计划文件为 UTF-8 JSON，用 `-` 读取标准输入。正常返回一行 JSON。CLI 退出码 0 表示请求已处理，任务是否成功看每项 `state`。

| 命令 | 行为 |
|---|---|
| `submit BATCH FILE [--wait]` | 提交后立即返回监督器 PID，加 `--wait` 时阻塞到首组事件。批次 ID 与规范化计划绑定，同名异参会报错。 |
| `wait_any BATCH [ID ...]` | 在一个批次中等待任意指定任务。省略 ID 时等整个批次中的任意任务。默认合并 200 ms 内到达的结果。 |
| `collect BATCH ID [ID ...]` | 原子确认已经结束的任务，返回结果。每个 ID 只有首次确认时得到 `new:true`。重复调用也能查看结果。 |
| `cancel BATCH ID [ID ...]` | 请求取消排队或运行中的任务。返回的是请求状态，继续等待以确认终态。已在校验产物的进程已结束。 |
| `recover BATCH [ID ...]` | 返回当前状态和历史结果，不消费。已结束项按结束时间在前，其余按提交顺序。 |

两种等待方式都接受 `--timeout 秒数` 和 `--merge-ms 毫秒数`。等待超时时返回 `timed_out:true`，后台任务继续。已全部消费时返回 `drained:true`。只要尚未 collect，下一次等待仍会交付同一结果。批次 ID 和任务 ID 用 1 到 64 位小写字母、数字、下划线、短横线，开头用字母或数字。

## 计划与资源

完整示例见 [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)。下面展示常用字段。先声明依赖，后声明使用它的任务。下例假设当前目录有相应脚本。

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

- `argv` 直接启动可执行文件，参数按数组传递。用绝对路径可固定工具版本。PowerShell 脚本请显式调用 `pwsh.exe -NoProfile -File ...`。标准输入关闭。`cwd` 相对提交目录解析，默认是提交目录。带目录的相对程序路径（如 `./.venv/Scripts/python.exe`）相对任务 cwd 解析，裸程序名只查 PATH 中的绝对目录。仅安装 py 启动器时，可用 `py -3 -c "import sys; print(sys.executable)"` 查到绝对路径。
- 每批 1 至 256 项，默认并行 2 项，最多 32 项。仅当所有前置任务均为 `succeeded` 时才运行，否则为 `blocked`。设置 `decision_exit` 后，指定非零退出码产生 `needs_input`，依赖它的项会标记 `blocked`。取得决定并检查副作用后，用新批次显式提交允许继续的部分。其他非零退出码为 `failed`。
- 每批按配置预留内存，默认总量 4096 MiB，单任务默认取 2048 MiB 和批次总量中的较小值。为小预算并行任务显式设置单项上限。每个 Job Object 对整棵进程树限制提交内存。Windows 报告 Job 内存限制事件时，终态附带 `memory_limit_hit:true`。这是观察到的分配拒绝，程序可以捕获并继续，最终状态仍以退出码和产物为准。事件不保证送达，缺少字段不能排除内存不足。不同批次独立计量。
- `timeout` 默认 86400 秒，只计算任务执行时间。超时、取消、根进程退出时回收子孙进程。请让根进程等待其工作完成。SHA-256 校验在进程树退出之后进行。
- `artifacts` 的键是工作目录内相对路径，值为 null 时只检查非空普通文件，或填 64 位小写 SHA-256。显式给出空文件的 SHA-256 时允许零字节标记文件。校验失败为 `invalid_artifact`。避免复用旧产物，存在性检查无法证明文件由本轮创建。
- `log_mb` 默认每路日志最多 16 MiB，默认超限后继续读取管道，保留每路前段及最后 64 KiB，合计不超过限额。终态的 `stdout_log`、`stdout_bytes`、`stdout_truncated` 分别为路径、累计读取字节和截断标记，stderr 同理。截断日志在拼接处可能跨行或切开多字节字符。需要完整原始证据时让工具另写文件，或增大限额。设 `log_overflow` 为 `terminate` 可恢复旧版超限即终止的 `log_limit` 行为。
- 状态盘或对应工作盘可用空间低于 `reserve_mb`（默认 256 MiB）时停止受影响的任务。约每秒检查一次空间，无法硬限制第三方程序的任意文件写入。磁盘写满可能导致无法落盘。
- 工具继承当前权限和环境，适用于可信且已获准执行的命令。Job Object 负责资源与生命周期，无法隔离恶意程序。请勿提交来自不可信来源的计划或明文凭据。`env` 可覆盖每个任务的环境变量，键不区分大小写，值为字符串。三个保留键 TEMP、TMP、TMPDIR 指向任务独有的 `t-ID/tmp`。进程树退出后清理该临时目录，无法清理时标注 `temp_retained:true`。需要保存的产物须写到其他位置。外部程序自己的缓存和输出位置由其配置决定。

## 可靠性与恢复

用 `ltr --home` 查看状态目录。安装版位于安装目录的 `state`，源码版位于仓库的 `.ltr`。每个批次在 `b-BATCH/` 保存独立 SQLite 数据库、`supervisor.log` 和 `t-ID/stdout.log`、`t-ID/stderr.log`。可在调用前用 `$env:LTR_HOME='D:\TaskState'` 指定另一个专用目录的绝对路径。保持路径不变，限制目录访问权限。原始输出可能包含敏感信息和恶意指令，默认结果不含日志。不要把日志拼入唤醒消息。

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
3. 若 PID 查询被拒绝，新版用监督器持有的文件锁独立核验。旧版没有锁证据时，recover 会标记 `owner_unverified`，请以原提交账户核查。不可据此推断任务已经停止。
4. `cleanup_error` 表示未能确认进程树和管道完成回收。先核对进程身份、资源占用与外部产物，再决定是否重试。取消和超时会直接终止仍在执行的进程树。程序需要保存检查点时，优先使用程序自己的正常停止机制。退出已被观察到时，后到的取消请求不覆盖实际退出结果。
5. 磁盘耗尽时先释放空间，保留状态库再恢复。数据库损坏或状态不确定时停止自动重试。删除状态库会同时删除防重依据。

## 检查、升级与卸载

在源码目录中运行。安装到了自定义目录时，下面每条管理命令都要追加 `--root "你的安装路径"`。

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

分别用于核验、更新、卸载。检查会核对安装文件摘要、用户 PATH、Skill 目标和启动器。需要升级时从新版本源码重新安装。操作前先完成或取消在途批次，勿同时运行多个安装器。安装器会拒绝覆盖校验不符的文件。启动器不改终端代码页。Python 路径含非 ASCII 字符时，优先使用用户目录变量或 Windows 短路径。若两者不可用，需从纯 ASCII 路径下的解释器安装。

卸载会移除受管程序、专用命令入口和 Skill 联接，保留任务状态、安装标记和用户文件。重开终端和 Codex 以刷新环境。确认不需要结果和防重记录后，可手动删除专用目录。没有计划任务、常驻服务或系统级安装。

- 找不到 ltr 时，先在新终端执行 `Get-Command ltr -All`，检查是否打开了旧终端的子窗口。可直接调用安装目录的 `bin\ltr.cmd`。
- 无法发现 Skill 时，检查 Codex 是否使用同一个 Windows 账户及项目是否限制 Skill。查看用户的 `.agents\skills\local-task-runner` 联接目标，避免手动复制出重名项。
- 若要使用其他解释器，在任务 argv 首项指定其绝对路径。不要把任务脚本的参数直接拼成 shell 命令。传给 ltr 的批次名和计划路径应由调用者控制。脚本含中文时优先传 UTF-8 文件，避免 Windows PowerShell 5.1 管道转码。

在仓库目录运行 `python -B -m unittest -v test_runner test_install`，使用真实 Windows 子进程和独立临时目录。安装测试使用临时 HKCU 子键和独立 Skill 路径，不改用户 PATH。详见 [验证记录](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md)。MIT 许可。

[报告问题或分享使用场景](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)
