"""Phiếu xuất ngoài bán hàng. SQL Server giữ khóa tồn và ghi giá vốn khi xuất."""
import json
import logging
from contextlib import contextmanager
from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.routes.common import require_page
from core.phieu_nhap.repository import PhieuNhapRepository
from core.sql_support import resolve_connection

router = APIRouter(prefix="/api/v1/stock-issues", tags=["stock-issues"])
logger = logging.getLogger(__name__)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Line(Input):
    product_code: str = Field(min_length=1, max_length=20)
    quantity: int = Field(strict=True, ge=1, le=999999)


class Reason(Input):
    reason: str = Field(min_length=1, max_length=255)


class Issue(Reason):
    request_id: UUID
    kind: Literal["HUY", "TRA_NCC", "NOI_BO", "TANG", "KHAC"]
    supplier_code: str | None = Field(default=None, min_length=1, max_length=20)
    items: list[Line] = Field(min_length=1, max_length=500)


def permissions(context):
    require_page(context, "stock_issues")
    user = context.principal["user"]
    manager = user["username"].casefold() == "admin" or user["role"] == "Quản lý"
    return {"can_create": manager or user["role"] == "Nhân viên kho", "can_cancel": manager}


def authorize(context, action):
    if not permissions(context)[action]:
        raise HTTPException(403, "Bạn không có quyền thực hiện thao tác này trên phiếu xuất.")


@contextmanager
def query(context, *, write=False):
    db = resolve_connection(context.db)
    cursor = db.cursor()
    try:
        yield cursor
        if write:
            db.commit()
    except Exception as exc:
        if write:
            db.rollback()
        if isinstance(exc, HTTPException):
            raise
        errors = {
            "51804": "Kho đang có giao dịch khác. Vui lòng thử lại.",
            "51805": "Phiếu đã được lưu với nội dung khác. Hãy tải lại danh sách.",
            "51806": "Nhà cung cấp không còn hoạt động. Hãy kiểm tra lại.",
            "51807": "Không đủ tồn khả dụng hoặc sản phẩm đã ngừng kinh doanh. Chưa xuất mặt hàng nào.",
            "51810": "Phiếu không tồn tại hoặc đã hủy. Hãy tải lại danh sách.",
        }
        for code, message in errors.items():
            if code in str(exc):
                raise HTTPException(409, message) from exc
        logger.exception("Không xử lý được phiếu xuất")
        raise HTTPException(500, "Không xử lý được phiếu xuất. Hãy kiểm tra lại danh sách.") from exc
    finally:
        cursor.close()


HEADER = ("code", "issued_at", "kind", "employee_code", "employee_name", "supplier_code",
          "supplier_name", "reason", "cancelled_at", "cancelled_by", "cancel_reason", "quantity", "value")
SELECT = """SELECT MAPXK,NGAYXUAT,LOAI,MANV,TENNV,MANCC,TENNCC,LY_DO,NGAYHUY,
                   NGUOI_HUY,LY_DO_HUY,SL,GIA_TRI FROM dbo.vw_PhieuXuat """


@router.get("/lookups")
def lookups(context: AuthenticatedContext = Depends(get_authenticated_context)):
    authorize(context, "can_create")
    repo = PhieuNhapRepository(context.db)
    return {"products": repo.list_products_for_import(for_issue=True),
            "suppliers": [{"code": code, "name": name} for code, name in repo.list_suppliers_for_import()]}


@router.get("")
def history(start_date: date, end_date: date, keyword: str = Query("", max_length=100),
            context: AuthenticatedContext = Depends(get_authenticated_context)):
    access = permissions(context)
    if start_date > end_date or end_date == date.max:
        raise HTTPException(422, "Khoảng ngày lọc phiếu xuất không hợp lệ.")
    with query(context) as c:
        c.execute(SELECT + """
            WHERE NGAYXUAT>=? AND NGAYXUAT<DATEADD(DAY,1,CONVERT(date,?))
            AND (?=N'' OR CHARINDEX(?,CONCAT(MAPXK,N' ',TENNV,N' ',MANV,N' ',TENNCC,N' ',LY_DO))>0
                 OR EXISTS (SELECT 1 FROM dbo.vw_ChiTietPhieuXuat C WHERE C.MAPXK=vw_PhieuXuat.MAPXK
                            AND CHARINDEX(?,CONCAT(C.MASP,N' ',C.TENSP))>0))
            ORDER BY NGAYXUAT DESC, MAPXK DESC
        """, start_date, end_date, keyword.strip(), keyword.strip(), keyword.strip())
        return {"permissions": access, "items": [dict(zip(HEADER, row)) for row in c.fetchall()]}


@router.get("/{code}")
def detail(code: str, context: AuthenticatedContext = Depends(get_authenticated_context)):
    permissions(context)
    with query(context) as c:
        c.execute(SELECT + "WHERE MAPXK=?", code)
        row = c.fetchone()
        if not row:
            raise HTTPException(404, "Không tìm thấy phiếu xuất.")
        c.execute("""SELECT MASP,TENSP,DVT,SOLUONG,GIAVON FROM dbo.vw_ChiTietPhieuXuat
                     WHERE MAPXK=? ORDER BY MASP""", code)
        fields = ("product_code", "name", "unit", "quantity", "cost")
        return {**dict(zip(HEADER, row)), "items": [dict(zip(fields, item)) for item in c.fetchall()]}


@router.post("", status_code=201)
def create(payload: Issue, context: AuthenticatedContext = Depends(get_authenticated_context)):
    authorize(context, "can_create")
    if (payload.kind == "TRA_NCC") != bool(payload.supplier_code):
        raise HTTPException(422, "Chỉ phiếu trả nhà cung cấp mới cần chọn nhà cung cấp.")
    if len({item.product_code.casefold() for item in payload.items}) != len(payload.items):
        raise HTTPException(422, "Gộp số lượng các dòng trùng mã sản phẩm trước khi xuất.")
    with query(context, write=True) as c:
        c.execute("EXEC dbo.sp_TaoPhieuXuat ?,?,?,?,?", str(payload.request_id), payload.kind, payload.reason,
                  payload.supplier_code, json.dumps([line.model_dump() for line in payload.items]))
        return {"code": c.fetchone()[0]}


@router.post("/{code}/cancel")
def cancel(code: str, payload: Reason, context: AuthenticatedContext = Depends(get_authenticated_context)):
    authorize(context, "can_cancel")
    with query(context, write=True) as c:
        c.execute("EXEC dbo.sp_HuyPhieuXuat ?,?", code, payload.reason)
        return {"code": c.fetchone()[0], "cancelled": True}
