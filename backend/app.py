"""FastAPI entry point cho Nhà sách Lạc Việt."""

from __future__ import annotations

import logging
import os
import secrets
import time
import uuid
from dataclasses import dataclass
from typing import Generator

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from backend.session_store import SessionStore
from backend.online_time import as_vietnam_time
from backend.operational_logging import configure_file_log
from backend.settings import Settings
from backend.http_utils import secure_cookie_for_request
from backend.sql_identity import IdentityError, connect_as_sql_login, read_sql_principal

logger = logging.getLogger("bookstore.web")

_VALIDATION_FIELD_LABELS = {
    "username": "Tài khoản",
    "employee_code": "Mã nhân viên",
    "employee_name": "Họ và tên",
    "full_name": "Họ và tên",
    "name": "Tên",
    "email": "Email",
    "phone": "Số điện thoại",
    "password": "Mật khẩu",
    "current_password": "Mật khẩu hiện tại",
    "new_password": "Mật khẩu mới",
    "confirm_password": "Xác nhận mật khẩu",
    "token": "Liên kết xác nhận",
    "quantity": "Số lượng",
    "product_code": "Mã sản phẩm",
    "supplier_code": "Mã nhà cung cấp",
    "promotion_code": "Mã khuyến mãi",
    "voucher_code": "Mã khuyến mãi",
    "per_account_limit": "Lượt mỗi tài khoản",
    "usage_limit": "Tổng số lượt dùng",
    "minimum_quantity": "Số lượng tối thiểu",
    "minimum_subtotal": "Giá trị đơn tối thiểu",
    "budget": "Ngân sách chương trình",
    "max_discount": "Mức giảm tối đa",
    "require_bundle": "Điều kiện mua đủ bộ",
    "is_public": "Hiển thị trong kho voucher",
    "invoice_code": "Mã hóa đơn",
    "order_code": "Mã đơn hàng",
    "receiver_name": "Tên người nhận",
    "receiver_phone": "Số điện thoại người nhận",
    "receiver_email": "Email người nhận",
    "province_id": "Tỉnh/thành phố",
    "ward_id": "Phường/xã",
    "address_detail": "Địa chỉ chi tiết",
    "payment_method": "Phương thức thanh toán",
    "start_date": "Ngày bắt đầu",
    "end_date": "Ngày kết thúc",
    "from_date": "Từ ngày",
    "to_date": "Đến ngày",
    "date": "Ngày",
    "status": "Trạng thái",
    "role": "Vai trò",
    "price": "Đơn giá",
    "amount": "Số tiền",
    "cash": "Tiền khách đưa",
    "discount_rate": "Tỷ lệ giảm giá",
    "shipping_fee": "Phí vận chuyển",
    "ma": "Mã",
    "manv": "Mã nhân viên",
    "tennv": "Họ tên nhân viên",
    "sdt": "Số điện thoại",
    "diachi": "Địa chỉ",
    "mst": "Mã số thuế",
    "mancc": "Mã nhà cung cấp",
    "tenncc": "Tên nhà cung cấp",
    "masp": "Mã sản phẩm",
    "tensp": "Tên sản phẩm",
    "loai": "Loại sản phẩm",
    "dvt": "Đơn vị tính",
    "gianhap": "Giá nhập",
    "giaban": "Giá bán",
    "slton": "Số lượng tồn",
    "vat": "Thuế VAT",
    "barcode": "Mã vạch",
    "isbn": "ISBN",
    "namxb": "Năm xuất bản",
    "manxb": "Nhà xuất bản",
    "math": "Thương hiệu",
    "makm": "Mã khuyến mãi",
    "tenkm": "Tên khuyến mãi",
    "tylegiam": "Tỷ lệ giảm giá",
    "ngaybd": "Ngày bắt đầu",
    "ngaykt": "Ngày kết thúc",
    "mahd": "Mã hóa đơn",
    "mahd_goc": "Mã hóa đơn gốc",
    "mapn": "Mã phiếu nhập",
    "mapdt": "Mã phiếu đổi trả",
    "ngaylap": "Ngày lập",
    "maca": "Mã ca",
    "soca": "Số ca",
    "tgmo": "Giờ mở ca",
    "tgdong": "Giờ đóng ca",
    "tien_dau_ca": "Tiền đầu ca",
    "tien_cuoi_ca": "Tiền cuối ca",
    "receiver_address": "Địa chỉ nhận hàng",
    "address": "Địa chỉ",
    "ward": "Phường/xã",
    "district": "Quận/huyện",
    "province": "Tỉnh/thành phố",
    "carrier_name": "Đơn vị vận chuyển",
    "tracking_code": "Mã vận đơn",
    "tracking_url": "Đường dẫn tra cứu",
    "reason": "Lý do",
    "condition": "Tình trạng sản phẩm",
    "action": "Hình thức xử lý",
    "books": "Danh sách bình chọn",
    "alt": "Mô tả ảnh",
    "image_url": "Đường dẫn ảnh",
}

