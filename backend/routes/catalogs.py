"""API cho tác giả, thể loại, nhà xuất bản và thương hiệu."""

import logging
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.routes.common import require_page, service_error
from core.catalog_config import CATALOGS
from core.danh_muc.repository import CatalogRepository
from core.danh_muc.service import CatalogService

logger = logging.getLogger("bookstore.web.catalogs")
router = APIRouter(prefix="/api/v1/catalogs", tags=["catalogs"])


class CatalogWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    extra: str | None = Field(default=None, max_length=255)


def _service(context: AuthenticatedContext, catalog_type: str) -> CatalogService:
    if catalog_type not in CATALOGS:
        raise HTTPException(status_code=404, detail="Loại danh mục không tồn tại.")
    return CatalogService(CatalogRepository(context.db, catalog_type))


def _require_catalog_access(context: AuthenticatedContext, catalog_type: str) -> None:
    permissions = set(context.principal.get("permissions") or [])
    required = "book_categories" if catalog_type == "book_categories" else "authors"
    if required not in permissions:
        raise HTTPException(status_code=403, detail="Bạn không có quyền quản lý danh mục.")


def _record(catalog_type: str, item: dict) -> dict:
    config = CATALOGS[catalog_type]
    fields = config["fields"]
    extra = item.get(fields[2][0]) if len(fields) > 2 else None
    return {
        "code": item.get(config["id_column"]),
        "name": item.get(fields[1][0]),
        "extra": extra,
    }


@router.get("/{catalog_type}")
def list_catalog_records(
    catalog_type: str,
    keyword: str = Query(default="", max_length=200),
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_catalog_access(context, catalog_type)
    service = _service(context, catalog_type)
    try:
        records = service.list_records(keyword)
        try:
            can_delete = service.can_soft_delete()
        except Exception:
            logger.info("SQL Login hiện tại không có quyền thực thi xóa danh mục.")
            can_delete = False
        can_write = context.principal["user"]["role"] in {"Quản trị hệ thống", "Quản lý", "Nhân viên kho"}
        return {
            "catalog_type": catalog_type,
            "items": [_record(catalog_type, item) for item in records],
            "permissions": {"can_add": can_write, "can_edit": can_write, "can_delete": can_delete},
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể tải danh mục %s", catalog_type)
        raise service_error(exc) from exc


@router.get("/{catalog_type}/next-code")
def next_catalog_code(
    catalog_type: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_catalog_access(context, catalog_type)
    service = _service(context, catalog_type)
    try:
        return {"code": service.preview_next_code()}
    except Exception as exc:
        logger.exception("Không thể sinh mã danh mục %s", catalog_type)
        raise service_error(exc) from exc


@router.post("/{catalog_type}")
def create_catalog_record(
    catalog_type: str,
    payload: CatalogWrite,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_catalog_access(context, catalog_type)
    service = _service(context, catalog_type)
    try:
        config = CATALOGS[catalog_type]
        values = []
        for field in config["fields"]:
            if field[0] == config["id_column"]:
                values.append(None)
            elif field is config["fields"][1]:
                values.append(payload.name)
            else:
                values.append(payload.extra)
        code = service.create_record(values)
        return {"created": True, "code": code}
    except Exception as exc:
        logger.exception("Không thể thêm danh mục %s", catalog_type)
        raise service_error(exc) from exc


@router.put("/{catalog_type}/{record_code}")
def update_catalog_record(
    catalog_type: str,
    record_code: str,
    payload: CatalogWrite,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_catalog_access(context, catalog_type)
    service = _service(context, catalog_type)
    try:
        config = CATALOGS[catalog_type]
        values = [payload.name]
        if len(config["fields"]) > 2:
            values.append(payload.extra)
        service.update_record(record_code, values)
        return {"updated": True, "code": record_code}
    except Exception as exc:
        logger.exception("Không thể cập nhật danh mục %s/%s", catalog_type, record_code)
        raise service_error(exc) from exc


@router.delete("/{catalog_type}/{record_code}")
def delete_catalog_record(
    catalog_type: str,
    record_code: str,
    context: AuthenticatedContext = Depends(get_authenticated_context),
):
    _require_catalog_access(context, catalog_type)
    service = _service(context, catalog_type)
    try:
        if not service.can_soft_delete():
            raise HTTPException(status_code=403, detail="Chỉ Quản lý hoặc Admin được xóa mềm danh mục.")
        service.soft_delete(record_code)
        return {"deleted": True, "code": record_code}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Không thể xóa mềm danh mục %s/%s", catalog_type, record_code)
        raise service_error(exc) from exc
