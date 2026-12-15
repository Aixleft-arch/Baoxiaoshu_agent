# 保小枢 · 智能保险顾问 Agent 服务

基于 FastAPI + LangGraph 构建的保险商城智能客服后端。服务通过意图路由把用户消息分发给不同工作流（闲聊、保险推荐、理赔、转人工），并基于「父子块 + 混合检索」的 RAG 方案回答保险条款问题，对话过程支持 SSE 流式输出与会话记忆。

## 功能特性

- **多意图路由**：先用规则识别寒暄（问候 / 感谢 / 告别），其余消息交给 DeepSeek 做结构化意图识别，支持结合上一轮工作流与上一轮 AI 回复做上下文判断。
- **多工作流编排**：主图按意图跳转到 `chitchat`、`recommendation_plan`、`claim`、`human_handoff`、`fallback` 节点。
- **闲聊子图**：独立编译的子图，自带 `chitchat_count` 计数，连续闲聊超过 3 次后引导用户回到保险业务。
- **保险顾问 Agent**：基于 `create_agent`，挂载「候选产品查询」和「条款检索」两个工具（当前已实现，尚未接入主图）。
- **父子块 RAG**：MinerU 解析条款 PDF → 大模型修正 Markdown → 按标题切父块、按 500/50 切子块 → 子块入 Milvus（dense + BM25 sparse 混合检索）→ 命中后回 PostgreSQL 取父块，兼顾召回精度与上下文完整性。
- **会话持久化**：LangGraph `AsyncPostgresSaver` 作为 Checkpointer，按 `thread_id` 保存对话状态；会话元数据（标题、归属用户）存于业务表。
- **流式对话**：`POST /api/v1/chat` 以 SSE 逐段返回模型输出。
- **工程化基础设施**：统一配置（pydantic-settings + `.env`）、结构化日志（structlog）、全局业务异常处理、数据库连接池与健康检查。

## 技术栈

| 分类 | 选型 |
| --- | --- |
| 语言 / 包管理 | Python 3.14、uv |
| Web 框架 | FastAPI、Uvicorn |
| Agent 编排 | LangChain 1.x、LangGraph |
| 大模型 | DeepSeek（对话与意图识别） |
| Embedding / 重排 | 阿里云 DashScope `qwen3.7-text-embedding-flash`、Milvus 内置 `gte-rerank-v2` |
| 向量库 | Milvus（dense + BM25 sparse 混合检索） |
| 关系库 | PostgreSQL 16（业务数据 + LangGraph Checkpoint） |
| 文档解析 | MinerU |

## 架构

```mermaid
flowchart TD
    U[客户端] -->|POST /api/v1/chat / SSE| API[FastAPI]
    API --> G[LangGraph 主图]
    G --> R[route 意图识别]
    R -->|chitchat| C[闲聊子图]
    R -->|recommendation_plan| P[保险推荐 - 占位节点]
    R -->|claim| L[理赔 - 占位节点]
    R -->|human_handoff| H[转人工 - 占位节点]
    R -->|fallback| F[兜底节点]
    C --> END[(END)]
    P --> END
    L --> END
    H --> END
    F --> END
```

RAG 数据流：

```mermaid
flowchart LR
    PDF[条款 PDF] --> MI[MinerU 解析]
    MI --> FX[大模型修正 Markdown]
    FX --> PC[父块: 按标题切分]
    PC --> CC[子块: 500/50 递归切分]
    CC --> MV[(Milvus dense+sparse)]
    PC --> PG[(PostgreSQL parent_chunks)]
    Q[用户问题] --> SR[Milvus 混合检索 + 重排]
    MV --> SR
    SR -->|parent_id| PG
    PG --> OUT[按召回顺序拼装父块]
```

## 目录结构

```text
agent-service/
├─ app/
│  ├─ main.py                 # FastAPI 入口、生命周期、路由注册、全局异常
│  ├─ agents/
│  │  ├─ orchestrator.py      # 主图：意图路由 + 各工作流节点
│  │  ├─ intent_router.py     # 规则寒暄 + LLM 结构化意图识别
│  │  ├─ chitchat.py          # 闲聊子图（带计数与业务引导）
│  │  ├─ insurance_advisor.py # 保险顾问 Agent（工具调用，暂未接入主图）
│  │  ├─ tools.py             # 候选产品查询、条款检索工具
│  │  └─ schemas.py           # 意图枚举、Agent 状态定义
│  ├─ core/                   # 配置、日志、异常
│  ├─ infra/                  # 异步数据库引擎、Postgres Checkpointer
│  ├─ modules/
│  │  ├─ chat/                # 对话接口（SSE 流式输出）
│  │  ├─ chat_thread/         # 会话管理（增删改查、历史消息）
│  │  └─ product/             # 保险产品查询
│  ├─ rag/                    # 解析入库流水线（父子块）、混合检索
│  └─ common/                 # ORM Base、公共模型
├─ data/raw/kb/               # 保险条款 PDF（10 份，RAG 数据源）
├─ data/raw/rate_tables/      # 费率表 PDF（10 份，当前代码未使用）
├─ notebooks/                 # day03 ~ day10 学习与实验笔记
├─ scripts/ingest_rag.py      # 知识库构建脚本
├─ pyproject.toml
├─ uv.lock
└─ .env.example
```

