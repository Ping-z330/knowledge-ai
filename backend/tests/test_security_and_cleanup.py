import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient


class SecurityAndCleanupTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self._env_backup = {
            key: os.environ.get(key)
            for key in ("DATABASE_URL", "STORAGE_DIR", "CHROMA_DIR")
        }
        os.environ["DATABASE_URL"] = f"sqlite:///{self.root / 'test.db'}"
        os.environ["STORAGE_DIR"] = str(self.root / "uploads")
        os.environ["CHROMA_DIR"] = str(self.root / "chroma")

        from app.config import get_settings
        from app.database import dispose_engine, init_db
        from app.services.keyword_search import get_keyword_engine

        get_settings.cache_clear()
        dispose_engine()
        init_db()
        engine = get_keyword_engine()
        engine.set_persist_dir(self.root)
        engine.reset()

    def tearDown(self) -> None:
        from app.config import get_settings
        from app.database import dispose_engine
        from app.services.keyword_search import get_keyword_engine

        get_keyword_engine().reset()
        dispose_engine()
        for key, value in self._env_backup.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        get_settings.cache_clear()
        self.temp_dir.cleanup()

    def test_delete_knowledge_base_cleans_uploads_vectors_and_bm25(self) -> None:
        from app.database import connection_scope
        from app.repositories.knowledge_bases import KnowledgeBaseRepository
        from app.routers import knowledge_bases as kb_router
        from app.schemas import KnowledgeBaseCreate
        from app.services.indexing import _collection_name
        from app.services.keyword_search import get_keyword_engine

        with connection_scope() as conn:
            kb = KnowledgeBaseRepository(conn).create(
                KnowledgeBaseCreate(name="待清理库", description="测试")
            )

        kb_id = kb["id"]
        upload_dir = self.root / "uploads" / kb_id
        upload_dir.mkdir(parents=True, exist_ok=True)
        (upload_dir / "sample.md").write_text("hello", encoding="utf-8")

        kw = get_keyword_engine()
        kw.build_index(
            _collection_name(kb_id),
            ["星澜科技规范手册", "差旅报销标准说明", "故障分级与复盘流程"],
            [{"chunk_id": "c1"}, {"chunk_id": "c2"}, {"chunk_id": "c3"}],
        )
        self.assertEqual(len(kw.search(_collection_name(kb_id), "星澜", top_k=5)), 1)

        with patch.object(kb_router, "delete_knowledge_base_vectors") as mock_del_vec:
            resp = kb_router.delete_knowledge_base(kb_id)

        self.assertEqual(resp.status_code, 204)
        mock_del_vec.assert_called_once_with(knowledge_base_id=kb_id)
        self.assertFalse(upload_dir.exists())
        self.assertEqual(kw.search(_collection_name(kb_id), "星澜", top_k=5), [])

    def test_rate_question_answer_rejects_cross_kb_access(self) -> None:
        from app.database import connection_scope
        from app.repositories.knowledge_bases import KnowledgeBaseRepository
        from app.repositories.question_answers import QuestionAnswerRepository
        from app.routers import history
        from app.schemas import KnowledgeBaseCreate, RatingUpdate

        with connection_scope() as conn:
            kb_repo = KnowledgeBaseRepository(conn)
            kb_a = kb_repo.create(KnowledgeBaseCreate(name="库 A"))
            kb_b = kb_repo.create(KnowledgeBaseCreate(name="库 B"))
            qa_record = QuestionAnswerRepository(conn).create(
                knowledge_base_id=kb_a["id"],
                question="Q1",
                answer="A1",
                sources=[],
                top_k=5,
            )

        # 用库 B 路径修改库 A 的回答评分 → 应返回 404
        with self.assertRaises(HTTPException) as ctx:
            history.rate_question_answer(kb_b["id"], qa_record["id"], RatingUpdate(rating=1))
        self.assertEqual(ctx.exception.status_code, 404)

        with connection_scope() as conn:
            unchanged = QuestionAnswerRepository(conn).get(qa_record["id"])
        self.assertIsNone(unchanged["rating"])

        # 用正确的库 A 路径 → 应成功更新
        updated = history.rate_question_answer(
            kb_a["id"], qa_record["id"], RatingUpdate(rating=1)
        )
        self.assertEqual(updated["rating"], 1)

    def test_create_conversation_returns_404_for_missing_kb(self) -> None:
        from app.routers import conversations

        with self.assertRaises(HTTPException) as ctx:
            conversations.create_conversation("nonexistent-kb-id")
        self.assertEqual(ctx.exception.status_code, 404)

    def test_bm25_atomic_json_persistence_roundtrip(self) -> None:
        from app.services.keyword_search import KeywordSearchEngine

        persist_dir = self.root / "bm25_json"
        engine1 = KeywordSearchEngine()
        engine1.set_persist_dir(persist_dir)
        engine1.build_index(
            "kb_demo",
            ["星澜科技研发规范", "MySQL 数据库连接池配置", "前端浅灰纸面风格设计"],
            [{"chunk_id": "c1"}, {"chunk_id": "c2"}, {"chunk_id": "c3"}],
        )

        json_path = persist_dir / "keyword_indexes.json"
        self.assertTrue(json_path.exists())
        self.assertFalse((persist_dir / "keyword_indexes.pkl").exists())
        # 确保没有残留临时文件
        self.assertEqual(list(persist_dir.glob("*.tmp")), [])
        # 验证内容为合法 JSON
        raw = json.loads(json_path.read_text(encoding="utf-8"))
        self.assertIn("kb_demo", raw)

        # 用全新引擎实例从磁盘加载并验证搜索
        engine2 = KeywordSearchEngine()
        engine2.set_persist_dir(persist_dir)
        self.assertTrue(engine2.load_from_disk())
        results = engine2.search("kb_demo", "MySQL 连接池", top_k=5)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].metadata["chunk_id"], "c2")

    def test_rate_limiter_evicts_expired_ips_and_handles_invalid_content_length(self) -> None:
        from app.main import create_app
        from app.rate_limit import RateLimiter

        limiter = RateLimiter(max_requests=2, window_seconds=0.05)
        self.assertTrue(limiter.is_allowed("10.0.0.1"))
        self.assertTrue(limiter.is_allowed("10.0.0.1"))
        self.assertFalse(limiter.is_allowed("10.0.0.1"))

        time.sleep(0.08)
        limiter._sweep_stale(time.monotonic() - 0.05)
        self.assertNotIn("10.0.0.1", limiter._store)
        self.assertTrue(limiter.is_allowed("10.0.0.1"))

        client = TestClient(create_app())
        resp = client.post(
            "/api/auth/login",
            headers={"content-length": "not-a-number"},
            content=b"{}",
        )
        self.assertEqual(resp.status_code, 400)


if __name__ == "__main__":
    unittest.main()
