"""API sản phẩm; mọi quy tắc nghiệp vụ tiếp tục do core Service và SQL objects xử lý."""

from datetime import date
from decimal import Decimal
from functools import lru_cache
import hashlib
import logging
import os
import re
import time
import uuid
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, File, Form, Response, UploadFile
from fastapi import Path as PathParam
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from backend import product_groups, shop_highlights
from backend.app import AuthenticatedContext, get_authenticated_context
from backend.online_time import as_vietnam_time, vietnam_fields
from backend.product_urls import build_product_url
from backend.routes.common import require_page, service_error
from core.san_pham.repository import ProductHasStockError, SanPhamRepository
from core.san_pham.service import SanPhamService

logger = logging.getLogger("bookstore.web.products")
router = APIRouter(prefix="/api/v1/products", tags=["products"])
PRODUCT_IMAGE_DIRECTORY = (
    Path(__file__).resolve().parents[2]
    / "web" / "public" / "assets" / "products"
)
MAX_PRODUCT_IMAGE_BYTES = 5 * 1024 * 1024
MAX_PRODUCT_IMAGES = 20


def _local_product_asset_filename(image_url: str) -> str | None:
    match = re.fullmatch(
        r"/assets/products/([A-Za-z0-9][A-Za-z0-9._-]*\.(?:jpe?g|png|webp))",
        image_url.strip(),
        re.IGNORECASE,
    )
    if match is None:
        return None
    filename = match.group(1)
    asset_root = PRODUCT_IMAGE_DIRECTORY.resolve()
    asset_path = (PRODUCT_IMAGE_DIRECTORY / filename).resolve()
    if asset_path.parent != asset_root:
        return None
    return filename


def _product_image_extension(content: bytes) -> tuple[str, str] | None:
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg", "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png", "image/png"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return ".webp", "image/webp"
    return None


class ProductPrimaryAssetWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    image_url: str = Field(min_length=1, max_length=1000)
    alt: str = Field(default="", max_length=255)
    is_primary: bool | None = None