## 快速开始

### 1. 前置条件

- Python 3.14（推荐用 uv 自动管理）
- PostgreSQL 16 及以上
- Milvus 2.5 及以上，且服务端已配置：中文 analyzer、BM25 Function、Ali `gte-rerank-v2` 重排模型凭据
- DeepSeek API Key（对话 / 意图识别）
- 阿里云 DashScope API Key（Embedding）
- MinerU Token（PDF 解析）

### 2. 安装依赖

```bash
uv sync
```

### 3. 配置环境变量

```bash
# Windows PowerShell
Copy-Item .env.example .env

# macOS / Linux
cp .env.example .env
```

然后编辑 `.env` 填入真实配置。变量说明：

| 变量 | 说明 |
| --- | --- |
| `APP_NAME` / `APP_HOST` / `APP_PORT` / `APP_DEBUG` | 服务名称、监听地址、端口、调试开关 |
| `LOGGING_LEVEL` | 日志级别：DEBUG / INFO / WARNING / ERROR / CRITICAL |
| `DB_HOST` / `DB_PORT` / `DB_NAME` / `DB_USER` / `DB_PASSWORD` | PostgreSQL 连接配置 |
| `DEEPSEEK_API_KEY` / `CHAT_MODEL` | DeepSeek 密钥与对话模型名 |
| `DASHSCOPE_API_KEY` / `DASHSCOPE_BASE_URL` | DashScope 密钥与兼容模式地址（Embedding 使用） |
| `MINERU_TOKEN` | MinerU 文档解析 Token |
| `MILVUS_HOST` / `MILVUS_PORT` | Milvus 地址 |

### 4. 准备数据库

- Checkpoint 相关表由 `AsyncPostgresSaver.setup()` 在应用启动时自动创建。
- 业务表需要提前存在：`products`、`chat_threads`、`parent_chunks`。仓库未包含迁移脚本，请按 ORM 模型（`app/modules/*/models.py`、`app/rag/models.py`）自行建表。
- `products` 表需先准备产品数据，其中 `clause_name` 要对应 `data/raw/kb/` 下的 PDF 文件名。

### 5. 构建 RAG 知识库

```bash
uv run python scripts/ingest_rag.py
```

脚本会遍历 `products` 表中的产品，逐个解析条款 PDF、切分父子块，并分别写入 Milvus 与 PostgreSQL。重复执行会先删除该产品的旧数据再写入。

### 6. 启动服务

```bash
uv run python -m app.main
```

- 接口文档：`http://localhost:8001/docs`
- 健康检查：`GET /healthy`

## 接口一览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/healthy` | 健康检查 |
| GET | `/api/v1/products` | 产品列表，支持 `category` 过滤 |
| GET | `/api/v1/products/candidates` | 候选产品查询（`categories`、`premium_min`、`limit_per_category`） |
| POST | `/api/v1/chat-threads` | 创建会话 |
| GET | `/api/v1/chat-threads` | 当前用户的会话列表 |
| PATCH | `/api/v1/chat-threads/{thread_id}` | 重命名会话 |
| DELETE | `/api/v1/chat-threads/{thread_id}` | 删除会话（同时清理 Checkpoint） |
| GET | `/api/v1/chat-threads/{thread_id}/messages` | 查询历史消息 |
| POST | `/api/v1/chat` | SSE 流式对话，返回 `message` 事件与 `done` 事件 |

会话与对话接口均要求请求头 `x-user-id`，服务端据此校验会话归属。

## 实现说明

- **意图路由**：`route_node` 通过 `Command(goto=...)` 直接指定下一节点；寒暄类消息走规则匹配，直接返回固定话术并结束本轮。
- **状态结构**：`InsuranceAgentState` 在 `MessagesState` 基础上扩展 `previous_workflow` 与 `active_workflow`，用于记录上一轮和本轮工作流。
- **子图复用**：闲聊子图编译时使用 `checkpointer=True`，复用父图传入的 Checkpointer 保存子图私有状态（如 `chitchat_count`）。
- **当前进度**：`recommendation_plan`、`claim`、`human_handoff` 仍为占位节点，返回固定提示语；具备工具调用能力的保险顾问 Agent 已实现，尚未接入主图。

## Notebooks

`notebooks/` 按天记录了项目搭建过程与实验：配置测试（day03）、Tool Calling 与 Checkpointer（day05）、RAG 预览与文档解析（day07）、Milvus 与 LangChain-Milvus（day08）、RAG Pipeline 与检索（day09）、LangGraph 基础与 Agent 编排（day10）。

## 安全说明

- `.env` 已被 `.gitignore` 排除，仓库只提供 `.env.example`，请勿提交真实密钥。
- `notebooks/day03/01.测试Settings.ipynb` 的输出已脱敏，密钥与数据库密码显示为 `***`。
- `app/core/config.py` 中保留了开发库的默认口令，部署前请移除该默认值，强制从 `.env` 读取。

## 说明

本项目为学习实践项目。`data/raw/` 下的保险条款与费率表 PDF 来源于公开渠道，版权归原保险公司所有，仅用于本地学习与检索实验。
