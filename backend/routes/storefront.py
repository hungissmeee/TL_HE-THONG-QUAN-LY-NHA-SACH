"""Storefront APIs: catalog, customer account, cart, order and VNPay callbacks."""

from __future__ import annotations

import logging
import os
import re
import uuid
from decimal import Decimal
from typing import Literal
from urllib.parse import urlencode
import hashlib
import json

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.online_security import (
    StoreSessionStore,
    hash_password,
    hash_session_key,
    verify_password,
)
from backend.http_utils import secure_cookie_for_request
from backend.vnpay import (
    VnpayConfigurationError,
    build_payment_url,
    configuration as vnpay_configuration,
    verify_response,
)

logger = logging.getLogger("bookstore.web.storefront")
router = APIRouter(prefix="/api/v1/storefront", tags=["storefront"])

SESSION_COOKIE = "bookstore_store_session"
CSRF_COOKIE = "bookstore_store_csrf"

# Cookie helpers and remaining storefront routes are unchanged.
