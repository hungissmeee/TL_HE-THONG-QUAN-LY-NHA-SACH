"""Phiếu xuất ngoài bán hàng. SQL Server giữ khóa tồn và ghi giá vốn khi xuất."""
import json
import logging
from contextlib import contextmanager
from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.online_time import vietnam_fields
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
    version: int | None = Field(default=None, strict=True, ge=1)
    reason: str = Field(min_length=1, max_length=255)


Kind = Literal["HUY", "TRA_NCC", "NOI_BO", "TANG", "KHAC"]


class IssueHeader(Input):
    kind: Kind
    reason: str | None = Field(default=None, max_length=255)
    supplier_code: str | None = Field(default=None, min_length=1, max_length=20)

    @model_validator(mode="after")
    def validate_header(self):
        if self.kind == "KHAC" and not self.reason:
            raise ValueError("Vui lòng nhập lý do cho phiếu xuất khác.")
        if (self.kind == "TRA_NCC") != bool(self.supplier_code):
            raise ValueError("Chỉ phiếu trả nhà cung cấp mới cần chọn nhà cung cấp.")
        self.reason = self.reason or None
        return self


class Issue(IssueHeader):
    request_id: UUID
    items: list[Line] = Field(min_length=1, max_length=500)


class IssueUpdate(IssueHeader):
    version: int = Field(strict=True, ge=1)
    items: list[Line] | None = Field(default=None, min_length=1, max_length=500)


def line_json(items: list[Line] | None) -> str | None:
    if items is None:
        return None
    if len({item.product_code.casefold() for item in items}) != len(items):
        raise HTTPException(422, "Gộp số lượng các dòng trùng mã sản phẩm trước khi xuất.")
    return json.dumps([line.model_dump() for line in items])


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
            "51840": "Phiếu đã thay đổi. Hãy mở lại phiếu và kiểm tra số lượng.",
            "51841": "Đã có giao dịch kho tiếp theo. Chỉ được sửa thông tin chung.",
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
          "supplier_name", "reason", "cancelled_at", "cancelled_by", "cancel_reason", "quantity", "value", "version")
SELECT = """SELECT MAPXK,NGAYXUAT,LOAI,MANV,TENNV,MANCC,TENNCC,LY_DO,NGAYHUY,
                   NGUOI_HUY,LY_DO_HUY,SL,GIA_TRI,PHIEN_BAN FROM dbo.vw_PhieuXuat """


@router.get("/lookups")
def lookups(context: AuthenticatedContext = Depends(get_authenticated_context)):
    authorize(context, "can_create")
    repo = PhieuNhapRepository(context.db)
    user = context.principal["user"]
    return {"employee": {"manv": user.get("employee_code") or user["username"],
                         "tennv": user.get("employee_name") or user["username"]},
            "products": repo.list_products_for_import(for_issue=True),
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
            AND (?=N'' OR CHARINDEX(?,CONCAT(MAPXK,N' ',TENNV,N' ',MANV,N' ',MANCC,N' ',TENNCC,N' ',LY_DO))>0
                 OR EXISTS (SELECT 1 FROM dbo.vw_ChiTietPhieuXuat C WHERE C.MAPXK=vw_PhieuXuat.MAPXK
                            AND CHARINDEX(?,CONCAT(C.MASP,N' ',C.TENSP))>0))
            ORDER BY NGAYXUAT DESC, MAPXK DESC
        """, start_date, end_date, keyword.strip(), keyword.strip(), keyword.strip())
        items = [vietnam_fields(dict(zip(HEADER, row)), "issued_at", "cancelled_at") for row in c.fetchall()]
        return {"permissions": access, "items": items}


@router.get("/{code}")
def detail(code: str, context: AuthenticatedContext = Depends(get_authenticated_context)):
    access = permissions(context)
    with query(context) as c:
        c.execute(SELECT + "WHERE MAPXK=?", code)
        row = c.fetchone()
        if not row:
            raise HTTPException(404, "Không tìm thấy phiếu xuất.")
        header = vietnam_fields(dict(zip(HEADER, row)), "issued_at", "cancelled_at")
        c.execute("EXEC dbo.sp_ChiTietPhieuXuat ?", code)
        fields = ("product_code", "name", "unit", "quantity", "cost", "barcode", "isbn", "publication_year",
                  "publisher", "manufactured_at", "brand", "brand_origin", "authors", "genres",
                  "image_url", "has_later_movement")
        items = [dict(zip(fields, item)) for item in c.fetchall()]
        later = any(item["has_later_movement"] for item in items)
        active = not header["cancelled_at"]
        edit = active and access["can_create"]
        return {**header, "items": items, "permissions": {
            "can_edit_header": edit, "can_edit_details": edit and not later,
            "has_later_stock_movement": later, "can_cancel": active and access["can_cancel"],
        }}


@router.post("", status_code=201)
def create(payload: Issue, context: AuthenticatedContext = Depends(get_authenticated_context)):
    authorize(context, "can_create")
    items = line_json(payload.items)
    with query(context, write=True) as c:
        c.execute("EXEC dbo.sp_TaoPhieuXuat ?,?,?,?,?", str(payload.request_id), payload.kind, payload.reason,
                  payload.supplier_code, items)
        return {"code": c.fetchone()[0]}


@router.put("/{code}")
def update(code: str, payload: IssueUpdate, context: AuthenticatedContext = Depends(get_authenticated_context)):
    authorize(context, "can_create")
    items = line_json(payload.items)
    with query(context, write=True) as c:
        c.execute("EXEC dbo.sp_SuaPhieuXuat ?,?,?,?,?,?", code, payload.version, payload.kind, payload.reason,
                  payload.supplier_code, items)
        return {"code": c.fetchone()[0], "updated": True}


@router.post("/{code}/cancel")
def cancel(code: str, payload: Reason, context: AuthenticatedContext = Depends(get_authenticated_context)):
    authorize(context, "can_cancel")
    with query(context, write=True) as c:
        c.execute("EXEC dbo.sp_HuyPhieuXuat ?,?,?", code, payload.reason, payload.version)
        return {"code": c.fetchone()[0], "cancelled": True}
