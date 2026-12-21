# 本机验证记录

2026-12-21，Windows x64，Python 3.11.9，Codex CLI 0.178.0，Desktop 26.1215.5372.0。以下是一次本机实测，不能直接外推到其他版本、主机或订阅额度。

## 等待期间的模型调用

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

`python -B -m unittest -v test_runner` 的 8 项集成测试全部通过，涵盖并发重复提交、异参冲突、无监听者时完成、重复交付和并发确认、等待端被终止、监督器被终止、超时取消、子孙清理、依赖失败、产物缺失和摘要不符、人工决策、磁盘和日志限制、内存硬限制与排队、乱序和短时合并。没有模拟进程、真实凭据或生产工作负载。

## 原生唤醒边界

使用独立 E 盘 CODEX_HOME 和 CODEX_SQLITE_HOME。仅向通过官方 app-server 新建的测试线程发送固定测试文本，未接入生产会话。隔离环境未登录，首轮请求收到 HTTP 401，未获得成功的模型响应。首轮结束并关闭该测试服务器后，使用该线程的 UUID 调用 `codex queue --resume`。

- 入队命令退出码 0，有消息 ID，同时明确警告缺少可用的本地 daemon 或指定服务器。
- 测试会话只有最初一次任务启动记录。没有证据证明目标端接收消息、恢复新一轮或消费结果。
- 尚未验证已登录且具备守护进程时的端到端唤醒，也没有假定 Desktop 与 CLI 共享服务。发布版保留阻塞等待，未内置自动发信或 UI 驱动。

参考 [Codex CLI 命令说明](https://learn.chatgpt.com/docs/developer-commands?surface=cli#cli-codex-queue)、[MCP 超时设置](https://developers.openai.com/codex/mcp/)、[Windows 创建进程属性](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-updateprocthreadattribute)和 [codex-long-jobs](https://github.com/zycdev/codex-long-jobs)。相关上游讨论涵盖[后台事件](https://github.com/openai/codex/issues/32188)、[用量问题](https://github.com/openai/codex/issues/45974)、[空闲线程](https://github.com/openai/codex/issues/33712)、[事件监视](https://github.com/openai/codex/issues/29922)、[消息来源](https://github.com/openai/codex/issues/54991)和 [TUI 占用线程](https://github.com/openai/codex/issues/63991)。
