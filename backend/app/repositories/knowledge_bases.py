from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import delete, insert, select, update
from sqlalchemy.engine import Connection, RowMapping

from ..database import knowledge_bases_table
from ..schemas import KnowledgeBaseCreate, KnowledgeBaseUpdate


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _to_dict(row: RowMapping | None) -> dict | None:
    return dict(row) if row is not None else None


class KnowledgeBaseRepository:
    def __init__(self, connection: Connection) -> None:
        self.connection = connection

    def list(self) -> list[dict]:
        rows = (
            self.connection.execute(
                select(
                    knowledge_bases_table.c.id,
                    knowledge_bases_table.c.name,
                    knowledge_bases_table.c.description,
                    knowledge_bases_table.c.created_at,
                    knowledge_bases_table.c.updated_at,
                ).order_by(knowledge_bases_table.c.created_at.desc())
            )
            .mappings()
            .all()
        )
        return [dict(row) for row in rows]

    def get(self, knowledge_base_id: str) -> dict | None:
        row = (
            self.connection.execute(
                select(
                    knowledge_bases_table.c.id,
                    knowledge_bases_table.c.name,
                    knowledge_bases_table.c.description,
                    knowledge_bases_table.c.created_at,
                    knowledge_bases_table.c.updated_at,
                ).where(knowledge_bases_table.c.id == knowledge_base_id)
            )
            .mappings()
            .first()
        )
        return _to_dict(row)

    def create(self, payload: KnowledgeBaseCreate) -> dict:
        timestamp = _now()
        knowledge_base_id = str(uuid4())
        self.connection.execute(
            insert(knowledge_bases_table).values(
                id=knowledge_base_id,
                name=payload.name.strip(),
                description=payload.description.strip(),
                created_at=timestamp,
                updated_at=timestamp,
            )
        )
        created = self.get(knowledge_base_id)
        if created is None:
            raise RuntimeError("Failed to create knowledge base")
        return created

    def update(self, knowledge_base_id: str, payload: KnowledgeBaseUpdate) -> dict | None:
        existing = self.get(knowledge_base_id)
        if existing is None:
            return None

        name = payload.name.strip() if payload.name is not None else existing["name"]
        description = (
            payload.description.strip()
            if payload.description is not None
            else existing["description"]
        )
        self.connection.execute(
            update(knowledge_bases_table)
            .where(knowledge_bases_table.c.id == knowledge_base_id)
            .values(name=name, description=description, updated_at=_now())
        )
        return self.get(knowledge_base_id)

    def delete(self, knowledge_base_id: str) -> bool:
        result = self.connection.execute(
            delete(knowledge_bases_table).where(
                knowledge_bases_table.c.id == knowledge_base_id
            )
        )
        return result.rowcount > 0
