"""Quản lý và Admin sửa hồ sơ nhân viên. Chỉ Admin quản trị tài khoản SQL."""

import logging
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.routes.common import require_page, service_error
from core.nhan_vien.repository import NhanVienRepository
from core.nhan_vien.service import NhanVienService

logger = logging.getLogger("bookstore.web.employees")
router = APIRouter(prefix="/api/v1/employees", tags=["employees"])

EmployeeRole = Literal["Quản lý", "Thu ngân", "Nhân viên kho", "Kế toán"]


class EmployeeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    role: EmployeeRole
    phone: str | None = Field(default=None, max_length=15)
    password: str = Field(min_length=1, max_length=128)
    confirm_password: str = Field(min_length=1, max_length=128)


class EmployeeProfileWrite(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str | None = Field(default=None, min_length=1, max_length=100)
    phone: str | None = Field(default=None, max_length=15)


class EmployeeRoleWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: EmployeeRole


class EmployeeStatusWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool


def _service(context: AuthenticatedContext) -> NhanVienService:
    return NhanVienService(NhanVienRepository(context.db))


def _profile_access(context: AuthenticatedContext) -> dict[str, bool]:
    require_page(context, "employees")
    user = context.principal.get("user") or {}
    admin = str(user.get("username") or "").strip().casefold() == "admin"
    if not admin and user.get("role") != "Quản lý":
        raise HTTPException(403, "Bạn không có quyền quản lý hồ sơ nhân viên.")
    return {"can_manage_accounts": admin, "can_create": admin, "can_edit_profile": True}


def _require_admin(context: AuthenticatedContext) -> None:
    if not _profile_access(context)["can_manage_accounts"]:
        raise HTTPException(403, "Chỉ tài khoản Admin được quản trị tài khoản SQL Server.")


def _validate_employee_payload(payload: EmployeeCreate) -> None:
    if not payload.name.strip():
        raise HTTPException(status_code=422, detail="Vui lòng nhập họ tên nhân viên.")
    if payload.phone and not re.fullmatch(r"[0-9+(). -]+", payload.phone.strip()):
        raise HTTPException(status_code=422, detail="Số điện thoại không hợp lệ.")
    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=422, detail="Mật khẩu xác nhận không khớp.")


def _employee(row) -> dict:
    return {
        "manv": str(row[0]),
        "tennv": str(row[1] or ""),
        "vaitro": str(row[2] or ""),
        "sdt": str(row[3]) if row[3] is not None else None,
    }


@router.get("")
def list_employees(
    keyword: str = Query(default="", max_length=200),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    access = _profile_access(context)
    try:
        rows = _service(context).list_employees(keyword)
        return {
            "items": [_employee(row) for row in rows],
            "keyword": keyword.strip(),
            "permissions": access,
        }
    except Exception as exc:
        logger.exception("Không thể tải danh sách nhân viên")
        raise service_error(exc) from exc


@router.get("/next-code")
def next_employee_code(
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_admin(context)
    try:
        return {"code": _service(context).preview_next_employee_code()}
    except Exception as exc:
        logger.exception("Không thể sinh mã nhân viên dự kiến")
        raise service_error(exc) from exc


@router.post("", status_code=201)
def create_employee(
    payload: EmployeeCreate,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_admin(context)
    _validate_employee_payload(payload)
    try:
        code = _service(context).create_employee(payload.model_dump())
        return {"created": True, "manv": code}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Không thể tạo nhân viên hoặc SQL Login")
        raise service_error(exc) from exc


@router.get("/{employee_code}")
def get_employee(
    employee_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    access = _profile_access(context)
    try:
        service = _service(context)
        item = _employee(service.get_employee(employee_code))
        access["can_edit_profile"] = item["manv"].strip().casefold() != "admin"
        return {
            "item": item,
            "account": service.get_employee_permissions(employee_code) if access["can_manage_accounts"] else None,
            "permissions": access,
        }
    except Exception as exc:
        logger.exception("Không thể tải chi tiết nhân viên %s", employee_code)
        raise service_error(exc) from exc


@router.patch("/{employee_code}/profile")
def update_employee_profile(
    employee_code: str,
    payload: EmployeeProfileWrite,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _profile_access(context)
    try:
        changes = payload.model_dump(exclude_unset=True)
        row = _service(context).update_employee_profile(employee_code, changes)
        return {"updated": True, "item": _employee(row)}
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except (LookupError, ValueError) as exc:
        raise service_error(exc) from exc
    except Exception as exc:
        logger.exception("Không thể cập nhật hồ sơ nhân viên %s", employee_code)
        raise HTTPException(500, "Không thể cập nhật hồ sơ nhân viên. Vui lòng thử lại.") from exc


@router.patch("/{employee_code}/role")
def update_employee_role(
    employee_code: str,
    payload: EmployeeRoleWrite,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_admin(context)
    try:
        _service(context).update_employee_role(employee_code, payload.role)
        return {"updated": True, "manv": employee_code, "vaitro": payload.role}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Không thể cập nhật vai trò nhân viên %s", employee_code)
        raise service_error(exc) from exc


@router.patch("/{employee_code}/status")
def update_employee_account_status(
    employee_code: str,
    payload: EmployeeStatusWrite,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_admin(context)
    try:
        changed = _service(context).set_account_enabled(employee_code, payload.enabled)
        if not changed:
            raise HTTPException(status_code=409, detail="Trạng thái tài khoản không thay đổi.")
        return {"updated": True, "manv": employee_code, "account_enabled": payload.enabled}
    except HTTPException:
        raise
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Không thể thay đổi trạng thái tài khoản nhân viên %s", employee_code)
        raise service_error(exc) from exc
