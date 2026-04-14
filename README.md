# Python Agent 从零搭建指南

这个项目已经为你落好了一个最小可运行的 Python Agent 骨架，它的目标是：

- 接收自然语言任务
- 调用大模型进行推理
- 通过本地工具读取代码、搜索代码、修改文件
- 在限定工作区内安全执行“分析代码、修改代码”类任务

如果你后面要继续扩展，可以在这个骨架上继续增加更多工具，比如执行测试、运行格式化、读取 Git diff、自动生成补丁等。

## 一、建议的搭建思路

搭建自己的代码 Agent，推荐按下面 5 层来设计：

1. `CLI 入口层`
   负责接收用户任务，比如“分析这个项目的 API 路由”或“修改 README 的某一段内容”。

2. `配置层`
   负责加载 `.env` 里的模型地址、API Key、模型名、最大步数、工作区路径等配置。

3. `LLM 适配层`
   负责和模型 API 通信。这里采用的是 OpenAI Compatible Chat Completions 接口，后续你也可以切换到自己的网关或别的兼容服务。

4. `工具层`
   这是 Agent 的“手和眼睛”。当前已经实现了这些能力：
   - 列出目录文件
   - 读取文件
   - 搜索代码文本
   - 写入文件
   - 替换文件中的指定文本
   - 精确 patch 文件
   - 执行非破坏性 PowerShell 命令
   - 查看 Git 状态和 diff

5. `Agent 调度层`
   负责维护对话上下文、决定何时调用工具、接收工具结果、直到输出最终答案。

这个设计的关键点是：`模型只负责决策，工具负责执行，Agent 负责调度`。这样结构清晰，后续扩展最稳定。

## 二、快速启动

### 1. 创建虚拟环境

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 2. 安装本项目

```powershell
pip install -e .
```

### 3. 配置环境变量

复制 `.env.example` 为 `.env`，然后填写你的模型配置：

```env
OPENAI_API_KEY=你的密钥
OPENAI_API_BASE=https://api.openai.com/v1
MODEL_NAME=gpt-4.1-mini
OPENAI_WIRE_API=chat_completions
RESPONSES_USE_STREAM=true
MODEL_REASONING_EFFORT=
MODEL_VERBOSITY=
MAX_OUTPUT_TOKENS=
REQUEST_TIMEOUT_SECONDS=180
WORKSPACE_ROOT=.
MAX_STEPS=8
TEMPERATURE=0.1
```

说明：

- `OPENAI_API_BASE` 支持兼容 OpenAI 的服务地址
- `WORKSPACE_ROOT` 用于限制 Agent 只能操作指定目录
- `MAX_STEPS` 用于限制 Agent 最多执行多少轮工具调用

### 4. 查看可用工具

```powershell
python -m my_agent tools
```

### 5. 运行 Agent

```powershell
python -m my_agent run "请分析当前项目结构，并提出可扩展建议"
```

或者：

```powershell
my-agent run "读取 README.md 并帮我优化内容"
```

### 6. 启动浏览器可视化界面

```powershell
cd D:\agent\my_agent
$env:PYTHONPATH='D:\agent\my_agent\src'
D:\App\python.exe -m my_agent serve --host 127.0.0.1 --port 8765
```

然后在浏览器打开：

```text
http://127.0.0.1:8765
```

这个页面支持：

- 输入目标项目目录
- 新建对话与查看历史对话
- 在页面里直接向 Agent 提问
- 通过点击选择文件或文件夹，把所选文件内容随问题一起发送
- 持续查看回答结果
- 通过快捷问题快速分析项目结构、Flutter 模块、重构点等

补充说明：

- 浏览器中点击“选择文件”或“选择文件夹”后，页面会读取所选文本文件内容，并在提问时一并发给 Agent
- 如果同时填写了真实 `workspace` 路径，Agent 可以继续使用工作区工具分析整个项目
- 历史对话会保存在 [`.my_agent`](D:/agent/my_agent/.my_agent) 目录下，刷新页面后仍可查看

## 三、如何作用到你自己的项目

这个 Agent 的代码可以放在 `D:\agent\my_agent`，但它分析和修改的目标项目不需要在这个目录里。

有两种正确使用方式：

### 方式 1：进入你的项目目录再运行

如果你已经把这个 Agent 安装好了，可以直接在你的业务项目目录里执行：

```powershell
cd D:\project\your_app
my-agent run "请分析当前项目代码结构，并给出优化建议"
```

这时 Agent 会默认把“当前目录”当成工作区。

### 方式 2：在任意目录显式指定目标项目

