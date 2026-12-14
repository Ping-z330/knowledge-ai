from datetime import UTC, datetime
import json
from uuid import uuid4

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.engine import Connection, RowMapping

from ..database import question_answers_table


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _to_dict(row: RowMapping | None) -> dict | None:
    if row is None:
        return None

    item = dict(row)
    item["sources"] = json.loads(item.pop("sources_json"))
    item["rating"] = item.get("rating")
    return item


_QA_COLUMNS = (
    question_answers_table.c.id,
    question_answers_table.c.knowledge_base_id,
    question_answers_table.c.conversation_id,
    question_answers_table.c.question,
    question_answers_table.c.answer,
    question_answers_table.c.sources_json,
    question_answers_table.c.top_k,
    question_answers_table.c.rating,
    question_answers_table.c.created_at,
)


class QuestionAnswerRepository:
    def __init__(self, connection: Connection) -> None:
        self.connection = connection

    def list_for_knowledge_base(
        self,
        knowledge_base_id: str,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> list[dict]:
        rows = (
            self.connection.execute(
                select(*_QA_COLUMNS)
                .where(
                    question_answers_table.c.knowledge_base_id == knowledge_base_id
                )
                .order_by(question_answers_table.c.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
            .mappings()
            .all()
        )
        return [_to_dict(row) for row in rows if row is not None]

    def get(self, answer_id: str) -> dict | None:
        row = (
            self.connection.execute(
                select(*_QA_COLUMNS).where(question_answers_table.c.id == answer_id)
            )
            .mappings()
            .first()
        )
        return _to_dict(row)

    def create(
        self,
        *,
        knowledge_base_id: str,
        question: str,
        answer: str,
        sources: list[dict],
        top_k: int,
        conversation_id: str = "",
    ) -> dict:
        answer_id = str(uuid4())
        timestamp = _now()
        conv_id = conversation_id or None
        self.connection.execute(
            insert(question_answers_table).values(
                id=answer_id,
                knowledge_base_id=knowledge_base_id,
                conversation_id=conv_id,
                question=question,
                answer=answer,
                sources_json=json.dumps(sources, ensure_ascii=False),
                top_k=top_k,
                created_at=timestamp,
            )
        )
        created = self.get(answer_id)
        if created is None:
            raise RuntimeError("Failed to create question answer")
        return created

    def list_by_conversation(self, conversation_id: str) -> list[dict]:
        rows = (
            self.connection.execute(
                select(*_QA_COLUMNS)
                .where(question_answers_table.c.conversation_id == conversation_id)
                .order_by(question_answers_table.c.created_at.asc())
            )
            .mappings()
            .all()
        )
        return [_to_dict(row) for row in rows if row is not None]

    def count_for_knowledge_base(self, knowledge_base_id: str) -> int:
        count = self.connection.execute(
            select(func.count())
            .select_from(question_answers_table)
            .where(question_answers_table.c.knowledge_base_id == knowledge_base_id)
        ).scalar()
        return int(count or 0)

    def update_rating(
        self,
        answer_id: str,
        rating: int,
        *,
        knowledge_base_id: str | None = None,
    ) -> dict | None:
        stmt = update(question_answers_table).where(
            question_answers_table.c.id == answer_id
        )
        if knowledge_base_id is not None:
            stmt = stmt.where(
                question_answers_table.c.knowledge_base_id == knowledge_base_id
            )
        result = self.connection.execute(stmt.values(rating=rating))
        if result.rowcount == 0:
            return None
        return self.get(answer_id)

    def delete(self, knowledge_base_id: str, answer_id: str) -> bool:
        result = self.connection.execute(
            delete(question_answers_table).where(
                question_answers_table.c.id == answer_id,
                question_answers_table.c.knowledge_base_id == knowledge_base_id,
            )
        )
        return result.rowcount > 0
