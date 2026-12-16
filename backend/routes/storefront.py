"""Storefront APIs: catalog, customer account, cart, order and VNPay callbacks."""

from __future__ import annotations

import logging
import os
import re
import uuid
from decimal import Decimal
from typing import Literal
from urllib.parse import urlencode, urlsplit
import hashlib
import json
import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.online_security import (
    StoreSessionStore,
    hash_password,
    hash_session_key,
    verify_password,
)
from backend.http_utils import secure_cookie_for_request
from backend.email_delivery import (
    EmailDeliveryConfigurationError, EmailDeliveryError, customer_action_link,
    ensure_email_delivery_configured, send_customer_email,
)
from backend.product_urls import build_product_url, product_code_from_url_key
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


class CustomerRegister(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str = Field(min_length=2, max_length=150)
    email: str = Field(min_length=5, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    phone: str = Field(min_length=9, max_length=15, pattern=r"^\+?[0-9]{9,15}$")
    password: str = Field(min_length=8, max_length=128)

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Họ và tên phải có ít nhất 2 ký tự.")
        return value

    @field_validator("phone", mode="before")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        return str(value).strip()


class CustomerLogin(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=5, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=1, max_length=128)


class CustomerPasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def validate_confirmation(self):
        if self.new_password != self.confirm_password:
            raise ValueError("Mật khẩu mới và xác nhận mật khẩu không khớp.")
        return self


class CustomerProfileWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str = Field(min_length=2, max_length=150)
    phone: str = Field(min_length=9, max_length=15, pattern=r"^\+?[0-9]{9,15}$")

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Họ và tên phải có ít nhất 2 ký tự.")
        return value

    @field_validator("phone", mode="before")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        return str(value).strip()


class CustomerEmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=5, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class CustomerEmailVerification(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=30, max_length=128)


class CustomerPasswordReset(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=30, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)

    @model_validator(mode="after")
    def validate_confirmation(self):
        if self.new_password != self.confirm_password:
            raise ValueError("Mật khẩu mới và xác nhận mật khẩu không khớp.")
        return self


class CartItemWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_code: str = Field(min_length=1, max_length=20)
    quantity: int = Field(gt=0, le=50)


class OrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    receiver_name: str = Field(min_length=2, max_length=150)
    receiver_phone: str = Field(min_length=9, max_length=15, pattern=r"^\+?[0-9]{9,15}$")
    receiver_email: str | None = Field(default=None, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    province_code: str = Field(pattern=r"^\d{2}$")
    commune_code: str = Field(pattern=r"^\d{5}$")
    address_detail: str = Field(min_length=1, max_length=255)
    note: str | None = Field(default=None, max_length=500)
    payment_method: Literal["COD", "VNPAY"]
    save_address: bool = False

    @field_validator("receiver_name")
    @classmethod
    def normalize_receiver_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Tên người nhận phải có ít nhất 2 ký tự.")
        return value

    @field_validator("receiver_phone", mode="before")
    @classmethod
    def normalize_receiver_phone(cls, value: str) -> str:
        return str(value).strip()

    @field_validator("address_detail")
    @classmethod
    def normalize_address_detail(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Vui lòng nhập địa chỉ chi tiết.")
        return value


class AddressWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str = Field(min_length=2, max_length=150)
    phone: str = Field(min_length=9, max_length=15, pattern=r"^\+?[0-9]{9,15}$")
    province_code: str = Field(pattern=r"^\d{2}$")
    commune_code: str = Field(pattern=r"^\d{5}$")
    address_detail: str = Field(min_length=1, max_length=255)
    note: str | None = Field(default=None, max_length=255)
    is_default: bool = False

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Tên người nhận phải có ít nhất 2 ký tự.")
        return value

    @field_validator("phone", mode="before")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        return str(value).strip()

    @field_validator("address_detail")
    @classmethod
    def normalize_address_detail(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Vui lòng nhập địa chỉ chi tiết.")
        return value

    @field_validator("note")
    @classmethod
    def normalize_note(cls, value: str | None) -> str | None:
        value = value.strip() if value else None
        return value or None


class OrderLookup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_code: str = Field(min_length=1, max_length=24)
    receiver_phone: str = Field(min_length=9, max_length=15, pattern=r"^\+?[0-9]{9,15}$")



def _resolve_administrative_address(cursor, province_code: str, commune_code: str) -> tuple[str, str, str | None]:
    cursor.execute("""
        SELECT T.TEN_TINH, X.TEN_XA, X.MA_BUU_CHINH
        FROM dbo.DON_VI_HANH_CHINH_TINH T
        INNER JOIN dbo.DON_VI_HANH_CHINH_XA X
            ON X.MA_TINH = T.MA_TINH
        WHERE T.MA_TINH = ?
          AND X.MA_XA = ?
          AND T.DANG_SU_DUNG = 1
          AND X.DANG_SU_DUNG = 1;
    """, province_code, commune_code)
    row = cursor.fetchone()
    if row is None:
        raise HTTPException(
            status_code=422,
            detail="Phường/xã không thuộc tỉnh/thành phố đã chọn hoặc địa chỉ hành chính không còn hiệu lực.",
        )
    return str(row[0]), str(row[1]), str(row[2]).strip() if row[2] else None


def _save_customer_address_from_order(
    cursor,
    customer_code: str,
    payload: OrderCreate,
    province_name: str,
    commune_name: str,
    postal_code: str | None,
) -> None:
    """Save a validated two-level address once, inside the order transaction."""
    cursor.execute("""
        SELECT TOP (1) MADC
        FROM dbo.DIA_CHI_KHACH_HANG WITH (UPDLOCK, HOLDLOCK)
        WHERE MAKH = ?
          AND TENNGUOINHAN = ?
          AND SDT_NGUOINHAN = ?
          AND MA_XA = ?
          AND DIACHI_CHI_TIET = ?;
    """, customer_code, payload.receiver_name.strip(), payload.receiver_phone.strip(),
        payload.commune_code, payload.address_detail.strip())
    if cursor.fetchone() is not None:
        return

    cursor.execute("""
        SELECT CASE WHEN EXISTS (
            SELECT 1 FROM dbo.DIA_CHI_KHACH_HANG WITH (UPDLOCK, HOLDLOCK)
            WHERE MAKH = ? AND MACDINH = 1
        ) THEN 0 ELSE 1 END;
    """, customer_code)
    is_default = bool(cursor.fetchone()[0])
    cursor.execute("""
        INSERT INTO dbo.DIA_CHI_KHACH_HANG (
            MAKH, TENNGUOINHAN, SDT_NGUOINHAN,
            MA_XA, DIACHI_CHI_TIET, MACDINH, GHICHU
        )
        VALUES (?, ?, ?, ?, ?, ?, NULL);
    """, customer_code, payload.receiver_name.strip(), payload.receiver_phone.strip(),
        payload.commune_code, payload.address_detail.strip(), is_default)


def get_online_db(request: Request):
    factory = request.app.state.online_db_factory
    try:
        # Only exceptions raised while opening SQL are database connection errors.
        # Exceptions raised by endpoint code after yield (e.g. RequestValidationError)
        # must be allowed to reach FastAPI unchanged.
        connection = factory()
    except RuntimeError as exc:
        logger.warning("Online database configuration is incomplete: %s", exc)
        raise HTTPException(
            status_code=503,
            detail=(
                "Phân hệ bán hàng online chưa được cấu hình kết nối cơ sở dữ liệu. "
                "Hãy tạo SQL Login bookhub_online_api, thêm vào role rl_OnlineStoreApi "
                "theo hướng dẫn docs/ONLINE_DATABASE_SETUP.md, điền BOOKSTORE_ONLINE_SQL_USER/PASSWORD "
                "vào file .env rồi khởi động lại backend."
            ),
        ) from exc
    except Exception as exc:
        logger.exception("Không thể kết nối cơ sở dữ liệu storefront")
        raise HTTPException(
            status_code=503,
            detail="Không thể kết nối cơ sở dữ liệu bán hàng online.",
        ) from exc

    try:
        yield connection
    finally:
        try:
            connection.close()
        except Exception:
            logger.exception("Không thể đóng kết nối storefront")


def get_store_session(request: Request) -> dict:
    token = request.cookies.get(SESSION_COOKIE)
    record = request.app.state.store_sessions.load(token)
    if record is None:
        raise HTTPException(status_code=401, detail="Phiên mua hàng đã hết hạn. Vui lòng tải lại trang.")
    record["session_id"] = token
    return record


def require_store_mutation(
    request: Request,
    session: dict = Depends(get_store_session),
) -> dict:
    header_token = request.headers.get("X-CSRF-Token", "")
    cookie_token = request.cookies.get(CSRF_COOKIE, "")
    expected = str(session.get("csrf_token") or "")
    import secrets
    if (
        not expected
        or not secrets.compare_digest(header_token, expected)
        or not secrets.compare_digest(cookie_token, expected)
    ):
        raise HTTPException(status_code=403, detail="Yêu cầu không hợp lệ (CSRF).")
    return session


def _set_store_cookies(response: Response, request: Request, token: str, csrf: str) -> None:
    secure = secure_cookie_for_request(request)
    max_age = request.app.state.store_sessions.absolute_seconds
    response.set_cookie(
        SESSION_COOKIE, token, max_age=max_age, httponly=True,
        secure=secure, samesite="lax", path="/",
    )
    response.set_cookie(
        CSRF_COOKIE, csrf, max_age=max_age, httponly=False,
        secure=secure, samesite="lax", path="/",
    )


def _ensure_cart(cursor, session: dict) -> int:
    customer_code = session.get("customer_code")
    session_key = hash_session_key(session["session_id"])
    if customer_code:
        cursor.execute("""
            SELECT TOP (1) MAGH
            FROM dbo.GIO_HANG WITH (UPDLOCK, HOLDLOCK)
            WHERE MAKH = ? AND TRANGTHAI = 'DANG_HOAT_DONG'
            ORDER BY NGAYCAPNHAT DESC, MAGH DESC;
        """, customer_code)
    else:
        cursor.execute("""
            SELECT TOP (1) MAGH
            FROM dbo.GIO_HANG WITH (UPDLOCK, HOLDLOCK)
            WHERE SESSION_KEY = ? AND MAKH IS NULL
              AND TRANGTHAI = 'DANG_HOAT_DONG'
            ORDER BY NGAYCAPNHAT DESC, MAGH DESC;
        """, session_key)
    row = cursor.fetchone()
    if row:
        return int(row[0])

    cursor.execute("""
        INSERT INTO dbo.GIO_HANG (MAKH, SESSION_KEY, TRANGTHAI)
        OUTPUT INSERTED.MAGH
        VALUES (?, ?, 'DANG_HOAT_DONG');
    """, customer_code, None if customer_code else session_key)
    return int(cursor.fetchone()[0])


def _merge_guest_cart(cursor, session_hash: str, customer_code: str) -> None:
    """Merge guest cart into account cart without duplicating product rows."""
    cursor.execute("""
        SELECT MAGH FROM dbo.GIO_HANG WITH (UPDLOCK, HOLDLOCK)
        WHERE SESSION_KEY = ? AND MAKH IS NULL AND TRANGTHAI = 'DANG_HOAT_DONG';
    """, session_hash)
    guest_carts = [int(row[0]) for row in cursor.fetchall()]
    if not guest_carts:
        return
    cursor.execute("""
        SELECT TOP (1) MAGH
        FROM dbo.GIO_HANG WITH (UPDLOCK, HOLDLOCK)
        WHERE MAKH = ? AND TRANGTHAI = 'DANG_HOAT_DONG'
        ORDER BY NGAYCAPNHAT DESC, MAGH DESC;
    """, customer_code)
    account_row = cursor.fetchone()
    account_cart = int(account_row[0]) if account_row else None
    if account_cart is None:
        cursor.execute("""
            UPDATE dbo.GIO_HANG
            SET MAKH = ?, SESSION_KEY = NULL, NGAYCAPNHAT = SYSUTCDATETIME()
            WHERE MAGH = ?;
        """, customer_code, guest_carts[0])
        account_cart = guest_carts[0]
        guest_carts = guest_carts[1:]
    for guest_cart in guest_carts:
        cursor.execute("""
            SELECT MASP, SOLUONG FROM dbo.CHI_TIET_GIO_HANG
            WHERE MAGH = ?;
        """, guest_cart)
        for product_code, quantity in cursor.fetchall():
            cursor.execute("""
                SELECT SOLUONG FROM dbo.CHI_TIET_GIO_HANG
                WHERE MAGH = ? AND MASP = ?;
            """, account_cart, product_code)
            current = cursor.fetchone()
            merged_quantity = min(50, int(quantity) + (int(current[0]) if current else 0))
            if current:
                cursor.execute("""
                    UPDATE dbo.CHI_TIET_GIO_HANG
                    SET SOLUONG = ?, NGAYCAPNHAT = SYSUTCDATETIME()
                    WHERE MAGH = ? AND MASP = ?;
                """, merged_quantity, account_cart, product_code)
            else:
                cursor.execute("""
                    INSERT INTO dbo.CHI_TIET_GIO_HANG (MAGH, MASP, SOLUONG)
                    VALUES (?, ?, ?);
                """, account_cart, product_code, min(50, int(quantity)))
        cursor.execute("""
            UPDATE dbo.GIO_HANG
            SET TRANGTHAI = 'DA_CHUYEN_DON', NGAYCAPNHAT = SYSUTCDATETIME()
            WHERE MAGH = ?;
        """, guest_cart)


def _cart_payload(cursor, cart_id: int) -> dict:
    cursor.execute("""
        SELECT
            CT.MASP, SP.TENSP, SP.GIABAN, SP.VAT,
            CT.SOLUONG, A.URL_ANH,
            SP.SLTON - COALESCE(H.GIU, 0) AS SL_KHA_DUNG,
            S.ISBN, S.NAMXB, NXB.TENNXB,
            (SELECT STRING_AGG(TG.TENTG, N', ')
             FROM dbo.THUOC_TG TTG
             INNER JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
             WHERE TTG.MASP = SP.MASP) AS AUTHORS,
            (SELECT STRING_AGG(TL.TENTL, N', ')
             FROM dbo.THUOC_TL TTL
             INNER JOIN dbo.THE_LOAI TL ON TL.MATL = TTL.MATL
             WHERE TTL.MASP = SP.MASP) AS GENRES,
            TH.TENTH, TH.XUATXU, SPK.NGAYSX,
            SP.MO_TA_NGAN, SP.MO_TA_CHI_TIET
        FROM dbo.CHI_TIET_GIO_HANG CT
        INNER JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
        LEFT JOIN dbo.SACH S ON S.MASP = SP.MASP
        LEFT JOIN dbo.NHA_XUAT_BAN NXB ON NXB.MANXB = S.MANXB
        LEFT JOIN dbo.SAN_PHAM_KHAC SPK ON SPK.MASP = SP.MASP
        LEFT JOIN dbo.THUONG_HIEU TH ON TH.MATH = SPK.MATH
        OUTER APPLY (
            SELECT TOP (1) URL_ANH
            FROM dbo.ANH_SAN_PHAM
            WHERE MASP = SP.MASP
            ORDER BY LA_ANH_DAI_DIEN DESC, THUTU, MAANH
        ) A
        OUTER APPLY (
            SELECT SUM(GH.SOLUONG_GIU) AS GIU
            FROM dbo.GIU_HANG_DON_HANG GH
            WHERE GH.MASP = SP.MASP
              AND GH.TRANGTHAI = 'DANG_GIU'
              AND GH.HAN_GIU > SYSUTCDATETIME()
        ) H
        WHERE CT.MAGH = ?
        ORDER BY SP.TENSP;
    """, cart_id)
    items = []
    total = Decimal("0")
    for row in cursor.fetchall():
        line_total = Decimal(str(row[2])) * int(row[4])
        total += line_total
        items.append({
            "product_code": row[0],
            "name": row[1],
            "url": build_product_url(row[0], row[1]),
            "unit_price": row[2],
            "vat": row[3],
            "quantity": int(row[4]),
            "image_url": row[5],
            "available_quantity": max(0, int(row[6] or 0)),
            "line_total": line_total,
            "isbn": row[7],
            "publication_year": row[8],
            "publisher": row[9],
            "authors": row[10],
            "genre_names": row[11],
            "brand": row[12],
            "brand_origin": row[13],
            "manufactured_at": row[14],
            "short_description": row[15],
            "description": row[16],
        })
    return {"cart_id": cart_id, "items": items, "subtotal": total, "item_count": sum(x["quantity"] for x in items)}


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _is_duplicate_customer_email_error(exc: Exception) -> bool:
    message = str(exc).casefold()
    return any(marker in message for marker in (
        "2601", "2627", "duplicate key", "unique key", "violation of unique",
    ))


def _create_customer_auth_token(cursor, customer_code: str, purpose: str) -> str:
    token = secrets.token_urlsafe(32)
    cursor.execute(
        """
        EXEC dbo.sp_TaoTokenKhachHang
            @MAKH = ?, @TOKEN_HASH = ?, @MUC_DICH = ?, @THOI_HAN_GIAY = ?;
        """,
        customer_code, _token_digest(token), purpose, 1800,
    )
    return token


def _send_customer_action_email(email: str, action: str, token: str) -> None:
    if action == "verify-email":
        subject = "Xác minh địa chỉ email - Nhà sách Lạc Việt"
        intro = "Bạn vừa đăng ký tài khoản tại Nhà sách Lạc Việt."
        instruction = "Mở liên kết sau để xác minh địa chỉ email:"
    elif action == "reset-password":
        subject = "Đặt lại mật khẩu - Nhà sách Lạc Việt"
        intro = "Chúng tôi nhận được yêu cầu đặt lại mật khẩu cho tài khoản của bạn."
        instruction = "Mở liên kết sau để tạo mật khẩu mới:"
    else:
        raise ValueError("Unsupported customer email action.")
    link = customer_action_link(action, token)
    send_customer_email(
        email, subject,
        f"{intro}\n\n{instruction}\n{link}\n\n"
        "Liên kết chỉ có hiệu lực trong 30 phút và chỉ sử dụng được một lần. "
        "Nếu bạn không thực hiện yêu cầu này, hãy bỏ qua email.",
    )


def _consume_customer_auth_attempt(request: Request, action: str, email: str) -> None:
    client_ip = request.client.host if request.client else "unknown"
    if request.app.state.store_sessions.consume_auth_action_attempt(action, email, client_ip):
        raise HTTPException(
            status_code=429,
            detail="Bạn đã gửi quá nhiều yêu cầu. Vui lòng thử lại sau 15 phút.",
            headers={"Retry-After": "900"},
        )


@router.get("/session")
def storefront_session(request: Request, response: Response):
    """Khởi tạo phiên guest và CSRF cookie trước khi storefront ghi dữ liệu."""
    token = request.cookies.get(SESSION_COOKIE)
    record = request.app.state.store_sessions.load(token)
    if record is None:
        token, csrf, record = request.app.state.store_sessions.create()
        _set_store_cookies(response, request, token, csrf)
    else:
        csrf = record["csrf_token"]
        _set_store_cookies(response, request, token, csrf)
    return {
        "ready": True,
        "csrf_header": "X-CSRF-Token",
        "csrf_token": csrf,
        "customer_authenticated": bool(record.get("customer_code")),
    }


@router.post("/auth/register", status_code=201)
def register_customer(
    payload: CustomerRegister,
    request: Request,
    response: Response,
    session: dict = Depends(require_store_mutation),
    connection=Depends(get_online_db),
):
    email = str(payload.email).strip().casefold()
    try:
        ensure_email_delivery_configured()
    except EmailDeliveryConfigurationError as exc:
        raise HTTPException(
            status_code=503,
            detail=(
                "Dịch vụ gửi email hiện chưa sẵn sàng nên hệ thống chưa tạo tài khoản. "
                "Vui lòng thử lại sau hoặc liên hệ quản trị viên."
            ),
        ) from exc

    _consume_customer_auth_attempt(request, "register", email)
    cursor = connection.cursor()
    verification_token = None
    existing_unverified_account = False
    try:
        cursor.execute("""
            SELECT TOP (1)
                MAKH, TRANGTHAI, EMAIL_DA_XAC_THUC, YEU_CAU_XAC_THUC_EMAIL
            FROM dbo.KHACH_HANG
            WHERE EMAIL = ? AND MATKHAU_HASH IS NOT NULL
            ORDER BY MAKH;
        """, email)
        existing = cursor.fetchone()

        if existing is not None:
            customer_code = str(existing[0])
            account_status = str(existing[1] or "").upper()
            email_verified = bool(existing[2])
            verification_required = bool(existing[3])

            if account_status != "HOAT_DONG":
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "Email này đã thuộc về một tài khoản đang bị khóa hoặc ngừng hoạt động. "
                        "Vui lòng liên hệ quản trị viên để được hỗ trợ."
                    ),
                )

            if email_verified or not verification_required:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "Email này đã có tài khoản và đã được xác minh. "
                        "Hãy chuyển sang Đăng nhập; nếu quên mật khẩu, hãy chọn Quên mật khẩu."
                    ),
                )

            # Re-registration for an unverified account only issues a fresh
            # single-use link. It never creates a duplicate account or changes
            # the password that was supplied on the first registration.
            verification_token = _create_customer_auth_token(
                cursor, customer_code, "EMAIL_VERIFY"
            )
            existing_unverified_account = True
            connection.commit()
            response.status_code = 200
        else:
            customer_code = "KH" + uuid.uuid4().hex[:18].upper()
            cursor.execute("""
                INSERT INTO dbo.VW_ONLINE_KHACH_HANG_TAO
                    (MAKH, HOTEN, EMAIL, SDT, TRANGTHAI, MATKHAU_HASH,
                     EMAIL_DA_XAC_THUC, YEU_CAU_XAC_THUC_EMAIL)
                VALUES (?, ?, ?, ?, 'HOAT_DONG', ?, 0, 1);
            """, customer_code, payload.full_name, email, payload.phone,
                hash_password(payload.password))
            verification_token = _create_customer_auth_token(
                cursor, customer_code, "EMAIL_VERIFY"
            )
            connection.commit()
    except HTTPException:
        connection.rollback()
        raise
    except Exception as exc:
        connection.rollback()
        if _is_duplicate_customer_email_error(exc):
            raise HTTPException(
                status_code=409,
                detail=(
                    "Email vừa được đăng ký ở một yêu cầu khác. "
                    "Hãy chuyển sang Đăng nhập hoặc yêu cầu gửi lại email xác minh."
                ),
            ) from exc
        logger.exception("Không thể đăng ký khách hàng")
        raise HTTPException(
            status_code=503,
            detail="Hệ thống chưa thể tạo tài khoản do lỗi lưu dữ liệu. Vui lòng thử lại sau.",
        ) from exc
    finally:
        cursor.close()

    email_sent = True
    try:
        _send_customer_action_email(email, "verify-email", verification_token)
    except (EmailDeliveryConfigurationError, EmailDeliveryError):
        email_sent = False
        logger.exception("Không gửi được email xác minh tài khoản khách hàng.")

    if existing_unverified_account:
        message = (
            "Email này đã có tài khoản nhưng chưa được xác minh. "
            "Hệ thống không tạo tài khoản mới và không thay đổi mật khẩu bạn đã đăng ký. "
            + (
                "Đã gửi một liên kết xác minh mới đến hộp thư của bạn. "
                "Hãy kiểm tra Inbox và Spam/Junk; liên kết mới có hiệu lực 30 phút và thay thế liên kết cũ."
                if email_sent else
                "Hiện chưa gửi được email xác minh. Tài khoản vẫn được giữ nguyên; "
                "hãy dùng nút Gửi lại email xác minh sau hoặc liên hệ quản trị viên để kiểm tra dịch vụ email."
            )
        )
    else:
        message = (
            "Tài khoản đã được tạo thành công. "
            + (
                "Hệ thống đã gửi email xác minh. Hãy kiểm tra Inbox và Spam/Junk; "
                "bạn cần xác minh email trước khi đăng nhập. Liên kết chỉ có hiệu lực 30 phút và dùng một lần."
                if email_sent else
                "Tuy nhiên, email xác minh chưa gửi được. Tài khoản chưa bị mất và bạn không cần đăng ký lại; "
                "hãy dùng nút Gửi lại email xác minh sau hoặc liên hệ quản trị viên."
            )
        )

    return {
        "registered": not existing_unverified_account,
        "verification_required": True,
        "verification_resent": existing_unverified_account,
        "email_sent": email_sent,
        "message": message,
    }


@router.post("/auth/login")
def login_customer(
    payload: CustomerLogin,
    request: Request,
    response: Response,
    session: dict = Depends(require_store_mutation),
    connection=Depends(get_online_db),
):
    email = str(payload.email).strip().casefold()
    client_ip = request.client.host if request.client else "unknown"
    store = request.app.state.store_sessions
    try:
        if store.is_login_rate_limited(email, client_ip):
            raise HTTPException(status_code=429, detail="Đăng nhập quá nhiều lần. Vui lòng thử lại sau 15 phút.")
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể kiểm tra giới hạn đăng nhập khách hàng")
        raise HTTPException(status_code=503, detail="Dịch vụ đăng nhập tạm thời chưa sẵn sàng.") from exc
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT MAKH, HOTEN, EMAIL, SDT, MATKHAU_HASH, TRANGTHAI,
                   EMAIL_DA_XAC_THUC, YEU_CAU_XAC_THUC_EMAIL
            FROM dbo.KHACH_HANG
            WHERE EMAIL = ? AND MATKHAU_HASH IS NOT NULL;
        """, email)
        row = cursor.fetchone()
        if (
            row is None
            or str(row[5]).upper() != "HOAT_DONG"
            or not verify_password(payload.password, str(row[4]))
        ):
            try:
                store.register_login_failure(email, client_ip)
            except Exception as exc:
                logger.exception("Không thể ghi nhận lần đăng nhập khách hàng thất bại")
                raise HTTPException(status_code=503, detail="Không thể cập nhật bảo vệ đăng nhập. Vui lòng thử lại.") from exc
            raise HTTPException(status_code=401, detail="Email hoặc mật khẩu không chính xác.")
        store.clear_login_failures(email, client_ip)
        if bool(row[7]) and not bool(row[6]):
            raise HTTPException(
                status_code=403,
                detail="Vui lòng xác minh email trước khi đăng nhập. Hãy kiểm tra hộp thư hoặc yêu cầu gửi lại email xác minh.",
            )
        cursor.execute(
            "EXEC dbo.sp_GhiNhanDangNhapKhachHang @MAKH = ?;",
            row[0],
        )
        guest_key = hash_session_key(session["session_id"])
        _merge_guest_cart(cursor, guest_key, str(row[0]))
        cursor.execute("""
            UPDATE dbo.DON_HANG_ONLINE
            SET MAKH = ?, SESSION_KEY = NULL
            WHERE SESSION_KEY = ? AND MAKH IS NULL;
        """, row[0], guest_key)
        connection.commit()
        new_token, new_csrf, _ = request.app.state.store_sessions.rotate(
            session["session_id"], str(row[0])
        )
        _set_store_cookies(response, request, new_token, new_csrf)
        return {"authenticated": True, "customer": {"customer_code": row[0], "full_name": row[1], "email": row[2], "phone": row[3], "email_verified": bool(row[6]) or not bool(row[7])}}
    except HTTPException:
        connection.rollback()
        raise
    except Exception as exc:
        connection.rollback()
        logger.exception("Không thể đăng nhập khách hàng")
        raise HTTPException(status_code=400, detail="Không thể đăng nhập tài khoản.") from exc
    finally:
        cursor.close()


@router.get("/auth/me")
def customer_me(
    session: dict = Depends(get_store_session),
    connection=Depends(get_online_db),
):
    customer_code = session.get("customer_code")
    if not customer_code:
        return {"authenticated": False, "customer": None}
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT MAKH, HOTEN, EMAIL, SDT, EMAIL_DA_XAC_THUC, YEU_CAU_XAC_THUC_EMAIL
            FROM dbo.KHACH_HANG
            WHERE MAKH = ? AND TRANGTHAI = 'HOAT_DONG';
        """, customer_code)
        row = cursor.fetchone()
        if row is None:
            raise HTTPException(status_code=401, detail="Tài khoản khách hàng không còn hoạt động.")
        return {"authenticated": True, "customer": {"customer_code": row[0], "full_name": row[1], "email": row[2], "phone": row[3], "email_verified": bool(row[4]) or not bool(row[5])}}
    finally:
        cursor.close()


