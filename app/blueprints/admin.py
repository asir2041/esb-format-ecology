"""Администрирование: пользователи и роли, правила хранения, заявки, резервные копии."""
from __future__ import annotations

from sqlalchemy import select

from flask import (
    Blueprint, abort, flash, g, redirect, render_template, request, url_for
)

from app.auth import hash_password, login_required, roles_required
from app.db import Session
from app.models import (
    ActionRequest, Backup, Dataset, RetentionRule, User, utcnow
)
from app.services import audit, backup as backup_service, lifecycle, settings as settings_service
from config import Config

bp = Blueprint("admin", __name__, url_prefix="/admin")

ROLE_CHOICES = ("owner", "steward", "admin", "auditor")


@bp.route("/users")
@roles_required("admin")
def users():
    db = Session()
    rows = list(db.scalars(select(User).order_by(User.created_at)))
    return render_template("admin/users.html", users=rows, roles=ROLE_CHOICES)


@bp.route("/users/create", methods=("POST",))
@roles_required("admin")
def create_user():
    db = Session()
    username = (request.form.get("username") or "").strip()
    password = request.form.get("password") or ""
    role = request.form.get("role", "owner")
    if len(username) < 3:
        flash("Имя пользователя должно содержать не менее 3 символов.", "danger")
    elif len(password) < 8:
        flash("Пароль должен содержать не менее 8 символов.", "danger")
    elif role not in ROLE_CHOICES:
        flash("Недопустимая роль.", "danger")
    elif db.query(User).filter(User.username == username).first():
        flash("Пользователь с таким именем уже существует.", "danger")
    else:
        user = User(
            username=username,
            full_name=request.form.get("full_name", ""),
            email=request.form.get("email", ""),
            role=role,
            password_hash=hash_password(password),
        )
        db.add(user)
        db.commit()
        audit.log(db, g.user, "user_create", "user", user.id, f"Создан пользователь {username} ({role})")
        flash(f"Пользователь {username} создан.", "success")
    return redirect(url_for("admin.users"))


@bp.route("/users/<int:user_id>/role", methods=("POST",))
@roles_required("admin")
def change_role(user_id: int):
    db = Session()
    user = db.get(User, user_id) or abort(404)
    role = request.form.get("role", "")
    if role not in ROLE_CHOICES:
        flash("Недопустимая роль.", "danger")
    elif user.id == g.user.id and role != "admin":
        flash("Нельзя лишить себя прав администратора.", "warning")
    else:
        old = user.role
        user.role = role
        db.commit()
        audit.log(db, g.user, "user_role", "user", user.id, f"Роль: {old} → {role}")
        flash("Роль пользователя изменена.", "success")
    return redirect(url_for("admin.users"))


@bp.route("/users/<int:user_id>/toggle", methods=("POST",))
@roles_required("admin")
def toggle_user(user_id: int):
    db = Session()
    user = db.get(User, user_id) or abort(404)
    if user.id == g.user.id:
        flash("Нельзя заблокировать собственную учётную запись.", "warning")
    else:
        user.is_active = not user.is_active
        db.commit()
        audit.log(db, g.user, "user_toggle", "user", user.id,
                  "Учётная запись активирована" if user.is_active else "Учётная запись заблокирована")
        flash("Статус учётной записи изменён.", "success")
    return redirect(url_for("admin.users"))


@bp.route("/users/<int:user_id>/password", methods=("POST",))
@roles_required("admin")
def reset_password(user_id: int):
    db = Session()
    user = db.get(User, user_id) or abort(404)
    password = request.form.get("password") or ""
    if len(password) < 8:
        flash("Пароль должен содержать не менее 8 символов.", "danger")
    else:
        user.password_hash = hash_password(password)
        db.commit()
        audit.log(db, g.user, "user_password_reset", "user", user.id, "Пароль сброшен администратором")
        flash("Пароль сброшен.", "success")
    return redirect(url_for("admin.users"))


@bp.route("/retention", methods=("GET", "POST"))
@roles_required("steward", "admin")
def retention():
    db = Session()
    if request.method == "POST":
        category = (request.form.get("category") or "").strip()
        if not category:
            flash("Укажите категорию.", "danger")
        else:
            rule = db.query(RetentionRule).filter(RetentionRule.category == category).first()
            if rule is None:
                rule = RetentionRule(category=category)
                db.add(rule)
            rule.retention_days = max(1, request.form.get("retention_days", 365, type=int))
            rule.action = request.form.get("action", "archive")
            rule.enabled = bool(request.form.get("enabled"))
            db.commit()
            audit.log(db, g.user, "retention_update", "rule", rule.id,
                      f"{category}: {rule.retention_days} дн., {rule.action}")
            flash("Правило хранения сохранено.", "success")
        return redirect(url_for("admin.retention"))

    rules = list(db.scalars(select(RetentionRule).order_by(RetentionRule.category)))
    candidates = lifecycle.retention_candidates(db)
    return render_template("admin/retention.html", rules=rules, candidates=candidates)


