"""API ca làm việc; kiểm tra thời gian, đăng ký và chốt tiền do SQL Server đảm nhiệm."""

import logging
from datetime import date, time
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.online_time import as_vietnam_time, vietnam_fields
from backend.routes.common import require_page, service_error
from core.ca_lam_viec.repository import CaLamViecRepository
from core.ca_lam_viec.service import CaLamViecService

logger = logging.getLogger("bookstore.web.shifts")
router = APIRouter(prefix="/api/v1/shifts", tags=["shifts"])

ShiftPeriod = Literal[
    "all", "today", "yesterday", "7days", "30days",
    "this_week", "this_month", "last_month", "this_year", "custom",
]


class ShiftCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    work_date: date
    opening_cash: Decimal = Field(ge=0, max_digits=15, decimal_places=2)
    start_time: time
    end_time: time


class ClosingCashWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    closing_cash: Decimal = Field(ge=0, max_digits=15, decimal_places=2)


def _service(context: AuthenticatedContext) -> CaLamViecService:
    return CaLamViecService(CaLamViecRepository(context.db))


def _identity(context: AuthenticatedContext):
    user = context.principal.get("user") or {}
    username = str(user.get("username") or "").strip()
    role = str(user.get("role") or "").strip()
    return username, role, username.casefold() == "admin"


def _require_page(context: AuthenticatedContext) -> None:
    require_page(context, "shifts")


def _require_manager(context: AuthenticatedContext) -> tuple[str, bool]:
    _require_page(context)
    username, role, is_admin = _identity(context)
    if not (is_admin or role.casefold() == "quản lý"):
        raise HTTPException(status_code=403, detail="Chỉ Quản lý hoặc Admin được quản lý lịch ca.")
    return username, is_admin


def _require_employee_shift_user(context: AuthenticatedContext) -> tuple[str, str, bool]:
    _require_page(context)
    username, role, is_admin = _identity(context)
    if is_admin or role.casefold() not in {"quản lý", "thu ngân", "nhân viên kho", "kế toán"}:
        raise HTTPException(status_code=403, detail="Vai trò hiện tại không được sử dụng chức năng ca làm việc.")
    return username, role, is_admin


def _can_close(username: str, role: str) -> bool:
    if username.casefold() == "admin":
        return role.casefold() == "quản trị hệ thống"
    return bool(username) and role.casefold() in {"quản lý", "kế toán"}


def _employee_shift(row) -> dict:
    return {
        "maca": int(row[0]),
        "soca": int(row[1]),
        "ngaylam": row[2],
        "tgmo": row[3],
        "tgdong": row[4],
        "so_nhan_vien": int(row[5] or 0),
        "is_registered": bool(row[6]),
        "tien_cuoi_ca": row[7],
        "is_ended": bool(row[8]),
    }


def _current_shift(row) -> dict:
    return {
        "maca": int(row[0]),
        "ngaylam": row[1],
        "soca": int(row[2]),
        "tgmo": row[3],
        "tgdong": row[4],
        "so_nhan_vien": int(row[5] or 0),
        "tien_cuoi_ca": row[6],
        "is_registered": bool(row[7]),
    }


def _history_shift(row) -> dict:
    return {
        "maca": int(row[0]),
        "ngaylam": row[1],
        "soca": int(row[2]),
        "tgmo": row[3],
        "tgdong": row[4],
        "so_nhan_vien": int(row[5] or 0),
        "tien_dau_ca": row[6],
        "tien_cuoi_ca": row[7],
        "trang_thai": str(row[8] or ""),
    }


