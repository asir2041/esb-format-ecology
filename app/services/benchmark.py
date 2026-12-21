"""Сравнительная оценка форматов обмена данными.

Методика: один и тот же канонический набор сообщений кодируется каждым
форматом; измеряются размер, сжимаемость, время и CPU сериализации и
десериализации, пиковая память, структурная избыточность. Инструментальные
показатели нормируются, экспертные — берутся из FormatSpec. Взвешенная
свёртка даёт интегральный индекс экологичности формата (0–100).
"""
from __future__ import annotations

import gzip
import statistics
import time
import tracemalloc
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

from config import Config
from app.formats import FORMAT_ORDER, FORMATS, Records, _norm

from app.db import Session
from app.models import BenchmarkRun, Dataset, FormatResult, MetricSnapshot
from app.services import metrics as metrics_service
from app.services.nosql import BenchmarkStore

store = BenchmarkStore(Config.NOSQL_PATH)


@dataclass
class Measurement:
    format: str
    title: str
    size_bytes: int = 0
    gzip_bytes: int = 0
    serialization_ms: float = 0.0
    deserialization_ms: float = 0.0
    ser_p95_ms: float = 0.0
    deser_p95_ms: float = 0.0
    cpu_ms: float = 0.0
    peak_mem_kb: float = 0.0
    structural_overhead: float = 0.0
    ser_mb_s: float = 0.0
    deser_mb_s: float = 0.0
    type_safety: float = 0.0
    readability: float = 0.0
    tooling: float = 0.0
    roundtrip_ok: bool = True
    index_score: float = 0.0
    rank: int = 0
    notes: str = ""
    ser_samples: list[float] = field(default_factory=list)
    deser_samples: list[float] = field(default_factory=list)

    def to_doc(self, run_id: int) -> dict:
        doc = asdict(self)
        doc["run_id"] = run_id
        doc["created_at"] = datetime.now(timezone.utc).isoformat()
        doc["ser_samples"] = [round(x, 4) for x in self.ser_samples[-120:]]
        doc["deser_samples"] = [round(x, 4) for x in self.deser_samples[-120:]]
        return doc


def _p95(samples: list[float]) -> float:
    if not samples:
        return 0.0
    ordered = sorted(samples)
    idx = min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))
    return ordered[idx]


def _measure_one(fmt_name: str, records: Records, repeats: int, warmup: int) -> Measurement:
    fmt = FORMATS[fmt_name]
    payload = fmt.dumps(records)
    m = Measurement(
        format=fmt_name,
        title=fmt.spec.title,
        size_bytes=len(payload),
        gzip_bytes=len(gzip.compress(payload, compresslevel=Config.GZIP_LEVEL)),
        type_safety=fmt.spec.type_safety,
        readability=fmt.spec.readability,
        tooling=fmt.spec.tooling,
        structural_overhead=round(fmt.structural_overhead(records, payload), 4),
    )

    for _ in range(max(0, warmup)):
        fmt.dumps(records)
        fmt.loads(payload)

    ser: list[float] = []
    deser: list[float] = []
    cpu0 = time.process_time()
    for _ in range(repeats):
        t0 = time.perf_counter()
        fmt.dumps(records)
        ser.append((time.perf_counter() - t0) * 1000)
    ser_cpu = (time.process_time() - cpu0) * 1000

    cpu1 = time.process_time()
    for _ in range(repeats):
        t0 = time.perf_counter()
        fmt.loads(payload)
        deser.append((time.perf_counter() - t0) * 1000)
    deser_cpu = (time.process_time() - cpu1) * 1000

    m.serialization_ms = round(statistics.fmean(ser), 4)
    m.deserialization_ms = round(statistics.fmean(deser), 4)
    m.ser_p95_ms = round(_p95(ser), 4)
    m.deser_p95_ms = round(_p95(deser), 4)
    m.cpu_ms = round(ser_cpu + deser_cpu, 4)
    m.ser_mb_s = round((len(payload) / 1e6) / (m.serialization_ms / 1000), 3) if m.serialization_ms else 0.0
    m.deser_mb_s = round((len(payload) / 1e6) / (m.deserialization_ms / 1000), 3) if m.deserialization_ms else 0.0

    # пиковая память — отдельный проход (tracemalloc искажает время)
    tracemalloc.start()
    fmt.dumps(records)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    m.peak_mem_kb = round(peak / 1024, 2)

    try:
        restored = fmt.loads(payload)
        m.roundtrip_ok = _norm(restored) == _norm(records)
    except Exception as exc:  # формат не смог разобрать собственный вывод
        m.roundtrip_ok = False
        m.notes = f"Ошибка обратного разбора: {exc}"

    m.ser_samples = ser
    m.deser_samples = deser
    return m


