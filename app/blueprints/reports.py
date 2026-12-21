"""Отчёты, журнал аудита и выгрузки для аудитора."""
from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select

from flask import Blueprint, Response, g, render_template, request

from app.auth import login_required, roles_required
from app.db import Session
from app.formats import FORMAT_ORDER, FORMATS
from app.models import AuditLog, BenchmarkRun, Dataset, FormatResult, MetricSnapshot, utcnow
from app.services import lifecycle, metrics, settings as settings_service
from config import Config

bp = Blueprint("reports", __name__, url_prefix="/reports")


@bp.route("/")
@roles_required("steward", "admin", "auditor")
def index():
    db = Session()
    snapshots = list(db.scalars(select(MetricSnapshot).order_by(MetricSnapshot.created_at)))
    runs = list(db.scalars(select(BenchmarkRun).order_by(BenchmarkRun.created_at.desc())))
    datasets = list(db.scalars(select(Dataset)))
    by_format: dict[str, list[FormatResult]] = {n: [] for n in FORMAT_ORDER}
    for run in runs:
        for r in run.results:
            if r.format_name in by_format:
                by_format[r.format_name].append(r)

    summary = []
    for name in FORMAT_ORDER:
        items = by_format[name]
        if not items:
            continue
        summary.append({
            "format": name,
            "title": FORMATS[name].spec.title,
            "runs": len(items),
            "avg_index": round(sum(i.index_score for i in items) / len(items), 2),
            "avg_size": round(sum(i.size_bytes for i in items) / len(items)),
            "avg_ser": round(sum(i.serialization_ms for i in items) / len(items), 3),
            "avg_deser": round(sum(i.deserialization_ms for i in items) / len(items), 3),
            "overhead": round(sum(i.structural_overhead for i in items) / len(items), 4),
        })
    summary.sort(key=lambda x: x["avg_index"], reverse=True)

    total_bytes = sum(d.size_bytes for d in datasets)
    best = summary[0] if summary else None
    return render_template(
        "reports/index.html", summary=summary, snapshots=snapshots,
        datasets=datasets, total_bytes=total_bytes, best=best,
        latest=snapshots[-1] if snapshots else None,
        rates=settings_service.get_all(db),
    )


@bp.route("/audit")
@roles_required("steward", "admin", "auditor")
def audit():
    db = Session()
    action = request.args.get("action", "")
    username = request.args.get("username", "")
    days = request.args.get("days", 30, type=int)
    page = max(1, request.args.get("page", 1, type=int))

    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if username:
        stmt = stmt.where(AuditLog.username.ilike(f"%{username}%"))
    if days and days > 0:
        stmt = stmt.where(AuditLog.created_at >= utcnow() - timedelta(days=days))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    stmt = stmt.order_by(AuditLog.created_at.desc()).offset((page - 1) * 30).limit(30)
    logs = list(db.scalars(stmt))
    actions = list(db.scalars(select(AuditLog.action).distinct().order_by(AuditLog.action)))
    return render_template(
        "reports/audit.html", logs=logs, actions=actions, action=action,
        username=username, days=days, page=page, pages=max(1, (total + 29) // 30),
        total=total,
    )


def _csv_response(rows: list[list], header: list[str], filename: str) -> Response:
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(header)
    writer.writerows(rows)
    return Response(
        buf.getvalue(), mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@bp.route("/datasets.csv")
@roles_required("steward", "admin", "auditor")
def datasets_csv():
    db = Session()
    rows = []
    for d in db.scalars(select(Dataset).order_by(Dataset.name)):
        rows.append([
            d.id, d.name, d.business_process, d.category, d.source_format,
            d.records_count, d.size_bytes, d.checksum, d.status,
            d.owner.username if d.owner else "", d.created_at, d.last_accessed_at,
        ])
    return _csv_response(
        rows,
        ["ID", "Наименование", "Процесс", "Категория", "Формат", "Сообщений",
         "Размер, байт", "SHA-256", "Статус", "Владелец", "Создан", "Последнее обращение"],
        "datasets.csv",
    )


@bp.route("/results.csv")
@roles_required("steward", "admin", "auditor")
def results_csv():
    db = Session()
    rows = []
    for r in db.scalars(
        select(FormatResult).join(BenchmarkRun).order_by(BenchmarkRun.created_at.desc())
    ):
        run = r.run
        rows.append([
            run.id, run.dataset.name if run.dataset else "", run.dataset.source_format if run.dataset else "",
            r.format_name, r.size_bytes, r.gzip_bytes, f"{r.serialization_ms:.3f}",
            f"{r.deserialization_ms:.3f}", f"{r.cpu_ms:.3f}", f"{r.peak_mem_kb:.1f}",
            f"{r.structural_overhead:.4f}", f"{r.index_score:.2f}", r.rank,
        ])
    return _csv_response(
        rows,
        ["Прогон", "Набор", "Исходный формат", "Формат", "Размер", "Gzip",
         "Сер., мс", "Десер., мс", "CPU, мс", "Память, КБ", "Избыточность", "Индекс", "Место"],
        "format_results.csv",
    )


@bp.route("/audit.csv")
@roles_required("admin", "auditor")
def audit_csv():
    db = Session()
    rows = [
        [l.id, l.created_at, l.username, l.action, l.entity, l.entity_id, l.details, l.ip]
        for l in db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()))
    ]
    return _csv_response(
        rows, ["ID", "Время", "Пользователь", "Действие", "Объект", "ID объекта", "Детали", "IP"],
        "audit_log.csv",
    )
