# Knowledge Agent — 系统架构与技术指南

> 项目展示与快速体验见 [README.md](README.md)。本文档聚焦系统架构、技术栈、核心链路、数据模型与本地开发测试。

---

## 1. 系统架构

前后端分离 + 后端分层单体（`Router → Service / Agent → Repository → DB & Vector/BM25`）：

```mermaid
flowchart LR
    subgraph Frontend["前端 SPA (Vue 3 + TypeScript + Ant Design Vue)"]
        UI["工作台 / 文档管理 / 引用与预览抽屉"]
        API["Axios (JWT 拦截) & Fetch SSE"]
    end

    subgraph Proxy["网关代理 (Nginx / Vite)"]
        P["/api/* & /health"]
    end

    subgraph Backend["FastAPI 后端 (backend/app)"]
        MW["中间件: CORS / IP限流 / Request-ID / 上传限额"]
        R["Routers: auth / kb / documents / qa / conversations / history"]
        RAG["RAG 引擎: Auto路由 / LangGraph 8节点 / 混合检索 + 重排 / 问答生成"]
        TQ["持久化任务队列: 解析 → 向量化 → 建索引"]
    end

    subgraph Storage["存储与外部模型"]
        DB[("MySQL 8.0 / SQLite (SQLAlchemy Core)")]
        Chroma[("ChromaDB 向量库")]
        BM25[("BM25 内存 + JSON 原子快照")]
        LLM["OpenAI-compatible LLM / Embedding / Reranker / DuckDuckGo"]
    end

    UI --> API --> P --> MW --> R
    R --> RAG
    R --> TQ
    RAG --> Chroma
    RAG --> BM25
    RAG --> LLM
    TQ --> Chroma
    TQ --> BM25
    TQ --> LLM
    R --> DB
    TQ --> DB
```

---

## 2. 技术栈与核心依赖

| 层级 | 技术选型 | 关键说明 |
| --- | --- | --- |
| **前端** | Vue 3.5 + TypeScript + Vite 8 + Ant Design Vue 4 | 浅灰纸面风工作台；Axios REST + 原生 `fetch` SSE（支持 `AbortController` 停止流式输出）；Vitest + Playwright |
| **后端** | FastAPI + Python 3.12 + Pydantic Settings | 分层架构；JWT + `API_TOKEN` 双轨鉴权；反代兼容 IP 滑动窗口限流；`X-Request-ID` 结构化日志 |
| **关系数据库** | SQLAlchemy Core 2.0 + PyMySQL + `cryptography` | 一套 Schema 同时兼容 **MySQL 8.0**（生产推荐，`InnoDB` + `utf8mb4` + 连接池）与 **SQLite**（本地/单测默认） |
| **检索与重排** | ChromaDB + `rank-bm25` + Cross-encoder | 向量语义 + 中文 bigram BM25 → RRF 4x 扩召回 → 可选硅基流动/本地重排 + BM25 Top-1 词法保护；BM25 原子 JSON 持久化 |
| **Agent 编排** | LangGraph + OpenAI SDK + DuckDuckGo (`ddgs`) | 8 节点上下文准备状态图 + 多子问题 `ThreadPoolExecutor` 首轮并行检索评分 + 预算控制 + 异常自动降级 |
| **文档解析** | `pypdf` + `pdfplumber` + 标准库 `zipfile/xml` | 支持 PDF（含表格）、DOCX、Markdown、TXT；上传校验后缀与魔术字节；段落感知切块（1200 / 200） |

---

## 3. 目录结构

```text
.
├── backend/
│   ├── app/
│   │   ├── main.py             # FastAPI 应用入口、lifespan、中间件、/health
│   │   ├── config.py           # Pydantic 环境变量加载与连接池配置
│   │   ├── database.py         # SQLAlchemy Core 7 张表 Schema、双库引擎与迁移
│   │   ├── auth.py             # JWT 签发与双轨鉴权依赖
│   │   ├── task_queue.py       # 持久化后台任务队列 (parse / index / ingest)
│   │   ├── rate_limit.py       # 滑动窗口限流 (支持 X-Forwarded-For 与过期清理)
│   │   ├── routers/            # auth, knowledge_bases, documents, qa, conversations, history
│   │   ├── repositories/       # knowledge_bases, documents, chunks, question_answers
│   │   ├── services/           # 解析、切块、Embedding缓存、混合检索、重排、路由、问答生成
│   │   └── agent/              # LangGraph state / nodes / graph (并行首轮 + 串行重试)
│   ├── eval/                   # 18 题三模式 RAG 评测脚本与指标
│   └── tests/                  # 150 个后端单元测试
├── frontend/
│   ├── src/
│   │   ├── views/              # Login, Welcome(空态/自动跳转), KbWorkspace, KbDocuments
│   │   ├── components/         # Sidebar, ConversationPanel, SourceDrawer, DocumentPanel, DocumentPreviewDrawer, HistoryPanel
│   │   ├── composables/        # useAuth, useKnowledgeBases, useDocuments, useConversation, useQA
│   │   └── utils/              # api, sse, citations(HTML转义+引文联动), authStorage
│   └── e2e/                    # 7 个 Playwright 冒烟测试
├── evaluation_corpus/          # 固定 5 文档评测语料
├── sample_docs/                # 中文测试示例文档 (制度手册 / 工业运维 SOP)
├── docker-compose.yml          # Ollama + Backend + Frontend + 可选 MySQL 8.0 (--profile mysql)
└── .github/workflows/ci.yml    # 后端单测 + 前端类型检查/单测/构建 + E2E
```