@router.post("/auth/verification/resend")
def resend_customer_verification(
    payload: CustomerEmailRequest,
    request: Request,
    session: dict = Depends(require_store_mutation),
    connection=Depends(get_online_db),
):
    email = payload.email.strip().casefold()
    _consume_customer_auth_attempt(request, "verification-resend", email)
    try:
        ensure_email_delivery_configured()
    except EmailDeliveryConfigurationError as exc:
        raise HTTPException(status_code=503, detail="Dịch vụ email chưa được cấu hình.") from exc

    cursor = connection.cursor()
    token = None
    try:
        cursor.execute("""
            SELECT TOP (1) MAKH
            FROM dbo.KHACH_HANG
            WHERE EMAIL = ? AND MATKHAU_HASH IS NOT NULL
              AND TRANGTHAI = 'HOAT_DONG'
              AND YEU_CAU_XAC_THUC_EMAIL = 1 AND EMAIL_DA_XAC_THUC = 0;
        """, email)
        row = cursor.fetchone()
        if row:
            token = _create_customer_auth_token(cursor, str(row[0]), "EMAIL_VERIFY")
            connection.commit()
        else:
            connection.rollback()
    except Exception as exc:
        connection.rollback()
        logger.exception("Không thể tạo lại token xác minh email")
        raise HTTPException(status_code=503, detail="Không thể xử lý yêu cầu gửi email lúc này.") from exc
    finally:
        cursor.close()
    if token:
        try:
            _send_customer_action_email(email, "verify-email", token)
        except (EmailDeliveryConfigurationError, EmailDeliveryError):
            logger.exception("Không gửi được email xác minh khách hàng.")
    return {
        "accepted": True,
        "message": (
            "Yêu cầu gửi lại email xác minh đã được tiếp nhận. Nếu email thuộc tài khoản đang hoạt động "
            "và chưa xác minh, hệ thống sẽ gửi liên kết mới đến địa chỉ đã đăng ký. Hãy kiểm tra Inbox, "
            "Spam/Junk và bảo đảm hộp thư không đầy. Liên kết mới có hiệu lực 30 phút và thay thế liên kết cũ. "
            "Nếu sau vài phút vẫn không nhận được email, hãy kiểm tra lại địa chỉ đã nhập, thử gửi lại sau "
            "hoặc liên hệ quản trị viên. Vì lý do bảo mật, hệ thống không xác nhận email có tài khoản hay không."
        ),
    }


