"""数据库管理模块（SQLAlchemy Core，兼容 SQLite 与 MySQL）。

支持通过 DATABASE_URL 配置数据库：
- SQLite（本地开发与单元测试默认）：sqlite:///path/to/knowledge_agent.db
- MySQL（生产推荐）：mysql+pymysql://user:password@host:3306/dbname
  （也自动兼容简写 mysql://user:password@host:3306/dbname）
"""

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
import threading

from sqlalchemy import (
    Column,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    event,
    inspect,
    text,
)
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.engine import Connection, Engine, make_url

from .config import get_settings

metadata = MetaData()

_MYSQL_TABLE_ARGS = {
    "mysql_engine": "InnoDB",
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_unicode_ci",
}

_LONG_TEXT = Text().with_variant(LONGTEXT, "mysql")

knowledge_bases_table = Table(
    "knowledge_bases",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("name", String(255), nullable=False),
    Column("description", Text, nullable=False, default=""),
    Column("created_at", String(64), nullable=False),
    Column("updated_at", String(64), nullable=False),
    Index("idx_knowledge_bases_created_at", "created_at"),
    **_MYSQL_TABLE_ARGS,
)

documents_table = Table(
    "documents",
    metadata,
    Column("id", String(64), primary_key=True),
    Column(
        "knowledge_base_id",
        String(64),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("filename", String(512), nullable=False),
    Column("content_type", String(255), nullable=False),
    Column("storage_path", String(1024), nullable=False),
    Column("parse_status", String(32), nullable=False),
    Column("index_status", String(32), nullable=False),
    Column("error_message", Text, nullable=True),
    Column("created_at", String(64), nullable=False),
    Column("updated_at", String(64), nullable=False),
    Index("idx_documents_knowledge_base_id", "knowledge_base_id"),
    Index("idx_documents_created_at", "created_at"),
    **_MYSQL_TABLE_ARGS,
)

chunks_table = Table(
    "chunks",
    metadata,
    Column("id", String(64), primary_key=True),
    Column(
        "knowledge_base_id",
        String(64),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column(
        "document_id",
        String(64),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("chunk_index", Integer, nullable=False),
    Column("text", _LONG_TEXT, nullable=False),
    Column("source_label", String(512), nullable=False),
    Column("page_number", Integer, nullable=True),
    Column("section_title", String(512), nullable=True),
    Column("vector_id", String(128), nullable=True),
    Column("created_at", String(64), nullable=False),
    Index("idx_chunks_knowledge_base_id", "knowledge_base_id"),
    Index("idx_chunks_document_id", "document_id"),
    **_MYSQL_TABLE_ARGS,
)

question_answers_table = Table(
    "question_answers",
    metadata,
    Column("id", String(64), primary_key=True),
    Column(
        "knowledge_base_id",
        String(64),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("conversation_id", String(64), nullable=True),
    Column("question", _LONG_TEXT, nullable=False),
    Column("answer", _LONG_TEXT, nullable=False),
    Column("sources_json", _LONG_TEXT, nullable=False),
    Column("top_k", Integer, nullable=False),
    Column("rating", Integer, nullable=True),
    Column("created_at", String(64), nullable=False),
    Index("idx_question_answers_knowledge_base_id", "knowledge_base_id"),
    Index("idx_question_answers_created_at", "created_at"),
    Index("idx_question_answers_conversation_id", "conversation_id"),
    **_MYSQL_TABLE_ARGS,
)

tasks_table = Table(
    "tasks",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("task_type", String(32), nullable=False),
    Column("knowledge_base_id", String(64), nullable=False),
    Column("document_id", String(64), nullable=False),
    Column("status", String(32), nullable=False, server_default="pending"),
    Column("attempts", Integer, nullable=False, server_default="0"),
    Column("error_message", Text, nullable=True),
    Column("created_at", String(64), nullable=False),
    Column("updated_at", String(64), nullable=False),
    Index("idx_tasks_status", "status"),
    **_MYSQL_TABLE_ARGS,
)

conversations_table = Table(
    "conversations",
    metadata,
    Column("id", String(64), primary_key=True),
    Column(
        "knowledge_base_id",
        String(64),
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("title", String(255), nullable=False, server_default=""),
    Column("created_at", String(64), nullable=False),
    Column("updated_at", String(64), nullable=False),
    Index("idx_conversations_knowledge_base_id", "knowledge_base_id"),
    **_MYSQL_TABLE_ARGS,
)

embedding_cache_table = Table(
    "embedding_cache",
    metadata,
    Column("text_hash", String(64), primary_key=True),
    Column("embedding_json", _LONG_TEXT, nullable=False),
    Column("model", String(255), nullable=False),
    Column("created_at", String(64), nullable=False),
    **_MYSQL_TABLE_ARGS,
)


_engine_lock = threading.Lock()
_cached_engine: Engine | None = None
_cached_url: str | None = None


def normalize_database_url(database_url: str) -> str:
    """规范化 DATABASE_URL，支持 sqlite:///、mysql:// 与 mysql+pymysql://。"""
    url = database_url.strip()
    if url.startswith("sqlite:///"):
        return url
    if url.startswith("mysql://"):
        return "mysql+pymysql://" + url.removeprefix("mysql://")
    if url.startswith("mysql+pymysql://"):
        return url
    raise ValueError(
        "Unsupported DATABASE_URL scheme. "
        "Supported schemes: sqlite:///, mysql://, mysql+pymysql://"
    )


def _build_engine(normalized_url: str) -> Engine:
    sa_url = make_url(normalized_url)
    backend = sa_url.get_backend_name()

    if backend == "sqlite":
        is_file_db = bool(sa_url.database and sa_url.database != ":memory:")
        if is_file_db:
            Path(sa_url.database).parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(
            normalized_url,
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
        )

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            try:
                if is_file_db:
                    cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA foreign_keys = ON")
            finally:
                cursor.close()

        return engine

    settings = get_settings()
    connect_args: dict[str, object] = {}
    if "charset" not in sa_url.query:
        connect_args["charset"] = "utf8mb4"

    return create_engine(
        normalized_url,
        connect_args=connect_args,
        pool_pre_ping=True,
        pool_recycle=settings.db_pool_recycle,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )


def get_engine() -> Engine:
    """获取缓存的 SQLAlchemy Engine；当 DATABASE_URL 变化时自动重建连接池。"""
    global _cached_engine, _cached_url
    normalized_url = normalize_database_url(get_settings().database_url)
    with _engine_lock:
        if _cached_engine is None or _cached_url != normalized_url:
            if _cached_engine is not None:
                _cached_engine.dispose()
            _cached_engine = _build_engine(normalized_url)
            _cached_url = normalized_url
        return _cached_engine


def dispose_engine() -> None:
    """释放当前数据库引擎及其连接池（用于关闭服务或测试清理）。"""
    global _cached_engine, _cached_url
    with _engine_lock:
        if _cached_engine is not None:
            _cached_engine.dispose()
            _cached_engine = None
            _cached_url = None


def connect() -> Connection:
    """获取一条数据库连接（调用方负责 commit 与 close，优先使用 connection_scope）。"""
    return get_engine().connect()


@contextmanager
def connection_scope() -> Generator[Connection, None, None]:
    """事务上下文管理器：正常退出自动提交，异常自动回滚，结束归还连接池。"""
    with get_engine().begin() as connection:
        yield connection


def init_db() -> None:
    """初始化所有表与索引，并兼容升级缺少历史字段的旧库。"""
    engine = get_engine()
    metadata.create_all(engine)

    inspector = inspect(engine)
    if inspector.has_table("question_answers"):
        existing_columns = {
            col["name"] for col in inspector.get_columns("question_answers")
        }
        existing_indexes = {
            idx["name"] for idx in inspector.get_indexes("question_answers")
        }
        with engine.begin() as connection:
            if "rating" not in existing_columns:
                connection.execute(
                    text("ALTER TABLE question_answers ADD COLUMN rating INTEGER")
                )
            if "conversation_id" not in existing_columns:
                connection.execute(
                    text(
                        "ALTER TABLE question_answers "
                        "ADD COLUMN conversation_id VARCHAR(64)"
                    )
                )
            if "idx_question_answers_conversation_id" not in existing_indexes:
                connection.execute(
                    text(
                        "CREATE INDEX idx_question_answers_conversation_id "
                        "ON question_answers(conversation_id)"
                    )
                )
