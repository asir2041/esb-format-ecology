"""Интеграционные тесты веб-приложения: авторизация, роли, каталог."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import Config


class TestConfig(Config):
    TESTING = True
    CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///" + (
        Path(tempfile.gettempdir()) / "esb_ecology_test.db"
    ).as_posix()


class AppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from app import create_app

        cls.app = create_app(TestConfig)

    def setUp(self):
        self.client = self.app.test_client()

    @classmethod
    def tearDownClass(cls):
        from app.db import Base, Session

        Session.remove()
        Base.metadata.drop_all(cls.app.extensions["engine"])

    def login(self, username="admin", password="admin12345"):
        return self.client.post(
            "/login", data={"username": username, "password": password},
            follow_redirects=True,
        )

    def test_login_page(self):
        resp = self.client.get("/login")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Вход в систему", resp.get_data(as_text=True))

    def test_dashboard_requires_auth(self):
        resp = self.client.get("/", follow_redirects=False)
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/login", resp.headers["Location"])

    def test_login_and_dashboard(self):
        resp = self.login()
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Сравнительная оценка форматов", resp.get_data(as_text=True))

    def test_wrong_password(self):
        resp = self.client.post(
            "/login", data={"username": "admin", "password": "wrong"},
            follow_redirects=True,
        )
        self.assertIn("Неверное имя пользователя или пароль", resp.get_data(as_text=True))

    def test_datasets_page(self):
        self.login()
        resp = self.client.get("/datasets/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Наборы данных", resp.get_data(as_text=True))

    def test_about_page(self):
        self.login()
        resp = self.client.get("/about")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Об авторе", resp.get_data(as_text=True))

    def test_404_page(self):
        self.login()
        resp = self.client.get("/no-such-page")
        self.assertEqual(resp.status_code, 404)
        self.assertIn("Страница не найдена", resp.get_data(as_text=True))

    def test_password_hash_not_plain(self):
        from app.auth import hash_password, verify_password

        stored = hash_password("Secret123")
        self.assertNotIn("Secret123", stored)
        self.assertTrue(verify_password("Secret123", stored))
        self.assertFalse(verify_password("secret123", stored))

    def test_csrf_rejects_post_without_token(self):
        """При включённой защите POST без CSRF-токена отклоняется (HTTP 400)."""
        self.app.config["CSRF_ENABLED"] = True
        try:
            client = self.app.test_client()
            resp = client.post("/login", data={"username": "admin", "password": "admin12345"})
            self.assertEqual(resp.status_code, 400)
        finally:
            self.app.config["CSRF_ENABLED"] = False

    def test_role_access_auditor_is_read_only(self):
        """Аудитор не попадает в администрирование (редирект), администратор — попадает."""
        from app.db import Session
        from app.models import User
        from app.auth import hash_password

        db = Session()
        if not db.query(User).filter_by(username="auditor_test").first():
            db.add(User(username="auditor_test", full_name="Тест Аудитор", role="auditor",
                        password_hash=hash_password("auditor123")))
            db.commit()
        self.login("auditor_test", "auditor123")
        resp = self.client.get("/admin/users", follow_redirects=False)
        self.assertEqual(resp.status_code, 302)
        self.assertNotIn("/admin/users", resp.headers["Location"])

        admin_client = self.app.test_client()
        admin_client.post("/login", data={"username": "admin", "password": "admin12345"})
        self.assertEqual(admin_client.get("/admin/users").status_code, 200)


if __name__ == "__main__":
    unittest.main()
