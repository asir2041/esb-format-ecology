"""Резервное копирование, проверка целостности и восстановление."""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from flask import current_app

from config import Config
from app.models import Backup, utcnow


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _collect_files(since: datetime | None = None) -> list[Path]:
    files: list[Path] = []
    db_path = Config.INSTANCE_DIR / "ecology.db"
    if db_path.exists():
        files.append(db_path)
    for root in (Config.SOURCE_DIR, Config.DATA_DIR / "nosql"):
        if root.exists():
            files.extend(p for p in root.rglob("*") if p.is_file())
    if since is not None:
        stamp = since.timestamp()
        files = [f for f in files if f.stat().st_mtime >= stamp]
    return sorted(set(files))


def create_backup(db, user_id: int, kind: str = "full") -> Backup:
    kind = kind if kind in ("full", "incremental") else "full"
    since = None
    if kind == "incremental":
        last = (
            db.query(Backup)
            .filter(Backup.status.in_(("created", "verified")))
            .order_by(Backup.created_at.desc())
            .first()
        )
        since = last.created_at if last else None

    files = _collect_files(since)
    if not files:
        raise ValueError("Нет изменённых файлов для инкрементальной копии")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"backup_{kind}_{stamp}.zip"
    target = Config.BACKUP_DIR / filename

    manifest = []
    for f in files:
        try:
            arcname = f.relative_to(Config.BASE_DIR).as_posix()
        except ValueError:
            arcname = f.name
        manifest.append({"path": arcname, "sha256": _sha256(f), "size": f.stat().st_size})

    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for f, item in zip(files, manifest):
            try:
                zf.write(f, item["path"])
            except ValueError:
                zf.write(f, f.name)
                item["path"] = f.name
        zf.writestr("manifest.json", json.dumps(
            {"created_at": stamp, "kind": kind, "files": manifest},
            ensure_ascii=False, indent=2,
        ))

    record = Backup(
        filename=filename,
        kind=kind,
        size_bytes=target.stat().st_size,
        files_count=len(files),
        checksum=_sha256(target),
        status="created",
        created_by=user_id,
    )
    db.add(record)
    db.commit()
    return record


def verify_backup(db, backup: Backup) -> dict:
    path = Config.BACKUP_DIR / backup.filename
    if not path.exists():
        backup.status = "missing"
        backup.verified = False
        backup.verification_note = "Файл копии не найден"
        db.commit()
        return {"ok": False, "errors": ["Файл копии не найден"], "checked": 0}

    errors: list[str] = []
    checked = 0
    with zipfile.ZipFile(path) as zf:
        try:
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        except KeyError:
            manifest = {"files": []}
            errors.append("Отсутствует manifest.json")
        names = set(zf.namelist())
        for item in manifest.get("files", []):
            checked += 1
            name = item["path"]
            if name not in names:
                errors.append(f"Нет файла в архиве: {name}")
                continue
            data = zf.read(name)
            digest = hashlib.sha256(data).hexdigest()
            if digest != item["sha256"]:
                errors.append(f"Контрольная сумма не совпала: {name}")

    backup.verified = not errors
    backup.status = "verified" if not errors else "corrupt"
    backup.verification_note = "Целостность подтверждена" if not errors else "; ".join(errors[:5])
    db.commit()
    return {"ok": not errors, "errors": errors, "checked": checked}


def restore_backup(db, backup: Backup) -> dict:
    """Разворачивает копию в staging-каталог и проверяет БД. Живые данные не перезаписываются."""
    path = Config.BACKUP_DIR / backup.filename
    if not path.exists():
        raise FileNotFoundError("Файл копии не найден")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    staging = Config.INSTANCE_DIR / "restore" / f"{backup.id}_{stamp}"
    staging.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as zf:
        zf.extractall(staging)

    result = {"staging": str(staging), "db_ok": False, "files": 0, "errors": []}
    for f in staging.rglob("*"):
        if f.is_file():
            result["files"] += 1
    restored_db = next(staging.rglob("ecology.db"), None)
    if restored_db and restored_db.exists():
        try:
            con = sqlite3.connect(f"file:{restored_db}?mode=ro", uri=True)
            check = con.execute("PRAGMA integrity_check").fetchone()
            con.close()
            result["db_ok"] = bool(check and check[0] == "ok")
            if not result["db_ok"]:
                result["errors"].append("PRAGMA integrity_check не подтвердил БД")
        except sqlite3.Error as exc:
            result["errors"].append(str(exc))
    else:
        result["errors"].append("В копии отсутствует файл БД")

    backup.status = "restored" if result["db_ok"] else "restore_failed"
    backup.verification_note = (
        f"Восстановлено в {staging.name}; проверка БД: "
        f"{'успешно' if result['db_ok'] else 'ошибка'}"
    )
    db.commit()
    return result