_VALIDATION_LOCATION_MARKERS = {"body", "query", "path", "header", "cookie"}


def _format_request_validation_errors(errors: list[dict]) -> str:
    """Convert FastAPI/Pydantic validation arrays into actionable Vietnamese text."""
    messages: list[str] = []
    for error in errors[:6]:
        location = error.get("loc") or ()
        field = next(
            (
                str(part)
                for part in reversed(location)
                if isinstance(part, str) and part not in _VALIDATION_LOCATION_MARKERS
            ),
            "",
        )
        label = _VALIDATION_FIELD_LABELS.get(
            field,
            field.replace("_", " ").capitalize() if field else "",
        )
        error_type = str(error.get("type") or "")
        context = error.get("ctx") if isinstance(error.get("ctx"), dict) else {}

        if error_type == "missing":
            explanation = "là thông tin bắt buộc."
        elif error_type == "string_too_short":
            minimum = context.get("min_length")
            explanation = f"phải có ít nhất {minimum} ký tự." if minimum is not None else "quá ngắn."
        elif error_type == "string_too_long":
            maximum = context.get("max_length")
            explanation = f"không được vượt quá {maximum} ký tự." if maximum is not None else "quá dài."
        elif error_type == "string_pattern_mismatch":
            if field in {"phone", "receiver_phone"}:
                explanation = "phải gồm 9–15 chữ số và có thể bắt đầu bằng dấu +."
            elif field in {"email", "receiver_email"}:
                explanation = "chưa đúng định dạng. Ví dụ: ten@example.com."
            elif field == "province_id":
                explanation = "chưa đúng mã tỉnh/thành phố."
            elif field == "ward_id":
                explanation = "chưa đúng mã phường/xã."
            else:
                explanation = "chưa đúng định dạng."
        elif error_type in {"greater_than", "greater_than_equal"}:
            bound = context.get("gt" if error_type == "greater_than" else "ge")
            explanation = f"phải {'lớn hơn' if error_type == 'greater_than' else 'lớn hơn hoặc bằng'} {bound}."
        elif error_type in {"less_than", "less_than_equal"}:
            bound = context.get("lt" if error_type == "less_than" else "le")
            explanation = f"phải {'nhỏ hơn' if error_type == 'less_than' else 'nhỏ hơn hoặc bằng'} {bound}."
        elif error_type in {"int_parsing", "int_type"}:
            explanation = "phải là số nguyên hợp lệ."
        elif error_type in {"float_parsing", "float_type"}:
            explanation = "phải là số hợp lệ."
        elif error_type == "bool_parsing":
            explanation = "có giá trị không hợp lệ."
        elif error_type == "extra_forbidden":
            explanation = "không được hỗ trợ. Hãy kiểm tra lại dữ liệu gửi lên."
        elif error_type == "json_invalid":
            explanation = "Dữ liệu gửi lên không đúng định dạng. Vui lòng tải lại trang và thử lại."
        elif error_type == "string_type":
            explanation = "phải là văn bản hợp lệ."
        elif error_type in {"model_type", "model_attributes_type", "dict_type"}:
            explanation = "có cấu trúc dữ liệu không hợp lệ."
        elif error_type == "literal_error":
            explanation = "có giá trị không được hỗ trợ."
        elif error_type == "value_error":
            explanation = str(error.get("msg") or "Thông tin không hợp lệ.")
            if explanation.casefold().startswith("value error,"):
                explanation = explanation.split(",", 1)[1].strip()
        else:
            explanation = "có giá trị không hợp lệ."

        if label and not explanation.startswith(label):
            messages.append(f"{label} {explanation}")
        else:
            messages.append(explanation)

    if not messages:
        return "Thông tin gửi lên chưa hợp lệ. Vui lòng kiểm tra lại các trường và thử lại."
    result = "Vui lòng kiểm tra lại thông tin: " + " ".join(messages)
    if len(errors) > 6:
        result += f" Còn {len(errors) - 6} lỗi khác cần kiểm tra."
    return result


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)
    confirm_password: str = Field(min_length=1, max_length=128)


