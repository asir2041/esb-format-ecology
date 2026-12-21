"""Главные страницы: дашборд, поиск, анализ качества, «Об авторе»."""
from __future__ import annotations

from sqlalchemy import or_, select

from flask import Blueprint, render_template, request

from app.auth import login_required
from app.db import Session
from app.formats import FORMAT_ORDER, FORMATS
from app.models import Dataset, MetricSnapshot
from app.services import lifecycle, metrics
from app.services.nosql import BenchmarkStore
from config import Config

bp = Blueprint("main", __name__)


@bp.route("/")
@login_required
def dashboard():
    db = Session()
    stats = metrics.dashboard_stats(db)
    recent_datasets = list(
        db.scalars(select(Dataset).order_by(Dataset.updated_at.desc()).limit(6))
    )
    recent_snapshots = list(
        db.scalars(select(MetricSnapshot).order_by(MetricSnapshot.created_at.desc()).limit(8))
    )
    store = BenchmarkStore(Config.NOSQL_PATH)
    return render_template(
        "dashboard.html",
        stats=stats,
        recent_datasets=recent_datasets,
        recent_snapshots=recent_snapshots,
        nosql=store.stats(),
        formats=[FORMATS[n].spec for n in FORMAT_ORDER],
        weights=Config.INDEX_WEIGHTS,
    )


@bp.route("/about")
@login_required
def about():
    return render_template("about.html")


@bp.route("/formats")
@login_required
def formats_catalog():
    return render_template(
        "formats.html",
        formats=[FORMATS[n].spec for n in FORMAT_ORDER],
        weights=Config.INDEX_WEIGHTS,
    )


@bp.route("/quality")
@login_required
def quality():
    db = Session()
    datasets = list(db.scalars(select(Dataset)))
    duplicates = metrics.find_duplicates(datasets)
    candidates = lifecycle.retention_candidates(db)
    dark = [d for d in datasets if d.is_dark and d.status == "active"]
    return render_template(
        "quality.html",
        duplicates=duplicates,
        candidates=candidates,
        dark=dark,
        dark_days=Config.DARK_DATA_DAYS,
        datasets=datasets,
    )


@bp.route("/search")
@login_required
def search():
    db = Session()
    q = (request.args.get("q") or "").strip()
    results = []
    if q:
        pattern = f"%{q}%"
        results = list(
            db.scalars(
                select(Dataset).where(
                    or_(
                        Dataset.name.ilike(pattern),
                        Dataset.business_process.ilike(pattern),
                        Dataset.category.ilike(pattern),
                        Dataset.source_format.ilike(pattern),
                        Dataset.checksum.ilike(pattern),
                    )
                ).limit(50)
            )
        )
    return render_template("search.html", q=q, results=results)
