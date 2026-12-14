"""Embedding cache backed by SQLAlchemy (SQLite / MySQL) — avoids redundant API calls."""

from datetime import UTC, datetime
import hashlib
import json

from sqlalchemy import select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from ..database import connection_scope, embedding_cache_table


def text_hash(text: str, model: str) -> str:
    """SHA-256 hash of model + text, used as cache key."""
    return hashlib.sha256(f"{model}:{text}".encode()).hexdigest()


def get_cached(hashes: list[str]) -> dict[str, list[float]]:
    """Return cached embeddings keyed by hash. Uncached hashes are absent from result."""
    if not hashes:
        return {}
    with connection_scope() as conn:
        rows = (
            conn.execute(
                select(
                    embedding_cache_table.c.text_hash,
                    embedding_cache_table.c.embedding_json,
                ).where(embedding_cache_table.c.text_hash.in_(hashes))
            )
            .mappings()
            .all()
        )
        return {row["text_hash"]: json.loads(row["embedding_json"]) for row in rows}


def save(entries: list[tuple[str, list[float], str]]) -> None:
    """Persist embeddings: [(text_hash, embedding, model), ...]."""
    if not entries:
        return
    timestamp = datetime.now(UTC).isoformat()
    rows = [
        {
            "text_hash": h,
            "embedding_json": json.dumps(emb),
            "model": model,
            "created_at": timestamp,
        }
        for h, emb, model in entries
    ]
    with connection_scope() as conn:
        if conn.dialect.name == "mysql":
            stmt = mysql_insert(embedding_cache_table).prefix_with("IGNORE")
        else:
            stmt = sqlite_insert(embedding_cache_table).on_conflict_do_nothing(
                index_elements=["text_hash"]
            )
        conn.execute(stmt, rows)