@dataclass
class AuthenticatedContext:
    session_id: str
    session: dict
    db: object
    principal: dict


def _is_sql_authentication_error(error: Exception) -> bool:
    diagnostic = " ".join(str(part) for part in getattr(error, "args", ())).casefold()
    return any(marker in diagnostic for marker in ("18456", "18470", "18487", "18488", "28000", "login failed"))


def _check_csrf(request: Request, session: dict, settings: Settings) -> None:
    header_token = request.headers.get("X-CSRF-Token", "")
    cookie_token = request.cookies.get(settings.csrf_cookie_name, "")
    expected = str(session.get("csrf_token") or "")
    if not expected or not secrets.compare_digest(header_token, expected) or not secrets.compare_digest(cookie_token, expected):
        raise HTTPException(status_code=403, detail="Yêu cầu không hợp lệ (CSRF).")


def get_authenticated_context(request: Request) -> Generator[AuthenticatedContext, None, None]:
    settings: Settings = request.app.state.settings
    store: SessionStore = request.app.state.session_store
    session_id = request.cookies.get(settings.session_cookie_name)
    if not session_id:
        raise HTTPException(status_code=401, detail="Phiên đăng nhập đã hết hạn.")
    # Automatic report reads must not count as staff activity.
    background = request.method == "GET" and request.headers.get("X-Report-Refresh") == "1"
    session = store.load(session_id, touch=False) if background else store.load(session_id)
    if session is None:
        raise HTTPException(status_code=401, detail="Phiên đăng nhập đã hết hạn.")
    if request.method.upper() not in {"GET", "HEAD", "OPTIONS"}:
        _check_csrf(request, session, settings)

    db = None
    try:
        password = session["sql_password"]
        db = connect_as_sql_login(session["username"], password)
        principal = read_sql_principal(db, session["username"])
        if not background:
            store.update_principal(session_id, session, principal)
    except IdentityError as exc:
        store.revoke(session_id)
        if db is not None:
            db.close()
        raise HTTPException(status_code=401, detail="Phiên đăng nhập không còn hợp lệ hoặc quyền SQL Server đã thay đổi.") from exc
    except Exception as exc:
        if db is not None:
            db.close()
        if _is_sql_authentication_error(exc):
            store.revoke(session_id)
            raise HTTPException(status_code=401, detail="Tài khoản đã bị vô hiệu hóa hoặc phiên SQL không còn hợp lệ.") from exc
        logger.exception("Không thể xác thực lại SQL identity cho request")
        raise HTTPException(status_code=503, detail="Không thể xác thực với SQL Server lúc này.") from exc

    try:
        yield AuthenticatedContext(session_id, session, db, principal)
    finally:
        if db is not None:
            db.close()


def install_chat(app: FastAPI):
    from backend.routes.chat import ChatEvents, router
    app.state.chat_events = ChatEvents()
    app.include_router(router)