@router.post("/auth/verify-email")
def verify_customer_email(
    payload: CustomerEmailVerification,
    session: dict = Depends(require_store_mutation),
    connection=Depends(get_online_db),
):
    cursor = connection.cursor()
    try:
        cursor.execute(
            "EXEC dbo.sp_XacThucEmailKhachHang @TOKEN_HASH = ?;",
            _token_digest(payload.token),
        )
        connection.commit()
        return {"verified": True}
    except Exception as exc:
        connection.rollback()
        raise HTTPException(
            status_code=400,
            detail=(
                "Liên kết xác minh không hợp lệ, đã hết hạn hoặc đã được sử dụng. "
                "Hãy quay lại trang đăng nhập và yêu cầu gửi lại email xác minh."
            ),
        ) from exc
    finally:
        cursor.close()


@router.post("/auth/password/forgot")
def request_customer_password_reset(
    payload: CustomerEmailRequest,
    request: Request,
    session: dict = Depends(require_store_mutation),
    connection=Depends(get_online_db),
):
    email = payload.email.strip().casefold()
    _consume_customer_auth_attempt(request, "password-reset", email)
    try:
        ensure_email_delivery_configured()
    except EmailDeliveryConfigurationError as exc:
        raise HTTPException(status_code=503, detail="Dịch vụ email chưa được cấu hình.") from exc

    cursor = connection.cursor()
    token = None
    try:
        cursor.execute("""
            SELECT TOP (1) MAKH
            FROM dbo.KHACH_HANG
            WHERE EMAIL = ? AND MATKHAU_HASH IS NOT NULL
              AND TRANGTHAI = 'HOAT_DONG'
              AND (YEU_CAU_XAC_THUC_EMAIL = 0 OR EMAIL_DA_XAC_THUC = 1);
        """, email)
        row = cursor.fetchone()
        if row:
            token = _create_customer_auth_token(cursor, str(row[0]), "PASSWORD_RESET")
            connection.commit()
        else:
            connection.rollback()
    except Exception as exc:
        connection.rollback()
        logger.exception("Không thể tạo token khôi phục mật khẩu")
        raise HTTPException(status_code=503, detail="Không thể xử lý yêu cầu lúc này.") from exc
    finally:
        cursor.close()
    if token:
        try:
            _send_customer_action_email(email, "reset-password", token)
        except (EmailDeliveryConfigurationError, EmailDeliveryError):
            logger.exception("Không gửi được email khôi phục mật khẩu.")
    return {
        "accepted": True,
        "message": (
            "Yêu cầu đặt lại mật khẩu đã được tiếp nhận. Nếu email thuộc tài khoản đang hoạt động và đủ điều kiện, "
            "hướng dẫn sẽ được gửi đến địa chỉ đã đăng ký. Hãy kiểm tra Inbox, Spam/Junk và bảo đảm hộp thư không đầy. "
            "Liên kết có hiệu lực 30 phút và chỉ sử dụng được một lần. Nếu sau vài phút vẫn không nhận được email, "
            "hãy kiểm tra lại địa chỉ đã nhập, thử gửi lại sau hoặc liên hệ quản trị viên. "
            "Vì lý do bảo mật, hệ thống không xác nhận email có tài khoản hay không."
        ),
    }


@router.post("/auth/password/reset")
def reset_customer_password(
    payload: CustomerPasswordReset,
    session: dict = Depends(require_store_mutation),
    connection=Depends(get_online_db),
):
    cursor = connection.cursor()
    try:
        cursor.execute(
            "EXEC dbo.sp_DatLaiMatKhauKhachHang @TOKEN_HASH = ?, @MATKHAU_HASH_MOI = ?;",
            _token_digest(payload.token),
            hash_password(payload.new_password),
        )
        connection.commit()
        return {"reset": True, "sessions_revoked": True}
    except Exception as exc:
        connection.rollback()
        raise HTTPException(
            status_code=400,
            detail=(
                "Liên kết đặt lại mật khẩu không hợp lệ, đã hết hạn hoặc đã được sử dụng. "
                "Hãy gửi lại yêu cầu Quên mật khẩu để nhận liên kết mới."
            ),
        ) from exc
    finally:
        cursor.close()


@router.put("/auth/profile")
def update_customer_profile(
    payload: CustomerProfileWrite,
    session: dict = Depends(require_store_mutation),
    connection=Depends(get_online_db),
):
    customer_code = _require_customer_code(session)
    cursor = connection.cursor()
    try:
        cursor.execute(
            "EXEC dbo.sp_CapNhatHoSoKhachHang @MAKH = ?, @HOTEN = ?, @SDT = ?;",
            customer_code,
            payload.full_name,
            payload.phone,
        )
        row = cursor.fetchone()
        if row is None:
            raise HTTPException(status_code=401, detail="Tài khoản khách hàng không còn hoạt động.")
        connection.commit()
        return {
            "updated": True,
            "customer": {
                "customer_code": row[0],
                "full_name": row[1],
                "email": row[2],
                "phone": row[3],
            },
        }
    except HTTPException:
        connection.rollback()
        raise
    except Exception as exc:
        connection.rollback()
        logger.exception("Không thể cập nhật hồ sơ khách hàng")
        raise HTTPException(status_code=400, detail="Không thể cập nhật thông tin tài khoản.") from exc
    finally:
        cursor.close()


@router.put("/auth/password")
def change_customer_password(
    payload: CustomerPasswordChange,
    session: dict = Depends(require_store_mutation),
    connection=Depends(get_online_db),
):
    customer_code = _require_customer_code(session)
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT MATKHAU_HASH
            FROM dbo.KHACH_HANG
            WHERE MAKH = ? AND TRANGTHAI = 'HOAT_DONG'
              AND MATKHAU_HASH IS NOT NULL;
        """, customer_code)
        row = cursor.fetchone()
        if row is None or not row[0]:
            raise HTTPException(status_code=401, detail="Tài khoản khách hàng không còn hoạt động.")

        current_hash = str(row[0])
        if not verify_password(payload.current_password, current_hash):
            raise HTTPException(status_code=400, detail="Mật khẩu hiện tại không chính xác.")
        if verify_password(payload.new_password, current_hash):
            raise HTTPException(status_code=400, detail="Mật khẩu mới phải khác mật khẩu hiện tại.")

        new_hash = hash_password(payload.new_password)
        cursor.execute(
            """
            EXEC dbo.sp_DoiMatKhauKhachHang
                @MAKH = ?, @MATKHAU_HASH_HIEN_TAI = ?,
                @MATKHAU_HASH_MOI = ?, @SESSION_HASH_HIEN_TAI = ?;
            """,
            customer_code,
            current_hash,
            new_hash,
            hash_session_key(session["session_id"]),
        )
        connection.commit()
        return {"updated": True, "other_sessions_revoked": True}
    except HTTPException:
        connection.rollback()
        raise
    except Exception as exc:
        connection.rollback()
        logger.exception("Không thể đổi mật khẩu khách hàng")
        raise HTTPException(
            status_code=409,
            detail="Không thể đổi mật khẩu. Hãy đăng nhập lại và thử lại.",
        ) from exc
    finally:
        cursor.close()


@router.post("/auth/logout")
def logout_customer(
    request: Request,
    response: Response,
    session: dict = Depends(require_store_mutation),
):
    request.app.state.store_sessions.revoke(session["session_id"])
    cookie_secure = secure_cookie_for_request(request)
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=cookie_secure, samesite="lax")
    response.delete_cookie(CSRF_COOKIE, path="/", httponly=False, secure=cookie_secure, samesite="lax")
    return {"authenticated": False}


def _require_customer_code(session: dict) -> str:
    customer_code = session.get("customer_code")
    if not customer_code:
        raise HTTPException(status_code=401, detail="Vui lòng đăng nhập để sử dụng chức năng này.")
    return str(customer_code)


def _address_record(row) -> dict:
    province_code = str(row[9]).strip() if row[9] else None
    commune_code = str(row[10]).strip() if row[10] else None
    requires_update = False
    return {
        "address_id": int(row[0]),
        "full_name": row[1],
        "phone": row[2],
        "province": row[3],
        "province_code": province_code,
        "commune": row[5],
        "commune_code": commune_code,
        "postal_code": str(row[11]).strip() if row[11] else None,
        "requires_update": requires_update,
        "legacy_district": None,
        "legacy_ward": None,
        "address_detail": row[6],
        "is_default": bool(row[7]),
        "note": row[8],
    }


@router.get("/address-catalog")
def get_address_catalog(connection=Depends(get_online_db)):
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT T.MA_TINH, T.TEN_TINH, T.LOAI,
                   X.MA_XA, X.TEN_XA, X.LOAI, X.MA_BUU_CHINH
            FROM dbo.DON_VI_HANH_CHINH_TINH T
            INNER JOIN dbo.DON_VI_HANH_CHINH_XA X
                ON X.MA_TINH = T.MA_TINH
            WHERE T.DANG_SU_DUNG = 1
              AND X.DANG_SU_DUNG = 1
            ORDER BY T.TEN_TINH, X.TEN_XA;
        """)
        provinces: dict[str, dict] = {}
        for row in cursor.fetchall():
            province_code = str(row[0]).strip()
            commune_code = str(row[3]).strip()
            if province_code not in provinces:
                provinces[province_code] = {
                    "code": province_code,
                    "name": row[1],
                    "type": row[2],
                    "display_name": f"{row[2]} {row[1]}",
                    "communes": [],
                }
            provinces[province_code]["communes"].append({
                "code": commune_code,
                "name": row[4],
                "type": row[5],
                "postal_code": str(row[6]).strip() if row[6] else None,
            })
        return {"provinces": list(provinces.values())}
    finally:
        cursor.close()


