"""Пользовательские настроечные показатели (стоимость и энергопотребление)."""
from __future__ import annotations

from app.models import Setting

DEFAULTS = {
    "storage_cost_rub_per_gb_month": 2.4,
    "energy_kwh_per_gb_year": 0.18,
    "messages_per_month": 1_000_000,
    "dark_data_days": 180,
}


def get_float(db, key: str, default: float | None = None) -> float:
    row = db.get(Setting, key)
    try:
        return float(row.value) if row and row.value else float(DEFAULTS.get(key, default or 0))
    except (TypeError, ValueError):
        return float(DEFAULTS.get(key, default or 0))


def get_all(db) -> dict[str, float]:
    return {key: get_float(db, key) for key in DEFAULTS}


def set_value(db, key: str, value: float) -> None:
    if key not in DEFAULTS:
        raise ValueError("Неизвестный параметр")
    if value < 0:
        raise ValueError("Значение не может быть отрицательным")
    row = db.get(Setting, key)
    if row is None:
        row = Setting(key=key, value=str(value))
        db.add(row)
    else:
        row.value = str(value)
    db.commit()
