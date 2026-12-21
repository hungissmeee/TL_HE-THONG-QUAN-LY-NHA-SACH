"""Recover incomplete product forms and private image files without publishing them."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from tempfile import TemporaryFile
from typing import Annotated, BinaryIO, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from backend.app import AuthenticatedContext, get_authenticated_context
from backend.form_drafts import FormDraft, FormDrafts, owner
from backend.routes import products
from backend.routes.common import require_page

router = APIRouter(prefix="/api/v1/product-drafts", tags=["products"])
Code = Annotated[str, Field(min_length=1, max_length=20)]
Codes = Annotated[list[Code], Field(max_length=100)]
ImageKey = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
AssetKey = Annotated[str, Field(max_length=1040)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Start(Input):
    product_code: Code | None = None


class Image(Input):
    key: ImageKey
    name: str = Field(max_length=512)
    alt: str = Field(max_length=255)


class Asset(Input):
    key: AssetKey
    image_url: str = Field(max_length=1000)
    alt: str = Field(max_length=255)


class Contents(Input):
    # Keep unfinished numbers, dates and optional inputs as typed. ProductWrite validates on save.
    fields: dict[Annotated[str, Field(max_length=32)], Annotated[str, Field(max_length=250)]] = Field(max_length=20)
    description: str = Field(max_length=51000)
    type: Literal["book", "other"]
    publisher: str = Field(max_length=20)
    brand: str = Field(max_length=20)
    authors: Codes
    genres: Codes
    bookCategories: Codes
    removedImageIds: list[int] = Field(max_length=products.MAX_PRODUCT_IMAGES)
    files: list[Image] = Field(max_length=products.MAX_PRODUCT_IMAGES)
    assetPathInput: str = Field(max_length=1000)
    pendingAssets: list[Asset] = Field(max_length=products.MAX_PRODUCT_IMAGES)
    primaryImageId: int | None
    primaryPendingKey: ImageKey | None
    primaryAssetKey: AssetKey | None


class Update(Input):
    version: int = Field(gt=0)
    contents: Contents | None


@dataclass
class ProductDraft(FormDraft[Contents]):
    code: str | None = None
    images: dict[str, BinaryIO] = field(default_factory=dict)
    reading: asyncio.Lock = field(default_factory=asyncio.Lock)

    def file_keys(self):
        return {item.key for item in self.contents.files} if self.contents else set()

    def apply(self, data: Update):
        self.update(data.version, data.contents)
        for key in self.images.keys() - self.file_keys():
            self.images.pop(key).close()

    def release(self):
        super().release()
        for stream in self.images.values():
            stream.close()
        self.images.clear()


ProductDrafts = FormDrafts[ProductDraft]


@dataclass
class Access:
    context: AuthenticatedContext
    permissions: dict
    drafts: ProductDrafts

    def allowed(self, code):
        return self.permissions.get("can_edit" if code else "can_add")

    def check(self, code):
        if not self.allowed(code):
            raise HTTPException(403, "Bạn không có quyền thao tác với bản nháp sản phẩm này.")

    def get(self, key, *, parked=False):
        draft = self.drafts.get(key, self.context, parked=parked)
        self.check(draft.code)
        return draft


def staff(request: Request, response: Response,
          context: AuthenticatedContext = Depends(get_authenticated_context, scope="function")):
    require_page(context, "products")
    response.headers["Cache-Control"] = "private, no-store"
    return Access(context, products._service(context).get_permissions(), request.app.state.product_drafts)


Staff = Annotated[Access, Depends(staff, scope="function")]


@router.post("")
async def start(data: Start, access: Staff):
    access.check(data.product_code)
    draft = ProductDraft(owner(access.context), code=data.product_code)
    return {"handle": access.drafts.open(draft, access.context.session_id)}


@router.get("")
async def recoveries(access: Staff):
    items = []
    for key, draft in access.drafts.parked.items():
        if draft.username == owner(access.context) and access.allowed(draft.code):
            label = f"Sửa {draft.code}" if draft.code else "Thêm mới"
            name = draft.contents.fields.get("tensp", "").strip() or "Chưa đặt tên"
            items.append({"id": key, "updated_at": draft.updated_at, "product": f"{label} · {name}", "quantity": 1})
    return {"items": items}


@router.post("/{handle}/change")
async def change(handle: str, data: Update, access: Staff):
    draft = access.get(handle)
    draft.apply(data)
    access.drafts.touch(draft)
    return {"version": draft.version, "uploaded": list(draft.images)}


@router.post("/{handle}/leave")
async def leave(handle: str, access: Staff, data: Update | None = None):
    draft = access.get(handle)
    draft.ensure_open()
    if data:
        draft.apply(data)
    return {"parked": access.drafts.park(draft)}


@router.post("/{key}/resume")
async def resume(key: str, access: Staff):
    draft = access.get(key, parked=True)
    product = None
    if draft.code:
        result = await run_in_threadpool(products.get_product_for_edit, draft.code, access.context)
        product = result["item"]
    handle = access.drafts.resume(key, access.context)
    return {"handle": handle, "item": product, "permissions": access.permissions,
            "contents": draft.contents, "uploaded": list(draft.images)}


@router.post("/{key}/discard")
async def discard(key: str, access: Staff):
    access.get(key, parked=True)
    access.drafts.discard(key)
    return {"discarded": True}


def temporary_image(content: bytes):
    stream = TemporaryFile()
    stream.write(content)
    stream.seek(0)
    return stream


@router.post("/{handle}/files/{key}")
async def upload(handle: str, key: ImageKey, file: UploadFile, access: Staff):
    access.get(handle).ensure_open()
    content = await file.read(products.MAX_PRODUCT_IMAGE_BYTES + 1)
    if len(content) > products.MAX_PRODUCT_IMAGE_BYTES or not products._product_image_extension(content):
        raise HTTPException(422, "Ảnh nháp phải là JPEG, PNG hoặc WebP và không quá 5 MB.")
    stream = await run_in_threadpool(temporary_image, content)
    try:
        # Recheck after the upload. A newer snapshot may have removed or saved this image.
        draft = access.get(handle)
        draft.ensure_open()
        if key not in draft.file_keys():
            raise HTTPException(409, "Ảnh đã bị bỏ khỏi bản nháp.")
        if key not in draft.images:
            draft.images[key] = stream
            stream = None
        access.drafts.touch(draft)
        return {"uploaded": True}
    finally:
        if stream:
            stream.close()


def read_image(stream: BinaryIO):
    stream.seek(0)
    return stream.read()


@router.get("/{handle}/files/{key}")
async def download(handle: str, key: ImageKey, access: Staff):
    # Concurrent downloads share the same temporary file offset.
    async with access.get(handle).reading:
        stream = access.get(handle).images.get(key)
        if stream is None:
            raise HTTPException(404, "Ảnh nháp không còn khả dụng.")
        try:
            content = await run_in_threadpool(read_image, stream)
        except ValueError as exc:  # Discarded during the read.
            raise HTTPException(404, "Ảnh nháp không còn khả dụng.") from exc
    return Response(content, media_type="application/octet-stream",
                    headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.post("/{handle}/save")
async def save(handle: str, data: products.ProductWrite, access: Staff):
    draft = access.get(handle)
    if draft.saved:
        return {"product_code": draft.saved, ("updated" if draft.code else "created"): True}
    draft.ensure_open()
    draft.saving = True
    try:
        if draft.code:
            result = await run_in_threadpool(products.update_product, draft.code, data, access.context)
        else:
            result = await run_in_threadpool(products.create_product, data, access.context)
        draft.saved = result["product_code"]
        draft.release()
        return result
    finally:
        draft.saving = False
        access.drafts.touch(draft)
