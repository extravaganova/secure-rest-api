"""Integration tests for the REST API."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

import jwt
from werkzeug.security import generate_password_hash

from secure_rest_api import create_app
from secure_rest_api.config import Config, ConfigurationError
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

    def test_login_rejects_sql_injection_payload(self) -> None:
        """Treat an SQL injection attempt as an ordinary invalid username."""
        response = self.client.post(
            "/auth/login",
            json={"username": "' OR 1=1 --", "password": "anything"},
        )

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

    def test_data_endpoint_rejects_expired_token(self) -> None:
        """Deny data access after a token's expiry time."""
        expired_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        token = jwt.encode(
            {
                "sub": "1",
                "iat": expired_at - timedelta(minutes=30),
                "exp": expired_at,
                "iss": TestConfig.JWT_ISSUER,
                "aud": TestConfig.JWT_AUDIENCE,
                "jti": "expired-test-token",
            },
            TestConfig.JWT_SECRET_KEY,
            algorithm="HS256",
        )

        response = self.client.get(
            "/api/data",
            headers={"Authorization": f"Bearer {token}"},
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            response.get_json(),
            {"error": "Token is invalid or expired"},
        )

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

    def test_data_output_escapes_html(self) -> None:
        """Escape active HTML before returning user-controlled data."""
        token = self.login()
        headers = {"Authorization": f"Bearer {token}"}
        payload = {
            "title": "<script>alert(1)</script>",
            "content": '<img src=x onerror="alert(1)">',
        }

        response = self.client.post("/api/data", headers=headers, json=payload)
        body = response.get_json()

        self.assertEqual(response.status_code, 201)
        self.assertNotIn("<script>", body["title"])
        self.assertNotIn("<img", body["content"])
        self.assertIn("&lt;script&gt;", body["title"])

    def test_responses_include_security_headers(self) -> None:
        """Attach browser hardening headers to every API response."""
        response = self.client.get("/health")

        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertIn("default-src 'none'", response.headers["Content-Security-Policy"])

    def test_oversized_request_is_rejected(self) -> None:
        """Reject request bodies above the configured size limit."""
        response = self.client.post(
            "/auth/login",
            data="x" * (TestConfig.MAX_CONTENT_LENGTH + 1),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.get_json(), {"error": "Request body is too large"})


class ConfigurationTestCase(unittest.TestCase):
    """Verify mandatory security configuration at startup."""

    def test_missing_jwt_secret_prevents_startup(self) -> None:
        """Refuse to start without a sufficiently long JWT secret."""

        class UnsafeConfig(Config):
            JWT_SECRET_KEY = None

        with self.assertRaises(ConfigurationError):
            create_app(UnsafeConfig)


if __name__ == "__main__":
    unittest.main()
