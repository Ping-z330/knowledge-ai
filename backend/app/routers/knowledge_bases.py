"""知识库 CRUD 端点。"""

import logging
import shutil

from fastapi import APIRouter, Depends, HTTPException, Response, status

from ..auth import require_auth
from ..config import get_settings
from ..database import connection_scope
from ..repositories.knowledge_bases import KnowledgeBaseRepository
from ..schemas import KnowledgeBaseCreate, KnowledgeBaseRead, KnowledgeBaseUpdate
from ..services.indexing import (
    IndexingError,
    delete_knowledge_base_vectors,
    invalidate_keyword_index,
)

_logger = logging.getLogger(__name__)

router = APIRouter(
    # 前缀和标签用于组织 API 文档
    prefix="/api/knowledge-bases",
    tags=["knowledge-bases"],
    dependencies=[Depends(require_auth)],
)


# 列出所有知识库
@router.get("", response_model=list[KnowledgeBaseRead])
def list_knowledge_bases() -> list[dict]:
    with connection_scope() as connection:
        return KnowledgeBaseRepository(connection).list()

# 创建新的知识库
@router.post(
    "",
    response_model=KnowledgeBaseRead,
    status_code=status.HTTP_201_CREATED,
)
def create_knowledge_base(payload: KnowledgeBaseCreate) -> dict:
    with connection_scope() as connection:
        return KnowledgeBaseRepository(connection).create(payload)

# 获取指定知识库的详细信息
@router.get("/{knowledge_base_id}", response_model=KnowledgeBaseRead)
def get_knowledge_base(knowledge_base_id: str) -> dict:
    with connection_scope() as connection:
        kb = KnowledgeBaseRepository(connection).get(knowledge_base_id)
    if kb is None:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return kb

# 更新指定知识库的信息
@router.patch("/{knowledge_base_id}", response_model=KnowledgeBaseRead)
def update_knowledge_base(
    knowledge_base_id: str,
    payload: KnowledgeBaseUpdate,
) -> dict:
    with connection_scope() as connection:
        kb = KnowledgeBaseRepository(connection).update(knowledge_base_id, payload)
    if kb is None:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return kb

# 删除指定知识库（先删 DB，再尽力清理向量集合、BM25 索引和上传目录）
@router.delete("/{knowledge_base_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_knowledge_base(knowledge_base_id: str) -> Response:
    with connection_scope() as connection:
        deleted = KnowledgeBaseRepository(connection).delete(knowledge_base_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Knowledge base not found")

    try:
        delete_knowledge_base_vectors(knowledge_base_id=knowledge_base_id)
    except IndexingError:
        _logger.warning("Failed to delete vector collection for kb %s", knowledge_base_id)

    try:
        invalidate_keyword_index(knowledge_base_id=knowledge_base_id)
    except Exception:
        _logger.warning("Failed to invalidate keyword index for kb %s", knowledge_base_id)

    kb_upload_dir = get_settings().storage_dir / knowledge_base_id
    if kb_upload_dir.exists():
        try:
            shutil.rmtree(kb_upload_dir)
        except OSError:
            _logger.warning("Failed to remove upload directory %s", kb_upload_dir)

    return Response(status_code=status.HTTP_204_NO_CONTENT)
