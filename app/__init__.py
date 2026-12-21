"""Фабрика Flask-приложения «Экология форматов ESB»."""
from __future__ import annotations

import os
from datetime import datetime

from flask import Flask, flash, g, redirect, render_template, request, session, url_for

from config import Config
from app.db import Session, init_db


def create_app(config_object: type = Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_object)

    init_db(app)

    from app import auth
    from app.blueprints import admin, datasets, main, reports

    app.register_blueprint(auth.bp)
    app.register_blueprint(main.bp)
    app.register_blueprint(datasets.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(reports.bp)

    _bootstrap_admin(app)

    # --- контекст шаблонов ---
    @app.context_processor
    def inject_globals():
        from app.models import ROLE_DESCRIPTIONS, ROLE_TITLES, ROLES
        from app.formats import FORMATS
        return {
            "current_year": datetime.now().year,
            "roles": ROLES,
            "role_titles": ROLE_TITLES,
            "role_descriptions": ROLE_DESCRIPTIONS,
            "format_specs": {
                k: {
                    "name": v.spec.name,
                    "title": v.spec.title,
                    "type_safety": v.spec.type_safety,
                    "readability": v.spec.readability,
                    "tooling": v.spec.tooling,
                    "schema": v.spec.schema,
                    "description": v.spec.description,
                }
                for k, v in FORMATS.items()
            },
            "csrf_token": auth.csrf_token,
            "esb_name": app.config["ESB_NAME"],
            "author": {
                "name": app.config["AUTHOR_NAME"],
                "group": app.config["AUTHOR_GROUP"],
                "email": app.config["AUTHOR_EMAIL"],
                "github": app.config["AUTHOR_GITHUB"],
                "start": app.config["PROJECT_START"],
                "end": app.config["PROJECT_END"],
            },
        }

    # доступно и в импортированных макросах (импорт без контекста)
    app.jinja_env.globals["csrf_token"] = auth.csrf_token

    @app.template_filter("dt")
    def _dt(value, fmt: str = "%d.%m.%Y %H:%M"):
        return value.strftime(fmt) if value else "—"

    @app.template_filter("filesize")
    def _filesize(value) -> str:
        try:
            size = float(value or 0)
        except (TypeError, ValueError):
            return "0 Б"
        for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
            if size < 1024 or unit == "ТБ":
                return f"{size:.1f} {unit}" if unit != "Б" else f"{int(size)} Б"
            size /= 1024
        return f"{size:.1f} ТБ"

    @app.template_filter("num")
    def _num(value) -> str:
        try:
            return f"{int(value):,}".replace(",", " ")
        except (TypeError, ValueError):
            return "0"

    @app.template_filter("status_label")
    def _status(value) -> str:
        return {
            "active": "Активен", "archived": "Архив", "deleted": "Удалён",
            "pending": "На рассмотрении", "approved": "Одобрено",
            "rejected": "Отклонено", "created": "Создана", "verified": "Проверена",
            "corrupt": "Повреждена", "restored": "Восстановлена",
            "missing": "Отсутствует", "restore_failed": "Ошибка восстановления",
            "ok": "Успешно", "running": "Выполняется",
        }.get(str(value), str(value))

    @app.before_request
    def _before():
        auth.load_logged_in_user()
        if request.method == "POST" and app.config.get("CSRF_ENABLED", True):
            if not auth.validate_csrf():
                flash("Форма устарела или запрос недействителен. Повторите действие.", "danger")
                return render_template("errors/400.html"), 400

    @app.after_request
    def _headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
            "font-src 'self' data:; form-action 'self'; frame-ancestors 'self'"
        )
        return response

    @app.teardown_appcontext
    def _teardown(_exc):
        Session.remove()

    @app.errorhandler(400)
    def _400(_e):
        return render_template("errors/400.html"), 400

    @app.errorhandler(403)
    def _403(_e):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def _404(_e):
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def _413(_e):
        flash("Файл слишком велик (максимум 32 МБ).", "danger")
        return render_template("errors/400.html"), 413

    @app.errorhandler(500)
    def _500(_e):
        Session.rollback()
        return render_template("errors/500.html"), 500

    return app


def _bootstrap_admin(app: Flask) -> None:
    """Создаёт администратора при первом запуске, чтобы система была доступна."""
    from app.auth import hash_password
    from app.models import User
    from app.services import lifecycle
    from app.services import audit

    db = Session()
    try:
        if (db.query(User).count() or 0) == 0:
            admin = User(
                username="admin",
                full_name="Администратор системы",
                email="admin@example.ru",
                role="admin",
                password_hash=hash_password(os.environ.get("ADMIN_PASSWORD", "admin12345")),
            )
            db.add(admin)
            db.commit()
            lifecycle.seed_rules(db)
            audit.log(db, admin, "bootstrap", "system", "", "Создан администратор по умолчанию")
            app.logger.warning(
                "Создан администратор admin с паролем по умолчанию. Смените пароль в профиле!"
            )
    finally:
        Session.remove()
