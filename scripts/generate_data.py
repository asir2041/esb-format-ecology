"""Генерация демонстрационных сообщений интеграционной шины.

Данные намеренно содержат «тёмные» (не используемые потребителями) поля и
небольшую долю дефектов — это позволяет измерить метрики избыточности,
актуальности и качества, а не только размер и скорость.
"""
from __future__ import annotations

import csv
import json
import random
import sys
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from config import SOURCE_DIR

random.seed(42)

STATUSES = ["NEW", "PAID", "SHIPPED", "CANCELLED", "CLOSED"]
REGIONS = ["Москва", "Санкт-Петербург", "Казань", "Новосибирск", "Екатеринбург", "Самара"]
SEGMENTS = ["RETAIL", "SMB", "CORPORATE", "VIP"]
PRODUCTS = [
    ("SKU-1001", "Клавиатура механическая", 5900.0),
    ("SKU-1002", "Мышь беспроводная", 2400.0),
    ("SKU-1003", "Монитор 27\"", 28900.0),
    ("SKU-1004", "Док-станция USB-C", 8700.0),
    ("SKU-1005", "Ноутбук 14\"", 84900.0),
    ("SKU-1006", "Наушники", 4300.0),
    ("SKU-1007", "Веб-камера", 5200.0),
]


def _order(i: int) -> dict:
    status = random.choice(STATUSES)
    items = []
    total = 0.0
    for _ in range(random.randint(1, 3)):
        sku, name, price = random.choice(PRODUCTS)
        qty = random.randint(1, 4)
        total += price * qty
        items.append({"sku": sku, "name": name, "qty": qty, "price": price})
    rec = {
        "order_id": f"ORD-2026-{i:06d}",
        "customer_id": f"CUS-{random.randint(1, 350):05d}",
        "order_date": (date(2026, 1, 1) + timedelta(days=random.randint(0, 300))).isoformat(),
        "currency": "RUB",
        "total": round(total, 2),
        "status": status,
        "priority": random.randint(1, 3),
        "items": items,
        # «тёмные» поля: потребители шины их не читают
        "source_system": random.choice(["WEB", "MOBILE", "PARTNER"]),
        "legacy_code": f"L-{random.randint(10000, 99999)}",
        "internal_note": random.choice(["", "срочная доставка", "проверить адрес", ""]),
        "tmp_flag": random.choice(["Y", "N"]),
        "marketing_segment": random.choice(SEGMENTS),
    }
    # дефекты качества (~4%)
    r = random.random()
    if r < 0.015:
        rec["status"] = "UNKNOWN"
    elif r < 0.03:
        rec["total"] = -abs(rec["total"])
    elif r < 0.04:
        rec["customer_id"] = ""
    return rec


def _invoice(i: int, orders: list[dict]) -> dict:
    order = random.choice(orders)
    amount = round(order["total"] * random.uniform(0.95, 1.05), 2)
    rec = {
        "invoice_id": f"INV-2026-{i:06d}",
        "order_id": order["order_id"],
        "amount": amount,
        "vat": round(amount * 0.2, 2),
        "due_date": (date(2026, 7, 1) + timedelta(days=random.randint(0, 150))).isoformat(),
        "currency": "RUB",
        "status": random.choice(["ISSUED", "PAID", "OVERDUE"]),
        "payer_name": f"ООО «Контрагент {random.randint(1, 120)}»",
        # тёмные поля
        "buyer_inn": f"{random.randint(10**9, 10**10 - 1)}",
        "operator_code": f"OP-{random.randint(1, 40):02d}",
        "print_form": random.choice(["STANDARD", "PACKING", "NONE"]),
    }
    r = random.random()
    if r < 0.02:
        rec["amount"] = -abs(rec["amount"])
    elif r < 0.035:
        rec["vat"] = ""
    elif r < 0.045:
        rec["due_date"] = "31.02.2026"
    return rec


def _customer(i: int) -> dict:
    rec = {
        "customer_id": f"CUS-{i:05d}",
        "name": f"{random.choice(['ООО', 'АО', 'ИП'])} «{random.choice(['Вектор','Север','Гранит','Орион','Кедр','Лада'])} {i}»",
        "inn": f"{random.randint(10**9, 10**10 - 1)}",
        "region": random.choice(REGIONS),
        "segment": random.choice(SEGMENTS),
        "status": random.choice(["ACTIVE", "BLOCKED", "ARCHIVED"]),
        # тёмные поля
        "email": f"client{i}@example.ru",
        "loyalty_card": f"LC-{random.randint(10**7, 10**8 - 1)}",
        "source_channel": random.choice(["PARTNER", "WEB", "OFFICE"]),
        "updated_by": random.choice(["operator1", "operator2", "import"]),
    }
    r = random.random()
    if r < 0.02:
        rec["inn"] = "12345"
    elif r < 0.035:
        rec["name"] = ""
    elif r < 0.05:
        rec["region"] = ""
    return rec


def _xml_invoices(records: list[dict], path: Path) -> None:
    root = ET.Element("messages")
    for rec in records:
        msg = ET.SubElement(root, "message")
        for key, value in rec.items():
            ET.SubElement(msg, key).text = str(value)
    ET.indent(root, space="  ")
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def main() -> None:
    orders = [_order(i) for i in range(1, 601)]
    invoices = [_invoice(i, orders) for i in range(1, 451)]
    customers = [_customer(i) for i in range(1, 351)]

    orders_dir = SOURCE_DIR / "orders_json"
    invoices_dir = SOURCE_DIR / "invoices_xml"
    customers_dir = SOURCE_DIR / "customers_csv"
    legacy_dir = SOURCE_DIR / "orders_legacy_json"
    for d in (orders_dir, invoices_dir, customers_dir, legacy_dir):
        d.mkdir(parents=True, exist_ok=True)

    orders_payload = json.dumps(orders, ensure_ascii=False, indent=2)
    (orders_dir / "orders.json").write_text(orders_payload, encoding="utf-8")
    # точная копия для демонстрации обнаружения дубликатов
    (legacy_dir / "orders.json").write_text(orders_payload, encoding="utf-8")

    _xml_invoices(invoices, invoices_dir / "invoices.xml")

    with (customers_dir / "customers.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(customers[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(customers)

    print(f"orders:    {len(orders)} → {orders_dir}")
    print(f"invoices:  {len(invoices)} → {invoices_dir}")
    print(f"customers: {len(customers)} → {customers_dir}")
    print(f"legacy duplicate → {legacy_dir}")


if __name__ == "__main__":
    main()
