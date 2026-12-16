"""SMTP delivery for customer account security messages."""
from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import parseaddr
from urllib.parse import urlsplit


class EmailDeliveryConfigurationError(RuntimeError):
    pass


class EmailDeliveryError(RuntimeError):
    pass


def _configuration() -> dict:
    host = os.getenv("BOOKSTORE_SMTP_HOST", "").strip()
    sender = os.getenv("BOOKSTORE_SMTP_FROM", "").strip()
    username = os.getenv("BOOKSTORE_SMTP_USER", "").strip()
    password = os.getenv("BOOKSTORE_SMTP_PASSWORD", "")
    storefront_url = os.getenv("BOOKSTORE_STOREFRONT_URL", "").strip().rstrip("/")
    if not host or not sender or not storefront_url:
        raise EmailDeliveryConfigurationError(
            "Cần cấu hình BOOKSTORE_SMTP_HOST, BOOKSTORE_SMTP_FROM và BOOKSTORE_STOREFRONT_URL."
        )
    if not parseaddr(sender)[1] or "@" not in parseaddr(sender)[1]:
        raise EmailDeliveryConfigurationError("BOOKSTORE_SMTP_FROM không phải địa chỉ email hợp lệ.")
    parsed_url = urlsplit(storefront_url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise EmailDeliveryConfigurationError("BOOKSTORE_STOREFRONT_URL phải là URL HTTP hoặc HTTPS tuyệt đối.")
    if bool(username) != bool(password):
        raise EmailDeliveryConfigurationError(
            "BOOKSTORE_SMTP_USER và BOOKSTORE_SMTP_PASSWORD phải được cấu hình cùng nhau."
        )

    use_ssl = os.getenv("BOOKSTORE_SMTP_SSL", "false").strip().casefold() in {"1", "true", "yes", "on"}
    starttls = os.getenv("BOOKSTORE_SMTP_STARTTLS", "true").strip().casefold() in {"1", "true", "yes", "on"}
    if use_ssl and starttls:
        raise EmailDeliveryConfigurationError("Không bật đồng thời BOOKSTORE_SMTP_SSL và BOOKSTORE_SMTP_STARTTLS.")
    if username and not (use_ssl or starttls):
        raise EmailDeliveryConfigurationError("SMTP có xác thực phải sử dụng SSL hoặc STARTTLS.")
    try:
        port = int(os.getenv("BOOKSTORE_SMTP_PORT", "587"))
        timeout = max(3, min(30, int(os.getenv("BOOKSTORE_SMTP_TIMEOUT_SECONDS", "10"))))
    except ValueError as exc:
        raise EmailDeliveryConfigurationError("Cổng hoặc timeout SMTP không hợp lệ.") from exc
    if not 1 <= port <= 65535:
        raise EmailDeliveryConfigurationError("BOOKSTORE_SMTP_PORT nằm ngoài phạm vi hợp lệ.")
    return {
        "host": host, "port": port, "sender": sender, "username": username,
        "password": password, "storefront_url": storefront_url,
        "use_ssl": use_ssl, "starttls": starttls, "timeout": timeout,
    }


def ensure_email_delivery_configured() -> None:
    _configuration()


def customer_action_link(action: str, token: str) -> str:
    if action not in {"verify-email", "reset-password"}:
        raise ValueError("Unsupported customer email action.")
    return f"{_configuration()['storefront_url']}/account#{action}={token}"


def send_customer_email(recipient: str, subject: str, body: str) -> None:
    config = _configuration()
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = config["sender"]
    message["To"] = recipient
    message.set_content(body)
    try:
        context = ssl.create_default_context()
        if config["use_ssl"]:
            client = smtplib.SMTP_SSL(
                config["host"], config["port"], timeout=config["timeout"], context=context
            )
        else:
            client = smtplib.SMTP(config["host"], config["port"], timeout=config["timeout"])
        with client:
            client.ehlo()
            if config["starttls"]:
                client.starttls(context=context)
                client.ehlo()
            if config["username"]:
                client.login(config["username"], config["password"])
            client.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        raise EmailDeliveryError("Không thể gửi email tài khoản khách hàng.") from exc
