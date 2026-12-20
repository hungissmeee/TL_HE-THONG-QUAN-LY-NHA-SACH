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

    @property
    def total(self):
        return sum(self.lines.values())


def _dong(amount):
    return int(amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def apply_voucher(cursor, voucher, lines):
    """lines maps SKU to (original unit price, quantity) read from SQL."""
    if not voucher:
        return Discount(None, {})
    cursor.execute("EXEC dbo.sp_TraVoucherShop ?, ?", voucher, json.dumps(list(lines)))
    rules = cursor.fetchall()
    if not rules:
        raise HTTPException(409, "Voucher không hợp lệ, chưa bắt đầu hoặc đã hết hạn.")
    promotion, rate, scope = rules[0][:3]
    minimum = rules[0][6]
    subtotal = sum(price * qty for price, qty in lines.values())
    if subtotal < minimum:
        threshold = f"{minimum:,}".replace(",", ".")
        missing = f"{ceil(minimum - subtotal):,}".replace(",", ".")
        raise HTTPException(409, f"Voucher áp dụng cho đơn từ {threshold} đ. Mua thêm {missing} đ tiền hàng để dùng mã.")
    discounts = {}
    if scope == "items":
        for _, _, _, code, kind, value, _ in rules:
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
    result = Discount(promotion, {code: amount for code, amount in discounts.items() if amount})
    if not result.total:
        raise HTTPException(409, "Voucher không áp dụng cho mặt hàng trong giỏ hoặc mức giảm chưa đủ 1 đ.")
    if result.total >= subtotal or any(amount > lines[code][0] * lines[code][1] for code, amount in result.lines.items()):
        raise HTTPException(409, "Mức giảm không phù hợp với giá trị giỏ hàng.")
    return result
