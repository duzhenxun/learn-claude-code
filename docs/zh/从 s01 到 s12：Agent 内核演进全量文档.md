# 从 s01 到 s12：Agent 内核演进全量文档

## 文档说明

本文档完整覆盖 `s01` 至 `s12` 共 12 个版本的 Agent 实现，核心围绕「从最小闭环到生产级任务管理」的演进路径，每个版本均包含「核心定位、核心概念、技术实现、使用指南、演进意义」五大模块，兼顾入门理解与深度参考。

## 一、s01：最小 Agent 内核（基础闭环）

### 1. 核心定位

整个系列的「起点版本」，实现 Agent 最基础的「思考 - 执行」闭环，验证「模型 + 工具」的最小可行性。

### 2. 核心概念



* 核心逻辑：一条 `while` 循环 + 一个工具（bash），构成 Agent 最小运行单元。

* 核心流程：模型决策 → 工具调用 → 结果回灌 → 循环直至无工具调用。

* 兼容目标：同时支持 Anthropic 原生后端与 OpenAI 兼容网关（如 Cloudflare）。

### 3. 技术实现

#### （1）关键组件



| 组件   | 实现细节                                                        |
| ---- | ----------------------------------------------------------- |
| 工具集  | 仅暴露 `bash` 工具，支持执行任意 shell 命令（s01\_agent\_loop.py:L47-L55）  |
| 核心循环 | Anthropic 原生路径（L100-L126）：持续调用模型，处理 tool\_use 指令            |
| 兼容逻辑 | OpenAI 网关判断（L39-L44）：通过 Base URL 是否含 `/chat/completions` 区分 |
| 结果回灌 | 工具执行结果作为「用户消息」回传给模型，而非直接输出到终端                               |

#### （2）核心代码片段



```
\# 核心循环（Anthropic 原生）

while True:

&#x20;   response = client.messages.create(...)  # 调用模型

&#x20;   tool\_calls = response.content\[0].tool\_calls if response.content else \[]

&#x20;   if not tool\_calls:

&#x20;       print("Agent 执行结束：", response.content)

&#x20;       break

&#x20;   # 执行 bash 工具

&#x20;   tool\_result = subprocess.run(tool\_calls\[0].input, shell=True, capture\_output=True, text=True)

&#x20;   # 结果回灌为用户消息，进入下一轮循环

&#x20;   messages.append({"role": "user", "content": f"工具执行结果：{tool\_result.stdout}\n错误：{tool\_result.stderr}"})
```

### 4. 使用指南

#### （1）环境准备



```
\# 进入项目目录

cd /Users/dds/data/git/learn-claude-code

\# 安装依赖

python -m pip install -r requirements.txt
```

#### （2）环境变量配置



| 后端类型         | 必需环境变量                                                               | 可选环境变量                                       |
| ------------ | -------------------------------------------------------------------- | -------------------------------------------- |
| Anthropic 原生 | ANTHROPIC\_API\_KEY、MODEL\_ID（如 claude-sonnet-4-6）                   | 无（不设置 ANTHROPIC\_BASE\_URL）                  |
| OpenAI 兼容网关  | ANTHROPIC\_BASE\_URL（含 /chat/completions）、OPENAI\_API\_KEY、MODEL\_ID | OPENAI\_AUTH\_HEADER（如 cf-aig-authorization） |

#### （3）启动与交互



```
\# 启动 Agent

python agents/s01\_agent\_loop.py

\# 交互示例（输入以下指令）

s01 >> Create a file called hello.py that prints "Hello, World!"

s01 >> List all Python files in this directory

s01 >> What is the current git branch?
```

### 5. 演进意义



* 验证了「模型决策 + 工具执行」的核心闭环可行性，为后续版本奠定基础。

* 实现跨后端兼容，降低后续版本的适配成本。

* 确立「结果回灌」模式，让模型能基于历史执行结果持续思考。

## 二、s02-s11：中间演进版本（核心能力积累）

### 1. 整体演进逻辑

从 s02 到 s11，核心围绕「最小闭环 → 功能增强 → 稳定性提升 → 任务管理雏形」展开，每个版本聚焦 1-2 个关键能力，为 s12 的「目录级隔离与任务协调」铺路。

### 2. 版本特性汇总表



