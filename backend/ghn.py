"""GHN two-level addresses, single-parcel quotes and shipment API."""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import time
import unicodedata
from concurrent.futures import Future
from dataclasses import asdict, dataclass, field, replace
from decimal import Decimal
from functools import lru_cache
from threading import Lock

import httpx
from dotenv import dotenv_values
from fastapi import HTTPException

from backend import PROJECT_ROOT

GATEWAYS = {
    "staging": "https://dev-online-gateway.ghn.vn/shiip/public-api",
    "production": "https://online-gateway.ghn.vn/shiip/public-api",
}
PREVIEW_TICKET_SECONDS = 600  # Permission to send contact details after a route error.
TRACKING = re.compile(r"[a-zA-Z0-9_-]{1,100}")
SHOP_LIST = "/v2/shop/all"
SHOP_REGISTER = "/v2/shop/register"
FEE_PATH = "/v2/shipping-order/fee"
PREVIEW_PATH = "/v2/shipping-order/preview"
CREATE_PATH = "/v2/shipping-order/create"
CLIENT_DETAIL_PATH = "/v2/shipping-order/detail-by-client-code"
ORDER_FEE_PATH = "/v2/shipping-order/soc"
PRINT_PATH = "/v2/a5/gen-token"
SERVICES_PATH = "/v2/shipping-order/available-services"
COMMON_SERVER_ERRORS = ("SERVER_ERR_COMMON", "SERVER_ERROR_COMMON")
logger = logging.getLogger("bookstore.ghn")
OPERATIONS = {
    SHOP_LIST: "kiểm tra cửa hàng",
    SHOP_REGISTER: "đăng ký kho lấy hàng",
    "/master-data/province": "tra tỉnh/thành ba cấp",
    "/master-data/district": "tra quận/huyện",
    "/master-data/ward": "tra phường/xã ba cấp",
    "/v3/master-data/province/all": "tra tỉnh/thành",
    "/v3/master-data/ward/all-by-province-id": "tra phường/xã",
    SERVICES_PATH: "kiểm tra dịch vụ theo tuyến",
    FEE_PATH: "tính phí",
    CREATE_PATH: "tạo vận đơn",
    CLIENT_DETAIL_PATH: "tra vận đơn theo mã yêu cầu",
    ORDER_FEE_PATH: "tra cước vận đơn",
    PRINT_PATH: "lấy nhãn in vận đơn",
    PREVIEW_PATH: "xem trước vận đơn",
    "/v2/shipping-order/detail": "tra vận đơn",
    "/v2/switch-status/cancel": "hủy vận đơn",
    "/v2/switch-status/return": "yêu cầu trả hàng",
}


@dataclass(frozen=True)
class Account:
    environment: str
    token: str = field(repr=False)


@dataclass(frozen=True)
class Config(Account):
    shop_id: int
    webhook_secret: str = field(repr=False, default="")


def read_account() -> tuple[Account | None, list[str]]:
    """Return invalid field names for local diagnostics without exposing their values."""
    env = os.getenv("BOOKSTORE_GHN_ENV", "staging").strip().lower()
    token = os.getenv("BOOKSTORE_GHN_TOKEN", "").strip()
    invalid = []
    if env not in GATEWAYS:
        invalid.append("BOOKSTORE_GHN_ENV")
    if not token or not token.isascii() or not token.isprintable():
        invalid.append("BOOKSTORE_GHN_TOKEN")
    return (None if invalid else Account(env, token)), invalid


def read_config() -> tuple[Config | None, list[str]]:
    account, invalid = read_account()
    shop = os.getenv("BOOKSTORE_GHN_SHOP_ID", "").strip()
    if not re.fullmatch(r"[1-9][0-9]{0,9}", shop):
        invalid.append("BOOKSTORE_GHN_SHOP_ID")
    if account is None or invalid:
        return None, invalid
    return Config(environment=account.environment, token=account.token, shop_id=int(shop),
                  webhook_secret=os.getenv("BOOKSTORE_GHN_WEBHOOK_SECRET", "").strip()), []


def configured() -> Config | None:
    return read_config()[0]


def require_config() -> Config:
    config = configured()
    if not config:
        raise HTTPException(503, "Chưa cấu hình dịch vụ GHN.")
    return config


class InvalidResponse(HTTPException):
    """A successful HTTP response with an unexpected payload."""

    def __init__(self, detail="Phản hồi GHN không hợp lệ. Hãy kiểm tra lại trên GHN.", *, reason="INVALID_RESPONSE"):
        self.reason = reason  # Fixed local diagnostic, never the carrier response body.
        super().__init__(502, detail)


class RejectedRequest(HTTPException):
    """Safe public error plus a machine-readable reason for the local diagnostic."""

    def __init__(self, path, status, result):
        self.http_status = status
        self.path = path
        self.operation = OPERATIONS.get(path, "xử lý yêu cầu")
        code = result.get("code_message")
        code = code.strip() if isinstance(code, str) else ""
        self.ghn_code = code if len(code) <= 80 and re.fullmatch(r"[A-Z]+(?:_[A-Z0-9]+)+|UNAUTHORIZED", code) else None
        # RejectedRequest also covers malformed envelopes and gateway failures.
        # Only a definite client error can release a non-idempotent cancellation.
        error_code = result.get("code")
        self.client_rejection = (
            error_code in (400, 401, 403, 404, 409, 422) and status in (200, error_code)
            and self.ghn_code not in COMMON_SERVER_ERRORS
        )
        # Staging uses SERVER_ERR_COMMON for several unrelated failures. Never
        # retain free-form carrier messages, which may contain contact details.
        self.service_lookup_unavailable = (
            path == SERVICES_PATH and status == 400 and error_code in (None, 400)
            and self.ghn_code in COMMON_SERVER_ERRORS
        )
        message = result.get("message")
        self.warehouse_error = (
            path in (CREATE_PATH, PREVIEW_PATH) and status == 400
            and self.ghn_code in COMMON_SERVER_ERRORS
            and isinstance(message, str)
            and "không lấy được thông tin kho" in unicodedata.normalize("NFC", message).casefold()
        )
        if self.warehouse_error:
            super().__init__(503, f"GHN không lấy được thông tin kho khi {self.operation}. "
                             "Kiểm tra kho lấy hàng và kho nhận hoàn trên GHN theo đúng Shop ID.")
            return
        super().__init__(*_rejection(path, status, result))


