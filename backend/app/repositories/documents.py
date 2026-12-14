from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.engine import Connection, RowMapping

from ..database import documents_table


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _to_dict(row: RowMapping | None) -> dict | None:
    return dict(row) if row is not None else None


_DOCUMENT_COLUMNS = (
    documents_table.c.id,
    documents_table.c.knowledge_base_id,
    documents_table.c.filename,
    documents_table.c.content_type,
    documents_table.c.storage_path,
    documents_table.c.parse_status,
    documents_table.c.index_status,
    documents_table.c.error_message,
    documents_table.c.created_at,
    documents_table.c.updated_at,
)


class DocumentRepository:
    def __init__(self, connection: Connection) -> None:
        self.connection = connection

    def list_for_knowledge_base(
        self, knowledge_base_id: str, *, limit: int = 50, offset: int = 0
    ) -> list[dict]:
        rows = (
            self.connection.execute(
                select(*_DOCUMENT_COLUMNS)
                .where(documents_table.c.knowledge_base_id == knowledge_base_id)
                .order_by(documents_table.c.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
            .mappings()
            .all()
        )
        return [dict(row) for row in rows]

    def count_for_knowledge_base(self, knowledge_base_id: str) -> int:
        count = self.connection.execute(
            select(func.count())
            .select_from(documents_table)
            .where(documents_table.c.knowledge_base_id == knowledge_base_id)
        ).scalar()
        return int(count or 0)

    def list_pending_parse(self, knowledge_base_id: str) -> list[dict]:
        rows = (
            self.connection.execute(
                select(*_DOCUMENT_COLUMNS)
                .where(
                    documents_table.c.knowledge_base_id == knowledge_base_id,
                    documents_table.c.parse_status.in_(("uploaded", "failed")),
                )
                .order_by(documents_table.c.created_at.asc())
            )
            .mappings()
            .all()
        )
        return [dict(row) for row in rows]

    def list_pending_index(self, knowledge_base_id: str) -> list[dict]:
        rows = (
            self.connection.execute(
                select(*_DOCUMENT_COLUMNS)
                .where(
                    documents_table.c.knowledge_base_id == knowledge_base_id,
                    documents_table.c.parse_status == "parsed",
                    documents_table.c.index_status.in_(("pending", "failed")),
                )
                .order_by(documents_table.c.created_at.asc())
            )
            .mappings()
            .all()
        )
        return [dict(row) for row in rows]

    def list_parsed(self, knowledge_base_id: str) -> list[dict]:
        rows = (
            self.connection.execute(
                select(*_DOCUMENT_COLUMNS)
                .where(
                    documents_table.c.knowledge_base_id == knowledge_base_id,
                    documents_table.c.parse_status == "parsed",
                )
                .order_by(documents_table.c.created_at.asc())
            )
            .mappings()
            .all()
        )
        return [dict(row) for row in rows]

    def get(self, document_id: str) -> dict | None:
        row = (
            self.connection.execute(
                select(*_DOCUMENT_COLUMNS).where(documents_table.c.id == document_id)
            )
            .mappings()
            .first()
        )
        return _to_dict(row)

    def create_uploaded(
        self,
        *,
        knowledge_base_id: str,
        filename: str,
        content_type: str,
        storage_path: str,
    ) -> dict:
        timestamp = _now()
        document_id = str(uuid4())
        self.connection.execute(
            insert(documents_table).values(
                id=document_id,
                knowledge_base_id=knowledge_base_id,
                filename=filename,
                content_type=content_type,
                storage_path=storage_path,
                parse_status="uploaded",
                index_status="pending",
                error_message=None,
                created_at=timestamp,
                updated_at=timestamp,
            )
        )
        created = self.get(document_id)
        if created is None:
            raise RuntimeError("Failed to create document")
        return created

    def update_parse_status(
        self,
        document_id: str,
        *,
        parse_status: str,
        error_message: str | None = None,
    ) -> dict | None:
        self.connection.execute(
            update(documents_table)
            .where(documents_table.c.id == document_id)
            .values(
                parse_status=parse_status,
                error_message=error_message,
                updated_at=_now(),
            )
        )
        return self.get(document_id)

    def update_index_status(
        self,
        document_id: str,
        *,
        index_status: str,
        error_message: str | None = None,
    ) -> dict | None:
        self.connection.execute(
            update(documents_table)
            .where(documents_table.c.id == document_id)
            .values(
                index_status=index_status,
                error_message=error_message,
                updated_at=_now(),
            )
        )
        return self.get(document_id)

    def update_parse_and_index_status(
        self,
        document_id: str,
        *,
        parse_status: str,
        index_status: str,
        error_message: str | None = None,
    ) -> dict | None:
        self.connection.execute(
            update(documents_table)
            .where(documents_table.c.id == document_id)
            .values(
                parse_status=parse_status,
                index_status=index_status,
                error_message=error_message,
                updated_at=_now(),
            )
        )
        return self.get(document_id)

    def delete(self, knowledge_base_id: str, document_id: str) -> dict | None:
        existing = self.get(document_id)
        if existing is None or existing["knowledge_base_id"] != knowledge_base_id:
            return None

        self.connection.execute(
            delete(documents_table).where(
                documents_table.c.id == document_id,
                documents_table.c.knowledge_base_id == knowledge_base_id,
            )
        )
        return existing
