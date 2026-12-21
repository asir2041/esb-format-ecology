"""Наборы данных: каталог, карточка, CRUD, запуск сравнительной оценки."""
from __future__ import annotations

import csv
import io

from sqlalchemy import func, or_, select

from flask import (
    Blueprint, Response, abort, flash, g, redirect, render_template, request, url_for
)

from app.auth import can_edit, login_required, roles_required
from app.db import Session
from app.formats import FORMAT_ORDER, FORMATS
from app.models import (
    BenchmarkRun, Dataset, FormatResult, MetricSnapshot, RetentionRule, User, utcnow
)
from app.services import audit, benchmark, inventory, metrics
from config import Config

bp = Blueprint("datasets", __name__, url_prefix="/datasets")

SORTABLE = {
    "name": Dataset.name,
    "size": Dataset.size_bytes,
    "records": Dataset.records_count,
    "created": Dataset.created_at,
    "modified": Dataset.modified_at,
    "accessed": Dataset.last_accessed_at,
    "status": Dataset.status,
}
CATEGORIES = [
    "Интеграционные сообщения",
    "Справочники",
    "Журналы обмена",
    "Персональные данные",
]
PROCESSES = [
    ("orders", "Заказы (Orders)"),
    ("invoices", "Счета (Invoices)"),
    ("customers", "Клиенты (Customers)"),
]


def _available_sources():
    out = []
    for p in sorted(Config.SOURCE_DIR.rglob("*")):
        if p.is_dir() and any(f.is_file() for f in p.rglob("*")):
            out.append(p.relative_to(Config.BASE_DIR).as_posix())
    return out


def _get_dataset(db, dataset_id: int) -> Dataset:
    ds = db.get(Dataset, dataset_id)
    if ds is None:
        abort(404)
    return ds