class ProductPacking(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    weight_g: int | None = Field(ge=1, le=19999)
    length_mm: int | None = Field(ge=1, le=2000)
    width_mm: int | None = Field(ge=1, le=2000)
    height_mm: int | None = Field(ge=1, le=2000)


class ProductWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tensp: str = Field(min_length=1, max_length=150)
    dvt: str = Field(min_length=1, max_length=30)
    giaban: Decimal
    vat: Decimal = Decimal("0")
    barcode: str | None = Field(default=None, max_length=50)
    product_type: Literal["book", "other"]
    isbn: str | None = Field(default=None, max_length=20)
    namxb: int | None = Field(default=None, ge=0, le=9999)
    manxb: str | None = Field(default=None, max_length=20)
    book_categories: list[str] = Field(default_factory=list, max_length=100)
    authors: list[str] = Field(default_factory=list, max_length=100)
    genres: list[str] = Field(default_factory=list, max_length=100)
    ngaysx: date | None = None
    math: str | None = Field(default=None, max_length=20)
    description: str | None = Field(default=None, max_length=51000)
    show_online: bool = False
    packing: ProductPacking | None = None


def _image_management_allowed(service: SanPhamService) -> bool:
    permissions = service.get_permissions()
    return bool(permissions.get("can_add") or permissions.get("can_edit"))


def _uploaded_product_image_filename(image_url: str) -> str | None:
    match = re.fullmatch(
        r"/api/v1/products/images/([a-f0-9]{32}\.(?:jpg|png|webp))",
        str(image_url or "").strip(),
        re.IGNORECASE,
    )
    return match.group(1) if match else None


def _insert_product_image(
    cursor,
    product_code: str,
    image_url: str,
    alt: str | None,
    make_primary: bool,
) -> tuple[int, bool]:
    cursor.execute("""
        SELECT
            COALESCE(MAX(THUTU), -1) + 1,
            COALESCE(MAX(CASE WHEN LA_ANH_DAI_DIEN = 1 THEN 1 ELSE 0 END), 0),
            COUNT_BIG(*)
        FROM dbo.ANH_SAN_PHAM WITH (UPDLOCK, HOLDLOCK)
        WHERE MASP = ?;
    """, product_code)
    next_order, has_primary, image_count = cursor.fetchone()
    if int(image_count) >= MAX_PRODUCT_IMAGES:
        raise HTTPException(
            status_code=422,
            detail=f"Mỗi sản phẩm được quản lý tối đa {MAX_PRODUCT_IMAGES} ảnh.",
        )
    is_primary = bool(make_primary or not has_primary)
    if is_primary:
        cursor.execute("""
            UPDATE dbo.ANH_SAN_PHAM
            SET LA_ANH_DAI_DIEN = 0
            WHERE MASP = ? AND LA_ANH_DAI_DIEN = 1;
        """, product_code)
    cursor.execute("""
        INSERT INTO dbo.ANH_SAN_PHAM
            (MASP, URL_ANH, ALT, THUTU, LA_ANH_DAI_DIEN)
        OUTPUT INSERTED.MAANH
        VALUES (?, ?, ?, ?, ?);
    """, product_code, image_url, alt, int(next_order), is_primary)
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError("SQL Server không trả về mã ảnh vừa tạo.")
    return int(row[0]), is_primary


def _product_payload(payload: ProductWrite) -> dict:
    data = payload.model_dump()
    if payload.packing is None:
        data.pop("packing")
    web_fields = {"description", "show_online"}
    if not web_fields.intersection(payload.model_fields_set):
        for field in web_fields:
            data.pop(field, None)
    return data


def _service(context: AuthenticatedContext) -> SanPhamService:
    return SanPhamService(SanPhamRepository(context.db))


def _json_product(product: dict | None) -> dict | None:
    if product is None:
        return None
    result = vietnam_fields(product, "web_updated_at")
    if result.get("masp") and result.get("tensp"):
        result["url"] = build_product_url(result["masp"], result["tensp"])
    for key in ("selected_author_codes", "selected_genre_codes", "selected_book_category_codes"):
        if key in result:
            result[key] = sorted(result[key] or [])
    return result


@router.get("")
def list_products(
    keyword: str = Query(default="", max_length=200),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "products")
    try:
        products = _service(context).list_products(keyword)
        return {"items": [vietnam_fields(p, "web_updated_at") for p in products], "keyword": keyword.strip()}
    except Exception as exc:
        logger.exception("Không thể tải danh sách sản phẩm")
        raise service_error(exc) from exc


@router.get("/permissions")
def product_permissions(context: AuthenticatedContext = Depends(get_authenticated_context)):
    require_page(context, "products")
    try:
        return _service(context).get_permissions()
    except Exception as exc:
        logger.exception("Không thể đọc quyền sản phẩm")
        raise service_error(exc) from exc


def _label_db(context: AuthenticatedContext = Depends(get_authenticated_context)):
    require_page(context, "products")
    user = context.principal.get("user") or {}
    manager = user.get("username", "").casefold() == "admin" or user.get("role") == "Quản lý"
    if not manager or not _service(context).get_permissions()["can_edit"]:
        raise HTTPException(403, "Chỉ quản lý và admin được chỉnh nhãn sản phẩm trên Shop.")
    return context.db.get_connection()


@router.get("/shop-labels")
def list_labels(db=Depends(_label_db)):
    return shop_highlights.catalog(db)


@router.put("/shop-labels")
def save_labels(payload: shop_highlights.LabelChanges, db=Depends(_label_db)):
    return shop_highlights.save(db, payload)


GroupId = Annotated[int, PathParam(gt=0, le=2147483647)]


def _group_db(context: AuthenticatedContext = Depends(get_authenticated_context)):
    require_page(context, "product_groups")
    if not _service(context).get_permissions()["can_edit"]:
        raise HTTPException(403, "Bạn không có quyền quản lý nhóm sản phẩm.")
    return context.db.get_connection()


@router.get("/groups/catalog")
def list_groups(db=Depends(_group_db)):
    return product_groups.catalog(db)


@router.post("/groups", status_code=201)
def create_group(payload: product_groups.GroupWrite, db=Depends(_group_db)):
    return product_groups.save(db, payload)


@router.put("/groups/{group_id}")
def update_group(group_id: GroupId, payload: product_groups.GroupWrite, db=Depends(_group_db)):
    return product_groups.save(db, payload, group_id)


@router.delete("/groups/{group_id}")
def delete_group(group_id: GroupId, revision: int = Query(gt=0, le=2147483647), db=Depends(_group_db)):
    return product_groups.dissolve(db, group_id, revision)


@router.get("/next-code")
def next_product_code(context: AuthenticatedContext = Depends(get_authenticated_context)):
    require_page(context, "products")
    try:
        return {"code": _service(context).preview_next_product_code()}
    except Exception as exc:
        logger.exception("Không thể sinh mã sản phẩm dự kiến")
        raise service_error(exc) from exc


@router.get("/lookups")
def product_lookups(
    selected_publisher: str | None = None,
    selected_brand: str | None = None,
    selected_author_codes: list[str] = Query(default=[]),
    selected_genre_codes: list[str] = Query(default=[]),
    selected_book_categories: list[str] = Query(default=[]),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "products")
    try:
        data = _service(context).get_lookup_data(
            selected_publisher=selected_publisher,
            selected_brand=selected_brand,
            selected_author_codes=selected_author_codes,
            selected_genre_codes=selected_genre_codes,
            selected_book_categories=selected_book_categories,
        )
        mappings = {
            "publishers": ("code", "name", "is_deleted"),
            "authors": ("code", "name", "is_deleted"),
            "genres": ("code", "name", "is_deleted"),
            "book_categories": ("code", "name", "is_deleted"),
            "brands": ("code", "name", "is_deleted"),
        }
        result = {}
        for key, names in mappings.items():
            result[key] = [dict(zip(names, row)) for row in data.get(key, [])]
        return result
    except Exception as exc:
        logger.exception("Không thể tải dữ liệu tra cứu sản phẩm")
        raise service_error(exc) from exc


_revision_lock = Lock()


@lru_cache(maxsize=2)
def _image_revision(directory: Path, interval: int) -> str:
    """Share a metadata scan across clients. Overwrites need not change the directory mtime."""
    digest = hashlib.blake2s(digest_size=12)
    try:
        with os.scandir(directory) as entries:
            for entry in sorted(entries, key=lambda item: item.name):
                if not entry.name.lower().endswith((".webp", ".jpg", ".jpeg", ".png")):
                    continue
                try:
                    info = entry.stat(follow_symlinks=False)
                except FileNotFoundError:
                    continue  # Replaced while scanning.
                digest.update(os.fsencode(entry.name))
                digest.update(f":{info.st_mtime_ns}:{info.st_ctime_ns}:{info.st_size};".encode())
    except FileNotFoundError:
        pass
    return digest.hexdigest()


def _notify_image_change() -> None:
    # Switching the cover can be a SQL-only edit. Signal it across API workers
    # after commit, even if a scan already saw the newly uploaded file.
    try:
        os.utime(PRODUCT_IMAGE_DIRECTORY, None)
    except OSError:
        logger.warning("Không thể cập nhật thời gian thư mục ảnh sản phẩm.", exc_info=True)
    with _revision_lock:
        _image_revision.cache_clear()


@router.get("/product-covers")
def get_product_covers(code: list[str] = Query(min_length=1, max_length=100), context: AuthenticatedContext = Depends(get_authenticated_context)):
    from backend.storefront_catalog import product_covers
    require_page(context, "products")
    connection = SanPhamRepository(context.db)._connection()
    cursor = connection.cursor()
    try:
        return product_covers(cursor, code, public=False)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        cursor.close()


@router.get("/images/revision", include_in_schema=False)
def product_image_revision(response: Response):
    response.headers["Cache-Control"] = "no-store"
    # Lock the lookup itself. lru_cache alone allows simultaneous cold misses.
    interval = int(time.monotonic() / 2)
    with _revision_lock:
        return _revision_snapshot(interval)


def _revision_snapshot(interval):
    try:
        catalog = PRODUCT_IMAGE_DIRECTORY.stat().st_mtime_ns
    except FileNotFoundError:
        catalog = 0
    return {
        "files": _image_revision(PRODUCT_IMAGE_DIRECTORY, interval),
        "catalog": str(catalog),
    }


@router.get("/images/{filename}", include_in_schema=False)
def get_product_image(filename: str):
    """Phục vụ ảnh sản phẩm đã tải lên; tên file chỉ nhận UUID do hệ thống tạo."""
    if not re.fullmatch(r"[a-f0-9]{32}\.(?:jpg|png|webp)", filename):
        raise HTTPException(status_code=404, detail="Không tìm thấy ảnh sản phẩm.")
    image_path = PRODUCT_IMAGE_DIRECTORY / filename
    if not image_path.is_file():
        raise HTTPException(status_code=404, detail="Không tìm thấy ảnh sản phẩm.")
    media_type = {
        ".jpg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }[image_path.suffix]
    return FileResponse(
        image_path,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


@router.get("/{product_code}/images")
def list_product_images(
    product_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "products")
    service = _service(context)
    if service.get_product_detail(product_code) is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm.")
    connection = None
    cursor = None
    try:
        connection = SanPhamRepository(context.db)._connection()
        cursor = connection.cursor()
        cursor.execute("""
            SELECT MAANH, URL_ANH, ALT, THUTU, LA_ANH_DAI_DIEN, NGAYTAO
            FROM dbo.ANH_SAN_PHAM
            WHERE MASP = ?
            ORDER BY LA_ANH_DAI_DIEN DESC, THUTU, MAANH;
        """, product_code)
        items = [{
            "image_id": int(row[0]),
            "image_url": row[1],
            "alt": row[2] or "",
            "sort_order": int(row[3]),
            "is_primary": bool(row[4]),
            "created_at": as_vietnam_time(row[5]),
        } for row in cursor.fetchall()]
        return {"items": items, "max_images": MAX_PRODUCT_IMAGES}
    except Exception as exc:
        logger.exception("Không thể tải danh sách ảnh sản phẩm %s", product_code)
        raise service_error(exc) from exc
    finally:
        if cursor is not None:
            cursor.close()


@router.post("/{product_code}/images", status_code=201)
async def upload_product_image(
    product_code: str,
    file: UploadFile = File(...),
    alt: str = Form(default=""),
    is_primary: bool | None = Form(default=None),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    """Lưu một ảnh; chỉ đặt làm ảnh đại diện khi được yêu cầu hoặc chưa có ảnh chính."""
    require_page(context, "products")
    service = _service(context)
    image_path: Path | None = None
    connection = None
    cursor = None
    try:
        if not _image_management_allowed(service):
            raise HTTPException(status_code=403, detail="Bạn không có quyền quản lý ảnh sản phẩm.")
        product = service.get_product_detail(product_code)
        if product is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm.")

        content = await file.read(MAX_PRODUCT_IMAGE_BYTES + 1)
        if not content:
            raise HTTPException(status_code=422, detail="Tệp ảnh đang trống.")
        if len(content) > MAX_PRODUCT_IMAGE_BYTES:
            raise HTTPException(status_code=413, detail="Ảnh sản phẩm không được vượt quá 5 MB.")
        image_type = _product_image_extension(content)
        if image_type is None:
            raise HTTPException(status_code=415, detail="Chỉ chấp nhận ảnh JPEG, PNG hoặc WebP hợp lệ.")

        extension, media_type = image_type
        filename = uuid.uuid4().hex + extension
        PRODUCT_IMAGE_DIRECTORY.mkdir(parents=True, exist_ok=True)
        image_path = PRODUCT_IMAGE_DIRECTORY / filename
        image_path.write_bytes(content)
        image_url = f"/api/v1/products/images/{filename}"
        alt_text = alt.strip()
        if len(alt_text) > 255:
            image_path.unlink(missing_ok=True)
            image_path = None
            raise HTTPException(status_code=422, detail="Mô tả ảnh không được vượt quá 255 ký tự.")

        repository = SanPhamRepository(context.db)
        connection = repository._connection()
        cursor = connection.cursor()
        image_id, primary = _insert_product_image(
            cursor, product_code, image_url, alt_text or product.get("tensp"),
            is_primary if is_primary is not None else True,
        )
        connection.commit()
        _notify_image_change()
        return {
            "uploaded": True,
            "product_code": product_code,
            "image_id": image_id,
            "image_url": image_url,
            "media_type": media_type,
            "is_primary": primary,
        }
    except HTTPException:
        if connection is not None:
            connection.rollback()
        if image_path is not None:
            image_path.unlink(missing_ok=True)
        raise
    except Exception as exc:
        if connection is not None:
            connection.rollback()
        if image_path is not None:
            image_path.unlink(missing_ok=True)
        logger.exception("Không thể tải ảnh sản phẩm %s", product_code)
        raise service_error(exc) from exc
    finally:
        if cursor is not None:
            cursor.close()
        if file is not None:
            await file.close()


@router.put("/{product_code}/images/primary")
def set_primary_product_asset(
    product_code: str,
    payload: ProductPrimaryAssetWrite,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    """Gán ảnh đã được quản lý thủ công trong web/public/assets/products."""
    require_page(context, "products")
    service = _service(context)
    connection = None
    cursor = None
    try:
        if not _image_management_allowed(service):
            raise HTTPException(status_code=403, detail="Bạn không có quyền quản lý ảnh sản phẩm.")

        product = service.get_product_detail(product_code)
        if product is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm.")

        image_url = payload.image_url.strip()
        filename = _local_product_asset_filename(image_url)
        if filename is None:
            raise HTTPException(
                status_code=422,
                detail="Đường dẫn ảnh phải thuộc /assets/products/ và dùng JPEG, PNG hoặc WebP.",
            )

        asset_root = PRODUCT_IMAGE_DIRECTORY.resolve()
        image_path = (PRODUCT_IMAGE_DIRECTORY / filename).resolve()
        if image_path.parent != asset_root or not image_path.is_file():
            raise HTTPException(
                status_code=404,
                detail="Không tìm thấy tệp ảnh trong web/public/assets/products.",
            )

        repository = SanPhamRepository(context.db)
        connection = repository._connection()
        cursor = connection.cursor()
        image_id, primary = _insert_product_image(
            cursor, product_code, image_url,
            payload.alt.strip() or product.get("tensp"),
            payload.is_primary if payload.is_primary is not None else True,
        )
        connection.commit()
        _notify_image_change()
        return {
            "created": True,
            "product_code": product_code,
            "image_id": image_id,
            "image_url": image_url,
            "is_primary": primary,
        }
    except HTTPException:
        if connection is not None:
            connection.rollback()
        raise
    except Exception as exc:
        if connection is not None:
            connection.rollback()
        logger.exception("Không thể gán ảnh assets cho sản phẩm %s", product_code)
        raise service_error(exc) from exc
    finally:
        if cursor is not None:
            cursor.close()


@router.patch("/{product_code}/images/{image_id}/primary")
def make_product_image_primary(
    product_code: str,
    image_id: int,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "products")
    service = _service(context)
    if not _image_management_allowed(service):
        raise HTTPException(status_code=403, detail="Bạn không có quyền quản lý ảnh sản phẩm.")
    connection = None
    cursor = None
    try:
        connection = SanPhamRepository(context.db)._connection()
        cursor = connection.cursor()
        cursor.execute("""
            SELECT LA_ANH_DAI_DIEN FROM dbo.ANH_SAN_PHAM WITH (UPDLOCK, HOLDLOCK)
            WHERE MASP = ? AND MAANH = ?;
        """, product_code, image_id)
        image = cursor.fetchone()
        if image is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy ảnh của sản phẩm.")
        if image[0]:
            connection.commit()
            return {"updated": True, "image_id": image_id, "is_primary": True}
        cursor.execute("""
            UPDATE dbo.ANH_SAN_PHAM
            SET LA_ANH_DAI_DIEN = 0
            WHERE MASP = ? AND LA_ANH_DAI_DIEN = 1;
        """, product_code)
        cursor.execute("""
            UPDATE dbo.ANH_SAN_PHAM
            SET LA_ANH_DAI_DIEN = 1
            WHERE MASP = ? AND MAANH = ?;
        """, product_code, image_id)
        connection.commit()
        _notify_image_change()
        return {"updated": True, "image_id": image_id, "is_primary": True}
    except HTTPException:
        if connection is not None:
            connection.rollback()
        raise
    except Exception as exc:
        if connection is not None:
            connection.rollback()
        logger.exception("Không thể đặt ảnh đại diện cho sản phẩm %s", product_code)
        raise service_error(exc) from exc
    finally:
        if cursor is not None:
            cursor.close()


@router.delete("/{product_code}/images/{image_id}")
def delete_product_image(
    product_code: str,
    image_id: int,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "products")
    service = _service(context)
    if not _image_management_allowed(service):
        raise HTTPException(status_code=403, detail="Bạn không có quyền quản lý ảnh sản phẩm.")
    connection = None
    cursor = None
    orphaned_upload: Path | None = None
    try:
        connection = SanPhamRepository(context.db)._connection()
        cursor = connection.cursor()
        cursor.execute("""
            SELECT URL_ANH, LA_ANH_DAI_DIEN
            FROM dbo.ANH_SAN_PHAM WITH (UPDLOCK, HOLDLOCK)
            WHERE MASP = ? AND MAANH = ?;
        """, product_code, image_id)
        image = cursor.fetchone()
        if image is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy ảnh của sản phẩm.")

        image_url = str(image[0])
        was_primary = bool(image[1])
        cursor.execute("""
            DELETE FROM dbo.ANH_SAN_PHAM
            WHERE MASP = ? AND MAANH = ?;
        """, product_code, image_id)

        if was_primary:
            cursor.execute("""
                UPDATE dbo.ANH_SAN_PHAM
                SET LA_ANH_DAI_DIEN = 0
                WHERE MASP = ? AND LA_ANH_DAI_DIEN = 1;
            """, product_code)
            cursor.execute("""
                SELECT TOP (1) MAANH
                FROM dbo.ANH_SAN_PHAM
                WHERE MASP = ?
                ORDER BY THUTU, MAANH;
            """, product_code)
            replacement = cursor.fetchone()
            if replacement is not None:
                cursor.execute("""
                    UPDATE dbo.ANH_SAN_PHAM
                    SET LA_ANH_DAI_DIEN = 1
                    WHERE MASP = ? AND MAANH = ?;
                """, product_code, int(replacement[0]))

        uploaded_filename = _uploaded_product_image_filename(image_url)
        if uploaded_filename:
            cursor.execute("""
                SELECT COUNT_BIG(*)
                FROM dbo.ANH_SAN_PHAM
                WHERE URL_ANH = ?;
            """, image_url)
            if int(cursor.fetchone()[0]) == 0:
                candidate = (PRODUCT_IMAGE_DIRECTORY / uploaded_filename).resolve()
                if candidate.parent == PRODUCT_IMAGE_DIRECTORY.resolve():
                    orphaned_upload = candidate

        connection.commit()
        if orphaned_upload is not None:
            try:
                orphaned_upload.unlink(missing_ok=True)
            except OSError:
                logger.warning(
                    "Không thể dọn tệp ảnh không còn tham chiếu: %s",
                    orphaned_upload,
                    exc_info=True,
                )
        _notify_image_change()
        return {"deleted": True, "image_id": image_id, "image_url": image_url}
    except HTTPException:
        if connection is not None:
            connection.rollback()
        raise
    except Exception as exc:
        if connection is not None:
            connection.rollback()
        logger.exception("Không thể xóa ảnh %s của sản phẩm %s", image_id, product_code)
        raise service_error(exc) from exc
    finally:
        if cursor is not None:
            cursor.close()


@router.get("/{product_code}/edit")
def get_product_for_edit(
    product_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "products")
    try:
        permissions = _service(context).get_permissions()
        if not permissions.get("can_edit"):
            raise HTTPException(status_code=403, detail="Bạn không có quyền chỉnh sửa sản phẩm.")
        product = _service(context).get_product_for_edit(product_code)
        return {"item": _json_product(product), "permissions": permissions}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể tải sản phẩm để chỉnh sửa")
        raise service_error(exc) from exc


@router.get("/{product_code}")
def get_product_detail(
    product_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "products")
    try:
        product = _service(context).get_product_detail(product_code)
        if product is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm.")
        return {"item": vietnam_fields(product, "web_updated_at"), "permissions": _service(context).get_permissions()}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể tải chi tiết sản phẩm")
        raise service_error(exc) from exc


@router.post("")
def create_product(
    payload: ProductWrite,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "products")
    service = _service(context)
    try:
        permissions = service.get_permissions()
        if not permissions.get("can_add"):
            raise HTTPException(status_code=403, detail="Bạn không có quyền thêm sản phẩm.")
        code = service.save_product(_product_payload(payload), product_code=None)
        return {"created": True, "product_code": code}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể thêm sản phẩm")
        raise service_error(exc) from exc


@router.put("/{product_code}")
def update_product(
    product_code: str,
    payload: ProductWrite,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "products")
    service = _service(context)
    try:
        permissions = service.get_permissions()
        if not permissions.get("can_edit"):
            raise HTTPException(status_code=403, detail="Bạn không có quyền chỉnh sửa sản phẩm.")
        code = service.save_product(_product_payload(payload), product_code=product_code)
        return {"updated": True, "product_code": code}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể cập nhật sản phẩm %s", product_code)
        raise service_error(exc) from exc


@router.delete("/{product_code}")
def delete_product(
    product_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    require_page(context, "products")
    service = _service(context)
    try:
        permissions = service.get_permissions()
        if not permissions.get("can_delete"):
            raise HTTPException(status_code=403, detail="Bạn không có quyền xóa sản phẩm.")
        name = service.soft_delete_product(product_code)
        return {"deleted": True, "product_code": product_code, "product_name": name}
    except ProductHasStockError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể xóa mềm sản phẩm %s", product_code)
        raise service_error(exc) from exc
