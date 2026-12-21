"""Жизненный цикл данных: правила хранения, архивирование, безопасное удаление.

Деструктивные операции выполняются только после подтверждения
уполномоченным пользователем (дата-стюард или администратор) и всегда
фиксируются в журнале. Файлы не уничтожаются безвозвратно сразу: каталог
перемещается в data/deleted, что позволяет восстановить данные из копии
или вручную.
"""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from config import Config
from app.models import ActionRequest, Dataset, RetentionRule, utcnow


def request_action(db, dataset: Dataset, user, action: str, reason: str = "") -> ActionRequest:
    if action not in ("archive", "delete"):
        raise ValueError("Недопустимое действие")
    if dataset.status != "active":
        raise ValueError("Набор уже архивирован или удалён")
    pending = (
        db.query(ActionRequest)
        .filter(
            ActionRequest.dataset_id == dataset.id,
            ActionRequest.status == "pending",
        )
        .first()
    )
    if pending:
        raise ValueError("По этому набору уже есть заявка на рассмотрении")
    req = ActionRequest(
        dataset_id=dataset.id,
        requested_by=user.id,
        action=action,
        reason=reason,
        status="pending",
    )
    db.add(req)
    db.commit()
    return req


def approve_request(db, req: ActionRequest, approver) -> str:
    if req.status != "pending":
        raise ValueError("Заявка уже рассмотрена")
    dataset = db.get(Dataset, req.dataset_id)
    if dataset is None:
        raise ValueError("Набор данных не найден")

    if req.action == "archive":
        dataset.status = "archived"
        dataset.archived_at = utcnow()
        result = "Набор переведён в архив"
    else:
        src = (Config.BASE_DIR / dataset.source_path).resolve()
        if src.exists() and Config.SOURCE_DIR.resolve() in src.parents:
            target_dir = Config.DATA_DIR / "deleted"
            target_dir.mkdir(parents=True, exist_ok=True)
            target = target_dir / f"{datetime.now():%Y%m%d_%H%M%S}_{src.name}"
            shutil.move(str(src), str(target))
        dataset.status = "deleted"
        dataset.archived_at = utcnow()
        result = "Набор удалён из активного контура (файлы перемещены в data/deleted)"

    req.status = "approved"
    req.approved_by = approver.id
    req.decided_at = utcnow()
    db.commit()
    return result


def reject_request(db, req: ActionRequest, approver) -> None:
    if req.status != "pending":
        raise ValueError("Заявка уже рассмотрена")
    req.status = "rejected"
    req.approved_by = approver.id
    req.decided_at = utcnow()
    db.commit()


def seed_rules(db) -> None:
    defaults = [
        ("Интеграционные сообщения", 365, "archive"),
        ("Справочники", 730, "archive"),
        ("Журналы обмена", 180, "delete"),
        ("Персональные данные", 90, "delete"),
    ]
    for category, days, action in defaults:
        if not db.query(RetentionRule).filter(RetentionRule.category == category).first():
            db.add(RetentionRule(category=category, retention_days=days, action=action))
    db.commit()


def retention_candidates(db) -> list[dict]:
    rules = {r.category: r for r in db.query(RetentionRule).filter(RetentionRule.enabled).all()}
    out = []
    for d in db.query(Dataset).filter(Dataset.status == "active").all():
        rule = rules.get(d.category)
        limit = rule.retention_days if rule else d.retention_days
        age = (utcnow() - (d.last_accessed_at or d.modified_at)).days
        if age > limit:
            out.append({
                "dataset": d,
                "age": age,
                "limit": limit,
                "action": rule.action if rule else "archive",
                "reclaim_bytes": d.size_bytes,
            })
    out.sort(key=lambda x: x["reclaim_bytes"], reverse=True)
    return out