@bp.route("/retention/<int:rule_id>/delete", methods=("POST",))
@roles_required("admin")
def delete_rule(rule_id: int):
    db = Session()
    rule = db.get(RetentionRule, rule_id) or abort(404)
    db.delete(rule)
    db.commit()
    audit.log(db, g.user, "retention_delete", "rule", rule_id, f"Удалено правило {rule.category}")
    flash("Правило удалено.", "success")
    return redirect(url_for("admin.retention"))


@bp.route("/requests")
@roles_required("steward", "admin")
def requests_list():
    db = Session()
    rows = list(db.scalars(select(ActionRequest).order_by(ActionRequest.created_at.desc())))
    return render_template("admin/requests.html", requests=rows)


@bp.route("/requests/<int:req_id>/<action>", methods=("POST",))
@roles_required("steward", "admin")
def decide_request(req_id: int, action: str):
    db = Session()
    req = db.get(ActionRequest, req_id) or abort(404)
    try:
        if action == "approve":
            msg = lifecycle.approve_request(db, req, g.user)
            audit.log(db, g.user, "request_approve", "dataset", req.dataset_id, msg)
            flash(msg, "success")
        elif action == "reject":
            lifecycle.reject_request(db, req, g.user)
            audit.log(db, g.user, "request_reject", "dataset", req.dataset_id, "Заявка отклонена")
            flash("Заявка отклонена.", "info")
        else:
            abort(404)
    except Exception as exc:
        flash(f"Операция не выполнена: {exc}", "danger")
    return redirect(url_for("admin.requests_list"))


@bp.route("/backups")
@roles_required("admin")
def backups():
    db = Session()
    rows = list(db.scalars(select(Backup).order_by(Backup.created_at.desc())))
    return render_template("admin/backups.html", backups=rows)


@bp.route("/backups/create", methods=("POST",))
@roles_required("admin")
def create_backup():
    db = Session()
    kind = request.form.get("kind", "full")
    try:
        rec = backup_service.create_backup(db, g.user.id, kind)
    except Exception as exc:
        flash(f"Копия не создана: {exc}", "danger")
    else:
        audit.log(db, g.user, "backup_create", "backup", rec.id,
                  f"{kind}: {rec.filename}, {rec.files_count} файлов")
        flash(f"Копия {rec.filename} создана ({rec.files_count} файлов).", "success")
    return redirect(url_for("admin.backups"))


@bp.route("/backups/<int:backup_id>/verify", methods=("POST",))
@roles_required("admin")
def verify_backup(backup_id: int):
    db = Session()
    rec = db.get(Backup, backup_id) or abort(404)
    result = backup_service.verify_backup(db, rec)
    audit.log(db, g.user, "backup_verify", "backup", rec.id,
              f"Проверено файлов: {result['checked']}; ошибок: {len(result['errors'])}")
    if result["ok"]:
        flash(f"Целостность подтверждена ({result['checked']} файлов).", "success")
    else:
        flash("Обнаружены ошибки: " + "; ".join(result["errors"][:3]), "danger")
    return redirect(url_for("admin.backups"))


@bp.route("/backups/<int:backup_id>/restore", methods=("POST",))
@roles_required("admin")
def restore_backup(backup_id: int):
    db = Session()
    rec = db.get(Backup, backup_id) or abort(404)
    try:
        result = backup_service.restore_backup(db, rec)
    except Exception as exc:
        flash(f"Восстановление не выполнено: {exc}", "danger")
    else:
        state = "успешно" if result["db_ok"] else "с ошибками"
        flash(f"Восстановление {state}: {result['files']} файлов, каталог {result['staging']}.", 
              "success" if result["db_ok"] else "warning")
        audit.log(db, g.user, "backup_restore", "backup", rec.id,
                  f" staging={result['staging']}, db_ok={result['db_ok']}")
    return redirect(url_for("admin.backups"))


@bp.route("/settings", methods=("GET", "POST"))
@roles_required("admin")
def settings_page():
    db = Session()
    if request.method == "POST":
        try:
            for key in settings_service.DEFAULTS:
                raw = request.form.get(key)
                if raw not in (None, ""):
                    settings_service.set_value(db, key, float(raw.replace(",", ".")))
        except ValueError as exc:
            flash(f"Некорректное значение: {exc}", "danger")
        else:
            audit.log(db, g.user, "settings_update", "settings", "", "Обновлены удельные показатели")
            flash("Настройки сохранены.", "success")
        return redirect(url_for("admin.settings_page"))
    return render_template("admin/settings.html", values=settings_service.get_all(db),
                           defaults=settings_service.DEFAULTS)
