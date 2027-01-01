"""Helpers dùng chung cho các API phân hệ."""

import json

from fastapi import HTTPException, Response
from fastapi.encoders import jsonable_encoder


def private_json(data: dict) -> Response:
    # Only for explicit response dictionaries. Walk large lists once, delegating
    # Decimal and date/time values to the same encoder used by FastAPI.
    body = json.dumps(data, default=jsonable_encoder, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return Response(body, media_type="application/json", headers={"Cache-Control": "private, no-store"})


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
