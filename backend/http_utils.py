"""Helpers for request metadata supplied by the trusted reverse proxy."""

from fastapi import Request


def secure_cookie_for_request(request: Request) -> bool:
    """Use Secure cookies for HTTPS while keeping LAN-only HTTP Admin usable."""
    return request.url.scheme.casefold() == "https"
