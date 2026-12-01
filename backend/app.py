"""FastAPI entry point cho Hệ thống quản lý nhà sách."""

from __future__ import annotations

import logging
import secrets
from dataclasses import dataclass
from typing import Generator

import redis
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from redis.exceptions import RedisError

from backend.session_store import SessionConfigurationError, SessionStore, decrypt_sql_password
from backend.settings import Settings
from backend.sql_identity import IdentityError, connect_as_sql_login, read_sql_principal

logger = logging.getLogger("bookstore.web")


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


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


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
    try:
        session = store.load(session_id)
    except RedisError as exc:
        logger.exception("Không thể đọc session store")
        raise HTTPException(status_code=503, detail="Dịch vụ phiên đăng nhập tạm thời không khả dụng.") from exc
    if session is None:
        raise HTTPException(status_code=401, detail="Phiên đăng nhập đã hết hạn.")
    if request.method.upper() not in {"GET", "HEAD", "OPTIONS"}:
        _check_csrf(request, session, settings)

    db = None
    try:
        password = decrypt_sql_password(session["encrypted_sql_password"], settings.session_encryption_key)
        db = connect_as_sql_login(session["username"], password)
        principal = read_sql_principal(db, session["username"])
        store.update_principal(session_id, session, principal)
    except IdentityError as exc:
        try:
            store.revoke(session_id)
        except RedisError:
            logger.exception("Không thể thu hồi session không còn hợp lệ")
        if db is not None:
            db.close()
        raise HTTPException(status_code=401, detail="Phiên đăng nhập không còn hợp lệ hoặc quyền SQL Server đã thay đổi.") from exc
    except SessionConfigurationError as exc:
        try:
            store.revoke(session_id)
        except RedisError:
            logger.exception("Không thể thu hồi session lỗi cấu hình")
        if db is not None:
            db.close()
        raise HTTPException(status_code=401, detail="Phiên đăng nhập không hợp lệ.") from exc
    except Exception as exc:
        if db is not None:
            db.close()
        if _is_sql_authentication_error(exc):
            try:
                store.revoke(session_id)
            except RedisError:
                logger.exception("Không thể thu hồi session đã bị SQL Server từ chối")
            raise HTTPException(status_code=401, detail="Tài khoản đã bị vô hiệu hóa hoặc phiên SQL không còn hợp lệ.") from exc
        logger.exception("Không thể xác thực lại SQL identity cho request")
        raise HTTPException(status_code=503, detail="Không thể xác thực với SQL Server lúc này.") from exc

    try:
        yield AuthenticatedContext(session_id, session, db, principal)
    finally:
        if db is not None:
            db.close()


