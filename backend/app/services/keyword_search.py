import json
import logging
import os
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

_logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class KeywordSearchResult:
    text: str
    score: float
    metadata: dict


class KeywordSearchEngine:
    """BM25 关键词检索引擎，内存缓存，按知识库分索引，使用原子 JSON 快照持久化。"""

    def __init__(self) -> None:
        self._indexes: dict[str, "BM25OkapiWrapper"] = {}
        self._timers: dict[str, threading.Timer] = {}
        self._lock = threading.Lock()
        self._persist_dir: Path | None = None

    def set_persist_dir(self, directory: Path) -> None:
        """Set the directory for auto-persisting index snapshots."""
        self._persist_dir = directory

    def build_index(
        self,
        collection_name: str,
        texts: list[str],
        metadatas: list[dict],
    ) -> None:
        from rank_bm25 import BM25Okapi

        tokenized = [_tokenize(text) for text in texts]
        with self._lock:
            self._indexes[collection_name] = BM25OkapiWrapper(
                bm25=BM25Okapi(tokenized),
                texts=list(texts),
                metadatas=list(metadatas),
            )
        _logger.info(
            "BM25 index built for %s with %d documents", collection_name, len(texts)
        )
        self._save()

    def schedule_rebuild(
        self,
        collection_name: str,
        texts: list[str],
        metadatas: list[dict],
        delay: float = 3.0,
    ) -> None:
        """延迟重建 BM25 索引，避免批量索引时反复全量重建。"""
        with self._lock:
            existing = self._timers.pop(collection_name, None)
            if existing is not None:
                existing.cancel()

            timer = threading.Timer(
                delay, self.build_index, args=[collection_name, texts, metadatas]
            )
            self._timers[collection_name] = timer
            timer.start()
        _logger.debug(
            "BM25 rebuild scheduled for %s in %.1fs", collection_name, delay
        )

    def invalidate(self, collection_name: str) -> None:
        with self._lock:
            self._indexes.pop(collection_name, None)
            timer = self._timers.pop(collection_name, None)
            if timer is not None:
                timer.cancel()
        self._save()

    def reset(self) -> None:
        """Clear all cached indexes and cancel pending rebuild timers (for test isolation)."""
        with self._lock:
            for timer in self._timers.values():
                timer.cancel()
            self._indexes.clear()
            self._timers.clear()
        path = self._persist_path()
        if path is not None:
            try:
                path.unlink(missing_ok=True)
            except Exception:
                pass

    def search(
        self,
        collection_name: str,
        query: str,
        *,
        top_k: int = 20,
    ) -> list[KeywordSearchResult]:
        with self._lock:
            index = self._indexes.get(collection_name)
        if index is None:
            return []

        tokenized_query = _tokenize(query)
        scores = index.bm25.get_scores(tokenized_query)

        ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)[:top_k]
        max_score = ranked[0][1] if ranked else 1.0

        results: list[KeywordSearchResult] = []
        for idx, raw_score in ranked:
            if raw_score <= 0:
                continue
            results.append(
                KeywordSearchResult(
                    text=index.texts[idx],
                    score=raw_score / max_score if max_score > 0 else 0.0,
                    metadata=index.metadatas[idx],
                )
            )
        return results

    # ── 持久化（安全 JSON + 原子替换） ────────────────────────────────

    def _persist_path(self) -> Path | None:
        if self._persist_dir is None:
            return None
        return self._persist_dir / "keyword_indexes.json"

    def _save(self) -> None:
        path = self._persist_path()
        if path is None:
            return
        with self._lock:
            payload = {
                name: {
                    "texts": wrapper.texts,
                    "metadatas": wrapper.metadatas,
                }
                for name, wrapper in self._indexes.items()
            }
        tmp_path: str | None = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=str(path.parent),
                prefix="keyword_indexes.",
                suffix=".tmp",
                delete=False,
            ) as tmp_file:
                tmp_path = tmp_file.name
                json.dump(payload, tmp_file, ensure_ascii=False)
                tmp_file.flush()
                os.fsync(tmp_file.fileno())
            os.replace(tmp_path, path)
            _logger.debug(
                "Keyword indexes saved to %s (%d collections)", path, len(payload)
            )
        except Exception:
            if tmp_path:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
            _logger.warning("Failed to save keyword indexes to disk", exc_info=True)

    def load_from_disk(self) -> bool:
        """从安全 JSON 快照加载并重建 BM25 索引。成功返回 True。"""
        path = self._persist_path()
        if path is None or not path.exists():
            return False
        try:
            from rank_bm25 import BM25Okapi

            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if not isinstance(raw, dict):
                return False

            rebuilt: dict[str, BM25OkapiWrapper] = {}
            for name, entry in raw.items():
                if not isinstance(entry, dict):
                    continue
                texts = entry.get("texts")
                metadatas = entry.get("metadatas")
                if (
                    not isinstance(texts, list)
                    or not isinstance(metadatas, list)
                    or len(texts) != len(metadatas)
                ):
                    continue
                if not texts:
                    continue
                tokenized = [_tokenize(str(t)) for t in texts]
                rebuilt[str(name)] = BM25OkapiWrapper(
                    bm25=BM25Okapi(tokenized),
                    texts=[str(t) for t in texts],
                    metadatas=metadatas,
                )

            with self._lock:
                self._indexes.update(rebuilt)
            _logger.info("Loaded %d keyword indexes from %s", len(rebuilt), path)
            return True
        except Exception:
            _logger.warning("Failed to load keyword indexes from disk", exc_info=True)
            return False


class BM25OkapiWrapper:
    def __init__(
        self,
        bm25: object,
        texts: list[str],
        metadatas: list[dict],
    ) -> None:
        self.bm25 = bm25
        self.texts = texts
        self.metadatas = metadatas


def _tokenize(text: str) -> list[str]:
    """简单的中英文分词：英文按空白+标点，中文按 bigram。"""
    import re

    tokens: list[str] = []
    for match in re.finditer(r"[一-鿿]+|[a-zA-Z]+|\d+", text.lower()):
        token = match.group()
        if re.match(r"[一-鿿]", token):
            tokens.extend(token[i : i + 2] for i in range(len(token)))
        else:
            tokens.append(token)
    return tokens


_keyword_engine: KeywordSearchEngine | None = None
_engine_lock = threading.Lock()


def get_keyword_engine() -> KeywordSearchEngine:
    global _keyword_engine
    if _keyword_engine is None:
        with _engine_lock:
            if _keyword_engine is None:
                _keyword_engine = KeywordSearchEngine()
    return _keyword_engine
