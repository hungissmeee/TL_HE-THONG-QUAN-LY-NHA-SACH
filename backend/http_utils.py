"""Helpers for request metadata supplied by the trusted reverse proxy."""

from fastapi import Request


def secure_cookie_for_request(request: Request) -> bool:
    """Use Secure cookies when the original request reached the trusted proxy over HTTPS."""
    return request.url.scheme.casefold() == "https"
