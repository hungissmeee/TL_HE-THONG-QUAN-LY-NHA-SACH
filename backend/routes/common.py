"""Helpers dùng chung cho các API phân hệ."""

from fastapi import HTTPException


def require_page(context, page_key: str) -> None:
    permissions = set(context.principal.get("permissions") or [])
    if page_key not in permissions:
        raise HTTPException(status_code=403, detail="Bạn không có quyền truy cập chức năng này.")


def service_error(error: Exception) -> HTTPException:
    if isinstance(error, ValueError):
        return HTTPException(status_code=422, detail=str(error))
    if isinstance(error, LookupError):
        return HTTPException(status_code=404, detail=str(error))
    return HTTPException(status_code=400, detail=str(error) or "Không thể thực hiện thao tác.")
