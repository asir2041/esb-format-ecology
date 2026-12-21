"""Модели предметной области.

Предметная область — интеграционная шина предприятия (ESB). Объект учёта —
набор сообщений (dataset), соответствующий одному бизнес-процессу и
хранящийся в каталоге-источнике. Для каждого набора система собирает
метаданные, выполняет сравнительную оценку форматов обмена данными,
рассчитывает метрики «токсичности» и хранит историю измерений.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.crypto import EncryptedString
from app.db import Base


def utcnow() -> datetime:
    """Локальное время сервера (единая шкала с датами файловых систем)."""
    return datetime.now()


ROLES = ("owner", "steward", "admin", "auditor")
ROLE_TITLES = {
    "owner": "Владелец данных",
    "steward": "Дата-стюард",
    "admin": "Администратор хранилища",
    "auditor": "Аудитор",
}
ROLE_DESCRIPTIONS = {
    "owner": "Загружает наборы данных, ведёт метаданные, запрашивает архивирование.",
    "steward": "Каталогизирует данные, запускает проверки качества и оценки форматов.",
    "admin": "Управляет пользователями, резервным копированием и жизненным циклом.",
    "auditor": "Просматривает журналы и отчёты, не изменяя данные.",
}


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(160), default="")
    email: Mapped[str] = mapped_column(EncryptedString(), default="")
    password_hash: Mapped[str] = mapped_column(String(256))
    role: Mapped[str] = mapped_column(String(16), default="owner", index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_login: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    datasets: Mapped[list["Dataset"]] = relationship(
        back_populates="owner", foreign_keys="Dataset.owner_id"
    )

    @property
    def role_title(self) -> str:
        return ROLE_TITLES.get(self.role, self.role)


class Dataset(Base):
    __tablename__ = "datasets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    business_process: Mapped[str] = mapped_column(String(120), default="")
    category: Mapped[str] = mapped_column(String(80), default="Интеграционные сообщения")
    description: Mapped[str] = mapped_column(EncryptedString(), default="")
    source_path: Mapped[str] = mapped_column(String(500))
    source_format: Mapped[str] = mapped_column(String(24), default="json")
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    records_count: Mapped[int] = mapped_column(Integer, default=0)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    checksum: Mapped[str] = mapped_column(String(64), default="")
    file_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    modified_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_accessed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    retention_days: Mapped[int] = mapped_column(Integer, default=365)
    status: Mapped[str] = mapped_column(String(24), default="active", index=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    owner: Mapped["User"] = relationship(back_populates="datasets", foreign_keys=[owner_id])
    runs: Mapped[list["BenchmarkRun"]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan"
    )

    @property
    def size_mb(self) -> float:
        return round(self.size_bytes / (1024 * 1024), 4)

    @property
    def age_days(self) -> int:
        return max(0, (utcnow() - (self.last_accessed_at or self.modified_at)).days)

    @property
    def is_dark(self) -> bool:
        return self.age_days >= 180


class BenchmarkRun(Base):
    __tablename__ = "benchmark_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    repeats: Mapped[int] = mapped_column(Integer, default=120)
    records: Mapped[int] = mapped_column(Integer, default=0)
    payload_bytes: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(24), default="ok")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    dataset: Mapped["Dataset"] = relationship(back_populates="runs")
    results: Mapped[list["FormatResult"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )
    snapshot: Mapped["MetricSnapshot | None"] = relationship(
        back_populates="run", cascade="all, delete-orphan", uselist=False
    )

    @property
    def best_result(self) -> "FormatResult | None":
        return max(self.results, key=lambda r: r.index_score) if self.results else None


class FormatResult(Base):
    __tablename__ = "format_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("benchmark_runs.id"))
    format_name: Mapped[str] = mapped_column(String(24), index=True)
    size_bytes: Mapped[int] = mapped_column(Integer)
    gzip_bytes: Mapped[int] = mapped_column(Integer)
    serialization_ms: Mapped[float] = mapped_column(Float)
    deserialization_ms: Mapped[float] = mapped_column(Float)
    ser_p95_ms: Mapped[float] = mapped_column(Float, default=0.0)
    deser_p95_ms: Mapped[float] = mapped_column(Float, default=0.0)
    ser_mb_s: Mapped[float] = mapped_column(Float, default=0.0)
    deser_mb_s: Mapped[float] = mapped_column(Float, default=0.0)
    cpu_ms: Mapped[float] = mapped_column(Float, default=0.0)
    peak_mem_kb: Mapped[float] = mapped_column(Float, default=0.0)
    structural_overhead: Mapped[float] = mapped_column(Float, default=0.0)
    type_safety: Mapped[float] = mapped_column(Float, default=0.0)
    readability: Mapped[float] = mapped_column(Float, default=0.0)
    tooling: Mapped[float] = mapped_column(Float, default=0.0)
    roundtrip_ok: Mapped[bool] = mapped_column(Boolean, default=True)
    index_score: Mapped[float] = mapped_column(Float, default=0.0)
    rank: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str] = mapped_column(Text, default="")

    run: Mapped["BenchmarkRun"] = relationship(back_populates="results")


class MetricSnapshot(Base):
    __tablename__ = "metric_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("benchmark_runs.id"))
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    verbosity_ratio: Mapped[float] = mapped_column(Float, default=0.0)
    compressibility: Mapped[float] = mapped_column(Float, default=0.0)
    dark_data_share: Mapped[float] = mapped_column(Float, default=0.0)
    quality_share: Mapped[float] = mapped_column(Float, default=0.0)
    integral_index: Mapped[float] = mapped_column(Float, default=0.0)
    best_format: Mapped[str] = mapped_column(String(24), default="")
    storage_gb_month: Mapped[float] = mapped_column(Float, default=0.0)
    cost_rub_year: Mapped[float] = mapped_column(Float, default=0.0)
    energy_kwh_year: Mapped[float] = mapped_column(Float, default=0.0)

    run: Mapped["BenchmarkRun"] = relationship(back_populates="snapshot")


class RetentionRule(Base):
    __tablename__ = "retention_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category: Mapped[str] = mapped_column(String(80), unique=True)
    retention_days: Mapped[int] = mapped_column(Integer, default=365)
    action: Mapped[str] = mapped_column(String(16), default="archive")  # archive|delete
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class ActionRequest(Base):
    __tablename__ = "action_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id"))
    requested_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(16))  # archive|delete
    reason: Mapped[str] = mapped_column(EncryptedString(), default="")
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    dataset: Mapped["Dataset"] = relationship()
    requester: Mapped["User"] = relationship(foreign_keys=[requested_by])
    approver: Mapped["User | None"] = relationship(foreign_keys=[approved_by])


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    username: Mapped[str] = mapped_column(String(64), default="system")
    action: Mapped[str] = mapped_column(String(64), index=True)
    entity: Mapped[str] = mapped_column(String(64), default="")
    entity_id: Mapped[str] = mapped_column(String(64), default="")
    details: Mapped[str] = mapped_column(Text, default="")
    ip: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class Backup(Base):
    __tablename__ = "backups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    filename: Mapped[str] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(16), default="full")  # full|incremental
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    files_count: Mapped[int] = mapped_column(Integer, default=0)
    checksum: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(24), default="created")
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verification_note: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