WARD_ERRORS = {"SEND_WARD_IS_INVALID", "RECEIVE_WARD_IS_INVALID", "WARD_IS_INVALID"}


def ward_rejected(exc: RejectedRequest, path=FEE_PATH) -> bool:
    return (exc.path == path and exc.http_status == 400 and exc.status_code == 422
            and exc.ghn_code in WARD_ERRORS)


def _rejection(path, status, result) -> tuple[int, str]:
    # Only display fixed messages. GHN's free-form message can contain customer data.
    action = OPERATIONS.get(path, "xử lý yêu cầu")
    code = result.get("code_message")
    reason = result.get("code")
    if status == 429 or reason == 429:
        return 503, f"GHN đang giới hạn yêu cầu khi {action}. Vui lòng thử lại sau."
    if code in ("CLIENT_NOT_OWNER_OF_SHOP", "CLIENT_NOT_BELONG_OF_SHOP"):
        return 502, f"GHN từ chối khi {action}. Tài khoản chưa có quyền dùng Shop ID này ({code})."
    if code == "SHOP_NO_ACTIVE":
        return 502, f"GHN báo cửa hàng chưa hoạt động khi {action} (SHOP_NO_ACTIVE)."
    if code == "SHOP_INFO_ERROR":
        return 503, f"GHN chưa xác nhận được thông tin cửa hàng khi {action}. Vui lòng liên hệ nhà sách."
    if status in (401, 403) or reason in (401, 403) or code in ("UNAUTHORIZED", "TOKEN_IS_INVALID"):
        return 502, f"GHN từ chối xác thực khi {action} (HTTP {status}). Nhà sách cần kiểm tra quyền truy cập."
    if code == "PHONE_INVALID" and path == SHOP_REGISTER:
        return 422, "GHN từ chối số điện thoại của kho. Hãy kiểm tra lại số liên hệ."
    if code == "PHONE_INVALID" and path in (CREATE_PATH, PREVIEW_PATH):
        return 422, f"GHN từ chối số điện thoại khi {action}. Kiểm tra số liên hệ của kho và người nhận."
    if code in ("SEND_WARD_IS_INVALID", "RECEIVE_WARD_IS_INVALID"):
        return 422, (f"GHN chưa xác định được phường/xã trên tuyến này khi {action}. "
                     "Kiểm tra phường/xã và địa chỉ chi tiết. Nếu đã đúng, vui lòng liên hệ nhà sách.")
    if code == "WARD_IS_INVALID":
        return 422, f"GHN chưa xác định được tuyến khi {action}. Kiểm tra số nhà, đường và phường/xã (WARD_IS_INVALID)."
    if code == "ROUTE_NOT_FOUND_SERVICE":
        return 422, f"GHN không có tuyến phù hợp khi {action}. Hãy kiểm tra địa chỉ giao hàng."
    if code == "SERVICE_NOT_FOUND_CONFIG_FEE":
        return 503, f"GHN chưa có bảng giá cho tuyến này khi {action}. Vui lòng liên hệ nhà sách."
    if status >= 500 or code in COMMON_SERVER_ERRORS:
        return 502, f"Máy chủ GHN gặp lỗi khi {action}. Vui lòng thử lại sau."
    if code == "USER_ERR_COMMON":
        return 502, f"GHN báo dữ liệu không hợp lệ khi {action} (USER_ERR_COMMON)."
    return 502, f"GHN từ chối khi {action} (HTTP {status}). Vui lòng liên hệ nhà sách."


@dataclass
class FeeBudget:
    """One retry and a shared wait budget for all COD adjustments in a quote."""
    deadline: float = field(default_factory=lambda: time.monotonic() + 45)
    retried: bool = False
    pickup: dict | None = None
    explicit_pickup: bool = False

    def timeout(self) -> httpx.Timeout:
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise HTTPException(504, "Đã hết thời gian tính phí GHN. Vui lòng lấy phí lại sau.")
        return httpx.Timeout(min(5, remaining), read=min(20, remaining))