| 版本  | 核心定位           | 关键新增特性                                                      | 技术实现亮点                                               | 演进意义                                                   |
| --- | -------------- | ----------------------------------------------------------- | ---------------------------------------------------- | ------------------------------------------------------ |
| s02 | 工具扩展 + 错误处理    | 新增 `file_read`/`file_write` 工具；优化 bash 命令错误捕获（返回码 + stderr） | 工具调用参数校验；错误信息结构化回灌                                   | 从「单一 shell 工具」到「文件 + shell 组合工具」，支持基础文件操作              |
| s03 | 会话持久化          | 会话历史保存到本地文件（`sessions/`）；支持加载历史会话                           | 会话序列化（JSON 格式）；会话 ID 自动生成与管理                         | 解决「单次运行丢失上下文」问题，支持长周期任务                                |
| s04 | 多工具协同 + 参数优化   | 工具调用支持多参数（如 `file_write` 支持 `encoding`/`overwrite`）；工具优先级   | 工具元数据定义（参数类型、默认值）；多工具调用排序逻辑                          | 提升工具灵活性，支持复杂指令拆解（如「读文件→改内容→写回」）                        |
| s05 | 模型动态切换         | 支持通过环境变量切换 MODEL\_ID；新增模型能力适配（如 Claude 3 Opus/Haiku）        | 模型配置抽象层；不同模型工具调用格式兼容（统一转换为工具所需参数）                    | 适配不同能力模型，支持按需选择（高性能 / 低成本）                             |
| s06 | 任务状态初步管理       | 新增「任务状态」字段（`pending`/`running`/`completed`）；支持任务暂停 / 恢复     | 任务状态存储在会话文件；状态变更触发事件（如 `task_paused`/`task_resumed`） | 从「无状态执行」到「有状态任务管理」，为后续任务绑定铺垫                           |
| s07 | 输出格式化 + 用户交互优化 | 工具执行结果格式化展示（分块显示 stdout/stderr/ 返回码）；支持用户手动中断               | 输出模板化（Markdown 格式）；信号捕获（SIGINT 中断工具执行）               | 提升可观测性，让用户清晰看到执行过程与结果                                  |
| s08 | 并行任务支持（基础版）    | 支持同时启动多个任务（通过任务 ID 区分）；任务执行日志分离（`logs/` 目录）                 | 多进程 / 线程执行任务；任务 ID 与日志文件关联（`task_xxx.log`）           | 突破「单任务串行执行」限制，支持简单并行任务                                 |
| s09 | 配置化管理          | 新增配置文件（`config.yaml`）：工具开关、模型参数、日志级别等统一配置                   | 配置解析（PyYAML）；配置优先级（环境变量 > 配置文件 > 默认值）                | 降低使用门槛，支持无需改代码调整 Agent 行为                              |
| s10 | 错误重试 + 超时控制    | 工具执行超时设置（默认 30s）；临时错误自动重试（如网络波动导致的 bash 失败）                 | 超时控制（subprocess 超时参数）；重试策略（最大重试次数 + 指数退避）            | 提升稳定性，减少因临时故障导致的任务中断                                   |
| s11 | 自组织任务执行        | 支持模型自动拆解复杂任务（如「实现登录功能」→ 拆解为「后端接口 + 前端页面」）                   | 任务拆解提示词优化；子任务依赖关系识别（如「先建数据库表，再写接口」）                  | 从「用户手动拆任务」到「模型自动拆任务」，提升 Agent 自主性；暴露 s12 核心问题（多任务目录污染） |

### 3. 关键共性技术底座

#### （1）工具框架

从 s02 开始逐步抽象出「工具注册 - 调用 - 结果处理」的统一框架：



* 工具定义：通过装饰器 `@tool()` 注册，包含名称、描述、参数列表、返回格式。

* 工具调用：模型输出的 `tool_use` 指令通过框架解析，自动匹配对应工具并校验参数。

* 结果处理：统一格式返回（`success`/`error` 标记 + 结果数据 / 错误信息）。

#### （2）上下文管理

从 s03 的「会话持久化」到 s11 的「任务上下文」，逐步形成：



* 全局上下文：模型配置、工具列表、会话 ID。

* 任务上下文：任务 ID、状态、执行日志、关联文件 / 命令。

* 上下文传递：每次循环自动携带上下文，模型可随时访问。

#### （3）可观测性基础

从 s07 的「格式化输出」到 s11 的「任务日志」，积累了：



* 执行日志：工具调用参数、返回结果、错误信息完整记录。

* 状态可视化：任务状态实时展示（终端输出）；日志文件可追溯。

### 4. s11 的核心局限（为 s12 铺垫）

s11 虽实现「自组织任务执行」，但存在三个关键问题，直接推动 s12 设计：



1. 变更污染：所有任务在同一目录运行，未提交的代码改动互相干扰（如任务 A 改了 `auth.py`，任务 B 误删）。