@bp.route("/")
@login_required
def index():
    db = Session()
    q = (request.args.get("q") or "").strip()
    status = request.args.get("status", "active")
    category = request.args.get("category", "")
    sort = request.args.get("sort", "modified")
    order = request.args.get("order", "desc")
    page = max(1, request.args.get("page", 1, type=int))

    stmt = select(Dataset)
    if q:
        pattern = f"%{q}%"
        stmt = stmt.where(
            or_(
                Dataset.name.ilike(pattern),
                Dataset.business_process.ilike(pattern),
                Dataset.category.ilike(pattern),
                Dataset.source_path.ilike(pattern),
                Dataset.checksum.ilike(pattern),
            )
        )
    if status and status != "all":
        stmt = stmt.where(Dataset.status == status)
    if category:
        stmt = stmt.where(Dataset.category == category)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    column = SORTABLE.get(sort, Dataset.modified_at)
    stmt = stmt.order_by(column.desc() if order == "desc" else column.asc())
    per_page = 15
    rows = list(db.scalars(stmt.offset((page - 1) * per_page).limit(per_page)))
    pages = max(1, (total + per_page - 1) // per_page)

    return render_template(
        "datasets/list.html",
        datasets=rows, q=q, status=status, category=category,
        sort=sort, order=order, page=page, pages=pages, total=total,
        categories=CATEGORIES,
    )


@bp.route("/new", methods=("GET", "POST"))
@roles_required("owner", "steward", "admin")
def create():
    db = Session()
    if request.method == "POST":
        try:
            ds = inventory.register_dataset(
                db,
                name=request.form.get("name", ""),
                folder=request.form.get("folder", ""),
                source_format=request.form.get("source_format", "json"),
                business_process=request.form.get("business_process", "orders"),
                category=request.form.get("category", CATEGORIES[0]),
                description=request.form.get("description", ""),
                owner_id=g.user.id if g.user.role == "owner" else request.form.get("owner_id", g.user.id, type=int),
                retention_days=request.form.get("retention_days", 365, type=int),
            )
        except Exception as exc:
            db.rollback()
            flash(f"Не удалось добавить источник: {exc}", "danger")
        else:
            audit.log(db, g.user, "dataset_create", "dataset", ds.id,
                      f"Источник {ds.source_path}, формат {ds.source_format}")
            flash("Набор данных добавлен, метаданные собраны.", "success")
            return redirect(url_for("datasets.detail", dataset_id=ds.id))

    owners = list(db.scalars(select(User).where(User.role.in_(("owner", "steward", "admin")))))
    return render_template(
        "datasets/form.html", dataset=None, sources=_available_sources(),
        formats=FORMAT_ORDER, categories=CATEGORIES, processes=PROCESSES,
        owners=owners, retention=Config.DEFAULT_RETENTION_DAYS,
    )


@bp.route("/<int:dataset_id>")
@login_required
def detail(dataset_id: int):
    db = Session()
    ds = _get_dataset(db, dataset_id)
    run = db.scalars(
        select(BenchmarkRun)
        .where(BenchmarkRun.dataset_id == ds.id)
        .order_by(BenchmarkRun.created_at.desc())
        .limit(1)
    ).first()
    results = sorted(run.results, key=lambda r: r.rank) if run else []
    snapshot = run.snapshot if run else None
    history = metrics.dataset_history(db, ds.id)
    recommendations = (
        metrics.build_recommendations(ds, snapshot, results) if snapshot else []
    )
    current = next((r for r in results if r.format_name == ds.source_format), None)
    best = next((r for r in results if r.rank == 1), None)
    return render_template(
        "datasets/detail.html",
        dataset=ds, run=run, results=results, snapshot=snapshot,
        history=history, recommendations=recommendations,
        current=current, best=best,
        formats=FORMATS, can_edit=can_edit(g.user, ds),
        repeats=Config.BENCHMARK_REPEATS,
    )


@bp.route("/<int:dataset_id>/edit", methods=("GET", "POST"))
@login_required
def edit(dataset_id: int):
    db = Session()
    ds = _get_dataset(db, dataset_id)
    if not can_edit(g.user, ds):
        abort(403)
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        if len(name) < 3:
            flash("Наименование слишком короткое.", "danger")
        else:
            ds.name = name
            ds.business_process = request.form.get("business_process", ds.business_process)
            ds.category = request.form.get("category", ds.category)
            ds.description = request.form.get("description", "")
            ds.retention_days = request.form.get("retention_days", ds.retention_days, type=int)
            if g.user.role in ("admin", "steward"):
                ds.owner_id = request.form.get("owner_id", ds.owner_id, type=int)
            try:
                inventory.refresh_metadata(db, ds)
            except Exception as exc:
                db.rollback()
                flash(f"Метаданные не обновлены: {exc}", "warning")
            db.commit()
            audit.log(db, g.user, "dataset_edit", "dataset", ds.id, "Изменены метаданные набора")
            flash("Изменения сохранены.", "success")
            return redirect(url_for("datasets.detail", dataset_id=ds.id))

    owners = list(db.scalars(select(User).where(User.role.in_(("owner", "steward", "admin")))))
    return render_template(
        "datasets/form.html", dataset=ds, sources=_available_sources(),
        formats=FORMAT_ORDER, categories=CATEGORIES, processes=PROCESSES,
        owners=owners, retention=ds.retention_days,
    )


@bp.route("/<int:dataset_id>/refresh", methods=("POST",))
@login_required
def refresh(dataset_id: int):
    db = Session()
    ds = _get_dataset(db, dataset_id)
    if not can_edit(g.user, ds):
        abort(403)
    try:
        inventory.refresh_metadata(db, ds)
    except Exception as exc:
        flash(f"Не удалось обновить метаданные: {exc}", "danger")
    else:
        audit.log(db, g.user, "dataset_refresh", "dataset", ds.id, "Повторная инвентаризация")
        flash("Метаданные обновлены.", "success")
    return redirect(url_for("datasets.detail", dataset_id=ds.id))


@bp.route("/<int:dataset_id>/run", methods=("POST",))
@roles_required("steward", "admin")
def run(dataset_id: int):
    db = Session()
    ds = _get_dataset(db, dataset_id)
    repeats = request.form.get("repeats", Config.BENCHMARK_REPEATS, type=int)
    try:
        result = benchmark.run_benchmark(ds.id, g.user.id, repeats)
    except Exception as exc:
        flash(f"Оценка не выполнена: {exc}", "danger")
    else:
        audit.log(db, g.user, "benchmark_run", "dataset", ds.id,
                  f"Прогон #{result.id}: {result.records} сообщений, {len(result.results)} форматов")
        flash(f"Сравнительная оценка завершена (прогон #{result.id}).", "success")
    return redirect(url_for("datasets.detail", dataset_id=ds.id))


@bp.route("/<int:dataset_id>/request", methods=("POST",))
@login_required
def request_action(dataset_id: int):
    from app.services import lifecycle
    db = Session()
    ds = _get_dataset(db, dataset_id)
    action = request.form.get("action", "archive")
    if g.user.role == "owner" and ds.owner_id != g.user.id:
        abort(403)
    if g.user.role == "auditor":
        abort(403)
    try:
        lifecycle.request_action(db, ds, g.user, action, request.form.get("reason", ""))
    except Exception as exc:
        flash(f"Заявка не создана: {exc}", "danger")
    else:
        audit.log(db, g.user, "action_request", "dataset", ds.id, f"Запрошено действие: {action}")
        flash("Заявка создана и передана на рассмотрение.", "success")
    return redirect(url_for("datasets.detail", dataset_id=ds.id))


@bp.route("/<int:dataset_id>/results.csv")
@login_required
def results_csv(dataset_id: int):
    db = Session()
    ds = _get_dataset(db, dataset_id)
    run = db.scalars(
        select(BenchmarkRun).where(BenchmarkRun.dataset_id == ds.id)
        .order_by(BenchmarkRun.created_at.desc()).limit(1)
    ).first()
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf, delimiter=";")
    writer.writerow([
        "Формат", "Размер, байт", "Gzip, байт", "Сер., мс", "Десер., мс",
        "CPU, мс", "Память, КБ", "Структ. избыточность", "Индекс", "Место",
    ])
    if run:
        for r in sorted(run.results, key=lambda x: x.rank):
            writer.writerow([
                r.format_name, r.size_bytes, r.gzip_bytes,
                f"{r.serialization_ms:.3f}", f"{r.deserialization_ms:.3f}",
                f"{r.cpu_ms:.3f}", f"{r.peak_mem_kb:.1f}",
                f"{r.structural_overhead:.4f}", f"{r.index_score:.2f}", r.rank,
            ])
    return Response(
        buf.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=dataset_{ds.id}_results.csv"},
    )


@bp.route("/compare")
@login_required
def compare():
    db = Session()
    datasets = list(db.scalars(select(Dataset).where(Dataset.status == "active")))
    data = []
    for ds in datasets:
        run = db.scalars(
            select(BenchmarkRun).where(BenchmarkRun.dataset_id == ds.id)
            .order_by(BenchmarkRun.created_at.desc()).limit(1)
        ).first()
        if run:
            data.append({
                "dataset": ds,
                "run": run,
                "best": next((r for r in run.results if r.rank == 1), None),
                "current": next((r for r in run.results if r.format_name == ds.source_format), None),
            })
    return render_template("datasets/compare.html", rows=data)


@bp.route("/runs/<int:run_id>")
@login_required
def run_detail(run_id: int):
    db = Session()
    run = db.get(BenchmarkRun, run_id)
    if run is None:
        abort(404)
    return render_template(
        "datasets/run.html", run=run,
        results=sorted(run.results, key=lambda r: r.rank),
        snapshot=run.snapshot, dataset=db.get(Dataset, run.dataset_id),
        formats=FORMATS,
    )