def _send(config, path, headers, query, body, budget):
    action = OPERATIONS.get(path, "xử lý yêu cầu")
    if path in (FEE_PATH, PREVIEW_PATH):
        budget = budget or FeeBudget()
    elif path not in (SHOP_LIST, SERVICES_PATH):
        budget = None  # Never replay registration, shipment creation or cancellation.
    while True:
        timeout = budget.timeout() if budget else httpx.Timeout(7, connect=3)
        if path in (SHOP_LIST, SERVICES_PATH) and budget:
            timeout = httpx.Timeout(min(timeout.read, 7), connect=min(timeout.connect, 3))
        start = time.monotonic()
        try:
            return httpx.request(
                "GET" if body is None else "POST", GATEWAYS[config.environment] + path,
                headers=headers, params=query, json=body, timeout=timeout, follow_redirects=False,
            )
        except httpx.HTTPError as exc:
            elapsed = time.monotonic() - start
            # Do not log exception text, headers, URL parameters or the request/response body.
            transient = isinstance(exc, (
                httpx.TimeoutException, httpx.ReadError, httpx.WriteError, httpx.RemoteProtocolError,
            ))
            retry = bool(path == FEE_PATH and budget and not budget.retried and transient
                         and budget.deadline - time.monotonic() > 1)
            logger.warning("[GHN] %s | %s | %s | %.2fs | retry=%s",
                           config.environment, action, type(exc).__name__, elapsed, retry)
            if retry:
                budget.retried = True
                time.sleep(0.25)
                continue
            if budget and isinstance(exc, httpx.TimeoutException):
                raise HTTPException(504, "GHN phản hồi quá chậm khi tính phí. Vui lòng lấy phí lại sau.") from None
            raise HTTPException(502, f"Kết nối đến GHN bị gián đoạn khi {action}. Vui lòng thử lại sau.") from None


def request(config: Account, path: str, *, query=None, body=None, budget: FeeBudget | None = None):
    """Keep credentials server-side. Never propagate provider payloads containing recipient data."""
    if path == SHOP_REGISTER and config.environment != "staging":
        raise HTTPException(403, "Chỉ cho phép đăng ký kho thử nghiệm trên GHN staging.")
    headers = {"Token": config.token, "Content-Type": "application/json"}
    if path != SHOP_LIST:
        if not isinstance(config, Config):
            raise HTTPException(503, "Chưa cấu hình mã cửa hàng GHN.")
        headers["ShopId"] = str(config.shop_id)
    response = _send(config, path, headers, query, body, budget)
    try:
        result = response.json()
    except ValueError:
        result = None
    if not isinstance(result, dict):
        if response.is_success:
            reason = "EMPTY_BODY" if not response.content.strip() else "INVALID_JSON_OBJECT"
            raise InvalidResponse(f"GHN không trả về đối tượng JSON khi {OPERATIONS.get(path, 'xử lý yêu cầu')}.",
                                  reason=reason)
        result = {}
    if not response.is_success or result.get("code") != 200:
        raise RejectedRequest(path, response.status_code, result)
    data = result.get("data")
    if path == SHOP_LIST:
        if data is None or isinstance(data, list):
            return {"shops": data}
        if not isinstance(data, dict):
            raise InvalidResponse("GHN trả về trường data sai định dạng khi liệt kê cửa hàng.")
        return data
    expected = list if "/master-data/" in path or path.startswith("/v2/switch-status/") or path == SERVICES_PATH else dict
    if "data" not in result:
        raise InvalidResponse(reason="MISSING_DATA")
    if data is None:
        raise InvalidResponse(reason="NULL_DATA")
    if not isinstance(data, expected):
        raise InvalidResponse(reason="INVALID_DATA_TYPE")
    if expected is list and not all(isinstance(i, dict) for i in data):
        raise InvalidResponse(reason="INVALID_ROW")
    return data


def shops_for_account(config: Account, *, budget: FeeBudget | None = None):
    offset = 0
    for _ in range(50):
        data = request(config, SHOP_LIST, query={"offset": offset, "limit": 20}, budget=budget)
        if "shops" not in data:
            raise InvalidResponse("GHN không trả về trường data.shops.")
        shops = data["shops"]
        if shops is None or shops == []:
            if offset == 0:
                raise InvalidResponse(
                    "GHN trả về danh sách cửa hàng trống. Kiểm tra xem tài khoản đã có cửa hàng "
                    "và địa chỉ lấy hàng trong môi trường này chưa."
                )
            break
        if not isinstance(shops, list) or not all(isinstance(shop, dict) for shop in shops):
            raise InvalidResponse("Danh sách data.shops không đúng định dạng.")
        for shop in shops:
            if not re.fullmatch(r"[1-9][0-9]{0,9}", str(shop.get("_id", ""))):
                raise InvalidResponse("GHN trả về cửa hàng thiếu mã _id hợp lệ.")
            yield shop
        next_offset = data.get("last_offset")
        if next_offset in (None, 0):
            break
        if type(next_offset) is not int or next_offset <= offset:
            raise InvalidResponse("Không đọc được trang tiếp theo trong danh sách cửa hàng GHN.")
        offset = next_offset
    else:
        raise InvalidResponse("Chưa kiểm tra hết danh sách cửa hàng. Hãy đối chiếu Shop ID trên GHN.")


def _catalog_rows(config: Config, province: int | None):
    """Page through GHN v3 before filtering disabled records or checking parents."""
    path = "/v3/master-data/" + ("ward/all-by-province-id" if province else "province/all")
    for offset in range(0, 4000, 200):
        params = {"offset": offset, "limit": 200}
        if province:
            params["province_id"] = province
        page = request(config, path, query=params)
        yield from page
        if len(page) < 200:
            return
    raise InvalidResponse()


@lru_cache(maxsize=80)
def _catalog(config: Config, province: int | None, hour: int):
    rows = []
    seen = set()
    for row in _catalog_rows(config, province):
        if row.get("status") != 1 or (province and row.get("parent_id") != province):
            continue
        key, name = row.get("_id"), row.get("name")
        # Use the same unpadded name for quotes, the address book and SQL.
        name = name.strip() if isinstance(name, str) else ""
        try:
            name_bytes = len(name.encode("utf-16-le"))
        except UnicodeEncodeError:
            raise InvalidResponse("Tên địa giới GHN không hợp lệ.") from None
        if (type(key) is not int or not 0 < key <= 2147483647 or key in seen
                or not name or name_bytes > (240 if province else 200)):
            raise InvalidResponse("Danh mục địa chỉ GHN trả về mã hoặc tên không hợp lệ.")
        seen.add(key)
        rows.append({"_id": key, "name": name})
    if not rows:
        # Do not cache a transient empty response for the rest of the hour.
        raise InvalidResponse("GHN chưa trả về địa chỉ đang hoạt động. Vui lòng thử lại.")
    return rows


