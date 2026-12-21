"""Дымовой тест всех страниц под каждой ролью.

Запуск: python scripts/smoke.py
Проверяет, что все маршруты отвечают 200 (кроме ожидаемого 404) и не падают
на шаблонах. Использует реальную БД instance/ecology.db.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from app import create_app

ROUTES = [
    "/", "/about", "/formats", "/quality", "/search?q=Заказы", "/profile",
    "/datasets/", "/datasets/1", "/datasets/1/edit", "/datasets/compare",
    "/datasets/runs/1", "/datasets/1/results.csv",
    "/admin/users", "/admin/retention", "/admin/requests", "/admin/backups",
    "/admin/settings",
    "/reports/", "/reports/audit", "/reports/datasets.csv",
    "/reports/results.csv", "/reports/audit.csv",
]

ACCOUNTS = [
    ("admin", "admin12345"),
    ("steward", "steward123"),
    ("owner", "owner12345"),
    ("auditor", "auditor123"),
]


def login(client, username, password):
    page = client.get("/login").get_data(as_text=True)
    token = re.search(r'name="_csrf_token" value="([^"]+)"', page).group(1)
    resp = client.post(
        "/login",
        data={"username": username, "password": password, "_csrf_token": token},
        follow_redirects=True,
    )
    return resp.status_code == 200 and "Выйти" in resp.get_data(as_text=True)


def main() -> int:
    app = create_app()
    failures = 0
    for username, password in ACCOUNTS:
        client = app.test_client()
        if not login(client, username, password):
            print(f"[FAIL] вход {username}")
            failures += 1
            continue
        for route in ROUTES:
            resp = client.get(route)
            # 302/403 — штатный отказ в доступе для роли
            ok = resp.status_code in (200, 302, 403)
            if not ok:
                failures += 1
            print(f"[{'ok' if ok else 'FAIL'}] {username:8s} {route:32s} {resp.status_code}")
        # 404
        resp = client.get("/does-not-exist")
        print(f"[{'ok' if resp.status_code == 404 else 'FAIL'}] {username:8s} /does-not-exist              {resp.status_code}")
        failures += 0 if resp.status_code == 404 else 1
        client.get("/logout")
    print(f"\nПровалов: {failures}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
