from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import delete, insert, select, update
from sqlalchemy.engine import Connection

from ..database import chunks_table, documents_table
from ..services.chunker import TextChunk


def _now() -> str:
    return datetime.now(UTC).isoformat()


_CHUNK_JOIN_COLUMNS = (
    chunks_table.c.id,
    chunks_table.c.knowledge_base_id,
    chunks_table.c.document_id,
    chunks_table.c.chunk_index,
    chunks_table.c.text,
    chunks_table.c.source_label,
    chunks_table.c.page_number,
    chunks_table.c.section_title,
    chunks_table.c.vector_id,
    chunks_table.c.created_at,
    documents_table.c.filename,
)


class ChunkRepository:
    def __init__(self, connection: Connection) -> None:
        self.connection = connection

    def list_for_knowledge_base(self, knowledge_base_id: str) -> list[dict]:
        rows = (
            self.connection.execute(
                select(*_CHUNK_JOIN_COLUMNS)
                .select_from(
                    chunks_table.join(
                        documents_table,
                        documents_table.c.id == chunks_table.c.document_id,
                    )
                )
                .where(chunks_table.c.knowledge_base_id == knowledge_base_id)
                .order_by(chunks_table.c.chunk_index.asc())
            )
            .mappings()
            .all()
        )
        return [dict(row) for row in rows]

    def list_for_document(self, document_id: str) -> list[dict]:
        rows = (
            self.connection.execute(
                select(*_CHUNK_JOIN_COLUMNS)
                .select_from(
                    chunks_table.join(
                        documents_table,
                        documents_table.c.id == chunks_table.c.document_id,
                    )
                )
                .where(chunks_table.c.document_id == document_id)
                .order_by(chunks_table.c.chunk_index.asc())
            )
            .mappings()
            .all()
        )
        return [dict(row) for row in rows]

    def replace_for_document(
        self,
        *,
        knowledge_base_id: str,
        document_id: str,
        chunks: list[TextChunk],
    ) -> list[dict]:
        self.connection.execute(
            delete(chunks_table).where(chunks_table.c.document_id == document_id)
        )

        if chunks:
            timestamp = _now()
            self.connection.execute(
                insert(chunks_table),
                [
                    {
                        "id": str(uuid4()),
                        "knowledge_base_id": knowledge_base_id,
                        "document_id": document_id,
                        "chunk_index": chunk.chunk_index,
                        "text": chunk.text,
                        "source_label": chunk.source_label,
                        "page_number": chunk.page_number,
                        "section_title": chunk.section_title,
                        "vector_id": None,
                        "created_at": timestamp,
                    }
                    for chunk in chunks
                ],
            )

        return self.list_for_document(document_id)

    def set_vector_ids(self, vector_ids_by_chunk_id: dict[str, str]) -> None:
        for chunk_id, vector_id in vector_ids_by_chunk_id.items():
            self.connection.execute(
                update(chunks_table)
                .where(chunks_table.c.id == chunk_id)
                .values(vector_id=vector_id)
            )