def inspect_wards(config: Config, province_name: str):
    """Diagnostic only. Resolve the province from GHN, then read all its public rows."""
    province = _match(regions(config), province_name, province=True)
    rows = list(_catalog_rows(config, province["_id"]))
    if not rows:
        raise InvalidResponse("GHN không trả về phường/xã cho tỉnh đã chọn.")
    return province, rows


# Keep only active lookups here. The LRU holds successful results, while
# concurrent callers share even a failed request without caching the failure.
_region_guard = Lock()
_region_pending: dict[tuple[Config, int | None, int], Future] = {}


def _cached_region(config, province, hour):
    key = (config, province, hour)
    with _region_guard:
        pending = _region_pending.get(key)
        leader = pending is None
        if leader:
            pending = _region_pending[key] = Future()
    if not leader:
        return pending.result()

    try:
        rows = _catalog(*key)
    except BaseException as exc:
        pending.set_exception(exc)
        raise
    else:
        pending.set_result(rows)
        return rows
    finally:
        with _region_guard:
            del _region_pending[key]


def regions(config: Config, province_id: int | None = None) -> list[dict]:
    """Only expose active GHN IDs and canonical names. Never query an arbitrary parent."""
    hour = int(time.time()) // 3600
    if province_id is not None:
        _by_id(_cached_region(config, None, hour), province_id)
    return _cached_region(config, province_id, hour)


def _by_id(rows, key: int):
    for row in rows:
        if row["_id"] == key:
            return row
    raise HTTPException(422, "Mã tỉnh hoặc phường/xã GHN không còn hợp lệ. Vui lòng chọn lại địa chỉ.")


@dataclass(frozen=True)
class Location:
    province_id: int
    ward_id: int
    province: str
    ward: str
    spelling: str = "original"

    @classmethod
    def from_regions(cls, province, ward):
        return cls(province["_id"], ward["_id"], province["name"], ward["name"])

    def order_parts(self, street: str) -> tuple[str, str]:
        """Keep the accepted delivery text in the order, separate from the address book."""
        detail = street_detail(street, self.ward, self.province)
        if self.spelling == "original":
            return detail, self.province
        if self.spelling == "number":
            detail = detail[3:] if detail.casefold().startswith("số ") else "Số " + detail
        prefix = "TP. " if self.spelling == "tp" else "Thành phố "
        return detail, prefix + self.province

    def route(self, street: str) -> dict:
        detail, city = self.order_parts(street)
        return {"is_new_to_address": True, "to_ward_id_v2": self.ward_id,
                "to_address_v2": delivery_address(detail, self.ward, city)}

    def spellings(self, street: str):
        yield self
        # Never change the ward, guess a road type, strip an alley or substitute a nearby point.
        if self.province != "Huế" or not self.ward.startswith("Phường "):
            return
        yield replace(self, spelling="city")
        yield replace(self, spelling="tp")
        detail = street_detail(street, self.ward, self.province)
        if re.match(r"^(?:số )?[0-9]+[a-z]?(?:[/\-][0-9]+[a-z]?)*(?:, | )\S", detail, re.I):
            numbered = replace(self, spelling="number")
            if len(numbered.order_parts(detail)[0].encode("utf-16-le")) <= 510:
                yield numbered


def selected_location(config: Config, province_id: int, ward_id: int) -> Location:
    hour = int(time.time()) // 3600
    province = _by_id(_cached_region(config, None, hour), province_id)
    ward = _by_id(_cached_region(config, province_id, hour), ward_id)
    return Location.from_regions(province, ward)


def named_location(config: Config, province_name: str, ward_name: str,
                   *, ward_spellings: tuple[str, ...] = ()) -> Location:
    """Resolve the public test destinations in the setup and diagnostic tools."""
    hour = int(time.time()) // 3600
    province = _match(_cached_region(config, None, hour), province_name, province=True)
    ward = _match(_cached_region(config, province["_id"], hour), ward_name, *ward_spellings)
    return Location.from_regions(province, ward)


def _region_name(value: str, *, province=False) -> str:
    value = unicodedata.normalize("NFC", " ".join(value.casefold().split()))
    # Keep ward type and Vietnamese tone marks to avoid cross-ward collisions.
    return re.sub(r"^(?:thành phố|tp\.?|tỉnh)\s+", "", value) if province else value


def _match(rows, name: str, *spellings: str, province=False):
    targets = {_region_name(value, province=province) for value in (name, *spellings)}
    matches = [row for row in rows if isinstance(row.get("name"), str)
               and _region_name(row["name"], province=province) in targets]
    if len(matches) != 1 or type(matches[0].get("_id")) is not int:
        raise HTTPException(422, "Không xác định được duy nhất một địa chỉ GHN. Hãy kiểm tra lại tỉnh và phường/xã.")
    return matches[0]


def _spec(name, default):
    try:
        value = int(os.getenv("BOOKSTORE_GHN_" + name) or default)
        if value > 0:
            return value
    except ValueError:
        pass
    raise HTTPException(503, "Cấu hình đóng gói GHN không hợp lệ.")