@router.get("/addresses")
def list_customer_addresses(
    session: dict = Depends(get_store_session),
    connection=Depends(get_online_db),
):
    customer_code = _require_customer_code(session)
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT A.MADC, A.TENNGUOINHAN, A.SDT_NGUOINHAN, T.TEN_TINH,
                   CAST(NULL AS NVARCHAR(100)) AS QUAN_HUYEN, X.TEN_XA,
                   A.DIACHI_CHI_TIET, A.MACDINH, A.GHICHU,
                   T.MA_TINH, X.MA_XA, X.MA_BUU_CHINH
            FROM dbo.DIA_CHI_KHACH_HANG A
            INNER JOIN dbo.DON_VI_HANH_CHINH_XA X ON X.MA_XA = A.MA_XA
            INNER JOIN dbo.DON_VI_HANH_CHINH_TINH T ON T.MA_TINH = X.MA_TINH
            WHERE A.MAKH = ?
            ORDER BY A.MACDINH DESC, A.MADC DESC;
        """, customer_code)
        return {"items": [_address_record(row) for row in cursor.fetchall()]}
    finally:
        cursor.close()


@router.post("/addresses", status_code=201)
def create_customer_address(
    payload: AddressWrite,
    session: dict = Depends(require_store_mutation),
    connection=Depends(get_online_db),
):
    customer_code = _require_customer_code(session)
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT COUNT_BIG(*)
            FROM dbo.DIA_CHI_KHACH_HANG WITH (UPDLOCK, HOLDLOCK)
            WHERE MAKH = ?;
        """, customer_code)
        is_first = int(cursor.fetchone()[0]) == 0
        make_default = bool(payload.is_default or is_first)
        if make_default:
            cursor.execute("""
                UPDATE dbo.DIA_CHI_KHACH_HANG
                SET MACDINH = 0
                WHERE MAKH = ? AND MACDINH = 1;
            """, customer_code)
        province_name, commune_name, postal_code = _resolve_administrative_address(
            cursor, payload.province_code, payload.commune_code
        )
        cursor.execute("""
            INSERT INTO dbo.DIA_CHI_KHACH_HANG (
                MAKH, TENNGUOINHAN, SDT_NGUOINHAN,
                MA_XA, DIACHI_CHI_TIET, MACDINH, GHICHU
            )
            OUTPUT INSERTED.MADC
            VALUES (?, ?, ?, ?, ?, ?, ?);
        """, customer_code, payload.full_name.strip(), payload.phone.strip(),
            payload.commune_code, payload.address_detail.strip(), make_default,
            payload.note.strip() or None if payload.note else None)
        address_id = int(cursor.fetchone()[0])
        connection.commit()
        return {
            "item": {
                "address_id": address_id,
                "full_name": payload.full_name.strip(),
                "phone": payload.phone.strip(),
                "province": province_name,
                "province_code": payload.province_code,
                "commune": commune_name,
                "commune_code": payload.commune_code,
                "postal_code": postal_code,
                "requires_update": False,
                "legacy_district": None,
                "legacy_ward": None,
                "address_detail": payload.address_detail.strip(),
                "is_default": make_default,
                "note": payload.note.strip() or None if payload.note else None,
            }
        }
    except HTTPException:
        connection.rollback()
        raise
    except Exception as exc:
        connection.rollback()
        logger.exception("Không thể tạo địa chỉ khách hàng")
        raise HTTPException(status_code=400, detail="Không thể lưu địa chỉ giao hàng.") from exc
    finally:
        cursor.close()


@router.put("/addresses/{address_id}")
def update_customer_address(
    address_id: int,
    payload: AddressWrite,
    session: dict = Depends(require_store_mutation),
    connection=Depends(get_online_db),
):
    customer_code = _require_customer_code(session)
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT MADC
            FROM dbo.DIA_CHI_KHACH_HANG WITH (UPDLOCK, HOLDLOCK)
            WHERE MADC = ? AND MAKH = ?;
        """, address_id, customer_code)
        if cursor.fetchone() is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy địa chỉ.")
        if payload.is_default:
            cursor.execute("""
                UPDATE dbo.DIA_CHI_KHACH_HANG
                SET MACDINH = 0
                WHERE MAKH = ? AND MADC <> ? AND MACDINH = 1;
            """, customer_code, address_id)
        province_name, commune_name, postal_code = _resolve_administrative_address(
            cursor, payload.province_code, payload.commune_code
        )
        cursor.execute("""
            UPDATE dbo.DIA_CHI_KHACH_HANG
            SET TENNGUOINHAN = ?, SDT_NGUOINHAN = ?,
                MA_XA = ?, DIACHI_CHI_TIET = ?, MACDINH = ?, GHICHU = ?
            WHERE MADC = ? AND MAKH = ?;
        """, payload.full_name.strip(), payload.phone.strip(),
            payload.commune_code, payload.address_detail.strip(), payload.is_default,
            payload.note.strip() or None if payload.note else None,
            address_id, customer_code)
        connection.commit()
        return {"item": {
            "address_id": address_id,
            "full_name": payload.full_name.strip(),
            "phone": payload.phone.strip(),
            "province": province_name,
            "province_code": payload.province_code,
            "commune": commune_name,
            "commune_code": payload.commune_code,
            "postal_code": postal_code,
            "requires_update": False,
            "legacy_district": None,
            "legacy_ward": None,
            "address_detail": payload.address_detail.strip(),
            "is_default": payload.is_default,
            "note": payload.note.strip() or None if payload.note else None,
        }}
    except HTTPException:
        connection.rollback()
        raise
    except Exception as exc:
        connection.rollback()
        logger.exception("Không thể cập nhật địa chỉ khách hàng")
        raise HTTPException(status_code=400, detail="Không thể cập nhật địa chỉ giao hàng.") from exc
    finally:
        cursor.close()


@router.delete("/addresses/{address_id}")
def delete_customer_address(
    address_id: int,
    session: dict = Depends(require_store_mutation),
    connection=Depends(get_online_db),
):
    customer_code = _require_customer_code(session)
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT MACDINH
            FROM dbo.DIA_CHI_KHACH_HANG WITH (UPDLOCK, HOLDLOCK)
            WHERE MADC = ? AND MAKH = ?;
        """, address_id, customer_code)
        row = cursor.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy địa chỉ.")
        was_default = bool(row[0])
        cursor.execute("""
            DELETE FROM dbo.DIA_CHI_KHACH_HANG
            WHERE MADC = ? AND MAKH = ?;
        """, address_id, customer_code)
        if was_default:
            cursor.execute("""
                SELECT TOP (1) MADC
                FROM dbo.DIA_CHI_KHACH_HANG
                WHERE MAKH = ?
                ORDER BY MADC DESC;
            """, customer_code)
            replacement = cursor.fetchone()
            if replacement:
                cursor.execute("""
                    UPDATE dbo.DIA_CHI_KHACH_HANG
                    SET MACDINH = 1
                    WHERE MADC = ? AND MAKH = ?;
                """, int(replacement[0]), customer_code)
        connection.commit()
        return {"deleted": True, "address_id": address_id}
    except HTTPException:
        connection.rollback()
        raise
    except Exception as exc:
        connection.rollback()
        logger.exception("Không thể xóa địa chỉ khách hàng")
        raise HTTPException(status_code=400, detail="Không thể xóa địa chỉ giao hàng.") from exc
    finally:
        cursor.close()


@router.post("/addresses/{address_id}/default")
def set_default_customer_address(
    address_id: int,
    session: dict = Depends(require_store_mutation),
    connection=Depends(get_online_db),
):
    customer_code = _require_customer_code(session)
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT MADC
            FROM dbo.DIA_CHI_KHACH_HANG WITH (UPDLOCK, HOLDLOCK)
            WHERE MADC = ? AND MAKH = ?;
        """, address_id, customer_code)
        if cursor.fetchone() is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy địa chỉ.")
        cursor.execute("""
            UPDATE dbo.DIA_CHI_KHACH_HANG
            SET MACDINH = CASE WHEN MADC = ? THEN 1 ELSE 0 END
            WHERE MAKH = ?;
        """, address_id, customer_code)
        connection.commit()
        return {"updated": True, "address_id": address_id}
    except HTTPException:
        connection.rollback()
        raise
    except Exception as exc:
        connection.rollback()
        logger.exception("Không thể đặt địa chỉ mặc định")
        raise HTTPException(status_code=400, detail="Không thể đặt địa chỉ mặc định.") from exc
    finally:
        cursor.close()


@router.get("/genres")
def list_store_genres(connection=Depends(get_online_db)):
    """Trả thể loại sách và nhóm loại sản phẩm đang được công khai online."""
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT
                TL.MATL,
                TL.TENTL,
                COUNT(DISTINCT SP.MASP) AS PRODUCT_COUNT
            FROM dbo.THE_LOAI TL
            LEFT JOIN dbo.THUOC_TL TTL
                ON TTL.MATL = TL.MATL
            LEFT JOIN dbo.SAN_PHAM SP
                ON SP.MASP = TTL.MASP
               AND SP.IS_DELETED = 0
               AND SP.HIEN_THI_ONLINE = 1
            WHERE ISNULL(TL.IS_DELETED, 0) = 0
            GROUP BY TL.MATL, TL.TENTL
            ORDER BY TL.TENTL, TL.MATL;
        """)
        genres = [
            {
                "code": row[0],
                "name": row[1],
                "product_count": int(row[2] or 0),
            }
            for row in cursor.fetchall()
        ]

        cursor.execute("""
            SELECT
                CASE WHEN S.MASP IS NOT NULL THEN 'book' ELSE 'other' END AS PRODUCT_TYPE,
                CASE WHEN S.MASP IS NOT NULL THEN N'Sách' ELSE N'Sản phẩm khác' END AS TYPE_NAME,
                COUNT_BIG(DISTINCT SP.MASP) AS PRODUCT_COUNT
            FROM dbo.SAN_PHAM SP
            LEFT JOIN dbo.SACH S ON S.MASP = SP.MASP
            LEFT JOIN dbo.SAN_PHAM_KHAC SPK ON SPK.MASP = SP.MASP
            WHERE SP.IS_DELETED = 0
              AND SP.HIEN_THI_ONLINE = 1
              AND (S.MASP IS NOT NULL OR SPK.MASP IS NOT NULL)
            GROUP BY
                CASE WHEN S.MASP IS NOT NULL THEN 'book' ELSE 'other' END,
                CASE WHEN S.MASP IS NOT NULL THEN N'Sách' ELSE N'Sản phẩm khác' END
            ORDER BY PRODUCT_TYPE;
        """)
        product_types = [
            {
                "code": row[0],
                "name": row[1],
                "product_count": int(row[2] or 0),
            }
            for row in cursor.fetchall()
        ]
        return {"items": genres, "product_types": product_types}
    finally:
        cursor.close()


@router.get("/products")
def list_store_products(
    keyword: str = Query(default="", max_length=150),
    genre: str | None = Query(default=None, max_length=20),
    product_type: Literal["book", "other"] | None = Query(default=None),
    sort: Literal["newest", "price_asc", "price_desc", "name"] = "newest",
    limit: int = Query(default=24, ge=1, le=60),
    offset: int = Query(default=0, ge=0, le=10000),
    connection=Depends(get_online_db),
):
    cursor = connection.cursor()
    order_by = {
        "newest": "SP.NGAY_CAP_NHAT_WEB DESC, SP.MASP",
        "price_asc": "SP.GIABAN ASC, SP.MASP",
        "price_desc": "SP.GIABAN DESC, SP.MASP",
        "name": "SP.TENSP ASC, SP.MASP",
    }[sort]
    try:
        search_term = keyword.strip()
        cursor.execute(f"""
            SELECT
                SP.MASP, SP.TENSP, SP.MO_TA_NGAN,
                SP.GIABAN, SP.VAT,
                CASE WHEN SP.SLTON - COALESCE(H.GIU, 0) > 0
                     THEN SP.SLTON - COALESCE(H.GIU, 0) ELSE 0 END AS SL_KHA_DUNG,
                A.URL_ANH, NXB.TENNXB,
                (SELECT STRING_AGG(TG.TENTG, N', ')
                 FROM dbo.THUOC_TG TTG
                 INNER JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
                 WHERE TTG.MASP = SP.MASP) AS TAC_GIA,
                SP.DVT,
                CASE WHEN S.MASP IS NOT NULL THEN N'Sách'
                     WHEN SPK.MASP IS NOT NULL THEN N'Sản phẩm khác'
                     ELSE N'Chưa phân loại' END AS LOAI_SAN_PHAM,
                TH.TENTH AS THUONG_HIEU,
                TH.XUATXU,
                SPK.NGAYSX,
                S.ISBN,
                S.NAMXB,
                (SELECT STRING_AGG(TL.TENTL, N', ')
                 FROM dbo.THUOC_TL TTL
                 INNER JOIN dbo.THE_LOAI TL ON TL.MATL = TTL.MATL
                 WHERE TTL.MASP = SP.MASP) AS THE_LOAI,
                DMS.TENDMS AS DANH_MUC_SACH
            FROM dbo.SAN_PHAM SP
            LEFT JOIN dbo.SACH S ON S.MASP = SP.MASP
            LEFT JOIN dbo.NHA_XUAT_BAN NXB ON NXB.MANXB = S.MANXB
            OUTER APPLY (
                SELECT STRING_AGG(DM.TENDMS, N', ') AS TENDMS
                FROM dbo.THUOC_DMS TD
                INNER JOIN dbo.DANH_MUC_SACH DM ON DM.MADMS = TD.MADMS
                WHERE TD.MASP = SP.MASP
            ) DMS
            LEFT JOIN dbo.SAN_PHAM_KHAC SPK ON SPK.MASP = SP.MASP
            LEFT JOIN dbo.THUONG_HIEU TH ON TH.MATH = SPK.MATH
            OUTER APPLY (
                SELECT TOP (1) URL_ANH
                FROM dbo.ANH_SAN_PHAM
                WHERE MASP = SP.MASP
                ORDER BY LA_ANH_DAI_DIEN DESC, THUTU, MAANH
            ) A
            OUTER APPLY (
                SELECT SUM(GH.SOLUONG_GIU) AS GIU
                FROM dbo.GIU_HANG_DON_HANG GH
                WHERE GH.MASP = SP.MASP
                  AND GH.TRANGTHAI = 'DANG_GIU'
                  AND GH.HAN_GIU > SYSUTCDATETIME()
            ) H
            WHERE SP.IS_DELETED = 0
              AND SP.HIEN_THI_ONLINE = 1
              AND (? = N'' OR SP.TENSP LIKE N'%' + ? + N'%'
                   OR SP.MASP LIKE N'%' + ? + N'%'
                   OR S.ISBN LIKE N'%' + ? + N'%'
                   OR EXISTS (
                       SELECT 1 FROM dbo.THUOC_TG TTG
                       JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
                       WHERE TTG.MASP = SP.MASP AND TG.TENTG LIKE N'%' + ? + N'%'
                   )
                   OR TH.TENTH LIKE N'%' + ? + N'%'
                   OR TH.XUATXU LIKE N'%' + ? + N'%')
              AND (? IS NULL
                   OR (? = 'book' AND S.MASP IS NOT NULL)
                   OR (? = 'other' AND SPK.MASP IS NOT NULL))
              AND (? IS NULL OR EXISTS (
                  SELECT 1 FROM dbo.THUOC_TL TTL
                  WHERE TTL.MASP = SP.MASP AND TTL.MATL = ?
              ))
            ORDER BY {order_by}
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY;
        """, search_term, search_term, search_term, search_term, search_term,
            search_term, search_term,
            product_type, product_type, product_type,
            genre, genre, offset, limit)
        items = [{
            "product_code": row[0],
            "name": row[1],
            "url": build_product_url(row[0], row[1]),
            "short_description": row[2],
            "price": row[3],
            "vat": row[4],
            "stock_quantity": row[5],
            "image_url": row[6],
            "publisher": row[7],
            "authors": row[8],
            "unit": row[9],
            "product_type": row[10],
            "brand": row[11],
            "brand_origin": row[12],
            "manufactured_at": row[13],
            "isbn": row[14] if len(row) > 14 else None,
            "publication_year": row[15] if len(row) > 15 else None,
            "genre_names": row[16] if len(row) > 16 else None,
            "category_name": row[17] if len(row) > 17 else None,
        } for row in cursor.fetchall()]
        return {
            "items": items,
            "limit": limit,
            "offset": offset,
            "keyword": keyword,
            "product_type": product_type,
        }
    finally:
        cursor.close()


