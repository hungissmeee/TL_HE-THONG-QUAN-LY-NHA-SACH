"""Regression tests for customer registration and email verification states."""

import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import backend.app  # noqa: F401 - Register routers before importing them directly.
from backend.routes.storefront import get_online_db, require_store_mutation, router as storefront_router
from backend.email_delivery import EmailDeliveryError


class FakeRegistrationCursor:
    def __init__(self, existing_account=None, duplicate_on_insert=False):
        self.existing_account = existing_account
        self.duplicate_on_insert = duplicate_on_insert
        self.statements = []
        self.pending_row = None
        self.closed = False

    def execute(self, statement, *parameters):
        self.statements.append((statement, parameters))
        if "FROM dbo.KHACH_HANG" in statement:
            self.pending_row = self.existing_account
        elif "INSERT INTO dbo.VW_ONLINE_KHACH_HANG_TAO" in statement and self.duplicate_on_insert:
            raise RuntimeError("Violation of UNIQUE KEY constraint. SQL Server error 2627.")
        return self

    def fetchone(self):
        row = self.pending_row
        self.pending_row = None
        return row

    def close(self):
        self.closed = True


class FakeRegistrationConnection:
    def __init__(self, existing_account=None, duplicate_on_insert=False):
        self.fake_cursor = FakeRegistrationCursor(
            existing_account=existing_account,
            duplicate_on_insert=duplicate_on_insert,
        )
        self.committed = False
        self.rolled_back = False

    def cursor(self):
        return self.fake_cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


class CustomerRegistrationFlowTests(unittest.TestCase):
    def make_client(self, connection):
        app = FastAPI()
        app.include_router(storefront_router)
        app.dependency_overrides[require_store_mutation] = lambda: {
            "session_id": "registration-test-session",
            "customer_code": None,
        }
        app.dependency_overrides[get_online_db] = lambda: connection
        return TestClient(app)

    @staticmethod
    def registration_payload():
        return {
            "full_name": "Nguyễn An",
            "email": "an@example.test",
            "phone": "0912345678",
            "password": "Passw0rd",
        }

    def common_patches(self, *, send_side_effect=None):
        return (
            patch("backend.routes.storefront.ensure_email_delivery_configured"),
            patch("backend.routes.storefront._consume_customer_auth_attempt"),
            patch("backend.routes.storefront.hash_password", return_value="test-password-hash"),
            patch("backend.routes.storefront._create_customer_auth_token", return_value="verification-token-" + "x" * 30),
            patch(
                "backend.routes.storefront._send_customer_action_email",
                side_effect=send_side_effect,
            ),
        )

    def test_re_registering_unverified_email_resends_link_without_creating_duplicate(self):
        connection = FakeRegistrationConnection(
            existing_account=("KH001", "HOAT_DONG", False, True)
        )
        patches = self.common_patches()
        with patches[0], patches[1], patches[2], patches[3] as create_token, patches[4] as send_email:
            with self.make_client(connection) as client:
                response = client.post(
                    "/api/v1/storefront/auth/register",
                    json=self.registration_payload(),
                )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertFalse(response.json()["registered"])
        self.assertTrue(response.json()["verification_required"])
        self.assertTrue(response.json()["verification_resent"])
        self.assertTrue(response.json()["email_sent"])
        self.assertIn("không tạo tài khoản mới", response.json()["message"].casefold())
        self.assertIn("liên kết mới", response.json()["message"].casefold())
        self.assertTrue(connection.committed)
        self.assertFalse(any(
            "INSERT INTO dbo.VW_ONLINE_KHACH_HANG_TAO" in query
            for query, _ in connection.fake_cursor.statements
        ))
        create_token.assert_called_once_with(
            connection.fake_cursor, "KH001", "EMAIL_VERIFY"
        )
        send_email.assert_called_once_with(
            "an@example.test", "verify-email", "verification-token-" + "x" * 30
        )

    def test_re_registering_unverified_email_reports_email_delivery_failure(self):
        connection = FakeRegistrationConnection(
            existing_account=("KH001", "HOAT_DONG", False, True)
        )
        patches = self.common_patches(
            send_side_effect=EmailDeliveryError("SMTP unavailable")
        )
        with patches[0], patches[1], patches[2], patches[3], patches[4]:
            with self.make_client(connection) as client:
                response = client.post(
                    "/api/v1/storefront/auth/register",
                    json=self.registration_payload(),
                )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertFalse(response.json()["email_sent"])
        self.assertIn("chưa gửi được", response.json()["message"].casefold())
        self.assertIn("không tạo tài khoản mới", response.json()["message"].casefold())
        self.assertTrue(connection.committed)

    def test_verified_email_returns_actionable_conflict(self):
        connection = FakeRegistrationConnection(
            existing_account=("KH001", "HOAT_DONG", True, False)
        )
        patches = self.common_patches()
        with patches[0], patches[1], patches[2], patches[3] as create_token, patches[4] as send_email:
            with self.make_client(connection) as client:
                response = client.post(
                    "/api/v1/storefront/auth/register",
                    json=self.registration_payload(),
                )

        self.assertEqual(response.status_code, 409)
        self.assertIn("đã được xác minh", response.json()["detail"].casefold())
        self.assertIn("đăng nhập", response.json()["detail"].casefold())
        self.assertIn("quên mật khẩu", response.json()["detail"].casefold())
        self.assertFalse(connection.committed)
        create_token.assert_not_called()
        send_email.assert_not_called()

    def test_inactive_account_returns_support_guidance(self):
        connection = FakeRegistrationConnection(
            existing_account=("KH001", "TAM_KHOA", False, True)
        )
        patches = self.common_patches()
        with patches[0], patches[1], patches[2], patches[3], patches[4]:
            with self.make_client(connection) as client:
                response = client.post(
                    "/api/v1/storefront/auth/register",
                    json=self.registration_payload(),
                )

        self.assertEqual(response.status_code, 409)
        self.assertIn("đang bị khóa", response.json()["detail"].casefold())
        self.assertIn("quản trị viên", response.json()["detail"].casefold())
        self.assertFalse(connection.committed)

    def test_duplicate_key_race_returns_conflict_not_generic_server_error(self):
        connection = FakeRegistrationConnection(duplicate_on_insert=True)
        patches = self.common_patches()
        with patches[0], patches[1], patches[2], patches[3], patches[4]:
            with self.make_client(connection) as client:
                response = client.post(
                    "/api/v1/storefront/auth/register",
                    json=self.registration_payload(),
                )

        self.assertEqual(response.status_code, 409)
        self.assertIn("yêu cầu khác", response.json()["detail"].casefold())
        self.assertTrue(connection.rolled_back)

    def test_new_account_is_created_but_mail_failure_is_reported_clearly(self):
        connection = FakeRegistrationConnection()
        patches = self.common_patches(
            send_side_effect=EmailDeliveryError("SMTP unavailable")
        )
        with patches[0], patches[1], patches[2], patches[3], patches[4]:
            with self.make_client(connection) as client:
                response = client.post(
                    "/api/v1/storefront/auth/register",
                    json=self.registration_payload(),
                )

        self.assertEqual(response.status_code, 201, response.text)
        self.assertTrue(response.json()["registered"])
        self.assertFalse(response.json()["email_sent"])
        self.assertTrue(connection.committed)
        self.assertTrue(any(
            "INSERT INTO dbo.VW_ONLINE_KHACH_HANG_TAO" in query
            for query, _ in connection.fake_cursor.statements
        ))
        self.assertIn("không cần đăng ký lại", response.json()["message"].casefold())


if __name__ == "__main__":
    unittest.main()
