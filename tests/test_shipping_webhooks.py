"""HTTP and signature tests for signed shipping webhooks."""

import hashlib
import hmac
import json
import os
import time
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.settings import Settings
from backend.session_store import SessionStore


class FakeCursor:
    def __init__(self, row):
        self.row = row
        self.statement = None
        self.parameters = None
        self.close = Mock()

    def execute(self, statement, *parameters):
        self.statement = statement
        self.parameters = parameters
        return self

    def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self, row):
        self.fake_cursor = FakeCursor(row)
        self.commit = Mock()
        self.rollback = Mock()
        self.close = Mock()

    def cursor(self):
        return self.fake_cursor


class ShippingWebhookTests(unittest.TestCase):
    def setUp(self):
        self.secret = "unit-test-shipping-secret-0123456789abcdef"
        self.payload = {
            "tracking_code": "TRACK-UNIT-001",
            "status": "DANG_GIAO",
            "description": "Đang giao",
            "location": "Đà Nẵng",
        }
        self.raw_body = json.dumps(
            self.payload,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        self.connection = FakeConnection((
            "UPDATED", "DH-UNIT-001", 81, "DA_LAY_HANG", "DANG_GIAO", "DANG_GIAO",
        ))
        self.environment = patch.dict(os.environ, {
            "BOOKSTORE_SHIPPING_WEBHOOK_PROVIDER": "carrier_demo",
            "BOOKSTORE_SHIPPING_WEBHOOK_CARRIER_NAME": "Carrier Demo",
            "BOOKSTORE_SHIPPING_WEBHOOK_SECRET": self.secret,
        })
        self.environment.start()
        self.connection_factory_patch = patch(
            "backend.online_database.connect_online_database",
            return_value=self.connection,
        )
        self.connection_factory = self.connection_factory_patch.start()
        settings = Settings(
            session_cookie_name="bookstore_session",
            csrf_cookie_name="bookstore_csrf",
            session_idle_seconds=1800,
            session_absolute_seconds=28800,
            cookie_secure=False,
            allowed_origins=(),
        )
        self.app = create_app(settings, SessionStore(settings))
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.connection_factory_patch.stop()
        self.environment.stop()

    def _headers(self, *, timestamp=None, event_id="event-unit-001", signature_override=None, body=None):
        timestamp = str(int(time.time()) if timestamp is None else timestamp)
        digest = hmac.new(
            self.secret.encode("utf-8"),
            timestamp.encode("ascii") + b"." + event_id.encode("ascii") + b"." + (self.raw_body if body is None else body),
            hashlib.sha256,
        ).hexdigest()
        return {
            "Content-Type": "application/json",
            "X-BookHub-Timestamp": timestamp,
            "X-BookHub-Event-Id": event_id,
            "X-BookHub-Signature": signature_override or f"sha256={digest}",
        }

    def test_valid_callback_executes_restricted_procedure(self):
        response = self.client.post(
            "/api/v1/webhooks/shipping/carrier_demo",
            content=self.raw_body,
            headers=self._headers(),
        )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertTrue(body["accepted"])
        self.assertTrue(body["applied"])
        self.assertEqual(body["order_code"], "DH-UNIT-001")
        self.assertEqual(body["status"], "DANG_GIAO")
        self.connection_factory.assert_called_once()
        self.assertIn("sp_BookHub_ApDungWebhookVanDon", self.connection.fake_cursor.statement)
        self.assertEqual(self.connection.fake_cursor.parameters[0], "carrier_demo")
        self.assertEqual(self.connection.fake_cursor.parameters[1], "Carrier Demo")
        self.assertEqual(self.connection.fake_cursor.parameters[2], "event-unit-001")
        self.connection.commit.assert_called_once()
        self.connection.close.assert_called_once()

    def test_bad_signature_is_rejected_before_opening_sql(self):
        response = self.client.post(
            "/api/v1/webhooks/shipping/carrier_demo",
            content=self.raw_body,
            headers=self._headers(signature_override="sha256=" + ("0" * 64)),
        )

        self.assertEqual(response.status_code, 401)
        self.connection_factory.assert_not_called()

    def test_expired_timestamp_is_rejected_before_opening_sql(self):
        response = self.client.post(
            "/api/v1/webhooks/shipping/carrier_demo",
            content=self.raw_body,
            headers=self._headers(timestamp=int(time.time()) - 600),
        )

        self.assertEqual(response.status_code, 401)
        self.connection_factory.assert_not_called()

    def test_unconfigured_provider_fails_closed(self):
        with patch.dict(os.environ, {"BOOKSTORE_SHIPPING_WEBHOOK_SECRET": ""}):
            response = self.client.post(
                "/api/v1/webhooks/shipping/carrier_demo",
                content=self.raw_body,
                headers=self._headers(),
            )

        self.assertEqual(response.status_code, 503)
        self.connection_factory.assert_not_called()

    def test_unknown_provider_does_not_open_sql(self):
        response = self.client.post(
            "/api/v1/webhooks/shipping/another_provider",
            content=self.raw_body,
            headers=self._headers(),
        )

        self.assertEqual(response.status_code, 404)
        self.connection_factory.assert_not_called()

    def test_duplicate_event_is_acknowledged_idempotently(self):
        self.connection.fake_cursor.row = (
            "DUPLICATE", "DH-UNIT-001", 81, "DANG_GIAO", "DANG_GIAO", "DANG_GIAO",
        )
        response = self.client.post(
            "/api/v1/webhooks/shipping/carrier_demo",
            content=self.raw_body,
            headers=self._headers(),
        )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["duplicate"])
        self.assertFalse(response.json()["applied"])

    def test_reused_event_id_with_different_payload_is_rejected(self):
        self.connection.fake_cursor.row = (
            "EVENT_ID_CONFLICT", "DH-UNIT-001", 81, "DANG_GIAO", "DANG_GIAO", "DANG_GIAO",
        )
        response = self.client.post(
            "/api/v1/webhooks/shipping/carrier_demo",
            content=self.raw_body,
            headers=self._headers(),
        )

        self.assertEqual(response.status_code, 409)

    def test_invalid_payload_is_rejected_without_opening_sql(self):
        invalid_body = b'{"tracking_code":"TRACK-1","status":"UNKNOWN"}'
        response = self.client.post(
            "/api/v1/webhooks/shipping/carrier_demo",
            content=invalid_body,
            headers=self._headers(body=invalid_body),
        )

        self.assertEqual(response.status_code, 422)
        self.connection_factory.assert_not_called()


if __name__ == "__main__":
    unittest.main()