def create_app(settings: Settings | None = None, redis_client=None) -> FastAPI:
    app = FastAPI(title="Hệ thống quản lý nhà sách", version="1.0.0", description="API cho Hệ thống quản lý nhà sách.", docs_url="/api/docs", redoc_url="/api/redoc", openapi_url="/api/openapi.json")
    app.state.settings = settings or Settings.from_env()
    client = redis_client or redis.Redis.from_url(app.state.settings.redis_url, decode_responses=True)
    app.state.redis = client
    app.state.session_store = SessionStore(client, app.state.settings)
    if app.state.settings.allowed_origins:
        app.add_middleware(CORSMiddleware, allow_origins=list(app.state.settings.allowed_origins), allow_credentials=True, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"], allow_headers=["Content-Type", "X-CSRF-Token"])

    @app.get("/api/v1/health/live", tags=["health"])
    def liveness():
        return {"status": "ok"}

    @app.get("/api/v1/health/ready", tags=["health"])
    def readiness():
        try:
            app.state.redis.ping()
        except RedisError as exc:
            raise HTTPException(status_code=503, detail="Session store chưa sẵn sàng.") from exc
        return {"status": "ready"}

    @app.post("/api/v1/auth/login", tags=["authentication"])
    def login(payload: LoginRequest, request: Request, response: Response):
        username, ip = payload.username.strip(), _client_ip(request)
        if not username:
            raise HTTPException(status_code=422, detail="Vui lòng nhập tài khoản.")
        try:
            if app.state.session_store.is_login_rate_limited(username, ip):
                raise HTTPException(status_code=429, detail="Bạn đã đăng nhập sai quá nhiều lần. Vui lòng thử lại sau 60 giây.")
        except RedisError as exc:
            logger.exception("Session store không khả dụng khi đăng nhập")
            raise HTTPException(status_code=503, detail="Dịch vụ đăng nhập tạm thời không khả dụng.") from exc

        db = None
        try:
            db = connect_as_sql_login(username, payload.password)
            principal = read_sql_principal(db, username)
            session_id, csrf_token, _ = app.state.session_store.create(username, payload.password, principal)
            try:
                app.state.session_store.clear_login_failures(username, ip)
            except RedisError:
                logger.exception("Không thể xóa bộ đếm đăng nhập sai")
        except IdentityError as exc:
            raise HTTPException(status_code=403, detail="Tài khoản chưa được cấp quyền hoặc chưa có hồ sơ nhân viên.") from exc
        except SessionConfigurationError as exc:
            logger.exception("Cấu hình mã hóa session không hợp lệ")
            raise HTTPException(status_code=503, detail="Backend chưa được cấu hình khóa mã hóa phiên đăng nhập.") from exc
        except HTTPException:
            raise
        except RedisError as exc:
            logger.exception("Redis lỗi khi tạo session")
            raise HTTPException(status_code=503, detail="Không thể tạo phiên đăng nhập lúc này.") from exc
        except Exception as exc:
            if _is_sql_authentication_error(exc):
                try:
                    app.state.session_store.register_login_failure(username, ip)
                except RedisError:
                    logger.exception("Không thể ghi nhận lần đăng nhập thất bại")
                raise HTTPException(status_code=401, detail="Tài khoản hoặc mật khẩu không chính xác.") from exc
            logger.exception("Lỗi khi tạo phiên đăng nhập SQL Server")
            raise HTTPException(status_code=503, detail="Không thể kết nối hoặc xác thực với SQL Server.") from exc
        finally:
            if db is not None:
                db.close()

        response.set_cookie(key=app.state.settings.session_cookie_name, value=session_id, max_age=app.state.settings.session_absolute_seconds, httponly=True, secure=app.state.settings.cookie_secure, samesite="lax", path="/")
        response.set_cookie(key=app.state.settings.csrf_cookie_name, value=csrf_token, max_age=app.state.settings.session_absolute_seconds, httponly=False, secure=app.state.settings.cookie_secure, samesite="lax", path="/")
        return {"authenticated": True, "user": principal["user"], "permissions": principal["permissions"], "csrf_header": "X-CSRF-Token", "csrf_cookie_name": app.state.settings.csrf_cookie_name}

    @app.get("/api/v1/auth/me", tags=["authentication"])
    def me(context: AuthenticatedContext = Depends(get_authenticated_context)):
        return {"authenticated": True, "user": context.principal["user"], "permissions": context.principal["permissions"], "csrf_cookie_name": app.state.settings.csrf_cookie_name}

    @app.post("/api/v1/auth/change-password", tags=["authentication"])
    def change_password(payload: ChangePasswordRequest, context: AuthenticatedContext = Depends(get_authenticated_context)):
        if payload.new_password != payload.confirm_password:
            raise HTTPException(status_code=422, detail="Mật khẩu mới xác nhận không khớp.")
        if payload.new_password == payload.current_password:
            raise HTTPException(status_code=422, detail="Mật khẩu mới phải khác mật khẩu hiện tại.")
        stored_password = decrypt_sql_password(context.session["encrypted_sql_password"], app.state.settings.session_encryption_key)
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
            try:
                app.state.session_store.revoke(context.session_id)
            except RedisError:
                logger.exception("Không thể thu hồi session sau khi đổi mật khẩu")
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
            try:
                session = app.state.session_store.load(session_id)
                if session is not None:
                    _check_csrf(request, session, settings)
                app.state.session_store.revoke(session_id)
            except RedisError as exc:
                logger.exception("Không thể thu hồi session")
                raise HTTPException(status_code=503, detail="Không thể kết thúc phiên đăng nhập lúc này.") from exc
        response.delete_cookie(settings.session_cookie_name, path="/", httponly=True, secure=settings.cookie_secure, samesite="lax")
        response.delete_cookie(settings.csrf_cookie_name, path="/", httponly=False, secure=settings.cookie_secure, samesite="lax")
        return {"authenticated": False}

    from backend.routes.catalogs import router as catalogs_router
    from backend.routes.products import router as products_router
    from backend.routes.suppliers import router as suppliers_router
    from backend.routes.imports import router as imports_router
    from backend.routes.invoices import router as invoices_router
    app.include_router(products_router)
    app.include_router(catalogs_router)
    app.include_router(suppliers_router)
    app.include_router(imports_router)
    app.include_router(invoices_router)

    return app


app = create_app()
