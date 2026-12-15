# Knowledge Agent

> 企业级 RAG 知识库问答平台 · 上传文档即刻构建可溯源的智能问答工作台  
> Vue 3 + FastAPI + LangGraph + MySQL 8.0 / SQLite

---

## 项目简介

Knowledge Agent 面向企业与团队内部知识管理场景（制度手册、技术规范、设备运维 SOP 等），解决私有文档检索难、大模型回答易幻觉且无法核对出处的问题。

上传文档后系统自动完成解析、切块与混合索引；提问时根据问题复杂度自动选择**快速检索**或**深度自主检索（Agentic RAG）**，以流式方式输出答案，并支持点击引文标记在右侧抽屉直接核对原文出处。

- **自动化测试保障**：150 个后端单元测试 + 26 个前端单元测试 + 7 个 E2E 冒烟测试
- **完整可部署**：支持 Docker Compose 一键启动（SQLite 或 MySQL 8.0，对接任意 OpenAI 兼容模型或本地 Ollama）

---

## 核心功能

- **零门槛文档入库与预览**：支持 PDF（含表格）、Word（DOCX）、Markdown、TXT 批量上传，上传后自动完成「解析 → 索引」；点击已解析文件名即可在右侧抽屉预览分段正文。
- **混合检索与精准重排**：结合向量语义检索 + BM25 关键词检索 + RRF 融合 + 可选 Cross-encoder 重排，并保留 BM25 首位精确匹配，确保编号、报警码、专有名词不被漏检。
- **自适应深度检索（Auto / 快速 / 深度）**：简单事实秒级直出；复杂跨章节问题自动拆解子问题、首轮并行检索评估、不足自动改写重试，可选 DuckDuckGo 联网搜索。
- **可核验的流式对话体验**：浅灰纸面极简工作台，支持逐 token 流式输出、随时停止生成、一键复制、重试、回答反馈、对话重命名，以及点击 `[1]` 弹出右侧引用抽屉核对完整原文。
- **生产级工程与安全细节**：JWT + API Token 双轨鉴权、前端回答 HTML 转义防 XSS、BM25 原子 JSON 持久化、删除知识库彻底清理文件与向量、系统健康状态浮层与全链路日志追踪。

---

## 界面预览

### 对话问答与引用溯源
![对话问答](docs/images/对话问答与索引溯源.png)

### 对话记录
![对话列表](docs/images/对话记录.png)

### 文档管理
![文档管理](docs/images/文档管理.png)

---

## 评测表现

在固定 5 文档语料 + 18 道人工标注题（禁用联网搜索）的三模式对比评测中，**Auto 自动路由**在准确率与延迟间取得最佳平衡：

| 指标 | 快速检索 (Standard) | 深度检索 (Agentic) | 自动路由 (Auto) |
| --- | ---: | ---: | ---: |
| 文档召回率 | 0.767 | 0.933 | **0.967** |
| 必要事实覆盖率 | 0.601 | 0.798 | **0.847** |
| Faithfulness | 0.967 | **0.994** | 0.986 |
| Answer Correctness | 0.556 | 0.936 | **0.986** |
| 无答案拒答准确率 | 1.000 | 1.000 | 1.000 |
| 平均延迟 | **11.65s** | 65.36s | 41.72s |

评测细则与复现方式见 [`backend/eval/README.md`](backend/eval/README.md)。

---

## 快速开始

### 1. 配置环境变量

```bash
cp .env.example .env
```

在 `.env` 中填入：
- 聊天模型：`LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`（支持 DeepSeek、阿里云百炼或本地 Ollama）
- 管理员登录：`ADMIN_USERNAME`、`ADMIN_PASSWORD`、`JWT_SECRET`
- 数据库（可选）：默认 SQLite；如需使用 MySQL 8.0，设置 `DATABASE_URL=mysql+pymysql://...`

### 2. 启动服务

```bash
# 方式 A：Docker Compose 一键启动（默认 SQLite）
docker compose up -d

# 方式 B：启用内置 MySQL 8.0
docker compose --profile mysql up -d
```

启动完成后浏览器访问 `http://localhost:8080` 登录使用，可上传 `sample_docs/` 中的示例文档立即体验。

---

## 更多文档

- **系统架构、技术栈、目录结构、API 与本地开发/测试指南**：详见 [DEVELOPMENT.md](DEVELOPMENT.md)
- **可复现 RAG 评测指南**：详见 [`backend/eval/README.md`](backend/eval/README.md)
