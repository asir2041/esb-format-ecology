"""Инициализация соединения с реляционной БД (SQLAlchemy 2.x)."""
from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, scoped_session, sessionmaker


class Base(DeclarativeBase):
    pass


Session = scoped_session(
    sessionmaker(autoflush=False, expire_on_commit=False, future=True)
)


def init_db(app) -> None:
    engine = create_engine(
        app.config["SQLALCHEMY_DATABASE_URI"],
        future=True,
        connect_args={"check_same_thread": False}
        if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite")
        else {},
    )

    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_conn, _record):  # pragma: no cover - инфраструктура
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

    Session.configure(bind=engine)
    app.extensions["engine"] = engine

    from app import models  # noqa: F401  (регистрация моделей)

    Base.metadata.create_all(engine)