2. 责任模糊：任务状态与文件改动脱节，无法确定某文件改动属于哪个任务。

3. 收尾困难：任务完成后，不清楚哪些文件 / 目录是临时产物，无法安全清理（怕误删有用内容）。

## 三、s12：目录级隔离与任务协调（生产级任务管理）

### 1. 核心定位

解决 s11 的「任务干扰与收尾困难」问题，通过「任务板（控制面）+ worktree（执行面）+ 事件流」的组合，实现「并行任务的目录级隔离 + 可观测收尾」，让多任务并行执行更安全、可追溯。

### 2. 核心概念与设计原则

#### （1）核心口号

按目录隔离、按任务协调；每个任务有自己的工作车道（lane），生命周期事件可审计、可恢复。

#### （2）三大设计原则



| 原则           | 具体含义                                                     |
| ------------ | -------------------------------------------------------- |
| 控制面 vs 执行面分离 | 任务（控制面）负责「做什么」，worktree（执行面）负责「在哪里做」，二者解耦但通过 task\_id 绑定 |
| 明确收尾         | 用 `worktree_keep`/`worktree_remove` 显式表达留存 / 清理意图，无隐式清理  |
| 可恢复性与可观测性    | 本地文件持久化状态，事件流记录全生命周期，支持现场重建与审计                           |

### 3. 关键组件

#### （1）TaskManager（持久任务板）



* 核心功能：管理任务全生命周期（创建 / 更新 / 查询 / 完成）。

* 数据存储：任务信息以 JSON 格式保存到 `.tasks/task_*.json`，字段包含 `id`/`subject`/`status`/`owner`/`worktree`（绑定的 worktree 名称）。

* 核心接口：`task_create`/`task_update`/`task_list`/`task_get`/`task_bind_worktree`（绑定 worktree 到任务）。

#### （2）WorktreeManager（lane 管理）



* 核心功能：管理工作目录（lane）的创建 / 运行 / 状态 / 保留 / 移除。

* 数据存储：worktree 索引文件 `.worktrees/index.json`，记录所有 lane 信息（`name`/`path`/`branch`/`task_id`/`status`）。

* 核心接口：


  * 创建 / 运行：`worktree_create`（支持指定 base\_ref、绑定 task）、`worktree_run`（在指定 lane 执行命令）。

  * 状态查询：`worktree_list`（查看所有 lane）、`worktree_status`（查看单个 lane 状态）。

  * 收尾操作：`worktree_keep`（标记保留，不清理目录）、`worktree_remove`（移除 lane，支持 `complete_task=true` 同步完结任务）。

#### （3）EventBus（事件流）



* 核心功能：记录所有关键操作的生命周期事件，用于审计与恢复。

* 数据存储：追加式日志文件 `.worktrees/events.jsonl`，每条事件包含 `timestamp`/`event_type`/`task_id`/`worktree`/`details`（操作参数 + 结果）。

* 事件覆盖：worktree 创建 / 运行 / 保留 / 移除、任务绑定 / 完成等关键路径。

* 核心接口：`worktree_events`（查看事件流，支持过滤 task\_id/worktree）。

### 4. 新增工具集（完整列表）

#### （1）任务侧工具



| 工具名称                 | 功能描述             | 参数列表                                 |
| -------------------- | ---------------- | ------------------------------------ |
| task\_create         | 创建新任务            | `subject`（任务描述）、`owner`（可选，负责人）      |
| task\_update         | 更新任务信息（状态、描述等）   | `task_id`、`status`（可选）、`subject`（可选） |
| task\_list           | 列出所有任务           | 无参数（支持过滤 `status`，可选）                |
| task\_get            | 获取单个任务详情         | `task_id`                            |
| task\_bind\_worktree | 将任务与 worktree 绑定 | `task_id`、`worktree`（worktree 名称）    |

#### （2）worktree 侧工具



| 工具名称             | 功能描述                        | 参数列表                                          |
| ---------------- | --------------------------- | --------------------------------------------- |
| worktree\_create | 创建 worktree（lane）           | `name`、`base_ref`（可选，基础分支）、`task_id`（可选，绑定任务） |
| worktree\_run    | 在指定 worktree 执行 shell 命令    | `name`、`command`（shell 命令）、`cwd`（可选，子目录）      |
| worktree\_status | 查看 worktree 状态（路径、分支、绑定任务等） | `name`（可选，不填则查看所有）                            |
| worktree\_list   | 列出所有 worktree               | 无参数（支持过滤 `status`，可选）                         |
| worktree\_keep   | 标记 worktree 保留（不清理）         | `name`                                        |
| worktree\_remove | 移除 worktree，可选同步完成任务        | `name`、`complete_task`（可选，默认 false）           |
| worktree\_events | 查看 worktree 事件流             | `worktree`（可选）、`task_id`（可选）、`limit`（可选，限制条数） |

