"""Форматы обмена данными интеграционной шины и их сравнительные свойства.

Каждый формат умеет:
  * сериализовать канонический список сообщений (list[dict]) в байты;
  * десериализовать байты обратно в список словарей;
  * сообщать экспертные оценки (типобезопасность, читаемость, зрелость
    инструментов), используемые в интегральном индексе.

Экспертные оценки выставлены по пятибалльной шкале и нормированы к [0; 1]
в пояснительной записке (таблица 3). Они не измеряются кодом, поэтому
явно отделены от инструментальных метрик.
"""
from __future__ import annotations

import csv
import io
import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import msgpack
import yaml

Records = list[dict[str, Any]]


def iter_keys(records: Records) -> Iterable[str]:
    """Обходит все ключи словарей, включая вложенные структуры."""

    def walk(value: Any):
        if isinstance(value, dict):
            for k, v in value.items():
                yield str(k)
                yield from walk(v)
        elif isinstance(value, list):
            for item in value:
                yield from walk(item)

    for record in records:
        yield from walk(record)


def _norm(value: Any) -> Any:
    """Нормализация для сравнения после round-trip (числа/строки)."""
    if isinstance(value, dict):
        return {str(k): _norm(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_norm(v) for v in value]
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


@dataclass(frozen=True)
class FormatSpec:
    name: str
    title: str
    type_safety: float
    readability: float
    tooling: float
    schema: bool
    description: str


class BaseFormat:
    spec: FormatSpec
    #: во сколько раз имя поля «дороже» в байтах (тег + закрывающий тег и т.п.)
    key_cost = 1

    def dumps(self, records: Records) -> bytes:  # pragma: no cover - абстрактный
        raise NotImplementedError

    def loads(self, raw: bytes) -> Records:  # pragma: no cover - абстрактный
        raise NotImplementedError

    def structural_overhead(self, records: Records, payload: bytes) -> float:
        if not payload:
            return 0.0
        key_bytes = sum(len(k) + self.key_cost for k in iter_keys(records))
        return min(1.0, key_bytes / len(payload))

    @property
    def name(self) -> str:
        return self.spec.name


class JsonFormat(BaseFormat):
    spec = FormatSpec(
        "json", "JSON", 0.60, 0.90, 1.00, False,
        "Текстовый формат, де-факто стандарт REST/ESB; схема задаётся отдельно (JSON Schema).",
    )

    def dumps(self, records: Records) -> bytes:
        return json.dumps(records, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    def loads(self, raw: bytes) -> Records:
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, list) else [data]


class XmlFormat(BaseFormat):
    spec = FormatSpec(
        "xml", "XML", 0.75, 0.70, 1.00, True,
        "Иерархический текстовый формат; строгая схема XSD, исторический стандарт SOAP/ESB.",
    )
    key_cost = 4  # '<key>' + '</key>' минус длина самого ключа

    def _build(self, parent: ET.Element, value: Any) -> None:
        if isinstance(value, dict):
            for k, v in value.items():
                child = ET.SubElement(parent, str(k))
                self._build(child, v)
        elif isinstance(value, list):
            for item in value:
                child = ET.SubElement(parent, "item")
                self._build(child, item)
        else:
            parent.text = "" if value is None else str(value)

    def dumps(self, records: Records) -> bytes:
        root = ET.Element("messages")
        for record in records:
            msg = ET.SubElement(root, "message")
            self._build(msg, record)
        return ET.tostring(root, encoding="utf-8", xml_declaration=True)

    def loads(self, raw: bytes) -> Records:
        root = ET.fromstring(raw)
        messages = root.findall("message") if root.tag == "messages" else [root]

        def convert(node: ET.Element) -> Any:
            children = list(node)
            if not children:
                text = (node.text or "").strip()
                return _coerce(text)
            if all(c.tag == "item" for c in children):
                return [convert(c) for c in children]
            return {c.tag: convert(c) for c in children}

        return [convert(m) for m in messages]


class YamlFormat(BaseFormat):
    spec = FormatSpec(
        "yaml", "YAML", 0.55, 0.95, 0.85, False,
        "Человекопонятный текстовый формат конфигураций; чувствителен к отступам.",
    )

    def dumps(self, records: Records) -> bytes:
        return yaml.safe_dump(
            records, allow_unicode=True, sort_keys=False, default_flow_style=False
        ).encode("utf-8")

    def loads(self, raw: bytes) -> Records:
        data = yaml.safe_load(raw.decode("utf-8"))
        if data is None:
            return []
        return data if isinstance(data, list) else [data]


class CsvFormat(BaseFormat):
    spec = FormatSpec(
        "csv", "CSV", 0.20, 0.85, 1.00, False,
        "Табличный текстовый формат; не поддерживает вложенность и типы без соглашения.",
    )

    @staticmethod
    def _flatten(record: dict[str, Any], prefix: str = "") -> dict[str, str]:
        out: dict[str, str] = {}
        for k, v in record.items():
            key = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, dict):
                out.update(CsvFormat._flatten(v, key))
            elif isinstance(v, list):
                out[key] = json.dumps(v, ensure_ascii=False, separators=(",", ":"))
            else:
                out[key] = "" if v is None else str(v)
        return out

    def dumps(self, records: Records) -> bytes:
        rows = [self._flatten(r) for r in records]
        fields: list[str] = []
        for row in rows:
            for key in row:
                if key not in fields:
                    fields.append(key)
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return buf.getvalue().encode("utf-8")

    def loads(self, raw: bytes) -> Records:
        text = raw.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        return [dict(row) for row in reader]


class MsgPackFormat(BaseFormat):
    spec = FormatSpec(
        "msgpack", "MessagePack", 0.65, 0.10, 0.80, False,
        "Бинарный формат «JSON-подобной» модели данных; компактен, но нечитаем без инструментов.",
    )
    key_cost = 1

    def dumps(self, records: Records) -> bytes:
        return msgpack.packb(records, use_bin_type=True)

    def loads(self, raw: bytes) -> Records:
        data = msgpack.unpackb(raw, raw=False)
        return data if isinstance(data, list) else [data]


def _coerce(text: str) -> Any:
    """Мягкое приведение типов при разборе XML/CSV (типы в них не хранятся)."""
    low = text.lower()
    if low in ("true", "false"):
        return low == "true"
    if text == "":
        return ""
    try:
        if "." in text or "e" in low:
            return float(text)
        return int(text)
    except ValueError:
        return text


FORMATS: dict[str, BaseFormat] = {
    f.spec.name: f
    for f in (JsonFormat(), XmlFormat(), YamlFormat(), CsvFormat(), MsgPackFormat())
}

FORMAT_ORDER = ["json", "xml", "yaml", "csv", "msgpack"]


def get_format(name: str) -> BaseFormat:
    try:
        return FORMATS[name.lower()]
    except KeyError as exc:
        raise ValueError(f"Неизвестный формат: {name}") from exc


def load_source_records(path: Path, fmt: str) -> Records:
    """Загружает канонические сообщения из каталога-источника (все файлы)."""
    fmt = fmt.lower()
    records: Records = []
    files = sorted(p for p in path.rglob("*") if p.is_file())
    if fmt == "csv":
        for f in files:
            records.extend(CsvFormat().loads(f.read_bytes()))
        return records
    for f in files:
        raw = f.read_bytes()
        try:
            part = get_format(fmt).loads(raw)
        except Exception as exc:  # пропускаем повреждённый файл, сообщаем выше
            raise ValueError(f"Файл {f.name} не разобран как {fmt}: {exc}") from exc
        records.extend(part)
    return records
