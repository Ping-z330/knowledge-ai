import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient


class HealthEndpointTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        temp_path = Path(self.temp_dir.name)
        self._env_backup = {
            key: os.environ.get(key)
            for key in ("DATABASE_URL", "CHROMA_DIR", "LLM_BASE_URL", "LLM_API_KEY")
        }
        os.environ["DATABASE_URL"] = f"sqlite:///{temp_path / 'test.db'}"
        os.environ["CHROMA_DIR"] = str(temp_path / "chroma")
        os.environ["LLM_BASE_URL"] = "http://llm.local/v1"
        os.environ["LLM_API_KEY"] = "test-key"

        from app.config import get_settings

        get_settings.cache_clear()

        from app.database import init_db

        init_db()

    def tearDown(self) -> None:
        for key, value in self._env_backup.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

        from app.config import get_settings

        get_settings.cache_clear()
        self.temp_dir.cleanup()

    def test_health_checks_database_chromadb_and_llm(self) -> None:
        from app.main import create_app

        mock_resp = MagicMock()
        mock_resp.status_code = 200

        with patch("httpx.get", return_value=mock_resp):
            client = TestClient(create_app())
            response = client.get("/health")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["checks"]["database"], "ok")
        self.assertEqual(body["checks"]["chromadb"], "ok")
        self.assertEqual(body["checks"]["llm"], "ok")


if __name__ == "__main__":
    unittest.main()