def _score(measurements: list[Measurement]) -> None:
    """Нормирует показатели и рассчитывает взвешенный индекс (0–100)."""
    if not measurements:
        return
    min_size = min(m.size_bytes for m in measurements) or 1
    min_gzip = min(m.gzip_bytes for m in measurements) or 1
    min_ser = min(m.serialization_ms for m in measurements) or 1e-9
    min_deser = min(m.deserialization_ms for m in measurements) or 1e-9
    min_cpu = min(m.cpu_ms for m in measurements) or 1e-9
    min_mem = min(m.peak_mem_kb for m in measurements) or 1e-9

    # «цена» структурной избыточности: 0 — идеально, 1 — половина объёма в ключах
    for m in measurements:
        compactness = min_size / m.size_bytes if m.size_bytes else 0
        compressibility = min_gzip / m.gzip_bytes if m.gzip_bytes else 0
        ser_speed = min_ser / m.serialization_ms if m.serialization_ms else 1
        deser_speed = min_deser / m.deserialization_ms if m.deserialization_ms else 1
        cpu = min_cpu / m.cpu_ms if m.cpu_ms else 1
        memory = min_mem / m.peak_mem_kb if m.peak_mem_kb else 1
        overhead = max(0.0, 1.0 - min(1.0, m.structural_overhead * 2))

        scores = {
            "compactness": compactness,
            "compressibility": compressibility,
            "ser_speed": ser_speed,
            "deser_speed": deser_speed,
            "cpu": cpu,
            "memory": memory,
            "type_safety": m.type_safety,
            "readability": m.readability,
            "tooling": m.tooling,
        }
        total = sum(Config.INDEX_WEIGHTS[k] * v for k, v in scores.items())
        # штраф за структурную избыточность: 0.5 * w_комп * min(1, 2θ), не более половины веса компактности
        # (индекс не исключает форматы с roundtrip_ok = False — см. ограничения в ПЗ)
        total -= Config.INDEX_WEIGHTS["compactness"] * (1 - overhead) * 0.5
        m.index_score = round(max(0.0, min(1.0, total)) * 100, 2)

    for rank, m in enumerate(sorted(measurements, key=lambda x: x.index_score, reverse=True), 1):
        m.rank = rank


def run_benchmark(dataset_id: int, user_id: int, repeats: int | None = None) -> BenchmarkRun:
    repeats = max(10, min(500, repeats or Config.BENCHMARK_REPEATS))
    db = Session()
    try:
        dataset = db.get(Dataset, dataset_id)
        if dataset is None:
            raise ValueError("Набор данных не найден")
        records = metrics_service.load_dataset_records(dataset)
        if not records:
            raise ValueError("Источник не содержит сообщений")

        run = BenchmarkRun(
            dataset_id=dataset.id,
            user_id=user_id,
            repeats=repeats,
            records=len(records),
            status="running",
        )
        db.add(run)
        db.commit()

        measurements: list[Measurement] = []
        for name in FORMAT_ORDER:
            try:
                measurements.append(_measure_one(name, records, repeats, Config.BENCHMARK_WARMUP))
            except Exception as exc:  # один формат не должен ломать весь прогон
                measurements.append(
                    Measurement(format=name, title=FORMATS[name].spec.title,
                                notes=f"Формат пропущен: {exc}")
                )
        _score(measurements)

        for m in measurements:
            db.add(
                FormatResult(
                    run_id=run.id,
                    format_name=m.format,
                    size_bytes=m.size_bytes,
                    gzip_bytes=m.gzip_bytes,
                    serialization_ms=m.serialization_ms,
                    deserialization_ms=m.deserialization_ms,
                    ser_p95_ms=m.ser_p95_ms,
                    deser_p95_ms=m.deser_p95_ms,
                    ser_mb_s=m.ser_mb_s,
                    deser_mb_s=m.deser_mb_s,
                    cpu_ms=m.cpu_ms,
                    peak_mem_kb=m.peak_mem_kb,
                    structural_overhead=m.structural_overhead,
                    type_safety=m.type_safety,
                    readability=m.readability,
                    tooling=m.tooling,
                    roundtrip_ok=m.roundtrip_ok,
                    index_score=m.index_score,
                    rank=m.rank,
                    notes=m.notes,
                )
            )

        run.payload_bytes = max((m.size_bytes for m in measurements), default=0)
        run.status = "ok"
        run.notes = f"Повторов на формат: {repeats}; сообщений: {len(records)}"
        db.flush()

        snapshot = metrics_service.build_snapshot(db, dataset, run, measurements)
        db.add(snapshot)
        dataset.last_accessed_at = metrics_service.utcnow()
        db.commit()

        for m in measurements:
            store.save(m.to_doc(run.id))

        db.refresh(run)
        return run
    except Exception:
        db.rollback()
        raise
