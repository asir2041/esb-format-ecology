"""Аутентификация, авторизация и защита форм (CSRF)."""
from __future__ import annotations

import functools
import hashlib
import hmac
import secrets
from datetime import datetime

from flask import (
    Blueprint, current_app, flash, g, redirect, render_template, request, session, url_for
)

from app.db import Session
from app.models import ROLES, User, utcnow
from app.services import audit

bp = Blueprint("auth", __name__)

PBKDF2_ITERATIONS = 240_000


# --- пароли ---------------------------------------------------------------
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt_hex, digest_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations)
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


# --- CSRF -----------------------------------------------------------------
def csrf_token() -> str:
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def validate_csrf() -> bool:
    if not current_app.config.get("CSRF_ENABLED", True):
        return True
    if request.method != "POST":
        return True
    sent = request.form.get("_csrf_token") or request.headers.get("X-CSRF-Token", "")
    expected = session.get("_csrf_token", "")
    return bool(expected) and hmac.compare_digest(sent, expected)


# --- текущий пользователь и декораторы ------------------------------------
def load_logged_in_user() -> None:
    user_id = session.get("user_id")
    g.user = Session().get(User, user_id) if user_id else None
    if g.user is not None and not g.user.is_active:
        session.clear()
        g.user = None


def login_required(view):
    @functools.wraps(view)
    def wrapped(**kwargs):
        if g.user is None:
            flash("Для доступа к системе необходимо войти.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(**kwargs)
    return wrapped


def roles_required(*roles: str):
    def decorator(view):
        @functools.wraps(view)
        def wrapped(**kwargs):
            if g.user is None:
                return redirect(url_for("auth.login", next=request.path))
            if g.user.role not in roles:
                flash("Недостаточно прав для выполнения операции.", "danger")
                return redirect(url_for("main.dashboard"))
            return view(**kwargs)
        return wrapped
    return decorator


def can_edit(user, dataset=None) -> bool:
    if user is None:
        return False
    if user.role in ("admin", "steward"):
        return True
    return user.role == "owner" and dataset is not None and dataset.owner_id == user.id


# --- маршруты -------------------------------------------------------------
@bp.route("/login", methods=("GET", "POST"))
def login():
    if g.user:
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        if not validate_csrf():
            flash("Сессия устарела. Повторите вход.", "danger")
            return render_template("auth/login.html"), 400
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        user = Session().query(User).filter(User.username == username).first()
        if user is None or not verify_password(password, user.password_hash):
            flash("Неверное имя пользователя или пароль.", "danger")
            return render_template("auth/login.html", username=username), 401
        if not user.is_active:
            flash("Учётная запись заблокирована администратором.", "danger")
            return render_template("auth/login.html"), 403
        session.clear()
        session["user_id"] = user.id
        session.permanent = True
        session["_csrf_token"] = secrets.token_urlsafe(32)
        user.last_login = utcnow()
        db = Session()
        audit.log(db, user, "login", "user", user.id, "Успешный вход", commit=False)
        db.commit()
        flash(f"Добро пожаловать, {user.full_name or user.username}!", "success")
        nxt = request.args.get("next") or request.form.get("next") or ""
        if nxt.startswith("/") and not nxt.startswith("//"):
            return redirect(nxt)
        return redirect(url_for("main.dashboard"))
    return render_template("auth/login.html")


@bp.route("/logout", methods=("POST",))
@login_required
def logout():
    if not validate_csrf():
        flash("Некорректный запрос.", "danger")
        return redirect(url_for("main.dashboard"))
    audit.log(Session(), g.user, "logout", "user", g.user.id, "Выход из системы")
    session.clear()
    flash("Вы вышли из системы.", "info")
    return redirect(url_for("auth.login"))


@bp.route("/profile", methods=("GET", "POST"))
@login_required
def profile():
    db = Session()
    if request.method == "POST":
        if not validate_csrf():
            flash("Некорректный запрос.", "danger")
            return redirect(url_for("auth.profile"))
        current = request.form.get("current_password") or ""
        new = request.form.get("new_password") or ""
        confirm = request.form.get("confirm_password") or ""
        if not verify_password(current, g.user.password_hash):
            flash("Текущий пароль указан неверно.", "danger")
        elif len(new) < 8:
            flash("Новый пароль должен содержать не менее 8 символов.", "danger")
        elif new != confirm:
            flash("Пароли не совпадают.", "danger")
        else:
            g.user.password_hash = hash_password(new)
            db.commit()
            audit.log(db, g.user, "password_change", "user", g.user.id, "Смена пароля")
            flash("Пароль изменён.", "success")
        return redirect(url_for("auth.profile"))
    return render_template("auth/profile.html", roles=ROLES)
