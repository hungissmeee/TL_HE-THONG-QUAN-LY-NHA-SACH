"""Apply one Shop voucher to the merchandise, before quoting freight."""

import json
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from math import ceil

from fastapi import HTTPException


@dataclass(frozen=True)
class Discount:
    promotion: str | None
    lines: dict[str, int]
    max_discount: int = 0

    @property
    def total(self):
        return sum(self.lines.values())


def _dong(amount):
    return int(amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _cap_discounts(discounts: dict[str, int], maximum: int) -> dict[str, int]:
    """Allocate whole đồng by largest remainder, breaking equal remainders by SKU."""
    total = sum(discounts.values())
    if not maximum or total <= maximum:
        return discounts
    shares = {}
    remainders = {}
    for code, amount in discounts.items():
        shares[code], remainders[code] = divmod(amount * maximum, total)
    remaining = maximum - sum(shares.values())
    ranked = sorted(shares, key=lambda code: (-remainders[code], code))
    for code in ranked[:remaining]:
        shares[code] += 1
    return shares


def apply_voucher(cursor, voucher, lines):
    """lines maps SKU to (original unit price, quantity) read from SQL."""
    if not voucher:
        return Discount(None, {})
    cursor.execute("EXEC dbo.sp_TraVoucherShop ?, ?", voucher, json.dumps(list(lines)))
    rules = cursor.fetchall()
    if not rules:
        raise HTTPException(409, "Voucher không hợp lệ, chưa bắt đầu hoặc đã hết hạn.")
    promotion, rate, scope = rules[0][:3]
    minimum, maximum, remaining_uses, remaining_budget = rules[0][6:10]
    if remaining_uses is not None and remaining_uses <= 0:
        raise HTTPException(409, "Voucher đã hết lượt sử dụng. Hãy chọn mã khác hoặc bỏ mã.")
    subtotal = sum(price * qty for price, qty in lines.values())
    if subtotal < minimum:
        threshold = f"{minimum:,}".replace(",", ".")
        missing = f"{ceil(minimum - subtotal):,}".replace(",", ".")
        raise HTTPException(409, f"Voucher áp dụng cho đơn từ {threshold} đ. Mua thêm {missing} đ tiền hàng để dùng mã.")
    discounts = {}
    if scope == "items":
        for rule in rules:
            code, kind, value = rule[3:6]
            if code not in lines:
                continue
            price, qty = lines[code]
            amount = value * qty if kind == "amount" else price * qty * value / 100
            if amount >= price * qty:
                raise HTTPException(409, "Giá mặt hàng đã thay đổi. Hãy kiểm tra lại voucher.")
            discounts[code] = _dong(amount)
    elif scope in ("shop", "both"):
        # Differences of cumulative rounded discounts always reconcile to the order discount.
        gross = Decimal(0)
        previous = 0
        for code in sorted(lines):
            price, qty = lines[code]
            gross += price * qty
            cumulative = _dong(gross * rate / 100)
            discounts[code] = cumulative - previous
            previous = cumulative
    discounts = _cap_discounts(discounts, maximum)
    result = Discount(promotion, {code: amount for code, amount in discounts.items() if amount}, maximum)
    if not result.total:
        raise HTTPException(409, "Voucher không áp dụng cho mặt hàng trong giỏ hoặc mức giảm chưa đủ 1 đ.")
    if result.total >= subtotal or any(amount > lines[code][0] * lines[code][1] for code, amount in result.lines.items()):
        raise HTTPException(409, "Mức giảm không phù hợp với giá trị giỏ hàng.")
    if remaining_budget is not None and result.total > remaining_budget:
        raise HTTPException(409, "Ngân sách voucher không đủ cho đơn này. Hãy chọn mã khác hoặc bỏ mã.")
    return result
