"""Журнал действий пользователей."""
from __future__ import annotations

from flask import has_request_context, request

from app.models import AuditLog


def log(db, user, action: str, entity: str = "", entity_id: str | int = "",
        details: str = "", commit: bool = True) -> AuditLog:
    entry = AuditLog(
        user_id=getattr(user, "id", None) if user else None,
        username=getattr(user, "username", "system") if user else "system",
        action=action,
        entity=entity,
        entity_id=str(entity_id),
        details=details[:2000],
        ip=(request.remote_addr or "") if has_request_context() else "",
    )
    db.add(entry)
    if commit:
        db.commit()
    return entry
