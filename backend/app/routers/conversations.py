"""对话 CRUD 端点。"""

from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import delete, insert, select, update

from ..auth import require_auth
from ..database import (
    connection_scope,
    conversations_table,
    knowledge_bases_table,
    question_answers_table,
)
from ..repositories.question_answers import QuestionAnswerRepository

router = APIRouter(
    prefix="/api/knowledge-bases",
    tags=["conversations"],
    dependencies=[Depends(require_auth)],
)


def _now() -> str:
    return datetime.now(UTC).isoformat()


@router.post("/{knowledge_base_id}/conversations")
def create_conversation(knowledge_base_id: str) -> dict:
    conv_id = str(uuid4())
    timestamp = _now()
    with connection_scope() as conn:
        kb = conn.execute(
            select(knowledge_bases_table.c.id).where(
                knowledge_bases_table.c.id == knowledge_base_id
            )
        ).first()
        if kb is None:
            raise HTTPException(status_code=404, detail="Knowledge base not found")
        conn.execute(
            insert(conversations_table).values(
                id=conv_id,
                knowledge_base_id=knowledge_base_id,
                title="",
                created_at=timestamp,
                updated_at=timestamp,
            )
        )
    return {
        "id": conv_id,
        "knowledge_base_id": knowledge_base_id,
        "title": "",
        "created_at": timestamp,
    }


@router.get("/{knowledge_base_id}/conversations")
def list_conversations(knowledge_base_id: str) -> list[dict]:
    with connection_scope() as conn:
        rows = (
            conn.execute(
                select(
                    conversations_table.c.id,
                    conversations_table.c.knowledge_base_id,
                    conversations_table.c.title,
                    conversations_table.c.created_at,
                    conversations_table.c.updated_at,
                )
                .where(conversations_table.c.knowledge_base_id == knowledge_base_id)
                .order_by(conversations_table.c.updated_at.desc())
            )
            .mappings()
            .all()
        )
    return [dict(r) for r in rows]


@router.get("/{knowledge_base_id}/conversations/{conv_id}")
def get_conversation(knowledge_base_id: str, conv_id: str) -> dict:
    with connection_scope() as conn:
        row = (
            conn.execute(
                select(
                    conversations_table.c.id,
                    conversations_table.c.knowledge_base_id,
                    conversations_table.c.title,
                    conversations_table.c.created_at,
                    conversations_table.c.updated_at,
                ).where(
                    conversations_table.c.id == conv_id,
                    conversations_table.c.knowledge_base_id == knowledge_base_id,
                )
            )
            .mappings()
            .first()
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
        conv = dict(row)
        messages = QuestionAnswerRepository(conn).list_by_conversation(conv_id)
    conv["messages"] = messages
    return conv


@router.patch("/{knowledge_base_id}/conversations/{conv_id}")
def update_conversation(knowledge_base_id: str, conv_id: str, payload: dict) -> dict:
    title = (payload.get("title") or "").strip()
    with connection_scope() as conn:
        row = conn.execute(
            select(conversations_table.c.id).where(
                conversations_table.c.id == conv_id,
                conversations_table.c.knowledge_base_id == knowledge_base_id,
            )
        ).first()
        if row is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
        conn.execute(
            update(conversations_table)
            .where(conversations_table.c.id == conv_id)
            .values(title=title, updated_at=_now())
        )
    return {"id": conv_id, "title": title}


@router.delete(
    "/{knowledge_base_id}/conversations/{conv_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_conversation(knowledge_base_id: str, conv_id: str) -> Response:
    with connection_scope() as conn:
        conn.execute(
            update(question_answers_table)
            .where(question_answers_table.c.conversation_id == conv_id)
            .values(conversation_id=None)
        )
        result = conn.execute(
            delete(conversations_table).where(
                conversations_table.c.id == conv_id,
                conversations_table.c.knowledge_base_id == knowledge_base_id,
            )
        )
        if result.rowcount == 0:
            raise HTTPException(status_code=404, detail="Conversation not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
