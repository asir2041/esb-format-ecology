"""Модульные тесты форматов и метрик (unittest, без внешних зависимостей)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.formats import FORMATS, _norm, get_format
from app.services import metrics

SAMPLE = [
    {
        "order_id": "ORD-1",
        "total": 1250.5,
        "items": [{"sku": "S-1", "qty": 2, "price": 625.25}],
        "status": "NEW",
        "comment": None,
    },
    {
        "order_id": "ORD-2",
        "total": 99.0,
        "items": [{"sku": "S-2", "qty": 1, "price": 99.0}],
        "status": "PAID",
        "comment": "тест",
    },
]


class FormatTests(unittest.TestCase):
    def test_size_ordering(self):
        sizes = {name: len(fmt.dumps(SAMPLE)) for name, fmt in FORMATS.items()}
        self.assertGreater(sizes["xml"], sizes["json"])
        self.assertLess(sizes["msgpack"], sizes["json"])

    def test_json_yaml_msgpack_roundtrip(self):
        for name in ("json", "yaml", "msgpack"):
            fmt = FORMATS[name]
            restored = fmt.loads(fmt.dumps(SAMPLE))
            self.assertEqual(_norm(restored), _norm(SAMPLE), name)

    def test_xml_roundtrip(self):
        fmt = FORMATS["xml"]
        restored = fmt.loads(fmt.dumps(SAMPLE))
        self.assertEqual(_norm(restored), _norm(SAMPLE))

    def test_csv_flattens_nested(self):
        raw = FORMATS["csv"].dumps(SAMPLE).decode("utf-8")
        self.assertIn("items", raw.splitlines()[0])
        rows = FORMATS["csv"].loads(raw.encode("utf-8"))
        self.assertEqual(len(rows), 2)

    def test_unknown_format(self):
        with self.assertRaises(ValueError):
            get_format("parquet")


class MetricTests(unittest.TestCase):
    def test_quality_detects_defects(self):
        records = [
            {"order_id": "1", "customer_id": "C", "order_date": "2026-01-01",
             "total": 10, "items": [], "status": "NEW"},
            {"order_id": "2", "customer_id": "C", "order_date": "2026-01-01",
             "total": -5, "items": [], "status": "???"},
        ]
        result = metrics.score_quality(records, "orders")
        self.assertGreater(result["invalid_share"], 0)
        self.assertGreater(result["issues"], 0)

    def test_dark_fields(self):
        records = [{"order_id": "1", "legacy_code": "X", "tmp_flag": "Y"}]
        share = metrics.dark_data_share(records, "orders")
        self.assertGreater(share, 0.5)

    def test_clean_records(self):
        records = [{"order_id": "1", "customer_id": "C", "order_date": "2026-01-01",
                    "total": 10, "items": [{"sku": "S", "qty": 1, "price": 10}],
                    "status": "NEW"}]
        self.assertEqual(metrics.score_quality(records, "orders")["invalid_share"], 0.0)


if __name__ == "__main__":
    unittest.main()
