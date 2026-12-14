import logging
import threading
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import insert, select, update

from .database import connection_scope, tasks_table

_logger = logging.getLogger(__name__)

TASK_PARSE = "parse"
TASK_INDEX = "index"
TASK_INGEST = "ingest"


class TaskQueue:
    """数据库持久化任务队列（SQLite / MySQL），服务重启不丢任务。"""

    def __init__(self) -> None:
        self._worker_thread: threading.Thread | None = None
        self._running = False
        self._handlers: dict[str, object] = {}
        self._wakeup = threading.Event()
        self._poll_timeout = 30.0

    def register_handler(self, task_type: str, handler) -> None:
        self._handlers[task_type] = handler

    def enqueue(
        self,
        task_type: str,
        *,
        knowledge_base_id: str,
        document_id: str,
    ) -> str:
        task_id = str(uuid4())
        timestamp = datetime.now(UTC).isoformat()
        with connection_scope() as connection:
            connection.execute(
                insert(tasks_table).values(
                    id=task_id,
                    task_type=task_type,
                    knowledge_base_id=knowledge_base_id,
                    document_id=document_id,
                    status="pending",
                    attempts=0,
                    created_at=timestamp,
                    updated_at=timestamp,
                )
            )
        _logger.info("Enqueued %s task %s for doc %s", task_type, task_id, document_id)
        self._wakeup.set()
        return task_id

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._worker_thread = threading.Thread(target=self._run, daemon=True)
        self._worker_thread.start()
        _logger.info("Task worker started")

    def stop(self) -> None:
        self._running = False
        self._wakeup.set()
        if self._worker_thread:
            self._worker_thread.join(timeout=10)
        _logger.info("Task worker stopped")

    def reset(self) -> None:
        """Stop worker and clear handlers (for test isolation)."""
        self.stop()
        self._handlers.clear()

    def _run(self) -> None:
        while self._running:
            has_work = False
            try:
                has_work = self._process_one()
            except Exception:
                _logger.exception("Task worker error")
            if not has_work:
                self._wakeup.wait(timeout=self._poll_timeout)
                self._wakeup.clear()

    def _process_one(self) -> bool:
        with connection_scope() as connection:
            stmt = (
                select(
                    tasks_table.c.id,
                    tasks_table.c.task_type,
                    tasks_table.c.knowledge_base_id,
                    tasks_table.c.document_id,
                    tasks_table.c.attempts,
                )
                .where(tasks_table.c.status == "pending")
                .order_by(tasks_table.c.created_at.asc())
                .limit(1)
            )
            if connection.dialect.name == "mysql":
                stmt = stmt.with_for_update()

            row = connection.execute(stmt).mappings().first()
            if row is None:
                return False

            task = dict(row)
            connection.execute(
                update(tasks_table)
                .where(tasks_table.c.id == task["id"])
                .values(status="running", updated_at=datetime.now(UTC).isoformat())
            )

        handler = self._handlers.get(task["task_type"])
        if handler is None:
            self._finish_task(
                task["id"], "failed", f"Unknown task type: {task['task_type']}"
            )
            return True

        try:
            handler(task["knowledge_base_id"], task["document_id"])
        except Exception as exc:
            attempts = task["attempts"] + 1
            if attempts < 3:
                with connection_scope() as connection:
                    connection.execute(
                        update(tasks_table)
                        .where(tasks_table.c.id == task["id"])
                        .values(
                            status="pending",
                            attempts=attempts,
                            error_message=str(exc),
                            updated_at=datetime.now(UTC).isoformat(),
                        )
                    )
                _logger.warning(
                    "Task %s failed (attempt %d/3): %s", task["id"], attempts, exc
                )
            else:
                self._finish_task(task["id"], "failed", str(exc))
                _logger.error("Task %s permanently failed: %s", task["id"], exc)
        else:
            self._finish_task(task["id"], "completed")
            _logger.info("Task %s completed", task["id"])

        return True

    def _finish_task(self, task_id: str, status: str, error_message: str = "") -> None:
        with connection_scope() as connection:
            connection.execute(
                update(tasks_table)
                .where(tasks_table.c.id == task_id)
                .values(
                    status=status,
                    error_message=error_message or None,
                    updated_at=datetime.now(UTC).isoformat(),
                )
            )


# 全局单例
task_queue = TaskQueue()