如果你想一直把 Agent 放在 `D:\agent\my_agent` 里运行，可以显式传 `--workspace`：

```powershell
cd D:\agent\my_agent
$env:PYTHONPATH='D:\agent\my_agent\src'
D:\App\python.exe -m my_agent run --workspace D:\project\your_app "请分析当前项目代码结构，并给出优化建议"
```

也可以使用仓库里新增的脚本：

```powershell
cd D:\agent\my_agent
.\run_agent.ps1 -Workspace "D:\project\your_app" -Task "请分析当前项目代码结构，并给出优化建议"
```

这两种方式的核心都是一样的：

- `Agent 程序` 放在 `D:\agent\my_agent`
- `Workspace 工作区` 指向你的真实项目目录
- Agent 读取和修改的是 `workspace` 里的文件，不是它自己源码目录里的文件

### 推荐调整方式

如果你希望它长期服务多个项目，建议这样使用：

1. 把 Agent 当成一个独立工具仓库，固定放在 `D:\agent\my_agent`
2. 把 API、模型等配置放在 [`.env`](D:/agent/my_agent/.env)
3. 每次运行时通过 `--workspace` 指向你要处理的项目

配置文件查找顺序如下：

1. 环境变量 `MY_AGENT_ENV_FILE` 指定的 `.env`
2. 当前执行目录下的 `.env`
3. Agent 仓库根目录下的 `.env`
4. `C:\Users\你的用户名\.my_agent\.env`

这意味着即使你在自己的业务项目目录里执行 `my-agent`，只要 Agent 仓库里的 [`.env`](D:/agent/my_agent/.env) 已经配置好，也可以自动读取到 API 和 key。

例如：

```powershell
D:\App\python.exe -m my_agent run --workspace D:\project\PC\flutter_pad "请检查 lib 目录结构并给出重构建议"
```

```powershell
D:\App\python.exe -m my_agent run --workspace D:\project\china\flutter-pad "请搜索登录逻辑并说明调用链"
```

## 四、当前项目结构

```text
D:\agent\my_agent
├── .env.example
├── .gitignore
├── pyproject.toml
├── README.md
├── src
│   └── my_agent
│       ├── __init__.py
│       ├── __main__.py
│       ├── agent.py
│       ├── cli.py
│       ├── config.py
│       ├── schemas.py
│       ├── llm
│       │   ├── __init__.py
│       │   └── openai_compatible.py
│       ├── tools
│           ├── __init__.py
│           ├── base.py
│           ├── registry.py
│           ├── file_tools.py
│           └── runtime_tools.py
│       └── web
│           ├── __init__.py
│           ├── server.py
│           ├── storage.py
│           └── static
│               └── index.html
└── tests
    ├── test_agent.py
    ├── test_file_tools.py
    ├── test_llm_client.py
    ├── test_runtime_tools.py
    ├── test_web_server.py
    └── test_web_storage.py
```

## 五、每个文件的作用

### 根目录文件

`README.md`

- 项目总说明文档
- 包含搭建思路、启动方式、项目结构说明、文件职责说明

`run_agent.ps1`

- PowerShell 启动脚本
- 用于从 Agent 仓库直接指定目标项目路径执行任务
- 内部会自动设置 `PYTHONPATH` 并调用 `my_agent`

`.env.example`

- 环境变量模板
- 告诉你这个 Agent 运行时需要哪些配置项

`.gitignore`

- 忽略虚拟环境、缓存、构建产物和本地密钥文件
- 避免把 `.env` 或 `__pycache__` 提交到仓库

`pyproject.toml`

- Python 项目的标准元数据文件
- 定义项目名、版本、Python 版本要求、打包方式
- 注册命令行入口 `my-agent`

### `src/my_agent` 包

`src/my_agent/__init__.py`

- 包初始化文件
- 暴露项目版本号

`src/my_agent/__main__.py`

- 支持直接使用 `python -m my_agent` 启动
- 内部会转到 `cli.py` 的入口函数

`src/my_agent/cli.py`

- 命令行入口
- 负责解析 `run` 和 `tools` 两个命令
- 负责解析 `serve` 命令并启动 Web 界面
- 负责加载配置、创建 Agent、打印最终结果

`src/my_agent/config.py`

- 负责读取 `.env` 和环境变量
- 生成 `Settings` 配置对象
- 统一管理 API Key、模型名、工作区路径、步数、温度等参数

`src/my_agent/schemas.py`

- 定义对话消息结构 `Message`
- 定义 Agent 输出动作结构 `AgentAction`
- 负责从模型返回文本中提取 JSON 动作

`src/my_agent/agent.py`