def parcel(quantity: int, subtotal: Decimal, *, measured=(), allow_zero=False) -> dict:
    """Stack flat items, using defaults only for missing units or measurements."""
    weight = _spec("PACKING_G", 100)
    height_mm = 20
    length_mm = width_mm = 0
    lines = list(measured)
    remaining = quantity - sum(count for count, _ in lines)
    if remaining < 0 or any(count <= 0 for count, _ in lines):
        raise HTTPException(409, "Số lượng đóng gói không khớp với giỏ hàng.")
    if remaining:
        lines.append((remaining, {}))
    for count, spec in lines:
        weight += count * (spec.get("weight_g") or _spec("ITEM_G", 350))
        height_mm += count * (spec.get("height_mm") or _spec("ITEM_CM", 2) * 10)
        a = spec.get("length_mm") or _spec("LENGTH_CM", 28) * 10
        b = spec.get("width_mm") or _spec("WIDTH_CM", 22) * 10
        length_mm = max(length_mm, a, b)
        width_mm = max(width_mm, min(a, b))
    # GHN expects whole cm. Round up after multiplying quantities and stacking.
    length, width, height = ((mm + 9) // 10 for mm in (length_mm, width_mm, height_mm))
    if quantity <= 0 or weight >= 20000 or max(length, width, height) > 200:
        raise HTTPException(422, "Kiện hàng vượt giới hạn GHN một kiện nhẹ. Hãy tách thành các đơn nhỏ hơn.")
    if subtotal != int(subtotal) or not (0 if allow_zero else 1) <= subtotal <= 5_000_000:
        raise HTTPException(422, "GHN cần giá trị hàng nguyên đồng và tối đa 5 triệu đồng. Vui lòng tách đơn.")
    return dict(weight=weight, length=length, width=width, height=height,
                service_type_id=2, insurance_value=int(subtotal))


def _sign(config, info, payload, session_hash, receiver=None, discounts=None):
    binding = [config.environment, config.shop_id, session_hash, payload.cart_revision,
               payload.province_id, payload.ward_id, payload.address_detail.strip(),
               payload.payment_method, info]
    if getattr(payload, "voucher_code", None):
        binding.extend([payload.voucher_code, sorted((discounts or {}).items())])
    if receiver is not None:
        binding.extend([receiver.receiver_name.strip(), receiver.receiver_phone.strip()])
    message = json.dumps(binding, separators=(",", ":"), ensure_ascii=False).encode()
    key = hmac.digest(config.token.encode(), b"BookHub/GHN/quote/v2", "sha256")
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def street_detail(street: str, ward: str, province: str) -> str:
    """Remove only matching administrative suffixes of a pasted full address."""
    street = unicodedata.normalize("NFC", street)
    parts = [" ".join(part.split()) for part in street.split(",") if part.strip()]
    # A full address can have been pasted and then expanded again by an older UI.
    # The stored street must still be the same when the parcel is dispatched.
    while parts:
        if _region_name(parts[-1], province=True) == _region_name(province, province=True):
            parts.pop()
        elif _region_name(parts[-1]) == _region_name(ward):
            parts.pop()
        else:
            break
    if not parts:
        raise HTTPException(422, "Vui lòng nhập số nhà, tên đường hoặc thôn/ấp để GHN xác định điểm giao.")
    detail = ", ".join(parts)
    if len(detail.encode("utf-16-le")) > 2 * 255:
        raise HTTPException(422, "Địa chỉ chi tiết quá dài. Vui lòng rút gọn số nhà, tên đường hoặc thôn/ấp.")
    return detail


def delivery_address(street: str, ward: str, province: str) -> str:
    return ", ".join((street_detail(street, ward, province), ward, province))


def destination(config, province_name, ward_name, street):
    location = named_location(config, province_name, ward_name)
    return location.province, location.ward, location.route(street)


def _pickup_codes(config: Config, budget: FeeBudget) -> dict:
    """Get only codes from the registered pickup. Service discovery only needs its district."""
    for shop in shops_for_account(config, budget=budget):
        if int(shop["_id"]) != config.shop_id:
            continue
        if str(shop.get("status")) != "1":
            break
        district, ward = shop.get("district_id"), shop.get("ward_code")
        codes = {}
        if re.fullmatch(r"[1-9][0-9]{0,9}", str(district)):
            codes["from_district_id"] = int(district)
        if isinstance(ward, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,32}", ward) and ward.strip("0"):
            codes.update(is_new_from_address=False, from_ward_code=ward)
        return codes
    raise HTTPException(503, "GHN chưa xác nhận được cửa hàng lấy hàng. Vui lòng liên hệ nhà sách.")


def fee_for_cod(config, route, package, cod: int, budget: FeeBudget) -> tuple[int, dict]:
    """Use the registered origin explicitly only if the implicit route fails."""
    def fetch(current_route):
        return request(config, FEE_PATH, body={**current_route, **package, "cod_value": cod}, budget=budget)

    if budget.explicit_pickup and budget.pickup:
        route = {**route, **budget.pickup}
    try:
        data = fetch(route)
    except RejectedRequest as exc:
        if (not ward_rejected(exc) or exc.ghn_code != "SEND_WARD_IS_INVALID"
                or "from_district_id" in route or "is_new_from_address" in route):
            raise
        if budget.pickup is None:
            budget.pickup = _pickup_codes(config, budget)
        if not {"from_district_id", "from_ward_code"} <= budget.pickup.keys():
            raise HTTPException(503, "GHN chưa xác nhận được địa chỉ kho lấy hàng. Vui lòng liên hệ nhà sách.")
        budget.explicit_pickup = True
        route = {**route, **budget.pickup}
        data = fetch(route)
    price = data.get("total")
    if type(price) is not int or price < 0:
        raise InvalidResponse()
    return price, route


def calculate_fee(config, route, package, subtotal: int, payment_method: str, *, budget=None, shipping_saving=None) -> int:
    budget = budget or FeeBudget()

    def fetch(cod):
        nonlocal route
        price, route = fee_for_cod(config, route, package, cod, budget)
        return price

    return _price_with_cod(fetch, subtotal, payment_method, shipping_saving)


def shipment_receiver(name, phone, street, ward, province):
    # GHN v3 names the city "Huế". Only the free-text delivery line uses its expanded spelling.
    canonical = "Huế" if province in ("TP. Huế", "Thành phố Huế") else province
    return dict(to_name=name, to_phone=phone, to_province_name=canonical, to_ward_name=ward,
                to_address=delivery_address(street, ward, province))


def _preview_price(data):
    price = data.get("total_fee")
    if data.get("order_code") != "" or type(price) is not int or price < 0:
        raise InvalidResponse()
    return price


def preview_fee(config, receiver, package, subtotal, payment_method, *, budget=None, shipping_saving=None):
    """GHN preview uses the same two-level names and body as dispatch. It never creates a shipment."""
    budget = budget or FeeBudget()

    def fetch(cod):
        body = shipment_body(receiver, package, cod)
        return _preview_price(request(config, PREVIEW_PATH, body=body, budget=budget))

    return _price_with_cod(fetch, subtotal, payment_method, shipping_saving)


def service_types(config: Config, district: int, route: dict, *, budget=None) -> set[int]:
    services = request(config, SERVICES_PATH, body={
        "shop_id": config.shop_id, "from_district": district, **route,
    }, budget=budget)
    if any(type(item.get("service_type_id")) is not int for item in services):
        raise InvalidResponse(reason="INVALID_SERVICE_TYPE")
    return {item["service_type_id"] for item in services}


@dataclass(frozen=True)
class ServiceChoice:
    service_type_id: int | None
    spelling: str
    checks: dict[str, str]


def choose_service(config, district, location, street, service, *, budget=None):
    """Distinguish an unavailable lookup from a list that excludes the requested service."""
    if not district:
        return ServiceChoice(None, "original", {"services": "NO_PICKUP_DISTRICT"})
    checks = {}
    for candidate in location.spellings(street):
        if candidate.spelling not in ("original", "tp"):
            continue
        key = "services" if candidate.spelling == "original" else "services_tp"
        route = candidate.route(street)
        try:
            types = service_types(config, district, route, budget=budget)
        except InvalidResponse as exc:
            checks[key] = exc.reason
            if exc.reason != "NULL_DATA":
                break
        except RejectedRequest as exc:
            if config.environment == "staging" and exc.service_lookup_unavailable:
                # A failed lookup says nothing about the route. Keep any earlier NOT_LISTED.
                checks[key] = exc.ghn_code
                if "NOT_LISTED" not in checks.values():
                    logger.warning("[GHN] staging | %s | HTTP %s | code_message = %s | thử tính phí trực tiếp",
                                   exc.operation, exc.http_status, exc.ghn_code)
                break
            if not ward_rejected(exc, SERVICES_PATH):
                raise
            checks[key] = exc.ghn_code
        else:
            if service in types:
                checks[key] = "OK"
                return ServiceChoice(service, candidate.spelling, checks)
            checks[key] = "NOT_LISTED"
    return ServiceChoice(None, "original", checks)


def price_destination(config, location, street, package, subtotal, payment_method, *,
                      contact=None, choice=None, budget=None, shipping_saving=None):
    """Only a rejected ward permits another spelling. All attempts share one time budget."""
    budget = budget or FeeBudget()
    candidates = location.spellings(street)
    if choice:
        if choice.service_type_id is not None:
            package = {**package, "service_type_id": choice.service_type_id}
        elif "NOT_LISTED" in choice.checks.values():
            raise HTTPException(422, "GHN chưa có dịch vụ hàng nhẹ cho địa chỉ này. Giỏ hàng vẫn được giữ.")
        # When discovery is inconclusive, only an actual fee can validate the route.
        if choice.spelling != "original":
            candidates = iter(sorted(candidates, key=lambda item: item.spelling != choice.spelling))
    candidate = next(candidates)
    while True:
        try:
            if contact is None:
                fee = calculate_fee(config, candidate.route(street), package, subtotal, payment_method, budget=budget,
                                    shipping_saving=shipping_saving)
            else:
                detail, city = candidate.order_parts(street)
                receiver = shipment_receiver(*contact, detail, candidate.ward, city)
                fee = preview_fee(config, receiver, package, subtotal, payment_method, budget=budget,
                                    shipping_saving=shipping_saving)
            return fee, candidate
        except RejectedRequest as exc:
            if not ward_rejected(exc, PREVIEW_PATH if contact is not None else FEE_PATH):
                raise
            candidate = next(candidates, None)
            if candidate is None:
                raise


def _price_with_cod(fetch, subtotal, payment_method, shipping_saving=None):
    fee = 0
    # COD includes shipping. Require a quote for the amount actually collected.
    for _ in range(3):
        customer_fee = fee - (shipping_saving(fee) if shipping_saving else 0)
        cod = subtotal + customer_fee if payment_method == "COD" else 0
        price = fetch(cod)
        net_price = price - (shipping_saving(price) if shipping_saving else 0)
        if net_price > 50_000_000 - subtotal:
            raise InvalidResponse()
        if not cod or net_price == customer_fee:
            return price
        fee = price
    raise HTTPException(503, "Phí thu hộ GHN thay đổi. Vui lòng lấy lại phí.")


def _quote_config_status(config: Config) -> str:
    """Compare with the file only for diagnostics. Never silently switch the active shop."""
    try:
        saved = dotenv_values(PROJECT_ROOT / ".env", encoding="utf-8-sig", interpolate=False)
    except (OSError, UnicodeError):
        return "không đọc được .env"
    fields = {
        "BOOKSTORE_GHN_ENV": config.environment,
        "BOOKSTORE_GHN_SHOP_ID": str(config.shop_id),
        "BOOKSTORE_GHN_TOKEN": config.token,
    }
    different = []
    checked = 0
    for key, value in fields.items():
        raw = (saved.get(key) or "").strip()
        if not raw or "${" in raw:
            continue
        checked += 1
        if key == "BOOKSTORE_GHN_ENV":
            raw = raw.lower()
        if raw != value:
            different.append(key)
    if different:
        return "khác .env ở " + ", ".join(different) + ". Kiểm tra biến môi trường và khởi động lại backend."
    return "khớp .env" if checked == len(fields) else "chưa đối chiếu đủ cấu hình trong .env"


def _preview_ticket(config, payload, session_hash, location, expires):
    info = ["allow-preview", expires, asdict(location)]
    return f"{expires}." + _sign(config, info, payload, session_hash)


def _check_preview_ticket(config, payload, session_hash, location):
    ticket = payload.preview.ticket
    expires = int(ticket.split(".", 1)[0])
    expected = _preview_ticket(config, payload, session_hash, location, expires)
    if expires <= time.time() or not hmac.compare_digest(ticket, expected):
        raise HTTPException(409, "Yêu cầu xem trước đã hết hạn hoặc địa chỉ đã đổi. Vui lòng lấy phí lại.")


def quote(config, payload, cart, session_hash, *, measured=(), discounts=None, shipping_saving=None,
          internal_fee=None):
    if not cart["items"] or cart["revision"] != payload.cart_revision:
        raise HTTPException(409, "Giỏ hàng đã thay đổi. Vui lòng kiểm tra lại trước khi lấy phí.")
    package = parcel(cart["item_count"], cart["subtotal"], measured=measured)
    subtotal = int(cart["subtotal"])
    preview = payload.preview
    def signed_quote(fee, location, source):
        info = [fee, asdict(location), package, source]
        token = json.dumps([info, _sign(config, info, payload, session_hash, preview, discounts)], ensure_ascii=False)
        return {"quote": token, "shipping_fee": fee, "total": subtotal + fee, "weight": package["weight"]}

    if internal_fee is not None:
        if config.environment != "staging" or preview:
            raise HTTPException(409, "Phương thức giao hàng đã thay đổi. Hãy lấy lại phí.")
        location = selected_location(config, payload.province_id, payload.ward_id)
        location.order_parts(payload.address_detail)
        return {**signed_quote(internal_fee, location, "internal"), "shipping_method": "INTERNAL"}

    location = None
    try:
        location = selected_location(config, payload.province_id, payload.ward_id)
        contact = choice = None
        budget = FeeBudget()
        if preview:
            _check_preview_ticket(config, payload, session_hash, location)
            contact = (preview.receiver_name, preview.receiver_phone)
        else:
            street = street_detail(payload.address_detail, location.ward, location.province)
            budget.pickup = _pickup_codes(config, budget)
            choice = choose_service(config, budget.pickup.get("from_district_id"), location, street,
                                    package["service_type_id"], budget=budget)
        fee, location = price_destination(config, location, payload.address_detail, package, subtotal,
                                          payload.payment_method, contact=contact, choice=choice, budget=budget,
                                          shipping_saving=shipping_saving)
    except RejectedRequest as exc:
        # The web access log only shows BookHub's status, which may differ from GHN's.
        logger.warning("[GHN] Shop | %s | %s | HTTP %s | code_message = %s | %s",
                       config.environment, exc.operation, exc.http_status, exc.ghn_code or "không có mã chuẩn",
                       _quote_config_status(config))
        if location and not preview and ward_rejected(exc):
            # Only a failed fee request unlocks preview. Sending name and phone requires a second click.
            expires = int(time.time()) + PREVIEW_TICKET_SECONDS
            exc.detail = {
                "message": "GHN chưa xác định được tuyến. Kiểm tra số nhà, tên đường hoặc thôn/tổ có thuộc phường/xã đã chọn.",
                "preview_ticket": _preview_ticket(config, payload, session_hash, location, expires),
            }
        if exc.path == PREVIEW_PATH and exc.ghn_code in WARD_ERRORS and exc.status_code == 422:
            exc.detail = ("GHN chưa định tuyến được địa chỉ này cả khi xem trước. "
                          "Hãy kiểm tra số nhà, tên đường hoặc thôn/tổ thuộc phường đã chọn. "
                          "Nếu đã đúng, vui lòng báo nhà sách. Giỏ hàng vẫn được giữ.")
        raise
    # A quote is scoped to the checkout inputs, not the elapsed reading time.
    return signed_quote(fee, location, "preview" if preview else "fee")


def verify_quote(config, payload, session_hash, *, discounts=None, internal_fee=None):
    try:
        info, signature = json.loads(payload.ghn_quote)
        if not isinstance(info, list) or len(info) != 4 or info[3] not in ("preview", "fee", "internal"):
            raise ValueError
        fee, saved, package, source = info
        expected = _sign(config, info, payload, session_hash, payload if source == "preview" else None, discounts)
        if not hmac.compare_digest(signature, expected):
            raise ValueError
        if (source == "internal") != (payload.shipping_method == "INTERNAL"):
            raise HTTPException(422, "Phương thức vận chuyển không khớp với báo giá.")
        if source == "internal":
            if config.environment != "staging" or fee != internal_fee:
                raise ValueError
        elif internal_fee is not None:
            raise ValueError
        location = Location(**saved)
    except (TypeError, ValueError, RecursionError):
        raise HTTPException(409, "Phí vận chuyển đã thay đổi. Hãy kiểm tra lại tổng tiền trước khi đặt.") from None
    return Decimal(fee), location, package


def shipment_body(receiver, package, cod):
    return {
        **package, **receiver, "is_new_to_address": True,
        "payment_type_id": 1, "cod_amount": cod, "required_note": "CHOXEMHANGKHONGTHU",
        "content": "Sách và văn phòng phẩm",
    }


def _staff_request(config, path, body):
    try:
        return request(config, path, body=body)
    except RejectedRequest as exc:
        logger.warning("[GHN] Admin | %s | %s | HTTP %s | code_message = %s | warehouse_error=%s",
                       config.environment, exc.operation, exc.http_status,
                       exc.ghn_code or "không có mã chuẩn", exc.warehouse_error)
        raise


def preview_shipment(config, client_code, receiver, package, cod):
    """Use the order's agreed COD, including shipping. Do not recalculate the buyer's total."""
    return preview_body(config, {**shipment_body(receiver, package, cod), "client_order_code": client_code})


def preview_body(config, body):
    return _preview_price(_staff_request(config, PREVIEW_PATH, body))


def create(config, client_code, receiver, package, cod):
    return create_body(config, {**shipment_body(receiver, package, cod), "client_order_code": client_code})


def create_body(config, body):
    data = _staff_request(config, CREATE_PATH, body)
    code, fee = data.get("order_code"), data.get("total_fee")
    if not isinstance(code, str) or not TRACKING.fullmatch(code) or type(fee) is not int or fee < 0:
        raise InvalidResponse()
    return code, fee


def detail_by_client_code(config, client_code, cod):
    data = request(config, CLIENT_DETAIL_PATH, query={"client_order_code": client_code})
    code, shop_id = data.get("order_code"), data.get("shop_id")
    # Without a locally known tracking number, even a cancellation must match the client code.
    if (not isinstance(code, str) or not TRACKING.fullmatch(code)
            or type(shop_id) is not int or shop_id != config.shop_id
            or data.get("client_order_code") != client_code):
        raise InvalidResponse("Không xác minh được mã vận đơn, mã yêu cầu hoặc cửa hàng GHN.")
    if type(data.get("cod_amount")) is not int or data["cod_amount"] != cod:
        raise HTTPException(409, "Tiền thu hộ trên GHN không khớp với đơn hàng. Cần đối soát trước khi lưu mã.")
    return data


def order_fee(config, code):
    data = request(config, ORDER_FEE_PATH, query={"order_code": code})
    detail = data.get("detail")
    if data.get("order_code") != code or not isinstance(detail, dict):
        raise InvalidResponse("Chưa xác minh được cước của vận đơn GHN.")
    # GHN omits total for a zero fee. Reject empty or unrelated payloads.
    if "total" not in detail and type(detail.get("main_service")) is int and detail["main_service"] >= 0:
        return 0
    total = detail.get("total")
    if type(total) is not int or total < 0:
        raise InvalidResponse("Cước vận đơn GHN không hợp lệ.")
    return total


def label_url(config, code):
    """Request an A5 label for one stored shipment. Never expose the account token."""
    if not isinstance(code, str) or not TRACKING.fullmatch(code):
        raise InvalidResponse()
    data = request(config, PRINT_PATH, body={"order_codes": [code]})
    token = data.get("token")
    if not isinstance(token, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", token) or token == config.token:
        raise InvalidResponse()
    origin = GATEWAYS[config.environment].split("/shiip/")[0]
    return f"{origin}/a5/public-api/printA5?token={token}"


# The carrier controls all other transitions. These are requests, never local events.
SWITCH_ACTIONS = {
    "cancel": ("cancel", {"ready_to_pick", "picking", "money_collect_picking"}, "hủy vận đơn"),
    "return": ("return", {"storing", "delivery_fail", "waiting_to_return"}, "trả hàng"),
}


def can_cancel(status):
    return status in SWITCH_ACTIONS["cancel"][1]


def allowed_actions(status):
    # A cancellation is an order decision with a public reason, never a shipment button.
    return ["return"] if status in SWITCH_ACTIONS["return"][1] else []


class SwitchRefused(HTTPException):
    """GHN explicitly returned result=false for the requested tracking code."""


def switch_status(config, code, action):
    endpoint, _, label = SWITCH_ACTIONS[action]
    body = {"order_codes": [code]}
    if action == "cancel":
        body["reason_code"] = "GHN-CANCEL-OTHER"
    data = request(config, "/v2/switch-status/" + endpoint, body=body)
    if len(data) != 1 or data[0].get("order_code") != code or type(data[0].get("result")) is not bool:
        raise InvalidResponse()
    if not data[0]["result"]:
        raise SwitchRefused(409, f"GHN chưa chấp nhận yêu cầu {label}. Hãy đồng bộ lại vận đơn.")


def detail(config, code, client_code):
    data = request(config, "/v2/shipping-order/detail", query={"order_code": code})
    shop_id = data.get("shop_id")
    if data.get("order_code") != code or type(shop_id) is not int or shop_id != config.shop_id:
        raise InvalidResponse("Mã vận đơn hoặc cửa hàng GHN không khớp. Chưa đồng bộ vận đơn.")
    # GHN can clear client_order_code after cancellation. A conflicting code is never valid.
    received = data.get("client_order_code")
    cleared_on_cancel = data.get("status") == "cancel" and received in (None, "")
    if received != client_code and not cleared_on_cancel:
        raise InvalidResponse("Mã đơn đối tác trên GHN không khớp. Chưa đồng bộ vận đơn.")
    return data