@router.get("/products/{product_key}")
def get_store_product(product_key: str, connection=Depends(get_online_db)):
    product_code = product_code_from_url_key(product_key)
    if product_code is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm.")
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT
                SP.MASP, SP.TENSP, SP.MO_TA_NGAN, SP.MO_TA_CHI_TIET,
                SP.DVT, SP.GIABAN, SP.VAT,
                CASE WHEN SP.SLTON - COALESCE(H.GIU, 0) > 0
                     THEN SP.SLTON - COALESCE(H.GIU, 0) ELSE 0 END AS SL_KHA_DUNG,
                S.ISBN, S.NAMXB, NXB.TENNXB,
                SPK.NGAYSX, TH.TENTH, TH.XUATXU,
                CASE WHEN S.MASP IS NOT NULL THEN N'Sách'
                     WHEN SPK.MASP IS NOT NULL THEN N'Sản phẩm khác'
                     ELSE N'Chưa phân loại' END AS LOAI_SAN_PHAM,
                DMS.TENDMS AS DANH_MUC_SACH
            FROM dbo.SAN_PHAM SP
            LEFT JOIN dbo.SACH S ON S.MASP = SP.MASP
            LEFT JOIN dbo.NHA_XUAT_BAN NXB ON NXB.MANXB = S.MANXB
            OUTER APPLY (
                SELECT STRING_AGG(DM.TENDMS, N', ') AS TENDMS
                FROM dbo.THUOC_DMS TD
                INNER JOIN dbo.DANH_MUC_SACH DM ON DM.MADMS = TD.MADMS
                WHERE TD.MASP = SP.MASP
            ) DMS
            LEFT JOIN dbo.SAN_PHAM_KHAC SPK ON SPK.MASP = SP.MASP
            LEFT JOIN dbo.THUONG_HIEU TH ON TH.MATH = SPK.MATH
            OUTER APPLY (
                SELECT SUM(GH.SOLUONG_GIU) AS GIU
                FROM dbo.GIU_HANG_DON_HANG GH
                WHERE GH.MASP = SP.MASP
                  AND GH.TRANGTHAI = 'DANG_GIU'
                  AND GH.HAN_GIU > SYSUTCDATETIME()
            ) H
            WHERE SP.IS_DELETED = 0 AND SP.HIEN_THI_ONLINE = 1
              AND SP.MASP = ?;
        """, product_code)
        row = cursor.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm.")
        cursor.execute("""
            SELECT A.URL_ANH, A.ALT, A.LA_ANH_DAI_DIEN
            FROM dbo.ANH_SAN_PHAM A
            WHERE A.MASP = ?
            ORDER BY A.LA_ANH_DAI_DIEN DESC, A.THUTU, A.MAANH;
        """, row[0])
        images = [{"url": x[0], "alt": x[1], "is_primary": bool(x[2])} for x in cursor.fetchall()]
        cursor.execute("""
            SELECT TG.TENTG
            FROM dbo.THUOC_TG TTG JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
            WHERE TTG.MASP = ? ORDER BY TG.TENTG;
        """, row[0])
        authors = [x[0] for x in cursor.fetchall()]
        cursor.execute("""
            SELECT TL.TENTL
            FROM dbo.THUOC_TL TTL JOIN dbo.THE_LOAI TL ON TL.MATL = TTL.MATL
            WHERE TTL.MASP = ? ORDER BY TL.TENTL;
        """, row[0])
        genres = [x[0] for x in cursor.fetchall()]
        return {
            "item": {
                "product_code": row[0], "name": row[1],
                "url": build_product_url(row[0], row[1]),
                "short_description": row[2], "description": row[3],
                "unit": row[4], "price": row[5], "vat": row[6],
                "stock_quantity": row[7], "isbn": row[8], "publication_year": row[9],
                "publisher": row[10], "manufactured_at": row[11],
                "brand": row[12], "brand_origin": row[13],
                "product_type": row[14], "category_name": row[15] if len(row) > 15 else None,
                "authors": authors, "genres": genres, "images": images,
            }
        }
    finally:
        cursor.close()


@router.get("/cart")
def get_cart(
    session: dict = Depends(get_store_session),
    connection=Depends(get_online_db),
):
    cursor = connection.cursor()
    try:
        cart_id = _ensure_cart(cursor, session)
        connection.commit()
        return _cart_payload(cursor, cart_id)
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()


@router.post("/cart/items")
def add_cart_item(
    payload: CartItemWrite,
    session: dict = Depends(require_store_mutation),
    connection=Depends(get_online_db),
):
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT SP.MASP,
               SP.SLTON - COALESCE((
                   SELECT SUM(GH.SOLUONG_GIU)
                   FROM dbo.GIU_HANG_DON_HANG GH
                   WHERE GH.MASP = SP.MASP
                     AND GH.TRANGTHAI = 'DANG_GIU'
                     AND GH.HAN_GIU > SYSUTCDATETIME()
               ), 0) AS SL_KHA_DUNG
        FROM dbo.SAN_PHAM SP
        WHERE SP.MASP = ? AND SP.IS_DELETED = 0 AND SP.HIEN_THI_ONLINE = 1;
        """, payload.product_code.strip())
        product = cursor.fetchone()
        if product is None:
            raise HTTPException(status_code=404, detail="Sản phẩm không được bán online.")
        cart_id = _ensure_cart(cursor, session)
        cursor.execute("""
            SELECT SOLUONG FROM dbo.CHI_TIET_GIO_HANG
            WHERE MAGH = ? AND MASP = ?;
        """, cart_id, payload.product_code.strip())
        current = cursor.fetchone()
        new_quantity = payload.quantity + (int(current[0]) if current else 0)
        if new_quantity > 50:
            raise HTTPException(status_code=422, detail="Mỗi sản phẩm chỉ được đặt tối đa 50 cuốn/lượt.")
        if new_quantity > int(product[1]):
            raise HTTPException(status_code=409, detail="Số lượng yêu cầu vượt quá tồn kho hiện tại.")
        if current:
            cursor.execute("""
                UPDATE dbo.CHI_TIET_GIO_HANG
                SET SOLUONG = ?, NGAYCAPNHAT = SYSUTCDATETIME()
                WHERE MAGH = ? AND MASP = ?;
            """, new_quantity, cart_id, payload.product_code.strip())
        else:
            cursor.execute("""
                INSERT INTO dbo.CHI_TIET_GIO_HANG (MAGH, MASP, SOLUONG)
                VALUES (?, ?, ?);
            """, cart_id, payload.product_code.strip(), payload.quantity)
        cursor.execute("UPDATE dbo.GIO_HANG SET NGAYCAPNHAT = SYSUTCDATETIME() WHERE MAGH = ?;", cart_id)
        connection.commit()
        return _cart_payload(cursor, cart_id)
    except HTTPException:
        connection.rollback()
        raise
    except Exception as exc:
        connection.rollback()
        logger.exception("Không thể thêm vào giỏ hàng")
        raise HTTPException(status_code=400, detail="Không thể thêm sản phẩm vào giỏ hàng.") from exc
    finally:
        cursor.close()


@router.patch("/cart/items/{product_code}")
def update_cart_item(
    product_code: str,
    payload: CartItemWrite,
    session: dict = Depends(require_store_mutation),
    connection=Depends(get_online_db),
):
    if payload.product_code != product_code:
        raise HTTPException(status_code=422, detail="Mã sản phẩm trong đường dẫn và nội dung không khớp.")
    cursor = connection.cursor()
    try:
        cart_id = _ensure_cart(cursor, session)
        cursor.execute("""
            SELECT SP.SLTON - COALESCE((
                SELECT SUM(GH.SOLUONG_GIU)
                FROM dbo.GIU_HANG_DON_HANG GH
                WHERE GH.MASP = SP.MASP
                  AND GH.TRANGTHAI = 'DANG_GIU'
                  AND GH.HAN_GIU > SYSUTCDATETIME()
            ), 0)
            FROM dbo.SAN_PHAM SP
            WHERE SP.MASP = ? AND SP.IS_DELETED = 0 AND SP.HIEN_THI_ONLINE = 1;
        """, product_code)
        stock = cursor.fetchone()
        if stock is None:
            raise HTTPException(status_code=404, detail="Sản phẩm đã ngừng bán online.")
        if payload.quantity > int(stock[0] or 0):
            raise HTTPException(status_code=409, detail="Số lượng vượt quá tồn khả dụng.")
        cursor.execute("""
            UPDATE dbo.CHI_TIET_GIO_HANG
            SET SOLUONG = ?, NGAYCAPNHAT = SYSUTCDATETIME()
            WHERE MAGH = ? AND MASP = ?;
        """, payload.quantity, cart_id, product_code)
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Sản phẩm không có trong giỏ hàng.")
        connection.commit()
        return _cart_payload(cursor, cart_id)
    except HTTPException:
        connection.rollback()
        raise
    finally:
        cursor.close()


@router.delete("/cart/items/{product_code}")
def remove_cart_item(
    product_code: str,
    session: dict = Depends(require_store_mutation),
    connection=Depends(get_online_db),
):
    cursor = connection.cursor()
    try:
        cart_id = _ensure_cart(cursor, session)
        cursor.execute(
            "DELETE FROM dbo.CHI_TIET_GIO_HANG WHERE MAGH = ? AND MASP = ?;",
            cart_id, product_code,
        )
        connection.commit()
        return _cart_payload(cursor, cart_id)
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()


