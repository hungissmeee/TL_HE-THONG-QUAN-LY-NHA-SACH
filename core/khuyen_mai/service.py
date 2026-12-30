"""Service nghiệp vụ chương trình khuyến mãi."""

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from core.khuyen_mai.repository import KhuyenMaiRepository


class KhuyenMaiService:
    def __init__(self, repository):
        if not isinstance(repository, KhuyenMaiRepository):
            raise TypeError("repository phải là KhuyenMaiRepository.")
        self.repository = repository

    def get_employee_role(self, username):
        return self.repository.get_employee_role(username)

    def list_promotions(self, keyword="", show_deleted=False):
        return self.repository.list_promotions(keyword, bool(show_deleted))

    def get_promotion(self, promotion_code):
        code = str(promotion_code or "").strip()
        if not code:
            raise ValueError("Mã khuyến mãi không hợp lệ.")
        promotion = self.repository.get_promotion(code)
        if promotion is None:
            raise LookupError("Không tìm thấy chương trình khuyến mãi.")
        return promotion

    @staticmethod
    def _parse_datetime(value, field_name):
        if isinstance(value, datetime):
            result = value
        else:
            try:
                result = datetime.fromisoformat(str(value).strip())
            except (TypeError, ValueError):
                raise ValueError(f"{field_name} không hợp lệ.")
        if result.tzinfo is not None:
            raise ValueError(
                f"{field_name} phải dùng giờ Việt Nam, không kèm timezone."
            )
        return result.replace(microsecond=0)

    def create_promotion(self, data, can_manage=False):
        return self.repository.create_promotion(self._promotion_data(data, can_manage))

    def update_promotion(self, code, data, can_manage=False):
        if not code or not code.strip() or len(code) > 32:
            raise ValueError("Mã khuyến mãi không hợp lệ.")
        return self.repository.create_promotion(self._promotion_data(data, can_manage), edit_code=code)

    def _promotion_data(self, data, can_manage):
        if not can_manage:
            raise PermissionError("Chỉ Admin/Quản lý được thêm khuyến mãi.")
        data = dict(data or {})
        name = str(data.get("name") or "").strip()
        if not name:
            raise ValueError("Tên chương trình không được để trống.")
        if len(name) > 100:
            raise ValueError("Tên chương trình không được vượt quá 100 ký tự.")
        try:
            rate = Decimal(str(data.get("discount_rate")))
        except (TypeError, ValueError, InvalidOperation):
            raise ValueError("Tỷ lệ giảm phải là số hợp lệ.")
        if not rate.is_finite() or rate < 0 or rate > 100:
            raise ValueError("Tỷ lệ giảm phải nằm trong khoảng 0 đến 100%.")
        rate = rate.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        start_at = self._parse_datetime(data.get("start_at"), "Thời gian bắt đầu")
        end_at = self._parse_datetime(data.get("end_at"), "Thời gian kết thúc")
        if end_at <= start_at:
            raise ValueError("Thời gian kết thúc phải sau thời gian bắt đầu.")
        scope = data.get("scope", "pos")
        minimum = data.get("minimum_subtotal", 0)
        if type(minimum) is not int or not 0 <= minimum <= 9_999_999_999_999:
            raise ValueError("Giá trị đơn tối thiểu phải là số đồng nguyên không âm.")
        maximum = data.get("max_discount", 0)
        if type(maximum) is not int or not 0 <= maximum <= 9_999_999_999_999:
            raise ValueError("Mức giảm tối đa phải là số đồng nguyên không âm.")
        limit = data.get("usage_limit", 0)
        if type(limit) is not int or not 0 <= limit <= 2_147_483_647:
            raise ValueError("Số lượt dùng phải là số nguyên không âm.")
        budget = data.get("budget", 0)
        if type(budget) is not int or not 0 <= budget <= 9_999_999_999_999:
            raise ValueError("Ngân sách phải là số đồng nguyên không âm.")
        account = data.get("per_account_limit", 0)
        quantity = data.get("minimum_quantity", 0)
        public = data.get("is_public", False)
        bundle = data.get("require_bundle", False)
        if any(type(n) is not int or not 0 <= n <= 2_147_483_647 for n in (account, quantity)):
            raise ValueError("Số lượng và lượt mỗi tài khoản phải là số nguyên không âm.")
        if type(public) is not bool or type(bundle) is not bool:
            raise ValueError("Tùy chọn công khai và mua đủ bộ không hợp lệ.")
        if public and scope == "pos":
            raise ValueError("Không thể công khai mã tại quầy lên Shop.")
        if bundle and (scope != "items" or len(data.get("items") or []) < 2):
            raise ValueError("Chọn ít nhất hai mặt hàng khác nhau để tạo bộ.")
        if (maximum or limit or budget or account or quantity) and scope not in {"shop", "items", "shipping"}:
            raise ValueError("Chỉ mã dành riêng cho Shop được đặt hạn mức.")
        voucher = (data.get("voucher_code") or "").strip().upper() or None
        if voucher and voucher.startswith("PHIEU-") and (scope != "pos" or len(voucher) == 6):
            raise ValueError("Mã PHIEU- cần có phần mã phía sau và chỉ áp dụng tại quầy.")
        items = data.get("items") or []
        tier = data.get("minimum_tier", 0)
        tiers = data.get("member_tiers", [])
        if (not isinstance(tiers, list) or any(type(t) is not int or t not in (1, 2, 3, 4) for t in tiers)
                or len(set(tiers)) != len(tiers) or (tiers and (tier or scope not in {"shop", "items", "shipping"}))):
            raise ValueError("Chọn các hạng hội viên hợp lệ cho voucher Shop.")
        if type(tier) is not int or not 0 <= tier <= 3 or (tier and scope not in {"shop", "items", "shipping"}):
            raise ValueError("Hạng tối thiểu chỉ dành cho voucher Shop.")
        if scope in {"flash", "direct"}:
            if minimum or public or not 0 < rate < 100:
                raise ValueError("Khuyến mãi tự động yêu cầu tỷ lệ từ 0,01% đến 99,99%, không đặt ngưỡng đơn hoặc công khai mã.")
            self.validate_items(items)
            if any(i["kind"] != "percent" or Decimal(str(i["value"])) != rate for i in items):
                raise ValueError("Tất cả mặt hàng phải dùng tỷ lệ của chương trình.")
        if scope not in {"pos", "shop", "both", "items", "shipping", "flash", "direct"}:
            raise ValueError("Phạm vi không hợp lệ.")
        if not voucher or not re.fullmatch(r"[A-Z0-9_-]{3,32}", voucher):
            raise ValueError("Mã khuyến mãi cần 3–32 ký tự gồm chữ không dấu, số, gạch ngang hoặc gạch dưới.")
        elif scope == "items":
            self.validate_items(items)
            if rate != 0:
                raise ValueError("Voucher mặt hàng không cộng thêm giảm toàn đơn.")
        elif scope == "shipping":
            if not 0 < rate <= 100:
                raise ValueError("Tỷ lệ giảm phí giao phải lớn hơn 0% và không vượt 100%.")
        elif scope != "pos" and not 0 < rate < 100:
            raise ValueError("Mức giảm toàn đơn trên Shop phải lớn hơn 0% và nhỏ hơn 100%.")
        if scope not in {"items", "flash", "direct"} and items:
            raise ValueError("Phạm vi này không cho phép chọn sản phẩm.")
        return {
            "scope": scope, "minimum_tier": tier, "member_tiers": tiers, "voucher_code": voucher, "items": items,
            "minimum_subtotal": minimum, "max_discount": maximum,
            "per_account_limit": account, "minimum_quantity": quantity,
            "is_public": public, "require_bundle": bundle,
            "usage_limit": limit, "budget": budget,
            "name": name,
            "discount_rate": rate,
            "start_at": start_at,
            "end_at": end_at,
        }

    def rename_promotion(self, promotion_code, name, can_manage=False):
        if not can_manage:
            raise PermissionError("Chỉ Admin/Quản lý được đổi tên khuyến mãi.")
        code = str(promotion_code or "").strip()
        name = str(name or "").strip()
        if not code:
            raise ValueError("Mã khuyến mãi không hợp lệ.")
        if not name:
            raise ValueError("Tên chương trình không được để trống.")
        if len(name) > 100:
            raise ValueError("Tên chương trình không được vượt quá 100 ký tự.")
        return self.repository.rename_promotion(code, name)

    def soft_delete_promotion(self, promotion_code, can_manage=False):
        if not can_manage:
            raise PermissionError("Chỉ Admin/Quản lý được xóa khuyến mãi.")
        code = str(promotion_code or "").strip()
        if not code:
            raise ValueError("Mã khuyến mãi không hợp lệ.")
        return self.repository.soft_delete_promotion(code)

    @staticmethod
    def validate_items(items):
        if not items or len(items) > 10000:
            raise ValueError("Chọn từ 1 đến 10.000 mặt hàng.")
        codes = set()
        for item in items:
            code = item["product_code"].strip().casefold()
            if not code or code in codes:
                raise ValueError("Có mã mặt hàng trống hoặc trùng.")
            codes.add(code)
            value = Decimal(str(item["value"]))
            kind = item["kind"]
            if kind not in {"percent", "amount"} or not value.is_finite() or value <= 0:
                raise ValueError("Mức giảm từng món phải lớn hơn 0.")
            if kind == "percent" and value >= 100:
                raise ValueError("Mức giảm từng món phải nhỏ hơn 100%.")
            if kind == "amount" and value != int(value):
                raise ValueError("Số tiền giảm phải là số đồng nguyên.")

    def update_voucher_items(self, code, items):
        if not code.strip() or len(code) > 32:
            raise ValueError("Mã khuyến mãi không hợp lệ.")
        self.validate_items(items)
        self.repository.update_voucher_items(code, items)
