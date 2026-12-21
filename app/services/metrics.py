"""Метрики «токсичности» данных применительно к форматам обмена.

Для сравнительно-исследовательской темы методические указания требуют
измерить показатели, определённые темой. Здесь используется адаптация
четырёх групп метрик из монографии В. Г. Абашина «Экология данных»:
  * объёмные       — размер сообщения, коэффициент сжатия;
  * избыточности   — структурная избыточность и «тёмные» поля;
  * актуальности   — доля полей вне контракта потребителя (dark data);
  * качества       — нарушения схемы и типов, доля дефектных сообщений.
Интегральный индекс формата рассчитывается как взвешенная свёртка
инструментальных и экспертных показателей (см. benchmark.py).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, select

from config import Config
from app.formats import _norm, load_source_records
from app.models import (
    ActionRequest,
    AuditLog,
    BenchmarkRun,
    Dataset,
    FormatResult,
    MetricSnapshot,
    User,
    utcnow,
)

# --- контракты потребителей шины (обязательные поля) ---------------------
PROCESS_RULES: dict[str, dict[str, Any]] = {
    "orders": {
        "required": ["order_id", "customer_id", "order_date", "total", "items"],
        "types": {"total": (int, float), "items": list, "priority": int},
        "domains": {"status": {"NEW", "PAID", "SHIPPED", "CANCELLED", "CLOSED"}},
        "contract": {
            "order_id", "customer_id", "order_date", "currency", "total",
            "status", "priority", "items", "sku", "qty", "price",
        },
    },
    "invoices": {
        "required": ["invoice_id", "order_id", "amount", "vat", "due_date"],
        "types": {"amount": (int, float), "vat": (int, float)},
        "domains": {},
        "contract": {
            "invoice_id", "order_id", "amount", "vat", "due_date",
            "currency", "status", "payer_name",
        },
    },
    "customers": {
        "required": ["customer_id", "name", "inn", "region"],
        "types": {"inn": str, "name": str},
        "domains": {},
        "contract": {"customer_id", "name", "inn", "region", "segment", "status"},
    },
}

GENERIC_RULES: dict[str, Any] = {
    "required": [],
    "types": {},
    "domains": {},
    "contract": set(),
}


def load_dataset_records(dataset: Dataset) -> list[dict[str, Any]]:
    path = Path(dataset.source_path)
    if not path.is_absolute():
        path = Config.SOURCE_DIR.parent.parent / path
    if not path.exists():
        raise FileNotFoundError(f"Каталог-источник не найден: {dataset.source_path}")
    return load_source_records(path, dataset.source_format)


def _leaf_values(value: Any, prefix: str = ""):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _leaf_values(v, f"{prefix}.{k}" if prefix else str(k))
    elif isinstance(value, list):
        for item in value:
            yield from _leaf_values(item, prefix)
    else:
        yield prefix, value


def score_quality(records: list[dict[str, Any]], process: str) -> dict[str, float]:
    """Доля сообщений, нарушающих контракт (обязательные поля, типы, домены)."""
    rules = PROCESS_RULES.get(process, GENERIC_RULES)
    if not records:
        return {"invalid_share": 0.0, "issues": 0.0, "checked": 0.0}
    invalid = 0
    issues = 0
    for rec in records:
        bad = False
        for field in rules["required"]:
            if rec.get(field) in (None, "", [], {}):
                bad = True
                issues += 1
        for field, expected in rules["types"].items():
            if field in rec and rec[field] not in (None, "") and not isinstance(rec[field], expected):
                bad = True
                issues += 1
        for field, allowed in rules["domains"].items():
            if field in rec and rec[field] not in allowed:
                bad = True
                issues += 1
        if bad:
            invalid += 1
    return {
        "invalid_share": round(invalid / len(records), 4),
        "issues": float(issues),
        "checked": float(len(records)),
    }


def dark_data_share(records: list[dict[str, Any]], process: str) -> float:
    """Доля значений полей, не входящих в контракт потребителя (тёмные данные)."""
    contract = PROCESS_RULES.get(process, GENERIC_RULES)["contract"]
    if not contract or not records:
        return 0.0
    total = 0
    dark = 0
    for rec in records:
        for path, _value in _leaf_values(rec):
            key = path.split(".")[-1]
            total += 1
            if key not in contract:
                dark += 1
    return round(dark / total, 4) if total else 0.0


def build_snapshot(db, dataset: Dataset, run: BenchmarkRun, measurements) -> MetricSnapshot:
    records = load_dataset_records(dataset)
    quality = score_quality(records, dataset.business_process)
    dark = dark_data_share(records, dataset.business_process)

    by_name = {m.format: m for m in measurements}
    current = by_name.get(dataset.source_format)
    best = max(measurements, key=lambda m: m.index_score) if measurements else None
    smallest = min((m for m in measurements if m.size_bytes), key=lambda m: m.size_bytes, default=None)

    ref = current or best
    verbosity = 0.0
    if current and smallest and smallest.size_bytes:
        verbosity = round(current.size_bytes / smallest.size_bytes, 3)
    compress_ratio = 0.0
    if ref and ref.size_bytes:
        # доля объёма, сэкономленная сжатием gzip (0…1, больше — лучше)
        compress_ratio = round(1 - ref.gzip_bytes / ref.size_bytes, 4)

    # экономика: расчёт на задаваемый поток сообщений
    from app.services import settings as settings_service

    rates = settings_service.get_all(db)
    # size_bytes — размер ВСЕГО набора из N сообщений, поэтому для расчёта потока
    # сначала переходим к среднему размеру одного сообщения.
    gb_month = 0.0
    if ref and run.records:
        bytes_per_message = ref.size_bytes / run.records
        gb_month = bytes_per_message * rates["messages_per_month"] / 1e9
    cost_year = gb_month * 12 * rates["storage_cost_rub_per_gb_month"]
    # удельное энергопотребление задано в кВт·ч на ГБ в год, поэтому множитель 12 не нужен
    energy_year = gb_month * rates["energy_kwh_per_gb_year"]

    return MetricSnapshot(
        run_id=run.id,
        dataset_id=dataset.id,
        verbosity_ratio=verbosity,
        compressibility=compress_ratio,
        dark_data_share=dark,
        quality_share=quality["invalid_share"],
        integral_index=round((ref.index_score if ref else 0.0), 2),
        best_format=(best.format if best else ""),
        storage_gb_month=round(gb_month, 4),
        cost_rub_year=round(cost_year, 2),
        energy_kwh_year=round(energy_year, 2),
    )


def build_recommendations(dataset: Dataset, snapshot: MetricSnapshot, results) -> list[dict[str, str]]:
    """Практические рекомендации с прогнозируемым эффектом."""
    recs: list[dict[str, str]] = []
    by_name = {r.format_name: r for r in results}
    current = by_name.get(dataset.source_format)
    best = max(results, key=lambda r: r.index_score) if results else None

    if current and best and best.format_name != current.format_name:
        saved = 1 - best.size_bytes / current.size_bytes if current.size_bytes else 0
        recs.append({
            "title": f"Перейти с {current.format_name.upper()} на {best.format_name.upper()}",
            "detail": (
                f"Индекс экологичности вырастет с {current.index_score:.1f} до "
                f"{best.index_score:.1f} из 100; объём сообщения снизится на {saved * 100:.0f}%."
            ),
            "effect": f"Экономия {saved * 100:.0f}% трафика и места хранения",
        })
    if snapshot.compressibility > 0.25:
        recs.append({
            "title": "Включить gzip на уровне транспорта шины",
            "detail": (
                f"Коэффициент сжатия текущего формата {snapshot.compressibility:.2f}; "
                "сжатие на транспортном уровне снижает нагрузку на канал без смены формата."
            ),
            "effect": f"Снижение объёма до {(1 - snapshot.compressibility) * 100:.0f}% от исходного",
        })
    if snapshot.dark_data_share > 0.10:
        recs.append({
            "title": "Исключить «тёмные» поля из контракта обмена",
            "detail": (
                f"{snapshot.dark_data_share * 100:.1f}% значений не используются потребителями. "
                "Рекомендуется удалить устаревшие поля (legacy_code, internal_note, tmp_flag) "
                "и зафиксировать контракт в схеме."
            ),
            "effect": f"Снижение объёма на {snapshot.dark_data_share * 100:.0f}% без потери информации",
        })
    if snapshot.quality_share > 0.02:
        recs.append({
            "title": "Ввести валидацию по схеме до публикации в шину",
            "detail": (
                f"{snapshot.quality_share * 100:.1f}% сообщений нарушают контракт. "
                "Схема (XSD/JSON Schema) на входе шины предотвращает распространение дефектов."
            ),
            "effect": "Снижение доли дефектных сообщений до целевых 2%",
        })
    recs.append({
        "title": "Стоимость и энергопотребление хранения",
        "detail": (
            f"Текущий формат требует {snapshot.storage_gb_month:.2f} ГБ·мес, "
            f"{snapshot.cost_rub_year:.0f} ₽/год и {snapshot.energy_kwh_year:.1f} кВт·ч/год."
        ).replace(",", " "),
        "effect": "База для бюджета хранения и углеродного следа",
    })
    return recs


# --- агрегаты для дашборда и отчётов ------------------------------------
def dashboard_stats(db) -> dict[str, Any]:
    datasets = db.scalars(select(Dataset)).all()
    runs = db.scalars(select(BenchmarkRun).order_by(BenchmarkRun.created_at)).all()
    snapshots = db.scalars(
        select(MetricSnapshot).order_by(MetricSnapshot.created_at)
    ).all()
    users = db.scalar(select(func.count()).select_from(User)) or 0

    total_bytes = sum(d.size_bytes for d in datasets)
    dark = [d for d in datasets if d.is_dark]
    duplicates = {}
    for d in datasets:
        duplicates.setdefault(d.checksum, []).append(d)
    duplicate_groups = [g for g in duplicates.values() if len(g) > 1]

    categories: dict[str, int] = {}
    for d in datasets:
        categories[d.category] = categories.get(d.category, 0) + d.size_bytes

    wins: dict[str, int] = {}
    for s in snapshots:
        if s.best_format:
            wins[s.best_format] = wins.get(s.best_format, 0) + 1

    latest = snapshots[-1] if snapshots else None
    pending = db.scalar(
        select(func.count()).select_from(ActionRequest).where(ActionRequest.status == "pending")
    ) or 0

    return {
        "users": users,
        "datasets": len(datasets),
        "runs": len(runs),
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / (1024 * 1024), 3),
        "dark_datasets": len(dark),
        "duplicate_groups": len(duplicate_groups),
        "duplicate_bytes": sum(
            sum(d.size_bytes for d in g[1:]) for g in duplicate_groups
        ),
        "categories": categories,
        "wins": wins,
        "latest_index": latest.integral_index if latest else 0.0,
        "pending_requests": pending,
        "timeline": [
            {"date": s.created_at.strftime("%d.%m %H:%M"), "value": s.integral_index}
            for s in snapshots[-30:]
        ],
    }


def dataset_history(db, dataset_id: int, limit: int = 20) -> list[MetricSnapshot]:
    return list(
        db.scalars(
            select(MetricSnapshot)
            .where(MetricSnapshot.dataset_id == dataset_id)
            .order_by(MetricSnapshot.created_at.desc())
            .limit(limit)
        )
    )


def check_retention(db, rules_by_category: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Кандидаты на архивирование/удаление по сроку хранения."""
    datasets = db.scalars(select(Dataset).where(Dataset.status == "active")).all()
    out = []
    for d in datasets:
        rule = (rules_by_category or {}).get(d.category)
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
    return out


def find_duplicates(datasets) -> list[list[Dataset]]:
    groups: dict[str, list[Dataset]] = {}
    for d in datasets:
        if d.checksum:
            groups.setdefault(d.checksum, []).append(d)
    return [g for g in groups.values() if len(g) > 1]
