"""Документно-ориентированное NoSQL-хранилище сырых измерений (TinyDB).

Реляционная БД (SQLite) хранит агрегированные результаты, пригодные для
таблиц и отчётов. Сырые выборки времени (до 120 замеров на формат) удобнее
хранить документами: у каждого прогона свой набор полей и вложенная
структура. Для этого используется TinyDB — встраиваемое документное
хранилище (аналог MongoDB, не требующий отдельного сервера).
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from tinydb import Query, TinyDB

_lock = threading.Lock()


class BenchmarkStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _db(self) -> TinyDB:
        return TinyDB(self.path, indent=2, ensure_ascii=False)

    def save(self, document: dict[str, Any]) -> int:
        with _lock, self._db() as db:
            return db.insert(document)

    def by_run(self, run_id: int) -> list[dict[str, Any]]:
        with self._db() as db:
            q = Query()
            return db.search(q.run_id == run_id)

    def latest(self, limit: int = 10) -> list[dict[str, Any]]:
        with self._db() as db:
            docs = db.all()
        return docs[-limit:]

    def stats(self) -> dict[str, int]:
        with self._db() as db:
            docs = db.all()
        return {"documents": len(docs), "formats": len({d.get("format") for d in docs})}