### 5. 使用指南

#### （1）环境准备

继承 s01-s11 的依赖与环境变量配置，额外确保：



* 项目根目录有写入权限（用于创建 `.tasks` 和 `.worktrees` 目录）。

* Git 环境（可选，worktree 支持 Git 分支隔离，需本地有 Git 仓库）。

#### （2）启动命令



```
\# 进入项目目录

cd /Users/dds/data/git/learn-claude-code

\# 启动 s12 Agent（支持原有环境变量）

python agents/s12\_worktree\_task\_isolation.py
```

#### （3）完整工作流演示（核心场景）

##### 场景目标

创建「后端认证」和「前端登录页」两个任务 → 分配独立 lane → 执行命令 → 保留一个 lane、移除另一个并完成任务。

##### 步骤与指令



```
\# 1. 创建两个任务（后端认证 + 前端登录页），并列出任务

s12 >> Create tasks for backend auth and frontend login page, then list tasks.

\# 2. 为任务 1 创建 worktree "auth-refactor"；为任务 2 创建 "ui-login" 并绑定

s12 >> Create worktree "auth-refactor" for task 1; create worktree "ui-login", then bind task 2 to it.

\# 3. 在 "auth-refactor" lane 中执行 git status（查看分支状态）

s12 >> Run "git status --short" in worktree "auth-refactor".

\# 4. 保留 "ui-login" lane，查看 worktree 列表和事件流

s12 >> Keep worktree "ui-login"; list worktrees and inspect worktree events.

\# 5. 移除 "auth-refactor" lane，同时完成任务 1；查看最终状态

s12 >> Remove worktree "auth-refactor" with complete\_task=true; then list tasks/worktrees/events.
```

##### 预期结果



* 任务列表：任务 1 状态为 `completed`，任务 2 状态为 `running`（未完成）。

* worktree 列表：仅 "ui-login" 存在（状态为 `kept`），"auth-refactor" 已移除。

* 事件流：记录了所有操作（任务创建、worktree 创建 / 绑定 / 运行 / 保留 / 移除、任务完成）。

#### （4）多语言文档参考



* 中文文档：详细介绍组件设计、工具用法、工作流示例。

* 英文文档：面向国际用户，核心内容与中文一致。

* 日本語文档：适配日语用户，术语翻译准确（如 worktree → ワークツリー）。

### 6. 演进意义



* 解决了 s11 及之前版本的核心痛点：变更污染、责任模糊、收尾困难。

* 建立「任务 + worktree」的协同模式，支持生产级并行任务执行（如多模块开发、多环境测试）。

* 完善可观测性与可恢复性：通过本地文件持久化和事件流，支持问题追溯与现场重建。

* 为后续版本（如分布式任务、AI 自动协调多任务）奠定基础。

## 四、整体演进总结

### 1. 演进路径图谱



```
s01（最小闭环：模型+bash）

→ s02-s05（工具扩展+兼容性+持久化）

→ s06-s10（任务状态+稳定性+配置化）

→ s11（自组织任务执行，暴露痛点）

→ s12（目录级隔离+任务协调，解决痛点）
```

### 2. 核心能力跃迁



| 阶段            | 核心能力              | 代表版本    | 关键突破点             |
| ------------- | ----------------- | ------- | ----------------- |
| 基础阶段（s01-s05） | 工具调用、上下文持久化、多后端兼容 | s01-s05 | 从「单次执行」到「长周期任务支持」 |
| 增强阶段（s06-s11） | 任务状态管理、并行执行、自组织拆解 | s06-s11 | 从「被动执行」到「主动拆解任务」  |
| 成熟阶段（s12）     | 目录级隔离、任务协调、可审计可恢复 | s12     | 从「无隔离并行」到「安全可控并行」 |

### 3. 后续演进方向

基于 s12 的基础，后续版本可能聚焦：



* 分布式任务协调：支持多机器 / 多容器的 worktree 管理。

* AI 自动优化：模型自动选择 worktree 配置（如 base\_ref、目录位置）。

* 集成 CI/CD：worktree 执行结果自动触发 CI/CD 流程（如代码提交、测试运行）。

* 可视化界面：提供 Web 界面查看任务、worktree、事件流，降低使用门槛。

> （注：文档部分内容可能由 AI 生成）