@router.post("/orders", status_code=201)
def create_store_order(
    payload: OrderCreate,
    request: Request,
    session: dict = Depends(require_store_mutation),
    connection=Depends(get_online_db),
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=50),
):
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,50}", idempotency_key):
        raise HTTPException(status_code=422, detail="Idempotency-Key chỉ được chứa chữ, số, dấu chấm, gạch dưới hoặc gạch ngang.")
    if payload.payment_method == "VNPAY":
        try:
            vnpay_configuration()
        except VnpayConfigurationError as exc:
            # The configuration error names the missing/invalid variable but never exposes secrets.
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    session_hash = hash_session_key(session["session_id"])
    scoped_idempotency = f"{session_hash[:24]}:{idempotency_key}"
    request_fingerprint = hashlib.sha256(
        json.dumps(payload.model_dump(), sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    cursor = connection.cursor()
    try:
        province_name, commune_name, postal_code = _resolve_administrative_address(
            cursor, payload.province_code, payload.commune_code
        )
        cursor.execute("""
            DECLARE @lock_result INT;
            EXEC @lock_result = sys.sp_getapplock
                @Resource = N'BookHubOnline:StockReservation',
                @LockMode = 'Exclusive',
                @LockOwner = 'Transaction',
                @LockTimeout = 10000;
            SELECT @lock_result;
        """)
        lock_row = cursor.fetchone()
        if lock_row is None or int(lock_row[0]) < 0:
            raise HTTPException(status_code=409, detail="Kho đang có giao dịch khác. Vui lòng thử lại.")
        cursor.execute("""
            UPDATE dbo.GIU_HANG_DON_HANG
            SET TRANGTHAI = 'HET_HAN', NGAYCAPNHAT = SYSUTCDATETIME()
            WHERE TRANGTHAI = 'DANG_GIU' AND HAN_GIU <= SYSUTCDATETIME();
        """)
        cursor.execute("""
            SELECT D.MADH, T.TONG_THANH_TOAN, D.TRANGTHAI_THANH_TOAN,
                   D.REQUEST_FINGERPRINT, D.TRANGTHAI
            FROM dbo.DON_HANG_ONLINE D WITH (UPDLOCK, HOLDLOCK)
            INNER JOIN dbo.vw_TongTienDonHangOnline T ON T.MADH = D.MADH
            WHERE D.IDEMPOTENCY_KEY = ? AND D.SESSION_KEY = ?;
        """, scoped_idempotency, session_hash)
        existing = cursor.fetchone()
        if existing:
            if str(existing[3]) != request_fingerprint:
                raise HTTPException(status_code=409, detail="Idempotency-Key đã được dùng cho nội dung đơn hàng khác.")
            result = {
                "created": True, "order_code": existing[0],
                "total": existing[1], "payment_status": existing[2],
                "idempotent_replay": True,
            }
            if payload.payment_method == "VNPAY":
                cursor.execute("""
                    SELECT TOP (1) MATT, SOTIEN, TRANGTHAI
                    FROM dbo.GIAO_DICH_THANH_TOAN WITH (UPDLOCK, HOLDLOCK)
                    WHERE MADH = ? AND PHUONG_THUC = 'VNPAY'
                    ORDER BY MATT DESC;
                """, existing[0])
                payment = cursor.fetchone()
                if payment and payment[2] == "CHO_THANH_TOAN":
                    cursor.execute("""
                        SELECT COUNT_BIG(*),
                               SUM(CASE
                                   WHEN GH.MASP IS NULL OR GH.SOLUONG_GIU <> CT.SOLUONG
                                   THEN 1 ELSE 0
                               END)
                        FROM dbo.CHI_TIET_DON_HANG_ONLINE CT
                        LEFT JOIN dbo.GIU_HANG_DON_HANG GH WITH (UPDLOCK, HOLDLOCK)
                            ON GH.MADH = CT.MADH
                           AND GH.MASP = CT.MASP
                           AND GH.TRANGTHAI = 'DANG_GIU'
                           AND GH.HAN_GIU > SYSUTCDATETIME()
                        WHERE CT.MADH = ?;
                    """, existing[0])
                    hold_check = cursor.fetchone()
                    reservation_valid = (
                        existing[4] == "CHO_XAC_NHAN"
                        and hold_check is not None
                        and int(hold_check[0] or 0) > 0
                        and int(hold_check[1] or 0) == 0
                    )
                    if not reservation_valid:
                        cursor.execute("""
                            UPDATE dbo.GIU_HANG_DON_HANG
                            SET TRANGTHAI = 'DA_GIAI_PHONG',
                                NGAYCAPNHAT = SYSUTCDATETIME()
                            WHERE MADH = ? AND TRANGTHAI = 'DANG_GIU';
                        """, existing[0])
                        if existing[4] in ("CHO_XAC_NHAN", "DA_XAC_NHAN", "DANG_CHUAN_BI"):
                            cursor.execute("""
                                UPDATE dbo.DON_HANG_ONLINE
                                SET TRANGTHAI = 'DA_HUY',
                                    NGAYCAPNHAT = SYSUTCDATETIME()
                                WHERE MADH = ? AND TRANGTHAI = ?;
                            """, existing[0], existing[4])
                            cursor.execute("""
                                INSERT INTO dbo.LICH_SU_DON_HANG
                                    (MADH, TRANGTHAI_CU, TRANGTHAI_MOI,
                                     NGUON_CAP_NHAT, NGUOI_CAP_NHAT, GHICHU)
                                VALUES (?, ?, 'DA_HUY', 'HE_THONG', N'VNPAY',
                                        N'Đơn thanh toán VNPay đã hết hạn giữ hàng; không cấp lại liên kết thanh toán.');
                            """, existing[0], existing[4])
                        connection.commit()
                        raise HTTPException(
                            status_code=409,
                            detail="Giữ hàng của đơn VNPay đã hết hạn hoặc không còn hợp lệ. Hãy tạo đơn mới để thanh toán lại.",
                        )
                    result["payment_url"] = build_payment_url(
                        int(payment[0]), Decimal(str(payment[1])),
                        str(existing[0]), request.client.host if request.client else "127.0.0.1",
                    )
                elif payment and payment[2] == "THANH_CONG":
                    result["payment_status"] = "THANH_CONG"
                    result["payment_method"] = "VNPAY"
                else:
                    raise HTTPException(status_code=409, detail="Giao dịch VNPay của đơn này đã kết thúc. Hãy tạo đơn hàng mới để thanh toán lại.")
            else:
                result["payment_method"] = "COD"
            connection.commit()
            return result

        cart_id = _ensure_cart(cursor, session)
        cursor.execute("""
            SELECT MASP, SOLUONG
            FROM dbo.CHI_TIET_GIO_HANG
            WHERE MAGH = ?
            ORDER BY MASP;
        """, cart_id)
        cart_rows = cursor.fetchall()
        if not cart_rows:
            raise HTTPException(status_code=409, detail="Giỏ hàng đang trống.")
        product_codes = [str(row[0]) for row in cart_rows]
        quantities = {str(row[0]): int(row[1]) for row in cart_rows}
        placeholders = ",".join("?" for _ in product_codes)
        cursor.execute(f"""
            SELECT
                SP.MASP, SP.TENSP, SP.GIABAN, SP.VAT, SP.SLTON,
                COALESCE((
                    SELECT SUM(GH.SOLUONG_GIU)
                    FROM dbo.GIU_HANG_DON_HANG GH
                    WHERE GH.MASP = SP.MASP
                      AND GH.TRANGTHAI = 'DANG_GIU'
                      AND GH.HAN_GIU > SYSUTCDATETIME()
                ), 0) AS DANG_GIU
            FROM dbo.SAN_PHAM SP WITH (UPDLOCK, HOLDLOCK)
            WHERE SP.MASP IN ({placeholders})
              AND SP.IS_DELETED = 0 AND SP.HIEN_THI_ONLINE = 1
            ORDER BY SP.MASP;
        """, *product_codes)
        product_rows = cursor.fetchall()
        products = {str(row[0]): row for row in product_rows}
        if len(products) != len(product_codes):
            raise HTTPException(status_code=409, detail="Một hoặc nhiều sản phẩm đã ngừng bán online.")
        subtotal = Decimal("0")
        order_lines = []
        for code in product_codes:
            row = products[code]
            qty = quantities[code]
            available = int(row[4]) - int(row[5] or 0)
            if qty > available:
                raise HTTPException(status_code=409, detail=f"Sản phẩm {code} chỉ còn {max(0, available)} sản phẩm có thể đặt.")
            price = Decimal(str(row[2]))
            vat = Decimal(str(row[3]))
            line_total = price * qty
            subtotal += line_total
            order_lines.append((code, str(row[1]), price, vat, qty))

        shipping_fee = Decimal(os.getenv("BOOKSTORE_ONLINE_SHIPPING_FEE", "30000"))
        if not shipping_fee.is_finite() or shipping_fee < 0:
            raise HTTPException(status_code=503, detail="Cấu hình phí vận chuyển không hợp lệ.")
        total = subtotal + shipping_fee
        order_code = "DH" + uuid.uuid4().hex[:20].upper()
        customer_code = session.get("customer_code")
        payment_status = "COD_CHO_THU" if payload.payment_method == "COD" else "CHO_THANH_TOAN"
        cursor.execute("""
            INSERT INTO dbo.VW_ONLINE_DON_HANG_TAO (
                MADH, MAKH, TRANGTHAI, TRANGTHAI_THANH_TOAN,
                TEN_NGUOI_NHAN, SDT_NGUOI_NHAN, EMAIL_NGUOI_NHAN,
                TINH_THANH, PHUONG_XA, MA_BUU_CHINH, DIA_CHI_GIAO_HANG,
                GHICHU, PHI_VAN_CHUYEN,
                IDEMPOTENCY_KEY, SESSION_KEY, REQUEST_FINGERPRINT, NGAYCAPNHAT
            )
            VALUES (?, ?, 'CHO_XAC_NHAN', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, SYSUTCDATETIME());
        """, order_code, customer_code, payment_status,
            payload.receiver_name.strip(), payload.receiver_phone.strip(),
            str(payload.receiver_email).strip().casefold() if payload.receiver_email else None,
            province_name, commune_name, postal_code, payload.address_detail.strip(),
            payload.note.strip() if payload.note else None,
            shipping_fee, scoped_idempotency, session_hash, request_fingerprint)

        hold_hours = 48 if payload.payment_method == "COD" else 15 / 60
        cursor.execute("SELECT DATEADD(minute, ?, SYSUTCDATETIME());", int(hold_hours * 60))
        hold_until = cursor.fetchone()[0]
        for code, name, price, vat, qty in order_lines:
            cursor.execute("""
                INSERT INTO dbo.CHI_TIET_DON_HANG_ONLINE
                    (MADH, MASP, TENSP_TAI_THOI_DIEM_DAT, DONGIA, VAT, SOLUONG, TIEN_GIAM)
                VALUES (?, ?, ?, ?, ?, ?, 0);
            """, order_code, code, name, price, vat, qty)
            cursor.execute("""
                INSERT INTO dbo.GIU_HANG_DON_HANG
                    (MADH, MASP, SOLUONG_GIU, HAN_GIU, TRANGTHAI)
                VALUES (?, ?, ?, ?, 'DANG_GIU');
            """, order_code, code, qty, hold_until)

        cursor.execute("""
            INSERT INTO dbo.LICH_SU_DON_HANG
                (MADH, TRANGTHAI_CU, TRANGTHAI_MOI, NGUON_CAP_NHAT, NGUOI_CAP_NHAT, GHICHU)
            VALUES (?, NULL, 'CHO_XAC_NHAN', 'HE_THONG', N'STOREFRONT', N'Khách hàng tạo đơn online.');
        """, order_code)

        payment_method = payload.payment_method
        cursor.execute("""
            INSERT INTO dbo.GIAO_DICH_THANH_TOAN
                (MADH, PHUONG_THUC, CONG_THANH_TOAN, SOTIEN, TRANGTHAI)
            OUTPUT INSERTED.MATT
            VALUES (?, ?, ?, ?, ?);
        """, order_code, payment_method, "VNPAY" if payment_method == "VNPAY" else None,
            total, "CHO_THANH_TOAN")
        payment_id = int(cursor.fetchone()[0])

        if customer_code and payload.save_address:
            _save_customer_address_from_order(
                cursor, str(customer_code), payload,
                province_name, commune_name, postal_code,
            )

        payment_url = None
        if payment_method == "VNPAY":
            # Build the redirect before COMMIT so a configuration/signing error
            # cannot leave a persisted order with an HTTP error response.
            payment_url = build_payment_url(
                payment_id, total, order_code,
                request.client.host if request.client else "127.0.0.1",
            )

        cursor.execute("""
            UPDATE dbo.GIO_HANG
            SET TRANGTHAI = 'DA_CHUYEN_DON', NGAYCAPNHAT = SYSUTCDATETIME()
            WHERE MAGH = ?;
        """, cart_id)
        connection.commit()

        result = {
            "created": True, "order_code": order_code,
            "subtotal": subtotal, "shipping_fee": shipping_fee,
            "total": total, "payment_method": payment_method,
            "payment_status": payment_status, "idempotent_replay": False,
        }
        if payment_url:
            result["payment_url"] = payment_url
        return result
    except HTTPException:
        connection.rollback()
        raise
    except Exception as exc:
        connection.rollback()
        logger.exception("Không thể tạo đơn hàng online")
        raise HTTPException(status_code=400, detail="Không thể tạo đơn hàng. Vui lòng kiểm tra giỏ hàng và thử lại.") from exc
    finally:
        cursor.close()


@router.get("/orders")
def list_customer_orders(
    status: str | None = Query(default=None, max_length=30),
    keyword: str = Query(default="", max_length=24),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=100000),
    session: dict = Depends(get_store_session),
    connection=Depends(get_online_db),
):
    customer_code = _require_customer_code(session)
    allowed_statuses = {
        "CHO_XAC_NHAN", "DA_XAC_NHAN", "DANG_CHUAN_BI",
        "DANG_GIAO", "DA_GIAO", "DA_HUY",
        "YEU_CAU_HOAN_TRA", "DA_HOAN_TAT",
    }
    if status and status not in allowed_statuses:
        raise HTTPException(status_code=422, detail="Trạng thái đơn hàng không hợp lệ.")

    keyword = keyword.strip()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT
                D.MADH, D.NGAYDAT, D.TRANGTHAI, D.TRANGTHAI_THANH_TOAN,
                T.TONG_THANH_TOAN AS TONG_THANH_TOAN, COUNT(CT.MASP) AS LINE_COUNT,
                P.PHUONG_THUC, V.DON_VI_VAN_CHUYEN, V.MA_VAN_DON,
                V.URL_TRA_CUU, V.TRANGTHAI
            FROM dbo.DON_HANG_ONLINE D
            LEFT JOIN dbo.CHI_TIET_DON_HANG_ONLINE CT
                ON CT.MADH = D.MADH
            LEFT JOIN dbo.vw_TongTienDonHangOnline T ON T.MADH = D.MADH
            OUTER APPLY (
                SELECT TOP (1) PHUONG_THUC
                FROM dbo.GIAO_DICH_THANH_TOAN
                WHERE MADH = D.MADH
                ORDER BY MATT DESC
            ) P
            OUTER APPLY (
                SELECT TOP (1)
                    DON_VI_VAN_CHUYEN, MA_VAN_DON, URL_TRA_CUU, TRANGTHAI
                FROM dbo.VAN_DON
                WHERE MADH = D.MADH
                ORDER BY NGAYTAO DESC, MAVD DESC
            ) V
            WHERE D.MAKH = ?
              AND (? IS NULL OR D.TRANGTHAI = ?)
              AND (? = N'' OR D.MADH LIKE N'%' + ? + N'%')
            GROUP BY D.MADH, D.NGAYDAT, D.TRANGTHAI,
                     D.TRANGTHAI_THANH_TOAN, T.TONG_THANH_TOAN, P.PHUONG_THUC,
                     V.DON_VI_VAN_CHUYEN, V.MA_VAN_DON, V.URL_TRA_CUU, V.TRANGTHAI
            ORDER BY D.NGAYDAT DESC, D.MADH DESC
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY;
        """, customer_code, status, status, keyword, keyword, offset, limit)
        rows = cursor.fetchall()

        cursor.execute("""
            SELECT COUNT_BIG(*)
            FROM dbo.DON_HANG_ONLINE
            WHERE MAKH = ?
              AND (? IS NULL OR TRANGTHAI = ?)
              AND (? = N'' OR MADH LIKE N'%' + ? + N'%');
        """, customer_code, status, status, keyword, keyword)
        total = int(cursor.fetchone()[0])

        return {
            "items": [{
                "order_code": row[0],
                "created_at": row[1],
                "status": row[2],
                "payment_status": row[3],
                "total": row[4],
                "line_count": int(row[5] or 0),
                "payment_method": row[6],
                "carrier": row[7],
                "tracking_code": row[8],
                "tracking_url": _safe_tracking_url(row[9]),
                "shipment_status": row[10],
            } for row in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }
    finally:
        cursor.close()


def _safe_tracking_url(value) -> str | None:
    if value is None:
        return None
    candidate = str(value).strip()
    if not candidate:
        return None
    try:
        parsed = urlsplit(candidate)
    except ValueError:
        return None
    if (
        parsed.scheme.lower() not in {"http", "https"}
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
    ):
        return None
    return candidate


def _store_order_detail_payload(cursor, order_code: str, row) -> dict:
    cursor.execute("""
        SELECT
            CT.MASP, CT.TENSP_TAI_THOI_DIEM_DAT, CT.DONGIA, CT.VAT,
            CT.SOLUONG, CAST(CT.DONGIA * CT.SOLUONG - CT.TIEN_GIAM AS DECIMAL(15,2)) AS THANH_TIEN,
            S.ISBN, S.NAMXB, NXB.TENNXB,
            (SELECT STRING_AGG(TG.TENTG, N', ')
             FROM dbo.THUOC_TG TTG
             INNER JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
             WHERE TTG.MASP = CT.MASP) AS AUTHORS,
            (SELECT STRING_AGG(TL.TENTL, N', ')
             FROM dbo.THUOC_TL TTL
             INNER JOIN dbo.THE_LOAI TL ON TL.MATL = TTL.MATL
             WHERE TTL.MASP = CT.MASP) AS GENRES,
            TH.TENTH, TH.XUATXU, SPK.NGAYSX,
            SP.MO_TA_NGAN, SP.MO_TA_CHI_TIET, A.URL_ANH
        FROM dbo.CHI_TIET_DON_HANG_ONLINE CT
        LEFT JOIN dbo.SACH S ON S.MASP = CT.MASP
        LEFT JOIN dbo.NHA_XUAT_BAN NXB ON NXB.MANXB = S.MANXB
        LEFT JOIN dbo.SAN_PHAM_KHAC SPK ON SPK.MASP = CT.MASP
        LEFT JOIN dbo.THUONG_HIEU TH ON TH.MATH = SPK.MATH
        LEFT JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
        OUTER APPLY (
            SELECT TOP (1) URL_ANH
            FROM dbo.ANH_SAN_PHAM
            WHERE MASP = CT.MASP
            ORDER BY LA_ANH_DAI_DIEN DESC, THUTU, MAANH
        ) A
        WHERE CT.MADH = ? ORDER BY CT.MASP;
    """, order_code)
    items = [{
        "product_code": x[0], "name": x[1], "unit_price": x[2],
        "vat": x[3], "quantity": x[4], "line_total": x[5],
        "isbn": x[6], "publication_year": x[7], "publisher": x[8],
        "authors": x[9], "genre_names": x[10], "brand": x[11],
        "brand_origin": x[12], "manufactured_at": x[13],
        "short_description": x[14], "description": x[15], "image_url": x[16],
    } for x in cursor.fetchall()]

    cursor.execute("""
        SELECT TRANGTHAI_CU, TRANGTHAI_MOI, NGUON_CAP_NHAT,
               NGUOI_CAP_NHAT, GHICHU, NGAYCAPNHAT
        FROM dbo.LICH_SU_DON_HANG
        WHERE MADH = ?
        ORDER BY NGAYCAPNHAT, MALICH_SU;
    """, order_code)
    status_history = [{
        "previous_status": x[0], "status": x[1], "source": x[2],
        "updated_by": x[3], "note": x[4], "created_at": x[5],
    } for x in cursor.fetchall()]

    cursor.execute("""
        SELECT TOP (1) MAVD, DON_VI_VAN_CHUYEN, MA_VAN_DON,
               URL_TRA_CUU, TRANGTHAI, NGAY_GIAO_THANH_CONG
        FROM dbo.VAN_DON
        WHERE MADH = ?
        ORDER BY NGAYTAO DESC, MAVD DESC;
    """, order_code)
    delivery = cursor.fetchone()
    tracking = None
    if delivery:
        cursor.execute("""
            SELECT TRANGTHAI, MO_TA, DIEM_CAP_NHAT, NGAYCAPNHAT
            FROM dbo.LICH_SU_VAN_DON
            WHERE MAVD = ?
            ORDER BY NGAYCAPNHAT, MALICH_VD;
        """, int(delivery[0]))
        tracking_history = [{
            "status": x[0], "description": x[1],
            "location": x[2], "created_at": x[3],
        } for x in cursor.fetchall()]
        tracking = {
            "carrier": delivery[1],
            "tracking_code": delivery[2],
            "tracking_url": _safe_tracking_url(delivery[3]),
            "status": delivery[4],
            "delivered_at": delivery[5],
            "history": tracking_history,
        }

    return {
        "order_code": row[0], "created_at": row[2],
        "status": row[3], "payment_status": row[4],
        "subtotal": row[5], "discount": row[6],
        "shipping_fee": row[7], "total": row[8],
        "receiver": {
            "name": row[9], "phone": row[10], "province": row[11],
            "district": row[12], "ward": row[13], "address": row[14],
            "province_code": None,
            "commune_code": None,
            "postal_code": str(row[19]).strip() if row[19] else None,
            "commune": row[13],
            "requires_update": False,
        },
        "note": row[15], "payment_method": row[16],
        "items": items, "status_history": status_history,
        "tracking": tracking,
    }


@router.post("/orders/lookup")
def lookup_store_order(
    payload: OrderLookup,
    request: Request,
    session: dict = Depends(require_store_mutation),
    connection=Depends(get_online_db),
):
    store = request.app.state.store_sessions
    client_ip = request.client.host if request.client else "unknown"
    try:
        blocked = store.consume_lookup_attempt(
            payload.order_code, payload.receiver_phone, client_ip
        )
    except Exception as exc:
        logger.exception("Không thể kiểm tra giới hạn tra cứu đơn hàng")
        raise HTTPException(status_code=503, detail="Chức năng tra cứu đơn tạm thời chưa sẵn sàng.") from exc
    if blocked:
        raise HTTPException(
            status_code=429,
            detail="Bạn đã tra cứu quá nhiều lần. Vui lòng thử lại sau 15 phút.",
            headers={"Retry-After": "900"},
        )
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT D.MADH, D.MAKH, D.NGAYDAT, D.TRANGTHAI,
                   D.TRANGTHAI_THANH_TOAN, T.TIEN_HANG, T.TIEN_GIAM,
                   D.PHI_VAN_CHUYEN, T.TONG_THANH_TOAN,
                   D.TEN_NGUOI_NHAN, D.SDT_NGUOI_NHAN, D.TINH_THANH,
                   CAST(NULL AS NVARCHAR(100)) AS QUAN_HUYEN, D.PHUONG_XA, D.DIA_CHI_GIAO_HANG,
                   D.GHICHU, P.PHUONG_THUC,
                   CAST(NULL AS CHAR(2)) AS MA_TINH, CAST(NULL AS CHAR(5)) AS MA_XA, D.MA_BUU_CHINH
            FROM dbo.DON_HANG_ONLINE D
            LEFT JOIN dbo.vw_TongTienDonHangOnline T ON T.MADH = D.MADH
            OUTER APPLY (
                SELECT TOP (1) PHUONG_THUC
                FROM dbo.GIAO_DICH_THANH_TOAN
                WHERE MADH = D.MADH
                ORDER BY MATT DESC
            ) P
            WHERE D.MADH = ? AND D.SDT_NGUOI_NHAN = ?;
        """, payload.order_code.strip(), payload.receiver_phone.strip())
        row = cursor.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng hoặc số điện thoại không chính xác.")
        return {"item": _store_order_detail_payload(cursor, payload.order_code.strip(), row)}
    finally:
        cursor.close()