---

## 4. 核心业务链路

### 文档入库链路
`上传文档 (?auto_process=true)` → 校验后缀/魔术字节并落盘 → 写 `documents` 表并入队 `TASK_INGEST` → 后台 Worker 解析切块写 `chunks` → 查 `embedding_cache`（未命中才批调 Embedding API）→ 写入 ChromaDB + 防抖重建 BM25 并原子落盘 `keyword_indexes.json` → 标记 `indexed`。

### 流式问答链路
`POST /questions/stream` → `rag_execution.prepare_answer()`：
- **快速检索（standard）**：ChromaDB + BM25 → RRF → 可选重排（保留 BM25 Top-1）。
- **深度检索（agentic）**：拆解子问题 → 多子问题首轮并行检索+评分 → 评分不足则串行改写重试（受单子问题与全局检索预算约束）→ 仍不足且开启联网时回退 DuckDuckGo。
- **自动路由（auto）**：确定性结构规则 + LLM 复杂度分析决定走快速还是深度（深度预算收敛至 2 轮 / 6 次）；任一步异常安全降级回快速检索。

随后统一通过 SSE 推送 `status` → `trace` → `sources` → 逐 `token` 流式生成（超过 8 条多轮历史自动触发 L2 摘要压缩）→ 持久化 `question_answers` 并推送 `done`。

---

## 5. 数据模型与核心 API

### 关系库表（7 张，定义于 `backend/app/database.py`）
- `knowledge_bases`：知识库元数据（删除时外键级联删子表，并同步清理磁盘、Chroma 集合与 BM25 索引）
- `documents`：文档元数据与 `parse_status` / `index_status` 状态机
- `chunks`：切块正文、章节/页码与 `vector_id` 映射
- `conversations` & `question_answers`：多轮对话、问答内容、引用来源 JSON 与评分
- `tasks`：后台异步任务队列持久化表（MySQL 拉取时启用 `FOR UPDATE` 行锁）
- `embedding_cache`：基于 `(model, text)` SHA-256 哈希的向量缓存表

### 主要 API 概览（均在 `/api` 下，除登录与 `/health` 外全部强制鉴权）
- **认证与健康**：`POST /api/auth/login`、`GET /api/auth/me`、`GET /health`
- **知识库**：`GET/POST /api/knowledge-bases`、`PATCH/DELETE /api/knowledge-bases/{kb_id}`
- **文档与切片**：`GET/POST /api/knowledge-bases/{kb_id}/documents`、`DELETE .../documents/{doc_id}`、`GET .../documents/{doc_id}/chunks`、`POST .../parse`、`POST .../index`、`POST .../reindex-all`
- **问答与历史**：`POST .../questions/stream`（主入口）、`POST .../retrieve`、`GET/POST/PATCH/DELETE .../conversations`、`GET/PATCH/DELETE .../question-answers`

---

## 6. 环境变量、本地开发与测试

完整环境变量模板见根目录 [.env.example](.env.example)。

### 本地启动
```bash
# 1. 可选：用 Docker 单独拉起 MySQL 8.0（若 .env 配了 MySQL）
docker compose --profile mysql up -d mysql

# 2. 启动后端（http://127.0.0.1:8000）
cd backend && .venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000 --reload

# 3. 启动前端（http://localhost:5173，自动代理 /api 和 /health）
cd frontend && npm run dev
```

### 测试与评测命令
```bash
# 后端单元测试（150 个，免外部数据库依赖）
cd backend && PYTHONPATH=. .venv/bin/python -m unittest discover -s tests -v

# 前端类型检查、单元测试（26 个）与生产构建
cd frontend && npx vue-tsc --noEmit && npm test && npm run build

# Playwright E2E 冒烟测试（7 个）
cd frontend && npm run test:e2e

# 运行 18 题三模式 RAG 评测（详见 backend/eval/README.md）
cd backend && PYTHONPATH=. .venv/bin/python -m eval.benchmark_runner --mode auto
```
