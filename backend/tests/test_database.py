import os
import tempfile
import unittest
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.dialects import mysql
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.schema import CreateIndex, CreateTable


class DatabaseLayerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = f"sqlite:///{Path(self.temp_dir.name) / 'test.db'}"

        from app.config import get_settings
        from app.database import dispose_engine

        get_settings.cache_clear()
        dispose_engine()

    def tearDown(self) -> None:
        from app.config import get_settings
        from app.database import dispose_engine

        dispose_engine()
        if self._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = self._old_db_url
        get_settings.cache_clear()
        self.temp_dir.cleanup()

    def test_normalize_database_url(self) -> None:
        from app.database import normalize_database_url

        self.assertEqual(
            normalize_database_url("sqlite:///tmp/test.db"),
            "sqlite:///tmp/test.db",
        )
        self.assertEqual(
            normalize_database_url("mysql://user:pass@127.0.0.1:3306/ka"),
            "mysql+pymysql://user:pass@127.0.0.1:3306/ka",
        )
        self.assertEqual(
            normalize_database_url("mysql+pymysql://user:pass@127.0.0.1:3306/ka"),
            "mysql+pymysql://user:pass@127.0.0.1:3306/ka",
        )
        with self.assertRaises(ValueError):
            normalize_database_url("postgresql://user:pass@localhost/ka")

    def test_mysql_ddl_compiles_with_innodb_utf8mb4_and_valid_keys(self) -> None:
        from app.database import embedding_cache_table, metadata

        mysql_dialect = mysql.dialect()
        compiled_tables = []
        for table in metadata.sorted_tables:
            ddl = str(CreateTable(table).compile(dialect=mysql_dialect))
            compiled_tables.append(ddl)
            self.assertIn("ENGINE=InnoDB", ddl)
            self.assertIn("CHARSET=utf8mb4", ddl)
            # 主键与索引列在 MySQL 中必须是 VARCHAR/INTEGER，不能是 TEXT
            for col in table.primary_key.columns:
                col_ddl = col.type.compile(dialect=mysql_dialect)
                self.assertNotIn("TEXT", col_ddl.upper(), f"{table.name}.{col.name}")
            for index in table.indexes:
                idx_ddl = str(CreateIndex(index).compile(dialect=mysql_dialect))
                self.assertIn("CREATE INDEX", idx_ddl)
                for col in index.columns:
                    col_ddl = col.type.compile(dialect=mysql_dialect)
                    self.assertNotIn(
                        "TEXT", col_ddl.upper(), f"index {index.name} on {col.name}"
                    )

        full_ddl = "\n".join(compiled_tables)
        self.assertIn("LONGTEXT", full_ddl)

        insert_stmt = mysql_insert(embedding_cache_table).prefix_with("IGNORE")
        compiled_insert = str(insert_stmt.compile(dialect=mysql_dialect))
        self.assertTrue(compiled_insert.startswith("INSERT IGNORE INTO embedding_cache"))

    def test_mysql_engine_configuration_without_network(self) -> None:
        from app.config import get_settings
        from app.database import dispose_engine, get_engine

        os.environ["DATABASE_URL"] = "mysql://ka_user:ka_pass@127.0.0.1:3306/ka_db"
        get_settings.cache_clear()
        dispose_engine()

        engine = get_engine()
        self.assertEqual(engine.dialect.name, "mysql")
        self.assertEqual(engine.driver, "pymysql")
        self.assertTrue(engine.pool._pre_ping)

    def test_init_db_upgrades_legacy_question_answers_table(self) -> None:
        from app.database import connection_scope, get_engine, init_db
        from sqlalchemy import inspect

        with connection_scope() as conn:
            conn.execute(
                text(
                    """
                    CREATE TABLE knowledge_bases (
                        id VARCHAR(64) PRIMARY KEY,
                        name VARCHAR(255) NOT NULL,
                        description TEXT NOT NULL,
                        created_at VARCHAR(64) NOT NULL,
                        updated_at VARCHAR(64) NOT NULL
                    )
                    """
                )
            )
            conn.execute(
                text(
                    """
                    CREATE TABLE question_answers (
                        id VARCHAR(64) PRIMARY KEY,
                        knowledge_base_id VARCHAR(64) NOT NULL,
                        question TEXT NOT NULL,
                        answer TEXT NOT NULL,
                        sources_json TEXT NOT NULL,
                        top_k INTEGER NOT NULL,
                        created_at VARCHAR(64) NOT NULL
                    )
                    """
                )
            )

        init_db()

        inspector = inspect(get_engine())
        columns = {col["name"] for col in inspector.get_columns("question_answers")}
        indexes = {idx["name"] for idx in inspector.get_indexes("question_answers")}
        self.assertIn("rating", columns)
        self.assertIn("conversation_id", columns)
        self.assertIn("idx_question_answers_conversation_id", indexes)

    def test_embedding_cache_save_and_deduplicate(self) -> None:
        from app.database import init_db
        from app.services import embedding_cache

        init_db()
        h1 = embedding_cache.text_hash("hello", "test-model")
        h2 = embedding_cache.text_hash("world", "test-model")

        embedding_cache.save([(h1, [0.1, 0.2], "test-model")])
        # 重复插入同一个 hash 不应报错，且保留原值
        embedding_cache.save(
            [
                (h1, [9.9, 9.9], "test-model"),
                (h2, [0.3, 0.4], "test-model"),
            ]
        )

        cached = embedding_cache.get_cached([h1, h2, "missing"])
        self.assertEqual(cached[h1], [0.1, 0.2])
        self.assertEqual(cached[h2], [0.3, 0.4])
        self.assertNotIn("missing", cached)

    def test_cascade_delete_and_task_queue_roundtrip(self) -> None:
        from app.database import connection_scope, init_db
        from app.repositories.documents import DocumentRepository
        from app.repositories.knowledge_bases import KnowledgeBaseRepository
        from app.schemas import KnowledgeBaseCreate
        from app.task_queue import TASK_PARSE, TaskQueue

        init_db()
        with connection_scope() as conn:
            kb = KnowledgeBaseRepository(conn).create(
                KnowledgeBaseCreate(name="测试库", description="说明")
            )
            doc = DocumentRepository(conn).create_uploaded(
                knowledge_base_id=kb["id"],
                filename="a.txt",
                content_type="text/plain",
                storage_path="/tmp/a.txt",
            )

        handled: list[tuple[str, str]] = []
        tq = TaskQueue()
        tq.register_handler(TASK_PARSE, lambda kb_id, doc_id: handled.append((kb_id, doc_id)))
        tq.enqueue(TASK_PARSE, knowledge_base_id=kb["id"], document_id=doc["id"])
        self.assertTrue(tq._process_one())
        self.assertEqual(handled, [(kb["id"], doc["id"])])
        self.assertFalse(tq._process_one())

        # 删除知识库后，关联文档应通过外键级联删除
        with connection_scope() as conn:
            self.assertTrue(KnowledgeBaseRepository(conn).delete(kb["id"]))
            self.assertIsNone(DocumentRepository(conn).get(doc["id"]))


if __name__ == "__main__":
    unittest.main()
