from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text, update

from .config import get_settings
from .database import (
    chunks_table,
    connection_scope,
    dispose_engine,
    documents_table,
    init_db,
    knowledge_bases_table,
    tasks_table,
)
from .logging_config import request_id_var, setup_logging
from .routers import auth, documents, history, knowledge_bases, qa
from .dependencies import get_tq
from .task_queue import TASK_INDEX, TASK_INGEST, TASK_PARSE

# 初始化日志记录器
_logger = logging.getLogger(__name__)


def _rebuild_all_keyword_indexes() -> None:
    """重建所有知识库的 BM25 关键词索引，优先从磁盘加载。"""
    try:
        from .dependencies import get_kw_engine

        engine = get_kw_engine()
        if engine.load_from_disk():
            _logger.info("Keyword indexes restored from disk, skipping full rebuild")
            return

        from .services.indexing import rebuild_keyword_index

        with connection_scope() as connection:
            kb_rows = connection.execute(
                select(knowledge_bases_table.c.id)
            ).mappings().all()
            chunk_rows = connection.execute(
                select(chunks_table.c.knowledge_base_id).group_by(
                    chunks_table.c.knowledge_base_id
                )
            ).mappings().all()
            kb_ids = {row["id"] for row in kb_rows}
            indexed_ids = {row["knowledge_base_id"] for row in chunk_rows}

            for kb_id in indexed_ids & kb_ids:
                chunk_dicts = (
                    connection.execute(
                        select(
                            chunks_table.c.id,
                            chunks_table.c.knowledge_base_id,
                            chunks_table.c.document_id,
                            chunks_table.c.chunk_index,
                            chunks_table.c.text,
                            chunks_table.c.source_label,
                            chunks_table.c.page_number,
                            chunks_table.c.section_title,
                            documents_table.c.filename,
                        )
                        .select_from(
                            chunks_table.join(
                                documents_table,
                                documents_table.c.id == chunks_table.c.document_id,
                            )
                        )
                        .where(chunks_table.c.knowledge_base_id == kb_id)
                        .order_by(chunks_table.c.chunk_index.asc())
                    )
                    .mappings()
                    .all()
                )
                if chunk_dicts:
                    rebuild_keyword_index(
                        knowledge_base_id=kb_id,
                        chunks=[dict(r) for r in chunk_dicts],
                        debounce=False,
                    )
    except Exception:
        _logger.warning("Failed to rebuild keyword indexes on startup", exc_info=True)


def _recover_stuck_documents() -> None:
    """将服务重启后卡在 running 状态的文档和 pending/running 任务标记为 failed。"""
    now = datetime.now(UTC).isoformat()
    with connection_scope() as connection:
        cursor = connection.execute(
            update(documents_table)
            .where(documents_table.c.parse_status == "running")
            .values(
                parse_status="failed",
                error_message="Server restarted while task was running",
                updated_at=now,
            )
        )
        parse_failed = cursor.rowcount
        cursor = connection.execute(
            update(documents_table)
            .where(documents_table.c.index_status == "running")
            .values(
                index_status="failed",
                error_message="Server restarted while task was running",
                updated_at=now,
            )
        )
        index_failed = cursor.rowcount
        cursor = connection.execute(
            update(tasks_table)
            .where(tasks_table.c.status.in_(("pending", "running")))
            .values(
                status="failed",
                error_message="Server restarted while task was running",
                updated_at=now,
            )
        )
        task_failed = cursor.rowcount
    if parse_failed or index_failed or task_failed:
        _logger.warning(
            "Recovered stuck documents: %d parse, %d index, %d tasks marked as failed",
            parse_failed,
            index_failed,
            task_failed,
        )

# lifespan函数用于在应用启动和关闭时执行初始化和清理操作
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    setup_logging(json_format=settings.log_json)
    _logger.info("Starting Knowledge Agent backend")
    # 初始化数据库
    init_db()
    # 恢复卡住的文档和任务状态
    _recover_stuck_documents()

    # 设置关键词索引持久化目录
    from .dependencies import get_kw_engine
    from .config import BACKEND_DIR

    get_kw_engine().set_persist_dir(BACKEND_DIR / "data")
    _rebuild_all_keyword_indexes()

    # 注册任务队列处理器并启动 worker
    from .routers.documents import (
        _run_index_document_task,
        _run_ingest_document_task,
        _run_parse_document_task,
    )

    tq = get_tq()
    tq.register_handler(TASK_PARSE, _run_parse_document_task)
    tq.register_handler(TASK_INDEX, _run_index_document_task)
    tq.register_handler(TASK_INGEST, _run_ingest_document_task)
    tq.start()

    yield

    tq.stop()
    dispose_engine()
    _logger.info("Shutting down Knowledge Agent backend")

