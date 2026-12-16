"""Tests for SMTP configuration and customer security email links."""
import os
import unittest
from unittest.mock import patch

from backend.email_delivery import (
    EmailDeliveryConfigurationError,
    customer_action_link,
    ensure_email_delivery_configured,
)


class EmailDeliveryConfigurationTests(unittest.TestCase):
    def test_smtp_configuration_requires_host_sender_and_storefront_url(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(EmailDeliveryConfigurationError):
                ensure_email_delivery_configured()

    def test_smtp_authenticated_delivery_requires_encryption(self):
        settings = {
            "BOOKSTORE_SMTP_HOST": "smtp.example.test",
            "BOOKSTORE_SMTP_FROM": "BookHub <no-reply@example.test>",
            "BOOKSTORE_STOREFRONT_URL": "https://shop.example.test",
            "BOOKSTORE_SMTP_USER": "mailer",
            "BOOKSTORE_SMTP_PASSWORD": "secret",
            "BOOKSTORE_SMTP_STARTTLS": "false",
            "BOOKSTORE_SMTP_SSL": "false",
        }
        with patch.dict(os.environ, settings, clear=True):
            with self.assertRaises(EmailDeliveryConfigurationError):
                ensure_email_delivery_configured()

    def test_action_link_places_opaque_token_in_url_fragment(self):
        settings = {
            "BOOKSTORE_SMTP_HOST": "smtp.example.test",
            "BOOKSTORE_SMTP_FROM": "no-reply@example.test",
            "BOOKSTORE_STOREFRONT_URL": "https://shop.example.test/",
        }
        with patch.dict(os.environ, settings, clear=True):
            link = customer_action_link("verify-email", "opaque_token-123")
        self.assertEqual(
            link,
            "https://shop.example.test/account#verify-email=opaque_token-123",
        )
        self.assertNotIn("opaque_token-123", link.split("#", 1)[0])


if __name__ == "__main__":
    unittest.main()
