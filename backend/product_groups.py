"""Nhóm do nhân viên biên tập. Sản phẩm vẫn là đơn vị tính giá và tồn kho."""

import json

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
import pyodbc

from backend.ghn_orders import transaction


def _members(*, books_only=False):
    # Chọn lại đại diện trong số thành viên còn hiển thị, trước khi lọc và phân trang.
    books = "JOIN dbo.SACH S ON S.MASP = P.MASP" if books_only else ""
    return f"""
        ProductGroups AS (
            SELECT P.MASP, N.MANHOM, N.TENNHOM, M.THUTU,
                   FIRST_VALUE(P.MASP) OVER (
                       PARTITION BY N.MANHOM ORDER BY M.LA_DAI_DIEN DESC, M.THUTU
                   ) AS DAI_DIEN,
                   COUNT(*) OVER (PARTITION BY N.MANHOM) AS SO_SP
            FROM dbo.NHOM_SAN_PHAM N
            JOIN dbo.THANH_VIEN_NHOM M ON M.MANHOM = N.MANHOM
            JOIN dbo.SAN_PHAM P ON P.MASP = M.MASP
            {books}
            WHERE P.IS_DELETED = 0 AND P.HIEN_THI_ONLINE = 1 AND P.GIABAN > 0
        )
    """


SHOP_GROUPS = _members()
VOTE_GROUPS = _members(books_only=True)


class GroupWrite(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    name: str = Field(min_length=1, max_length=150)
    description: str = Field(default="", max_length=4000)
    products: list[str] = Field(min_length=1)
    representative_code: str | None = Field(default=None, min_length=1, max_length=20)
    revision: int = Field(default=0, ge=0, le=2147483647)

    @field_validator("name")
    @classmethod
    def valid_name(cls, name):
        if not name.isprintable() or len(name.encode("utf-16-le")) > 300:
            raise ValueError("Tên nhóm không hợp lệ.")
        return name

    @field_validator("description")
    @classmethod
    def valid_description(cls, description):
        if len(description.encode("utf-16-le")) > 8000:
            raise ValueError("Mô tả nhóm vượt quá 4.000 ký tự.")
        return description

    @field_validator("products")
    @classmethod
    def distinct_codes(cls, codes):
        invalid = any(not code or not code.isprintable() or len(code) > 20 for code in codes)
        if invalid or len({c.casefold() for c in codes}) != len(codes):
            raise ValueError("Kiểm tra các mã sản phẩm trong nhóm.")
        return codes

    @model_validator(mode="after")
    def validate_representative(self):
        if self.representative_code is not None and self.representative_code not in self.products:
            raise ValueError("Sản phẩm đại diện phải thuộc nhóm.")
        return self


def catalog(db):
    with transaction(db) as cursor:
        cursor.execute("""
            SELECT MANHOM, TENNHOM, PHIEN_BAN, MO_TA FROM dbo.NHOM_SAN_PHAM WITH (HOLDLOCK)
            ORDER BY dbo.fn_KhoaSapXepTuNhien(TENNHOM) COLLATE Vietnamese_CI_AS, MANHOM
        """)
        groups = [{"id": r[0], "name": r[1], "revision": r[2], "description": r[3] or ""} for r in cursor.fetchall()]
        cursor.execute("""
            SELECT P.MASP, P.TENSP, M.MANHOM, P.HIEN_THI_ONLINE, P.GIABAN, P.IS_DELETED, M.LA_DAI_DIEN
            FROM dbo.SAN_PHAM P LEFT JOIN dbo.THANH_VIEN_NHOM M ON M.MASP=P.MASP
            WHERE P.IS_DELETED=0 OR M.MANHOM IS NOT NULL
            ORDER BY M.MANHOM, M.THUTU, P.MASP
        """)
        products = [{"code": code, "name": name, "group": group, "deleted": bool(deleted),
                     "representative": bool(representative), "visible": bool(online and price > 0 and not deleted)}
                    for code, name, group, online, price, deleted, representative in cursor.fetchall()]
    return {"groups": groups, "products": products}


def save(db, data: GroupWrite, group_id: int | None = None):
    try:
        with transaction(db) as cursor:
            if group_id is None:
                cursor.execute("""
                    INSERT dbo.NHOM_SAN_PHAM(TENNHOM, MO_TA) OUTPUT inserted.MANHOM VALUES (?, ?)
                """, data.name, data.description or None)
                group_id = cursor.fetchone()[0]
            else:
                cursor.execute("""
                    UPDATE dbo.NHOM_SAN_PHAM SET TENNHOM=?, MO_TA=?, PHIEN_BAN=PHIEN_BAN+1
                    WHERE MANHOM=? AND PHIEN_BAN=?
                """, data.name, data.description or None, group_id, data.revision)
                if cursor.rowcount != 1:
                    raise HTTPException(409, "Nhóm đã thay đổi. Hãy tải lại danh sách.")
                cursor.execute("DELETE FROM dbo.THANH_VIEN_NHOM WHERE MANHOM=?", group_id)
            # Khóa chính MASP ngăn hai phiên cùng đưa một sản phẩm vào hai nhóm.
            cursor.execute("""
                INSERT dbo.THANH_VIEN_NHOM(MANHOM, MASP, THUTU, LA_DAI_DIEN)
                SELECT ?, P.MASP, CONVERT(int, J.[key]), CASE WHEN P.MASP = ? THEN 1 ELSE 0 END
                FROM OPENJSON(?) J
                JOIN dbo.SAN_PHAM P WITH (HOLDLOCK) ON P.MASP = J.value
                WHERE P.IS_DELETED = 0
            """, group_id, data.representative_code, json.dumps(data.products, ensure_ascii=False))
            if cursor.rowcount != len(data.products):
                raise HTTPException(409, "Có sản phẩm không còn trong danh mục. Hãy tải lại danh sách.")
    except pyodbc.IntegrityError as exc:
        raise HTTPException(409, "Tên nhóm đã tồn tại hoặc sản phẩm đã thuộc nhóm khác. Hãy kiểm tra lại.") from exc
    return {"id": group_id}


def dissolve(db, group_id, revision):
    with transaction(db) as cursor:
        cursor.execute("DELETE FROM dbo.NHOM_SAN_PHAM WHERE MANHOM=? AND PHIEN_BAN=?", group_id, revision)
        if cursor.rowcount != 1:
            raise HTTPException(409, "Nhóm đã thay đổi. Hãy tải lại danh sách.")
    return {"removed": True}