@router.get("/my")
def list_my_shifts(
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    username, role, _ = _require_employee_shift_user(context)
    is_accountant = role.casefold() == "kế toán"
    try:
        service = _service(context)
        server_time = service.get_server_time()
        can_close = _can_close(username, role)
        rows = service.list_employee_shifts(username, can_close)
        return {
            "server_time": as_vietnam_time(server_time),
            "items": [_employee_shift(row) for row in rows],
            "permissions": {
                "can_register": True,
                "can_record_closing_cash": can_close,
            },
            "accountant_view": is_accountant,
        }
    except Exception as exc:
        logger.exception("Không thể tải ca làm việc của %s", username)
        raise service_error(exc) from exc


@router.post("/{shift_id}/register")
def register_shift(
    shift_id: int,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    username, _, _ = _require_employee_shift_user(context)
    try:
        _service(context).register_current_shift(shift_id, username)
        return {"registered": True, "maca": shift_id}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        for code, message in {
            52003: "Không tìm thấy ca làm việc.",
            52004: "Chỉ được đăng ký ca đang diễn ra.",
            52005: "Ca này đã chốt, không thể đăng ký thêm.",
            52006: "Bạn đã đăng ký ca này rồi.",
            52007: "Ca này trùng giờ với một ca bạn đã đăng ký.",
        }.items():
            if f"({code})" in str(exc):
                raise HTTPException(status_code=409, detail=message) from exc
        logger.exception("Không thể đăng ký ca %s cho %s", shift_id, username)
        raise service_error(exc) from exc


@router.post("/{shift_id}/closing-cash")
def record_closing_cash(
    shift_id: int,
    payload: ClosingCashWrite,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_page(context)
    username, role, _ = _identity(context)
    if not _can_close(username, role):
        raise HTTPException(403, "Chỉ Quản lý, Kế toán hoặc Admin được ghi tiền cuối ca.")
    try:
        _service(context).record_closing_cash(shift_id, username, payload.closing_cash)
        return {"recorded": True, "maca": shift_id, "closing_cash": payload.closing_cash}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        for code, (status, message) in {
            52101: (422, "Tiền cuối ca phải là số không âm."),
            52102: (403, "Tài khoản không có quyền chốt ca."),
            52103: (404, "Không tìm thấy ca làm việc hợp lệ."),
            52104: (409, "Chỉ được ghi tiền khi ca đã kết thúc."),
            52105: (409, "Ca đã chốt. Hãy tải lại danh sách ca."),
            52106: (409, "Không thể chốt ca. Hãy tải lại danh sách ca."),
        }.items():
            if f"({code})" in str(exc):
                raise HTTPException(status, message) from exc
        logger.exception("Không thể ghi tiền cuối ca %s", shift_id)
        raise HTTPException(500, "Không thể xác nhận chốt ca. Hãy kiểm tra lại danh sách ca.") from exc


@router.get("/manager/summary")
def manager_summary(
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_manager(context)
    try:
        return vietnam_fields(_service(context).get_manager_summary(), "server_time")
    except Exception as exc:
        logger.exception("Không thể tải tổng quan ca làm việc")
        raise service_error(exc) from exc


@router.get("/manager/current")
def manager_current_shifts(
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_manager(context)
    try:
        rows = _service(context).list_current_shifts()
        return {"items": [_current_shift(row) for row in rows]}
    except Exception as exc:
        logger.exception("Không thể tải ca đang diễn ra")
        raise service_error(exc) from exc


@router.get("/manager/history")
def manager_shift_history(
    period: ShiftPeriod = Query(default="this_month"),
    start_date: date | None = None,
    end_date: date | None = None,
    keyword: str = Query(default="", max_length=200),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_manager(context)
    try:
        rows = _service(context).list_shift_history(
            period,
            start_date.isoformat() if start_date else None,
            end_date.isoformat() if end_date else None,
            keyword,
        )
        return {"items": [_history_shift(row) for row in rows], "period": period}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Không thể tải lịch sử ca")
        raise service_error(exc) from exc


@router.get("/manager/next")
def next_shift_number(work_date: date, context: AuthenticatedContext = Depends(get_authenticated_context)):
    _require_manager(context)
    return {"soca": _service(context).next_shift_number(work_date)}


@router.post("/manager", status_code=201)
def create_shift(
    payload: ShiftCreate,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_manager(context)
    try:
        created = _service(context).create_shift({
            "ngaylam": payload.work_date.isoformat(),
            "tmdauca": payload.opening_cash,
            "tgmo": payload.start_time.isoformat(),
            "tgdong": payload.end_time.isoformat(),
        }, is_manager=True)
        return {"created": True, **created}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        if "(52205)" in str(exc):
            raise HTTPException(409, "Khung giờ này trùng với một ca đã có. Vui lòng chọn giờ khác.") from exc
        if "(52204)" in str(exc):
            raise HTTPException(409, "Lịch ca đang được cập nhật. Vui lòng thử lại.") from exc
        if "(52203)" in str(exc):
            raise HTTPException(422, "Ngày kết thúc ca vượt quá giới hạn cho phép.") from exc
        logger.exception("Không thể tạo ca ngày %s", payload.work_date)
        raise service_error(exc) from exc


@router.get("/manager/{shift_id}")
def get_shift_detail(
    shift_id: int,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_manager(context)
    try:
        detail = _service(context).get_shift_detail(shift_id)
        if detail is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy ca làm việc.")
        return {"item": detail}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể tải chi tiết ca %s", shift_id)
        raise service_error(exc) from exc


@router.get("/manager/{shift_id}/roster")
def get_shift_roster(
    shift_id: int,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_manager(context)
    try:
        rows = _service(context).get_shift_roster(shift_id)
        return {
            "items": [{
                "manv": row[0],
                "tennv": row[1],
                "vaitro": row[2],
                "sdt": row[3],
            } for row in rows],
        }
    except Exception as exc:
        logger.exception("Không thể tải danh sách nhân viên của ca %s", shift_id)
        raise service_error(exc) from exc


@router.delete("/manager/{shift_id}")
def delete_shift(
    shift_id: int,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_manager(context)
    try:
        _service(context).delete_shift(shift_id, is_manager=True)
        return {"deleted": True, "maca": shift_id}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Không thể xóa ca %s", shift_id)
        raise service_error(exc) from exc
