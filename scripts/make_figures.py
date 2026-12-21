"""Построение рисунков для пояснительной записки по фактическим данным БД.

Запуск: python scripts/make_figures.py
Результат: docs/figures/*.png
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from config import Config

BASE = Path(__file__).resolve().parents[1]
FIG_DIR = BASE / "docs" / "figures"
DB = BASE / "instance" / "ecology.db"

GREEN = "#167a5a"
GREEN_L = "#7fc9ab"
GREEN_XL = "#cfe9de"
INK = "#22312b"
GREY = "#7a8a82"
ORANGE = "#d98324"
PALETTE = ["#167a5a", "#3fa982", "#7fc9ab", "#d9a441", "#b7cfc4"]

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.edgecolor": "#b9c8c0",
    "axes.labelcolor": INK,
    "text.color": INK,
    "xtick.color": INK,
    "ytick.color": INK,
    "figure.dpi": 110,
    "savefig.dpi": 220,
})

FORMAT_TITLES = {
    "json": "JSON", "xml": "XML", "yaml": "YAML", "csv": "CSV", "msgpack": "MessagePack",
}


def load() -> dict:
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    datasets = {r["id"]: dict(r) for r in con.execute("SELECT * FROM datasets ORDER BY id")}
    runs = {r["id"]: dict(r) for r in con.execute("SELECT * FROM benchmark_runs ORDER BY id")}
    results = [dict(r) for r in con.execute("SELECT * FROM format_results ORDER BY run_id, rank")]
    snaps = [dict(r) for r in con.execute("SELECT * FROM metric_snapshots ORDER BY id")]
    con.close()
    return {"datasets": datasets, "runs": runs, "results": results, "snaps": snaps}


def fig_architecture() -> None:
    fig, ax = plt.subplots(figsize=(8, 4.1))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 52)
    ax.axis("off")

    def box(x, y, w, h, title, sub, fill="#eef5ee"):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.8",
                                    linewidth=1.6, facecolor=fill, edgecolor="#5a8272"))
        ax.text(x + w / 2, y + h - 4, title, ha="center", va="center",
                fontsize=10.5, fontweight="bold", color="#1f4a3d")
        ax.text(x + w / 2, y + h / 2 - 3, sub, ha="center", va="center",
                fontsize=8.6, color="#4a6359", linespacing=1.5)

    def arrow(x1, y1, x2, y2, label=""):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>",
                                     mutation_scale=14, linewidth=1.6, color="#5a8272"))
        if label:
            ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 1.6, label, ha="center",
                    fontsize=8.4, color="#6b8579")

    ax.text(1, 50, "Архитектура локальной системы", fontsize=13.5,
            fontweight="bold", color="#1f4a3d", va="center")
    box(1, 28, 28, 16, "Веб-интерфейс", "Bootstrap 5 · Chart.js\nшаблоны Jinja2")
    box(36, 28, 28, 16, "Flask · Python 3.11", "Маршруты · сессии · CSRF\nролевой доступ")
    box(71, 28, 28, 16, "SQLite", "Модели SQLAlchemy\nаудит · шифрование")
    box(36, 4, 28, 16, "Сервисы", "Измерение форматов\nметрики и жизн. цикл")
    box(71, 4, 28, 16, "Файлы и TinyDB", "Источники · копии\nвыборки времени", "#f6f1e9")
    arrow(29.8, 36, 35.2, 36, "HTTP")
    arrow(64.8, 36, 70.2, 36, "ORM")
    arrow(50, 27.2, 50, 20.8)
    arrow(64.8, 12, 70.2, 12, "файлы")
    ax.text(1, 1.2, "Стрелки показывают направление вызовов между компонентами.",
            fontsize=8, color="#6b8579")
    fig.savefig(FIG_DIR / "fig01_architecture.png", dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_classes() -> None:
    fig, ax = plt.subplots(figsize=(8, 4.9))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 62)
    ax.axis("off")
    bw, bh = 28, 19

    def entity(x, y, name, fields):
        ax.add_patch(FancyBboxPatch((x, y), bw, bh, boxstyle="round,pad=0.3,rounding_size=1.5",
                                    linewidth=1.5, facecolor="#eef5ee", edgecolor="#5a8272"))
        ax.add_patch(FancyBboxPatch((x, y + bh - 5), bw, 5, boxstyle="round,pad=0.3,rounding_size=1.5",
                                    linewidth=1.5, facecolor="#2f5d50", edgecolor="#2f5d50"))
        ax.text(x + bw / 2, y + bh - 2.5, name, ha="center", va="center",
                fontsize=10, fontweight="bold", color="white")
        for i, f in enumerate(fields):
            ax.text(x + 2, y + bh - 8.5 - i * 3.4, f, fontsize=8.2, va="center", color="#4a6359")

    def link(a, b, label, dx=0, dy=1.5):
        ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=13,
                                     linewidth=1.5, color="#5a8272"))
        ax.text((a[0] + b[0]) / 2 + dx, (a[1] + b[1]) / 2 + dy, label, ha="center",
                fontsize=8.2, color="#6b8579")

    ax.text(1, 60, "Основные сущности и связи", fontsize=13, fontweight="bold",
            color="#1f4a3d", va="center")
    entity(1, 34, "User", ["id", "username", "role"])
    entity(36, 34, "Dataset", ["id", "name", "source_format"])
    entity(71, 34, "BenchmarkRun", ["id", "dataset_id → Dataset", "user_id → User"])
    entity(1, 8, "ActionRequest", ["id", "dataset_id → Dataset", "status"])
    entity(36, 8, "MetricSnapshot", ["id", "run_id → BenchmarkRun", "integral_index"])
    entity(71, 8, "FormatResult", ["id", "run_id → BenchmarkRun", "format_name, rank"])
    link((29.8, 43), (35.2, 43), "1:N")
    link((64.8, 43), (70.2, 43), "1:N")
    link((85, 33.2), (85, 27.8), "1:N", dx=3, dy=0)
    link((50, 33.2), (50, 27.8), "1:N", dx=3, dy=0)
    link((38, 33.2), (25, 27.8), "1:N", dx=-2, dy=1)
    ax.text(1, 2.5, "Остальные таблицы (RetentionRule, AuditLog, Backup, Setting) не показаны.",
            fontsize=8, color="#6b8579")
    fig.savefig(FIG_DIR / "fig02_classes.png", dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_weights() -> None:
    labels = {
        "compactness": "Компактность", "compressibility": "Сжимаемость",
        "ser_speed": "Скорость сериализации", "deser_speed": "Скорость десериализации",
        "cpu": "Процессорное время", "memory": "Память",
        "type_safety": "Типобезопасность", "readability": "Читаемость",
        "tooling": "Зрелость инструментов",
    }
    items = sorted(Config.INDEX_WEIGHTS.items(), key=lambda kv: kv[1])
    fig, ax = plt.subplots(figsize=(7.6, 4.4))
    names = [labels[k] for k, _ in items]
    vals = [v * 100 for _, v in items]
    bars = ax.barh(names, vals, color=[GREEN if v >= 10 else GREEN_L for v in vals], height=.62)
    for b, v in zip(bars, vals):
        ax.text(v + .4, b.get_y() + b.get_height() / 2, f"{v:.0f}%", va="center", fontsize=9)
    ax.set_xlabel("Вес критерия, %")
    ax.set_xlim(0, max(vals) + 5)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x", color="#e2ece7", linewidth=.8)
    ax.set_axisbelow(True)
    fig.savefig(FIG_DIR / "fig03_weights.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_size(data) -> None:
    results = data["results"]
    ds_order = [1, 2, 3]
    names = ["json", "xml", "yaml", "csv", "msgpack"]
    width = .15
    fig, ax = plt.subplots(figsize=(8.6, 4.4))
    for i, ds_id in enumerate(ds_order):
        ds = data["datasets"][ds_id]
        rows = {r["format_name"]: r for r in results if r["run_id"] == ds_id}
        vals = [rows[n]["size_bytes"] / ds["records_count"] / 1024 for n in names]
        xs = [j + (i - 1) * width for j in range(len(names))]
        ax.bar(xs, vals, width=width, label=ds["name"].split(" (")[0], color=PALETTE[i])
    ax.set_xticks(range(len(names)))
    ax.set_xticklabels([FORMAT_TITLES[n] for n in names])
    ax.set_ylabel("Кбайт на сообщение")
    ax.legend(frameon=False, fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e2ece7", linewidth=.8)
    ax.set_axisbelow(True)
    fig.savefig(FIG_DIR / "fig04_size.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_speed(data) -> None:
    ds_id = 1
    rows = {r["format_name"]: r for r in data["results"] if r["run_id"] == ds_id}
    names = ["json", "xml", "yaml", "csv", "msgpack"]
    ser = [rows[n]["serialization_ms"] for n in names]
    deser = [rows[n]["deserialization_ms"] for n in names]
    x = range(len(names))
    fig, ax = plt.subplots(figsize=(8.2, 4.2))
    ax.bar([i - .18 for i in x], ser, width=.34, label="Сериализация", color=GREEN)
    ax.bar([i + .18 for i in x], deser, width=.34, label="Десериализация", color=GREEN_L)
    ax.set_yscale("log")
    ax.set_xticks(list(x))
    ax.set_xticklabels([FORMAT_TITLES[n] for n in names])
    ax.set_ylabel("Время, мс (логарифмическая шкала)")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e2ece7", linewidth=.8, which="both")
    ax.set_axisbelow(True)
    fig.savefig(FIG_DIR / "fig05_speed.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_index(data) -> None:
    names = ["json", "xml", "yaml", "csv", "msgpack"]
    fig, ax = plt.subplots(figsize=(8.4, 4.2))
    width = .25
    for i, ds_id in enumerate([1, 2, 3]):
        rows = {r["format_name"]: r for r in data["results"] if r["run_id"] == ds_id}
        vals = [rows[n]["index_score"] for n in names]
        xs = [j + (i - 1) * width for j in range(len(names))]
        bars = ax.bar(xs, vals, width=width, label=data["datasets"][ds_id]["name"].split(" (")[0],
                      color=PALETTE[i])
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 1, f"{v:.0f}", ha="center", fontsize=6.6)
    ax.set_xticks(range(len(names)))
    ax.set_xticklabels([FORMAT_TITLES[n] for n in names])
    ax.set_ylabel("Интегральный индекс, баллы из 100")
    ax.set_ylim(0, 85)
    ax.legend(frameon=False, fontsize=8, ncol=3, loc="upper center")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e2ece7", linewidth=.8)
    ax.set_axisbelow(True)
    fig.savefig(FIG_DIR / "fig06_index.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_components(data) -> None:
    ds_id = 1
    rows = {r["format_name"]: r for r in data["results"] if r["run_id"] == ds_id}
    names = ["json", "xml", "yaml", "csv", "msgpack"]
    mins = {
        "size": min(rows[n]["size_bytes"] for n in names),
        "gzip": min(rows[n]["gzip_bytes"] for n in names),
        "ser": min(rows[n]["serialization_ms"] for n in names),
        "deser": min(rows[n]["deserialization_ms"] for n in names),
        "cpu": min(rows[n]["cpu_ms"] for n in names),
        "mem": min(rows[n]["peak_mem_kb"] for n in names),
    }
    w = Config.INDEX_WEIGHTS
    comps = [
        ("Компактность", "compactness", lambda r: mins["size"] / r["size_bytes"]),
        ("Сжимаемость", "compressibility", lambda r: mins["gzip"] / r["gzip_bytes"]),
        ("Скорость сер.", "ser_speed", lambda r: mins["ser"] / r["serialization_ms"]),
        ("Скорость десер.", "deser_speed", lambda r: mins["deser"] / r["deserialization_ms"]),
        ("CPU", "cpu", lambda r: mins["cpu"] / r["cpu_ms"]),
        ("Память", "memory", lambda r: mins["mem"] / r["peak_mem_kb"]),
        ("Экспертные", None, None),
    ]
    fig, ax = plt.subplots(figsize=(8.8, 4.6))
    left = [0.0] * len(names)
    colors = ["#167a5a", "#2f8f6d", "#59b58f", "#8ccfb2", "#bfe3d2", "#e6c98a", "#c9d8d1"]
    for (label, key, fn), color in zip(comps, colors):
        vals = []
        for n in names:
            r = rows[n]
            if key:
                vals.append(w[key] * fn(r) * 100)
            else:
                expert = (w["type_safety"] * r["type_safety"] +
                          w["readability"] * r["readability"] +
                          w["tooling"] * r["tooling"])
                vals.append(expert * 100)
        ax.barh([FORMAT_TITLES[n] for n in names], vals, left=left, color=color,
                label=label, height=.6)
        left = [a + b for a, b in zip(left, vals)]
    for i, n in enumerate(names):
        ax.text(left[i] + .8, i, f"{rows[n]['index_score']:.1f}", va="center", fontsize=8.5,
                fontweight="bold")
    ax.set_xlabel("Вклад критериев в интегральный индекс, баллы")
    ax.set_xlim(0, max(left) + 8)
    ax.legend(frameon=False, fontsize=7.2, ncol=4, loc="lower center", bbox_to_anchor=(.5, -.34))
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x", color="#e2ece7", linewidth=.8)
    ax.set_axisbelow(True)
    fig.savefig(FIG_DIR / "fig07_components.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_quality(data) -> None:
    snaps = {s["dataset_id"]: s for s in data["snaps"]}
    ids = [1, 2, 3]
    labels = [data["datasets"][i]["name"].split(" (")[0] for i in ids]
    dark = [snaps[i]["dark_data_share"] * 100 for i in ids]
    qual = [snaps[i]["quality_share"] * 100 for i in ids]
    verb = [snaps[i]["verbosity_ratio"] for i in ids]
    fig, ax = plt.subplots(figsize=(8.2, 4.1))
    x = range(len(ids))
    b1 = ax.bar([i - .2 for i in x], dark, width=.38, color=GREEN, label="«Тёмные» поля, %")
    b2 = ax.bar([i + .2 for i in x], qual, width=.38, color=ORANGE, label="Дефектные сообщения, %")
    for bars in (b1, b2):
        for b in bars:
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + .6,
                    f"{b.get_height():.1f}", ha="center", fontsize=8)
    ax2 = ax.twinx()
    ax2.plot(list(x), verb, color="#4b6b5d", marker="o", linewidth=1.6, label="Избыточность объёма, ×")
    for i, v in enumerate(verb):
        ax2.annotate(f"×{v:.2f}", (i, v), textcoords="offset points", xytext=(0, 8),
                     ha="center", fontsize=8, color="#4b6b5d")
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels, fontsize=9)
    ax.set_ylabel("Доля, %")
    ax2.set_ylabel("Кратность избыточности")
    ax.set_ylim(0, 50)
    ax2.set_ylim(0, 3.6)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, frameon=False, fontsize=8, loc="upper right")
    ax.spines[["top"]].set_visible(False)
    ax2.spines[["top"]].set_visible(False)
    fig.savefig(FIG_DIR / "fig08_quality.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_economics(data) -> None:
    snaps = {s["dataset_id"]: s for s in data["snaps"]}
    ids = [1, 2, 3]
    labels = [data["datasets"][i]["name"].split(" (")[0] for i in ids]
    cost = [snaps[i]["cost_rub_year"] for i in ids]
    energy = [snaps[i]["energy_kwh_year"] for i in ids]
    fig, ax = plt.subplots(figsize=(8.0, 3.9))
    x = range(len(ids))
    bars = ax.bar(x, cost, width=.5, color=GREEN)
    for b, c, e in zip(bars, cost, energy):
        ax.text(b.get_x() + b.get_width() / 2, c + max(cost) * 0.02, f"{c:.2f} ₽",
                ha="center", fontsize=8.6, fontweight="bold")
        ax.text(b.get_x() + b.get_width() / 2, c / 2, f"{e:.2f} кВт·ч",
                ha="center", va="center", fontsize=7.8, color="white")
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels, fontsize=9)
    ax.set_ylabel("Стоимость хранения, ₽/год\n(1 000 000 сообщений/мес)")
    ax.set_ylim(0, max(cost) * 1.22)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e2ece7", linewidth=.8)
    ax.set_axisbelow(True)
    fig.savefig(FIG_DIR / "fig09_economics.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_p95(data) -> None:
    rows = [r for r in data["results"] if r["run_id"] == 1]
    names = [FORMAT_TITLES[r["format_name"]] for r in rows]
    ratio = [r["ser_p95_ms"] / r["serialization_ms"] if r["serialization_ms"] else 0 for r in rows]
    ratio_d = [r["deser_p95_ms"] / r["deserialization_ms"] if r["deserialization_ms"] else 0 for r in rows]
    fig, ax = plt.subplots(figsize=(7.8, 3.8))
    x = range(len(rows))
    ax.bar([i - .18 for i in x], ratio, width=.34, color=GREEN, label="Сериализация")
    ax.bar([i + .18 for i in x], ratio_d, width=.34, color=GREEN_L, label="Десериализация")
    ax.axhline(1, color=GREY, linewidth=.8, linestyle="--")
    ax.set_xticks(list(x))
    ax.set_xticklabels(names)
    ax.set_ylabel("p95 / среднее")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e2ece7", linewidth=.8)
    ax.set_axisbelow(True)
    fig.savefig(FIG_DIR / "fig10_p95.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    data = load()
    fig_architecture()
    fig_classes()
    fig_weights()
    fig_size(data)
    fig_speed(data)
    fig_index(data)
    fig_components(data)
    fig_quality(data)
    fig_economics(data)
    fig_p95(data)
    print("Рисунки:", ", ".join(sorted(p.name for p in FIG_DIR.glob("*.png"))))


if __name__ == "__main__":
    main()
