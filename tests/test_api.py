"""Integration tests for the REST API."""

from __future__ import annotations

import unittest

from werkzeug.security import generate_password_hash

from secure_rest_api import create_app
from secure_rest_api.config import Config
from secure_rest_api.extensions import db
from secure_rest_api.models import User


class TestConfig(Config):
    """Isolated in-memory configuration for API tests."""

    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    JWT_SECRET_KEY = "0123456789abcdef0123456789abcdef"


class ApiTestCase(unittest.TestCase):
    """Exercise the complete API through Flask's HTTP test client."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create one reusable password hash for the test suite."""
        cls.password_hash = generate_password_hash("correct-password", method="scrypt")

    def setUp(self) -> None:
        """Create a fresh application and database for every test."""
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()
        with self.app.app_context():
            db.session.add(
                User(username="alice", password_hash=self.password_hash),
            )
            db.session.commit()

    def tearDown(self) -> None:
        """Dispose of the isolated database after every test."""
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def login(self) -> str:
        """Authenticate the test user and return an access token."""
        response = self.client.post(
            "/auth/login",
            json={"username": "alice", "password": "correct-password"},
        )
        self.assertEqual(response.status_code, 200)
        return response.get_json()["access_token"]

    def test_health_endpoint(self) -> None:
        """Report that the application is running."""
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "ok"})

    def test_login_returns_access_token(self) -> None:
        """Issue a bearer token for valid credentials."""
        response = self.client.post(
            "/auth/login",
            json={"username": "alice", "password": "correct-password"},
        )

        body = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(body["token_type"], "Bearer")
        self.assertIsInstance(body["access_token"], str)

    def test_login_rejects_invalid_credentials(self) -> None:
        """Return the same unauthorized response for invalid credentials."""
        credentials = (
            {"username": "alice", "password": "wrong-password"},
            {"username": "unknown", "password": "correct-password"},
        )

        for payload in credentials:
            with self.subTest(payload=payload):
                response = self.client.post("/auth/login", json=payload)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(
                    response.get_json(),
                    {"error": "Invalid username or password"},
                )

    def test_data_endpoint_requires_token(self) -> None:
        """Deny data access when a bearer token is missing."""
        response = self.client.get("/api/data")

        self.assertEqual(response.status_code, 401)

    def test_data_endpoint_rejects_invalid_token(self) -> None:
        """Deny data access when a bearer token is malformed."""
        response = self.client.get(
            "/api/data",
            headers={"Authorization": "Bearer invalid-token"},
        )

        self.assertEqual(response.status_code, 401)

    def test_create_and_list_data(self) -> None:
        """Create an item and return it in the current user's list."""
        token = self.login()
        headers = {"Authorization": f"Bearer {token}"}

        create_response = self.client.post(
            "/api/data",
            headers=headers,
            json={"title": "First note", "content": "Laboratory data"},
        )
        list_response = self.client.get("/api/data", headers=headers)

        self.assertEqual(create_response.status_code, 201)
        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(
            list_response.get_json()["items"][0]["title"],
            "First note",
        )

    def test_create_data_validates_required_fields(self) -> None:
        """Reject missing, empty, and incorrectly typed item fields."""
        token = self.login()
        headers = {"Authorization": f"Bearer {token}"}
        invalid_payloads = (
            {},
            {"title": "", "content": "value"},
            {"title": 123, "content": "value"},
        )

        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                response = self.client.post(
                    "/api/data",
                    headers=headers,
                    json=payload,
                )
                self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