@router.post("/orders/{order_code}/cancel")
def cancel_customer_order(
    order_code: str,
    session: dict = Depends(require_store_mutation),
    connection=Depends(get_online_db),
):
    customer_code = _require_customer_code(session)
    cursor = connection.cursor()
    try:
        cursor.execute(
            "EXEC dbo.sp_HuyDonHangOnline_KhachHang @MADH = ?, @MAKH = ?;",
            order_code,
            customer_code,
        )
        result = cursor.fetchone()
        if result is None:
            connection.rollback()
            raise HTTPException(status_code=409, detail="Không nhận được kết quả hủy đơn hàng.")

        result_code = str(result[0])
        previous_status = str(result[1]) if result[1] is not None else None
        if result_code == "NOT_FOUND":
            connection.rollback()
            raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
        if result_code == "BUSY":
            connection.rollback()
            raise HTTPException(status_code=409, detail="Kho đang xử lý giao dịch khác. Vui lòng thử lại.")
        if result_code == "NOT_CANCELLABLE":
            connection.rollback()
            raise HTTPException(
                status_code=409,
                detail=(
                    "Chỉ có thể tự hủy đơn COD đang chờ xác nhận hoặc đã xác nhận "
                    "khi kho chưa bắt đầu chuẩn bị."
                ),
            )
        if result_code != "CANCELLED":
            connection.rollback()
            raise HTTPException(status_code=409, detail="Trạng thái đơn hàng không cho phép tự hủy.")

        connection.commit()
        return {
            "cancelled": True,
            "order_code": order_code,
            "previous_status": previous_status,
            "status": "DA_HUY",
            "payment_status": "THAT_BAI",
        }
    except HTTPException:
        connection.rollback()
        raise
    except Exception as exc:
        connection.rollback()
        logger.exception("Khách hàng %s không thể hủy đơn %s", customer_code, order_code)
        raise HTTPException(status_code=500, detail="Không thể hủy đơn hàng. Vui lòng thử lại.") from exc
    finally:
        cursor.close()