- Agent 的核心调度器
- 负责拼接系统提示词、维护消息上下文、调用 LLM
- 根据模型返回结果决定是“继续调工具”还是“直接输出最终结果”

### `src/my_agent/llm`

`src/my_agent/llm/__init__.py`

- LLM 模块导出文件
- 对外统一暴露 `OpenAICompatibleClient`

`src/my_agent/llm/openai_compatible.py`

- 模型调用适配层
- 通过 OpenAI Compatible Chat Completions 接口向模型发送请求
- 返回模型输出文本给 Agent

### `src/my_agent/tools`

`src/my_agent/tools/__init__.py`

- 工具模块导出文件
- 对外暴露工具注册表和默认工具构建方法

`src/my_agent/tools/base.py`

- 定义工具抽象基类 `Tool`
- 定义工具异常 `ToolError`
- 定义工具注册中心 `ToolRegistry`
- 让 Agent 可以统一管理和调用不同工具

`src/my_agent/tools/file_tools.py`

- 实现当前的本地代码工具
- 包含：
  - `list_files`：列出目录下文件
  - `read_file`：读取文件内容
  - `search_text`：搜索代码文本
  - `write_file`：创建或覆盖文件
  - `replace_text`：替换文件中的指定文本
- 同时实现路径安全校验，防止越出工作区

`src/my_agent/tools/runtime_tools.py`

- 新增运行时工具
- 包含：
  - `run_shell`：执行非破坏性 PowerShell 命令
  - `git_status`：查看当前仓库状态
  - `git_diff`：查看 diff
  - `patch_file`：对文件做精确 patch 操作

`src/my_agent/tools/registry.py`

- 统一组装默认工具集合
- 把文件工具和运行时工具一起注册给 Agent

`src/my_agent/web/server.py`

- 本地 Web 服务入口
- 提供静态页面和 `/api/chat` 接口
- 提供新建对话、会话列表、会话详情接口
- 负责从浏览器请求中读取任务、调用 Agent 并返回结果

`src/my_agent/web/storage.py`

- 本地对话持久化模块
- 负责新建会话、保存消息、读取历史对话列表

`src/my_agent/web/static/index.html`

- 浏览器前端页面
- 提供现代化的聊天界面、会话列表、工作区输入框和文件选择按钮
- 可用于在网页中和 Agent 交互

### `tests`

`tests/test_file_tools.py`

- 基础单元测试
- 验证文件写入、读取、文本替换是否正常
- 验证工具不会越过工作区访问外部路径

`tests/test_runtime_tools.py`

- 验证新增运行时工具行为
- 包括 patch 工具和 shell 工具的安全限制

`tests/test_agent.py`

- 验证 Agent 在模型格式不规范时的重试行为

`tests/test_llm_client.py`

- 验证模型接口适配层
- 包括 responses payload、流式输出解析等逻辑

`tests/test_web_server.py`

- 验证 Web 服务构造 Agent 请求时，能把历史消息和所选文件一起拼入上下文

`tests/test_web_storage.py`

- 验证本地会话存储的创建、追加和读取逻辑

## 六、这个骨架现在能做什么

当前版本已经具备一个“最小可运行代码 Agent”的核心能力：

- 能接收自然语言任务
- 能调用大模型判断下一步动作
- 能通过本地工具分析代码文件
- 能在工作区内安全修改文件
- 能运行基础工程命令
- 能查看 Git 仓库状态和差异
- 能通过浏览器页面进行可视化对话
- 能扩展成更完整的工程型 Agent

## 七、下一步建议你怎么扩展

如果你想把它做成真正长期可用的“个人智能编程助手”，下一步建议增加这些模块：

1. `shell/command tool`
   让 Agent 可以运行测试、安装依赖、执行格式化。

2. `git tool`
   让 Agent 能读取 diff、查看当前改动、生成提交说明。

3. `patch tool`
   不直接覆盖整个文件，而是按代码块精确修改。

4. `memory module`
   保存你的代码风格、常用命令、项目背景。

5. `task planner`
   先规划步骤，再执行工具，减少模型无效调用。

6. `review mode`
   专门做代码审查，输出风险、缺陷和测试建议。

## 八、建议的后续使用方式

你现在可以把这个仓库当成自己的 Agent 起点，然后持续迭代：

- 如果你偏向“本地 coding assistant”，就继续增强工具层
- 如果你偏向“多任务智能体”，就继续增强规划层和记忆层
- 如果你偏向“团队开发助手”，就继续增加 Git、测试、PR 总结能力

这个结构已经具备继续演进的基础，而且各层职责是拆开的，后面不会难以维护。
