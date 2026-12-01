"""API hồ sơ nhân viên và quản lý SQL Login; chỉ tài khoản Admin được truy cập."""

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


class EmployeeRoleWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: EmployeeRole


class EmployeeStatusWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool


def _service(context: AuthenticatedContext) -> NhanVienService:
    return NhanVienService(NhanVienRepository(context.db))


def _require_admin(context: AuthenticatedContext) -> None:
    require_page(context, "employees")
    username = str((context.principal.get("user") or {}).get("username") or "").strip()
    if username.casefold() != "admin":
        raise HTTPException(status_code=403, detail="Chỉ tài khoản Admin được quản lý nhân viên và tài khoản SQL Server.")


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
    _require_admin(context)
    try:
        rows = _service(context).list_employees(keyword)
        return {
            "items": [_employee(row) for row in rows],
            "keyword": keyword.strip(),
            "permissions": {"can_manage_accounts": True, "can_create": True},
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
    _require_admin(context)
    try:
        service = _service(context)
        employee = service.get_employee(employee_code)
        account = service.get_employee_permissions(employee_code)
        return {
            "item": _employee(employee),
            "account": account,
            "permissions": {"can_manage_accounts": True},
        }
    except Exception as exc:
        logger.exception("Không thể tải chi tiết nhân viên %s", employee_code)
        raise service_error(exc) from exc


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