class AccessTiming:
    """Time the last ASGI body frame without buffering SSE or reading request data."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request_id = uuid.uuid4().hex
        start = time.perf_counter()
        status, headers_at, finished, size = 500, None, None, 0

        async def forward(event):
            nonlocal status, headers_at, finished, size
            if event["type"] == "http.response.start":
                status = event["status"]
                headers = [(k, v) for k, v in event.get("headers", []) if k.lower() != b"x-request-id"]
                event = {**event, "headers": [*headers, (b"x-request-id", request_id.encode("ascii"))]}
                headers_at = time.perf_counter()
            await send(event)
            if event["type"] == "http.response.body":
                size += len(event.get("body", b""))
                if not event.get("more_body", False):
                    finished = time.perf_counter()

        try:
            await self.app(scope, receive, forward)
        finally:
            end = finished or time.perf_counter()
            logging.getLogger("bookstore.access").info(
                "request_id=%s method=%s path=%s status=%s duration_ms=%.1f "
                "headers_ms=%.1f bytes=%d complete=%d server_error=%d",
                request_id, scope["method"], getattr(scope.get("route"), "path", "unmatched"),
                status, (end - start) * 1000, ((headers_at or end) - start) * 1000,
                size, finished is not None, status >= 500,
            )


def create_app(settings: Settings | None = None, session_store: SessionStore | None = None) -> FastAPI:
    app = FastAPI(title="Nhà sách Lạc Việt", version="1.0.0", description="API cho Nhà sách Lạc Việt.", docs_url="/api/docs", redoc_url="/api/redoc", openapi_url="/api/openapi.json")

    @app.exception_handler(RequestValidationError)
    async def request_validation_exception_handler(
        request: Request,
        exc: RequestValidationError,
    ):
        return JSONResponse(
            status_code=422,
            content={
                "code": "VALIDATION_ERROR",
                "detail": _format_request_validation_errors(exc.errors()),
            },
        )

    app.state.settings = settings or Settings.from_env()
    app.state.require_persistent_sessions = session_store is None
    # Employee sessions store an encrypted SQL password in SQL Server so each
    # request can reconnect under that employee's own SQL identity.
    from backend.online_database import connect_online_database
    from backend.online_security import StoreSessionStore
    app.state.online_db_factory = connect_online_database
    encryption_key = os.getenv("BOOKSTORE_SESSION_ENCRYPTION_KEY", "").strip()
    app.state.session_store = session_store or SessionStore(
        app.state.settings,
        connection_factory=connect_online_database if encryption_key else None,
        encryption_key=encryption_key or None,
    )
    app.state.store_sessions = StoreSessionStore(
        connection_factory=connect_online_database,
    )

    configure_file_log()
    if app.state.settings.allowed_origins:
        app.add_middleware(CORSMiddleware, allow_origins=list(app.state.settings.allowed_origins), allow_credentials=True, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"], allow_headers=["Content-Type", "X-CSRF-Token", "X-Chat-Customer", "Idempotency-Key", "X-Report-Refresh"])

    @app.get("/api/v1/health/live", tags=["health"])
    def liveness():
        return {"status": "ok"}

    @app.get("/api/v1/health/ready", tags=["health"])
    def readiness():
        # Explicitly injected in-memory stores are used by isolated unit tests.
        # The normal application path always requires persistent SQL sessions.
        if not app.state.require_persistent_sessions:
            return {
                "status": "ready",
                "session_store": "injected",
                "storefront_session_store": "injected",
            }
        if (
            not app.state.session_store.persistent
            or not app.state.store_sessions.persistent
        ):
            raise HTTPException(
                status_code=503,
                detail=(
                    "Kho phiên SQL Server chưa được cấu hình. "
                    "Kiểm tra bảng dbo.BOOKHUB_WEB_SESSION và BOOKSTORE_SESSION_ENCRYPTION_KEY."
                ),
            )
        try:
            app.state.session_store.ping()
            app.state.store_sessions.ping()
        except Exception as exc:
            logger.exception("BookHub readiness check failed")
            raise HTTPException(
                status_code=503,
                detail="Cơ sở dữ liệu hoặc kho phiên chưa sẵn sàng.",
            ) from exc
        return {
            "status": "ready",
            "session_store": "sqlserver",
            "storefront_session_store": "sqlserver",
        }

    app.add_middleware(AccessTiming)

    @app.post("/api/v1/auth/login", tags=["authentication"])
    def login(payload: LoginRequest, request: Request, response: Response):
        if app.state.require_persistent_sessions and not app.state.session_store.persistent:
            raise HTTPException(
                status_code=503,
                detail="Kho phiên nhân viên chưa sẵn sàng. Chạy start.ps1 để tạo khóa session và kiểm tra bảng dbo.BOOKHUB_WEB_SESSION.",
            )
        username = payload.username.strip()
        if not username:
            raise HTTPException(status_code=422, detail="Vui lòng nhập tài khoản.")

        db = None
        try:
            db = connect_as_sql_login(username, payload.password)
            principal = read_sql_principal(db, username)
            session_id, csrf_token, _ = app.state.session_store.create(
                principal["user"]["username"], payload.password, principal
            )
        except IdentityError as exc:
            raise HTTPException(status_code=403, detail="Tài khoản chưa được cấp quyền hoặc chưa có hồ sơ nhân viên.") from exc
        except HTTPException:
            raise
        except Exception as exc:
            if _is_sql_authentication_error(exc):
                raise HTTPException(status_code=401, detail="Tài khoản hoặc mật khẩu không chính xác.") from exc
            logger.exception("Lỗi khi tạo phiên đăng nhập SQL Server")
            raise HTTPException(status_code=503, detail="Không thể kết nối hoặc xác thực với SQL Server.") from exc
        finally:
            if db is not None:
                db.close()

        cookie_secure = secure_cookie_for_request(request)
        response.set_cookie(key=app.state.settings.session_cookie_name, value=session_id, max_age=app.state.settings.session_absolute_seconds, httponly=True, secure=cookie_secure, samesite="lax", path="/")
        response.set_cookie(key=app.state.settings.csrf_cookie_name, value=csrf_token, max_age=app.state.settings.session_absolute_seconds, httponly=False, secure=cookie_secure, samesite="lax", path="/")
        return {"authenticated": True, "user": principal["user"], "permissions": principal["permissions"], "csrf_header": "X-CSRF-Token", "csrf_cookie_name": app.state.settings.csrf_cookie_name}

    @app.get("/api/v1/auth/me", tags=["authentication"])
    def me(context: AuthenticatedContext = Depends(get_authenticated_context)):
        return {"authenticated": True, "user": context.principal["user"], "permissions": context.principal["permissions"], "csrf_cookie_name": app.state.settings.csrf_cookie_name}

    @app.get("/api/v1/system/time", tags=["system"])
    def system_time(request: Request, response: Response):
        session_id = request.cookies.get(app.state.settings.session_cookie_name)
        try:
            now = app.state.session_store.sql_time_for_session(session_id) if session_id else None
        except Exception as exc:
            logger.exception("Không thể đọc giờ hệ thống")
            raise HTTPException(status_code=503, detail="Không thể đồng bộ giờ hệ thống.") from exc
        if now is None:
            raise HTTPException(status_code=401, detail="Phiên đăng nhập đã hết hạn.")
        response.headers["Cache-Control"] = "no-store"
        return {"server_time": as_vietnam_time(now)}

    @app.post("/api/v1/auth/change-password", tags=["authentication"])
    def change_password(payload: ChangePasswordRequest, context: AuthenticatedContext = Depends(get_authenticated_context)):
        if payload.new_password != payload.confirm_password:
            raise HTTPException(status_code=422, detail="Mật khẩu mới xác nhận không khớp.")
        if payload.new_password == payload.current_password:
            raise HTTPException(status_code=422, detail="Mật khẩu mới phải khác mật khẩu hiện tại.")
        stored_password = context.session["sql_password"]
        if not secrets.compare_digest(payload.current_password, stored_password):
            raise HTTPException(status_code=401, detail="Mật khẩu hiện tại không chính xác.")

        try:
            context.db.change_password(payload.current_password, payload.new_password)
        except Exception as exc:
            logger.warning("SQL Server từ chối yêu cầu đổi mật khẩu của %s", context.principal["user"]["username"])
            raise HTTPException(status_code=400, detail="SQL Server không chấp nhận mật khẩu mới. Hãy kiểm tra chính sách mật khẩu.") from exc

        verification_db = None
        try:
            username = context.principal["user"]["username"]
            verification_db = connect_as_sql_login(username, payload.new_password)
            principal = read_sql_principal(verification_db, username)
            app.state.session_store.rotate_sql_password(context.session_id, context.session, payload.new_password, principal)
        except Exception as exc:
            app.state.session_store.revoke(context.session_id)
            logger.exception("Đổi mật khẩu SQL thành công nhưng không thể cập nhật session")
            raise HTTPException(status_code=503, detail="Mật khẩu SQL đã được thay đổi. Vui lòng đăng nhập lại bằng mật khẩu mới.") from exc
        finally:
            if verification_db is not None:
                verification_db.close()
        return {"changed": True, "message": "Đổi mật khẩu thành công."}

    @app.post("/api/v1/auth/logout", tags=["authentication"])
    def logout(request: Request, response: Response):
        settings = app.state.settings
        session_id = request.cookies.get(settings.session_cookie_name)
        if session_id:
            session = app.state.session_store.load(session_id)
            if session is not None:
                _check_csrf(request, session, settings)
            app.state.session_store.revoke(session_id)
        cookie_secure = secure_cookie_for_request(request)
        response.delete_cookie(settings.session_cookie_name, path="/", httponly=True, secure=cookie_secure, samesite="lax")
        response.delete_cookie(settings.csrf_cookie_name, path="/", httponly=False, secure=cookie_secure, samesite="lax")
        return {"authenticated": False}

    from backend.routes.customers import router as customers_router
    from backend.routes.catalogs import router as catalogs_router
    from backend.routes.products import router as products_router
    from backend.routes.product_drafts import ProductDrafts, router as product_drafts_router
    from backend.routes.overview import router as overview_router
    from backend.routes.suppliers import router as suppliers_router
    from backend.routes.stock_issues import router as stock_issues_router
    from backend.routes.issue_drafts import IssueDrafts, router as issue_drafts_router
    from backend.routes.imports import router as imports_router
    from backend.routes.import_drafts import ImportDrafts, router as import_drafts_router
    from backend.routes.invoices import router as invoices_router
    from backend.routes.invoice_drafts import InvoiceDrafts, router as invoice_drafts_router
    from backend.routes.scan_links import ScanLinks, router as scan_links_router
    from backend.routes.promotions import router as promotions_router
    from backend.routes.returns import router as returns_router
    from backend.routes.employees import router as employees_router
    from backend.routes.shifts import router as shifts_router
    from backend.routes.reports import router as reports_router
    from backend.routes.storefront import router as storefront_router
    from backend.routes.online_orders import router as online_orders_router
    from backend.routes.book_vote import create_router as create_book_vote_router
    app.include_router(products_router)
    app.state.product_drafts = ProductDrafts()
    app.include_router(product_drafts_router)
    app.include_router(overview_router)
    app.include_router(catalogs_router)
    app.include_router(customers_router)
    app.include_router(suppliers_router)
    app.include_router(imports_router)
    app.include_router(stock_issues_router)
    app.state.issue_drafts = IssueDrafts()
    app.include_router(issue_drafts_router)
    app.state.import_drafts = ImportDrafts()
    app.include_router(import_drafts_router)
    app.include_router(invoices_router)
    app.state.invoice_drafts = InvoiceDrafts()
    app.include_router(invoice_drafts_router)
    app.state.scan_links = ScanLinks()
    app.include_router(scan_links_router)
    app.include_router(promotions_router)
    app.include_router(returns_router)
    app.include_router(employees_router)
    app.include_router(shifts_router)
    app.include_router(reports_router)
    app.include_router(storefront_router)
    app.include_router(online_orders_router)
    app.include_router(create_book_vote_router(get_authenticated_context))
    install_chat(app)
    return app


app = create_app()