# 创建 FastAPI 应用实例，并配置 CORS、请求限流、中间件和路由。
def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, lifespan=lifespan)

    # CORS — allow_origins 通过 CORS_ORIGINS 环境变量配置（逗号分隔），默认 "*"
    # 遵循规范：通配符 "*" 不与 allow_credentials=True 同时开启
    cors_origins = settings.cors_origins
    if cors_origins == "*":
        allow_origins = ["*"]
        allow_credentials = False
    else:
        allow_origins = [
            origin.strip() for origin in cors_origins.split(",") if origin.strip()
        ]
        allow_credentials = True

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allow_origins,
        allow_credentials=allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Rate limiting — 默认 60 req/min per IP（支持反代头 X-Forwarded-For / X-Real-IP）
    from .rate_limit import RateLimiter, get_client_ip

    _settings = get_settings()
    _limiter = RateLimiter(
        max_requests=_settings.rate_limit_requests,
        window_seconds=_settings.rate_limit_window,
    )
    _skip_paths = {"/health", "/"}

    @app.middleware("http")
    async def rate_limit_middleware(request: Request, call_next):
        if request.url.path in _skip_paths:
            return await call_next(request)
        ip = get_client_ip(request)
        if not _limiter.is_allowed(ip):
            return JSONResponse(
                status_code=429,
                content={"detail": "请求过于频繁，请稍后重试。"},
            )
        return await call_next(request)

    # X-Request-ID — 透传客户端传入的，否则生成新的
    @app.middleware("http")
    async def add_request_id(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request_id_var.set(req_id)
        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        return response

    # 限制上传请求体大小
    from fastapi.responses import JSONResponse

    @app.middleware("http")
    async def enforce_max_upload(request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                size = int(content_length)
            except ValueError:
                return JSONResponse(
                    status_code=400,
                    content={"detail": "Invalid Content-Length header."},
                )
            if size < 0:
                return JSONResponse(
                    status_code=400,
                    content={"detail": "Invalid Content-Length header."},
                )
            if size > settings.max_upload_bytes:
                return JSONResponse(
                    status_code=413,
                    content={
                        "detail": f"Request body too large. Maximum is {settings.max_upload_bytes} bytes."
                    },
                )
        return await call_next(request)

    app.include_router(auth.router)
    app.include_router(knowledge_bases.router)
    app.include_router(documents.router)
    app.include_router(qa.router)
    app.include_router(history.router)

    from .routers import conversations

    app.include_router(conversations.router)

    @app.get("/")
    def root() -> dict[str, str]:
        return {"message": "Knowledge Agent backend is running"}

    @app.get("/health")
    def health() -> dict:
        checks: dict[str, str] = {}

        # 数据库
        try:
            with connection_scope() as conn:
                conn.execute(text("SELECT 1"))
            checks["database"] = "ok"
        except Exception as exc:
            checks["database"] = f"error: {exc}"

        # ChromaDB
        try:
            from .services.vector_store import ChromaVectorStore

            store = ChromaVectorStore()
            store.client.list_collections()
            checks["chromadb"] = "ok"
        except Exception as exc:
            checks["chromadb"] = f"error: {exc}"

        # LLM
        try:
            import httpx
            from .config import get_settings

            settings = get_settings()
            if settings.llm_base_url:
                resp = httpx.get(
                    f"{settings.llm_base_url.rstrip('/')}/models",
                    headers={"Authorization": f"Bearer {settings.llm_api_key}"}
                    if settings.llm_api_key
                    else {},
                    timeout=5.0,
                    proxy=None,
                )
                if resp.status_code < 500:
                    checks["llm"] = "ok"
                else:
                    checks["llm"] = f"error: status {resp.status_code}"
            else:
                checks["llm"] = "skipped (not configured)"
        except Exception as exc:
            checks["llm"] = f"error: {exc}"

        all_ok = all(v == "ok" for v in checks.values())
        return {"status": "ok" if all_ok else "degraded", "checks": checks}

    return app


app = create_app()