@router.post("/orders/{order_code}/complete")
def complete_customer_order(
    order_code: str,
    session: dict = Depends(require_store_mutation),
    connection=Depends(get_online_db),
):
    customer_code = _require_customer_code(session)
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT TRANGTHAI
            FROM dbo.DON_HANG_ONLINE WITH (UPDLOCK, HOLDLOCK)
            WHERE MADH = ? AND MAKH = ?;
        """, order_code, customer_code)
        order = cursor.fetchone()
        if order is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")

        current_status = str(order[0])
        if current_status == "DA_HOAN_TAT":
            connection.commit()
            return {
                "completed": True,
                "already_completed": True,
                "order_code": order_code,
                "status": "DA_HOAN_TAT",
            }
        if current_status != "DA_GIAO":
            raise HTTPException(
                status_code=409,
                detail="Chỉ có thể hoàn tất đơn sau khi vận đơn xác nhận giao thành công.",
            )

        cursor.execute("""
            SELECT TOP (1) MAVD
            FROM dbo.VAN_DON WITH (UPDLOCK, HOLDLOCK)
            WHERE MADH = ?
              AND TRANGTHAI = 'GIAO_THANH_CONG'
              AND NGAY_GIAO_THANH_CONG IS NOT NULL
            ORDER BY NGAY_GIAO_THANH_CONG DESC, MAVD DESC;
        """, order_code)
        if cursor.fetchone() is None:
            raise HTTPException(
                status_code=409,
                detail="Đơn hàng chưa có vận đơn xác nhận giao thành công.",
            )

        cursor.execute("""
            UPDATE dbo.DON_HANG_ONLINE
            SET TRANGTHAI = 'DA_HOAN_TAT',
                NGAYCAPNHAT = SYSUTCDATETIME()
            WHERE MADH = ? AND MAKH = ? AND TRANGTHAI = 'DA_GIAO';
        """, order_code, customer_code)
        if cursor.rowcount != 1:
            raise HTTPException(
                status_code=409,
                detail="Đơn hàng vừa được cập nhật. Vui lòng tải lại trạng thái đơn.",
            )

        cursor.execute("""
            INSERT INTO dbo.LICH_SU_DON_HANG
                (MADH, TRANGTHAI_CU, TRANGTHAI_MOI,
                 NGUON_CAP_NHAT, NGUOI_CAP_NHAT, GHICHU)
            VALUES (?, 'DA_GIAO', 'DA_HOAN_TAT', 'KHACH_HANG', ?,
                    N'Khách hàng xác nhận đã nhận hàng và hoàn tất đơn.');
        """, order_code, customer_code)
        connection.commit()
        return {
            "completed": True,
            "already_completed": False,
            "order_code": order_code,
            "status": "DA_HOAN_TAT",
        }
    except HTTPException:
        connection.rollback()
        raise
    except Exception as exc:
        connection.rollback()
        logger.exception("Khách hàng %s không thể hoàn tất đơn %s", customer_code, order_code)
        raise HTTPException(status_code=500, detail="Không thể hoàn tất đơn hàng. Vui lòng thử lại.") from exc
    finally:
        cursor.close()


@router.get("/orders/{order_code}")
def get_store_order(
    order_code: str,
    session: dict = Depends(get_store_session),
    connection=Depends(get_online_db),
):
    cursor = connection.cursor()
    try:
        session_hash = hash_session_key(session["session_id"])
        cursor.execute("""
            SELECT D.MADH, D.MAKH, D.NGAYDAT, D.TRANGTHAI,
                   D.TRANGTHAI_THANH_TOAN, T.TIEN_HANG, T.TIEN_GIAM,
                   D.PHI_VAN_CHUYEN, T.TONG_THANH_TOAN,
                   D.TEN_NGUOI_NHAN, D.SDT_NGUOI_NHAN, D.TINH_THANH,
                   CAST(NULL AS NVARCHAR(100)) AS QUAN_HUYEN, D.PHUONG_XA, D.DIA_CHI_GIAO_HANG,
                   D.GHICHU, P.PHUONG_THUC,
                   CAST(NULL AS CHAR(2)) AS MA_TINH, CAST(NULL AS CHAR(5)) AS MA_XA, D.MA_BUU_CHINH
            FROM dbo.DON_HANG_ONLINE D
            LEFT JOIN dbo.vw_TongTienDonHangOnline T ON T.MADH = D.MADH
            OUTER APPLY (
                SELECT TOP (1) PHUONG_THUC
                FROM dbo.GIAO_DICH_THANH_TOAN
                WHERE MADH = D.MADH
                ORDER BY MATT DESC
            ) P
            WHERE D.MADH = ?
              AND (
                  (? IS NOT NULL AND D.MAKH = ?)
                  OR D.SESSION_KEY = ?
              );
        """, order_code, session.get("customer_code"), session.get("customer_code"), session_hash)
        row = cursor.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
        return _store_order_detail_payload(cursor, order_code, row)
    finally:
        cursor.close()


def _process_vnpay_ipn(connection, params: dict[str, str]) -> tuple[str, str]:
    try:
        cfg = vnpay_configuration()
    except VnpayConfigurationError:
        return "99", "Payment gateway is not configured"
    if not verify_response(params, cfg["secret"]):
        return "97", "Invalid signature"
    if params.get("vnp_TmnCode") != cfg["tmn_code"]:
        return "97", "Invalid terminal code"
    try:
        payment_id = int(params.get("vnp_TxnRef", ""))
        amount_minor = int(params.get("vnp_Amount", ""))
    except (TypeError, ValueError):
        return "01", "Order not found"

    cursor = connection.cursor()
    try:
        # Use the same transaction-scoped lock as checkout so that reservation
        # validation and a new checkout cannot race with one another.
        cursor.execute("""
            DECLARE @lock_result INT;
            EXEC @lock_result = sys.sp_getapplock
                @Resource = N'BookHubOnline:StockReservation',
                @LockMode = 'Exclusive',
                @LockOwner = 'Transaction',
                @LockTimeout = 10000;
            SELECT @lock_result;
        """)
        lock_row = cursor.fetchone()
        if lock_row is None or int(lock_row[0]) < 0:
            connection.rollback()
            return "99", "Stock reservation is busy"

        cursor.execute("""
            SELECT MATT, MADH, SOTIEN, TRANGTHAI, PHUONG_THUC
            FROM dbo.GIAO_DICH_THANH_TOAN WITH (UPDLOCK, HOLDLOCK)
            WHERE MATT = ?;
        """, payment_id)
        payment = cursor.fetchone()
        if payment is None or str(payment[4]).upper() != "VNPAY":
            connection.rollback()
            return "01", "Order not found"
        expected_info = f"Thanh toan don hang {payment[1]}"
        if params.get("vnp_OrderInfo") != expected_info:
            connection.rollback()
            return "01", "Order information mismatch"
        expected_minor = int((Decimal(str(payment[2])) * 100).to_integral_value())
        if amount_minor != expected_minor:
            connection.rollback()
            return "04", "Invalid amount"
        success = (
            params.get("vnp_ResponseCode") == "00"
            and params.get("vnp_TransactionStatus") == "00"
        )
        payment_status = str(payment[3]).upper()
        if payment_status not in {"CHO_THANH_TOAN", "HET_HAN"}:
            connection.rollback()
            return "02", "Order already confirmed"

        cursor.execute("""
            SELECT TRANGTHAI, TRANGTHAI_THANH_TOAN
            FROM dbo.DON_HANG_ONLINE WITH (UPDLOCK, HOLDLOCK)
            WHERE MADH = ?;
        """, payment[1])
        order = cursor.fetchone()
        if order is None:
            connection.rollback()
            return "01", "Order not found"
        gateway_transaction = str(params.get("vnp_TransactionNo") or "")[:150] or None

        if success:
            # Expire this order's stale reservation rows before validating that
            # every ordered product still has its full, unexpired reservation.
            cursor.execute("""
                UPDATE dbo.GIU_HANG_DON_HANG
                SET TRANGTHAI = 'HET_HAN',
                    NGAYCAPNHAT = SYSUTCDATETIME()
                WHERE MADH = ?
                  AND TRANGTHAI = 'DANG_GIU'
                  AND HAN_GIU <= SYSUTCDATETIME();
            """, payment[1])
            cursor.execute("""
                SELECT COUNT_BIG(*),
                       SUM(CASE
                           WHEN GH.MASP IS NULL OR GH.SOLUONG_GIU <> CT.SOLUONG
                           THEN 1 ELSE 0
                       END)
                FROM dbo.CHI_TIET_DON_HANG_ONLINE CT
                LEFT JOIN dbo.GIU_HANG_DON_HANG GH WITH (UPDLOCK, HOLDLOCK)
                    ON GH.MADH = CT.MADH
                   AND GH.MASP = CT.MASP
                   AND GH.TRANGTHAI = 'DANG_GIU'
                   AND GH.HAN_GIU > SYSUTCDATETIME()
                WHERE CT.MADH = ?;
            """, payment[1])
            hold_check = cursor.fetchone()
            reservation_valid = (
                order[0] == "CHO_XAC_NHAN"
                and order[1] == "CHO_THANH_TOAN"
                and hold_check is not None
                and int(hold_check[0] or 0) > 0
                and int(hold_check[1] or 0) == 0
            )

            if not reservation_valid:
                # VNPay has collected the money, but this order can no longer
                # be fulfilled from a complete, valid reservation. Keep the
                # capture visible as awaiting refund; never mark it as paid.
                cursor.execute("""
                    UPDATE dbo.GIAO_DICH_THANH_TOAN
                    SET TRANGTHAI = 'CHO_HOAN_TIEN',
                        MA_GIAO_DICH_NCC = ?,
                        NGAYCAPNHAT = SYSUTCDATETIME()
                    WHERE MATT = ? AND TRANGTHAI IN ('CHO_THANH_TOAN', 'HET_HAN');
                """, gateway_transaction, payment_id)
                cursor.execute("""
                    UPDATE dbo.GIU_HANG_DON_HANG
                    SET TRANGTHAI = 'DA_GIAI_PHONG',
                        NGAYCAPNHAT = SYSUTCDATETIME()
                    WHERE MADH = ? AND TRANGTHAI = 'DANG_GIU';
                """, payment[1])
                if order[0] in ("CHO_XAC_NHAN", "DA_XAC_NHAN", "DANG_CHUAN_BI"):
                    cursor.execute("""
                        UPDATE dbo.DON_HANG_ONLINE
                        SET TRANGTHAI = 'DA_HUY',
                            TRANGTHAI_THANH_TOAN = 'CHO_HOAN_TIEN',
                            NGAYCAPNHAT = SYSUTCDATETIME()
                        WHERE MADH = ?;
                    """, payment[1])
                    cursor.execute("""
                        INSERT INTO dbo.LICH_SU_DON_HANG
                            (MADH, TRANGTHAI_CU, TRANGTHAI_MOI,
                             NGUON_CAP_NHAT, NGUOI_CAP_NHAT, GHICHU)
                        VALUES (?, ?, 'DA_HUY', 'HE_THONG', N'VNPAY',
                                N'VNPay đã thu tiền nhưng giữ hàng hết hạn hoặc không còn đủ; giao dịch được chuyển sang chờ hoàn tiền.');
                    """, payment[1], order[0])
                else:
                    cursor.execute("""
                        UPDATE dbo.DON_HANG_ONLINE
                        SET TRANGTHAI_THANH_TOAN = 'CHO_HOAN_TIEN',
                            NGAYCAPNHAT = SYSUTCDATETIME()
                        WHERE MADH = ?;
                    """, payment[1])
                connection.commit()
                logger.warning(
                    "VNPay payment captured after reservation became invalid; refund review required payment_id=%s order_code=%s",
                    payment_id, payment[1],
                )
                return "00", "Payment received; refund review required"

            cursor.execute("""
                UPDATE dbo.GIAO_DICH_THANH_TOAN
                SET TRANGTHAI = 'THANH_CONG',
                    MA_GIAO_DICH_NCC = ?,
                    NGAYCAPNHAT = SYSUTCDATETIME()
                WHERE MATT = ? AND TRANGTHAI IN ('CHO_THANH_TOAN', 'HET_HAN');
            """, gateway_transaction, payment_id)
            cursor.execute("""
                UPDATE dbo.DON_HANG_ONLINE
                SET TRANGTHAI_THANH_TOAN = 'THANH_CONG',
                    NGAYCAPNHAT = SYSUTCDATETIME()
                WHERE MADH = ?;
            """, payment[1])
            cursor.execute("""
                UPDATE dbo.GIU_HANG_DON_HANG
                SET HAN_GIU = DATEADD(hour, 48, SYSUTCDATETIME()),
                    NGAYCAPNHAT = SYSUTCDATETIME()
                WHERE MADH = ? AND TRANGTHAI = 'DANG_GIU';
            """, payment[1])
        else:
            cursor.execute("""
                UPDATE dbo.GIAO_DICH_THANH_TOAN
                SET TRANGTHAI = 'THAT_BAI',
                    MA_GIAO_DICH_NCC = ?,
                    NGAYCAPNHAT = SYSUTCDATETIME()
                WHERE MATT = ? AND TRANGTHAI IN ('CHO_THANH_TOAN', 'HET_HAN');
            """, gateway_transaction, payment_id)
            cursor.execute("""
                UPDATE dbo.DON_HANG_ONLINE
                SET TRANGTHAI_THANH_TOAN = 'THAT_BAI',
                    TRANGTHAI = 'DA_HUY',
                    NGAYCAPNHAT = SYSUTCDATETIME()
                WHERE MADH = ? AND TRANGTHAI_THANH_TOAN <> 'THANH_CONG';
            """, payment[1])
            cursor.execute("""
                UPDATE dbo.GIU_HANG_DON_HANG
                SET TRANGTHAI = 'DA_GIAI_PHONG',
                    NGAYCAPNHAT = SYSUTCDATETIME()
                WHERE MADH = ? AND TRANGTHAI = 'DANG_GIU';
            """, payment[1])
            if order[0] != "DA_HUY":
                cursor.execute("""
                    INSERT INTO dbo.LICH_SU_DON_HANG
                        (MADH, TRANGTHAI_CU, TRANGTHAI_MOI,
                         NGUON_CAP_NHAT, NGUOI_CAP_NHAT, GHICHU)
                    VALUES (?, ?, 'DA_HUY', 'HE_THONG', N'VNPAY',
                            N'Thanh toán trực tuyến không thành công; hàng đã được giải phóng.');
                """, payment[1], order[0])

        connection.commit()
        return "00", "Confirm Success"
    except Exception:
        connection.rollback()
        logger.exception("Không thể ghi nhận IPN VNPay")
        return "99", "Unknown error"
    finally:
        cursor.close()

@router.get("/payments/{transaction_ref}")
def get_customer_payment_status(
    transaction_ref: int,
    session: dict = Depends(get_store_session),
    connection=Depends(get_online_db),
):
    """Return the server-confirmed payment status for the signed VNPay return."""
    customer_code = session.get("customer_code")
    session_hash = hash_session_key(session["session_id"])
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT P.MATT, P.MADH, P.PHUONG_THUC, P.TRANGTHAI,
                   D.TRANGTHAI_THANH_TOAN
            FROM dbo.GIAO_DICH_THANH_TOAN P
            INNER JOIN dbo.DON_HANG_ONLINE D ON D.MADH = P.MADH
            WHERE P.MATT = ?
              AND ((? IS NOT NULL AND D.MAKH = ?) OR D.SESSION_KEY = ?);
        """, transaction_ref, customer_code, customer_code, session_hash)
        row = cursor.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy giao dịch thanh toán.")
        if str(row[2]).upper() != "VNPAY":
            raise HTTPException(status_code=404, detail="Giao dịch không thuộc VNPay.")
        status_map = {
            "THANH_CONG": "success",
            "THAT_BAI": "failed",
            "HET_HAN": "expired",
            "CHO_THANH_TOAN": "processing",
            "CHO_HOAN_TIEN": "processing",
            "DA_HOAN_TIEN": "refunded",
        }
        return {
            "transaction_ref": row[0],
            "order_code": row[1],
            "status": status_map.get(str(row[3]).upper(), "processing"),
            "payment_status": row[4],
        }
    finally:
        cursor.close()


@router.get("/payments/vnpay/ipn")
def vnpay_ipn(request: Request, connection=Depends(get_online_db)):
    params = {key: value for key, value in request.query_params.items()}
    response_code, message = _process_vnpay_ipn(connection, params)

    transaction_ref = str(params.get("vnp_TxnRef") or "").strip()
    if not re.fullmatch(r"\d{1,20}", transaction_ref):
        transaction_ref = "invalid"
    gateway_response = str(params.get("vnp_ResponseCode") or "missing")
    transaction_status = str(params.get("vnp_TransactionStatus") or "missing")
    log = logger.info if response_code in {"00", "02"} else logger.warning
    log(
        "VNPay IPN callback transaction_ref=%s response_code=%s "
        "transaction_status=%s result_code=%s message=%s",
        transaction_ref,
        gateway_response[:8],
        transaction_status[:8],
        response_code,
        message,
    )
    return {"RspCode": response_code, "Message": message}


@router.get("/payments/vnpay/return")
def vnpay_return(request: Request):
    params = {key: value for key, value in request.query_params.items()}
    cfg = None
    try:
        cfg = vnpay_configuration()
        valid = (
            verify_response(params, cfg["secret"])
            and params.get("vnp_TmnCode") == cfg["tmn_code"]
        )
    except VnpayConfigurationError:
        valid = False

    transaction_ref = str(params.get("vnp_TxnRef") or "").strip()
    response_code = str(params.get("vnp_ResponseCode") or "").strip()
    transaction_status = str(params.get("vnp_TransactionStatus") or "").strip()

    # Return is a browser notification. It may tell the customer VNPay's result,
    # but only the independently verified IPN is allowed to update SQL payment state.
    if not valid or not transaction_ref.isdigit():
        status = "invalid"
    elif response_code == "00" and transaction_status == "00":
        status = "success"
    else:
        status = "failed"

    logger.info(
        "VNPay browser Return received transaction_ref=%s signature_valid=%s response_code=%s transaction_status=%s",
        transaction_ref or "missing", bool(valid), response_code or "missing",
        transaction_status or "missing",
    )

    frontend = os.getenv("BOOKSTORE_STOREFRONT_URL", "").strip().rstrip("/")
    if not frontend.startswith(("https://", "http://")):
        logger.error("VNPay Return received but BOOKSTORE_STOREFRONT_URL is invalid")
        return {
            "received": True,
            "verified": bool(valid),
            "status": status,
            "transaction_ref": transaction_ref or None,
            "message": "Đã nhận Return từ VNPay. Hãy kiểm tra trạng thái đơn hàng trong tài khoản.",
        }
    query = urlencode({"payment": status, "transaction": transaction_ref})
    return RedirectResponse(f"{frontend}/payment-result?{query}", status_code=302)
