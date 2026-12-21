"""Инвентаризация источника данных: сбор метаданных и контрольных сумм."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import Config
from app.formats import load_source_records
from app.models import Dataset, utcnow


class InventoryError(ValueError):
    """Некорректный источник данных."""


def resolve_source(folder: str) -> Path:
    """Разрешает путь и запрещает выход за пределы каталога источников."""
    candidate = Path(folder)
    if not candidate.is_absolute():
        candidate = (Config.BASE_DIR / candidate).resolve()
    else:
        candidate = candidate.resolve()
    root = Config.SOURCE_DIR.resolve()
    if candidate != root and root not in candidate.parents:
        raise InventoryError("Источник должен находиться внутри каталога data/source")
    if not candidate.is_dir():
        raise InventoryError(f"Каталог не найден: {folder}")
    return candidate


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def scan_folder(folder: str, source_format: str) -> dict[str, Any]:
    path = resolve_source(folder)
    files = sorted(p for p in path.rglob("*") if p.is_file())
    if not files:
        raise InventoryError("Каталог-источник пуст")

    digest = hashlib.sha256()
    total = 0
    mtimes: list[float] = []
    atimes: list[float] = []
    for f in files:
        rel = f.relative_to(path).as_posix()
        file_hash = _sha256_file(f)
        digest.update(rel.encode("utf-8"))
        digest.update(file_hash.encode("ascii"))
        total += f.stat().st_size
        mtimes.append(f.stat().st_mtime)
        atimes.append(f.stat().st_atime)

    try:
        records = load_source_records(path, source_format)
    except Exception as exc:
        raise InventoryError(f"Не удалось прочитать сообщения: {exc}") from exc
    if not records:
        raise InventoryError("В источнике нет сообщений")

    newest = datetime.fromtimestamp(max(mtimes), tz=timezone.utc).replace(tzinfo=None)
    oldest_access = datetime.fromtimestamp(min(atimes), tz=timezone.utc).replace(tzinfo=None)
    return {
        "path": path,
        "relative_path": path.relative_to(Config.BASE_DIR).as_posix(),
        "files": len(files),
        "size_bytes": total,
        "checksum": digest.hexdigest(),
        "records": len(records),
        "modified_at": newest,
        "last_accessed_at": oldest_access,
    }


def register_dataset(
    db,
    *,
    name: str,
    folder: str,
    source_format: str,
    business_process: str,
    category: str,
    description: str,
    owner_id: int,
    retention_days: int,
) -> Dataset:
    name = (name or "").strip()
    if len(name) < 3:
        raise InventoryError("Наименование должно содержать не менее 3 символов")
    if db.query(Dataset).filter(Dataset.name == name).first():
        raise InventoryError("Набор с таким наименованием уже существует")

    info = scan_folder(folder, source_format)
    dataset = Dataset(
        name=name,
        business_process=business_process,
        category=category,
        description=description,
        source_path=info["relative_path"],
        source_format=source_format,
        owner_id=owner_id,
        records_count=info["records"],
        size_bytes=info["size_bytes"],
        checksum=info["checksum"],
        file_count=info["files"],
        modified_at=info["modified_at"],
        last_accessed_at=info["last_accessed_at"],
        retention_days=retention_days,
        status="active",
    )
    db.add(dataset)
    db.commit()
    return dataset


def refresh_metadata(db, dataset: Dataset) -> Dataset:
    info = scan_folder(dataset.source_path, dataset.source_format)
    dataset.records_count = info["records"]
    dataset.size_bytes = info["size_bytes"]
    dataset.checksum = info["checksum"]
    dataset.file_count = info["files"]
    dataset.modified_at = info["modified_at"]
    dataset.last_accessed_at = info["last_accessed_at"]
    dataset.updated_at = utcnow()
    db.commit()
    return dataset


def touch(db, dataset: Dataset) -> None:
    dataset.last_accessed_at = utcnow()
    db.commit()
