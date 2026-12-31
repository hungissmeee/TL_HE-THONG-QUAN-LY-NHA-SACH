"""Evaluate one Shop voucher against the server basket and any signed shipping fee."""

import json
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from math import ceil

from fastapi import HTTPException

from backend.online_time import as_vietnam_time


@dataclass(frozen=True)
class Discount:
    promotion: str | None
    lines: dict[str, int]
    max_discount: int = 0
    shipping_rate: Decimal = Decimal(0)

    def shipping_saving(self, fee):
        amount = _dong(Decimal(fee) * self.shipping_rate / 100)
        return min(amount, self.max_discount) if self.max_discount else amount

    @property
    def quote_binding(self):
        # Include the freight rule, even when no merchandise lines are discounted.
        if self.shipping_rate:
            return {"shipping": [int(self.shipping_rate * 100), self.max_discount]}
        return self.lines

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


def apply_voucher(cursor, voucher, lines, customer=None):
    """lines maps SKU to (unit price after automatic product discounts, quantity) read from SQL."""
    if not voucher:
        return Discount(None, {})
    cursor.execute("EXEC dbo.sp_TraVoucherShop ?, ?, ?", voucher, json.dumps(list(lines)), customer)
    rules = cursor.fetchall()
    if not rules:
        raise HTTPException(409, "Voucher không hợp lệ, chưa bắt đầu hoặc đã hết hạn.")
    return _evaluate(rules, lines, customer)


def _member_tiers(row):
    mask = row[20] if len(row) > 20 else 0
    minimum = row[18] if len(row) > 18 else 0
    return [i for i in (1, 2, 3, 4) if mask & (1 << (i-1)) or (minimum and i >= minimum)]


def _allowed(row, customer):
    tiers = _member_tiers(row)
    return not tiers or (customer and len(row) >= 20 and row[19] in tiers)


def _evaluate(rules, lines, customer):
    promotion, rate, scope = rules[0][:3]
    if scope not in ("shop", "items", "both", "shipping"):
        raise HTTPException(409, "Mã này không dùng tại bước thanh toán.")
    if not _allowed(rules[0], customer):
        raise HTTPException(409, "Voucher không áp dụng cho hạng hội viên hiện tại.")
    minimum, maximum, remaining_uses, remaining_budget = rules[0][6:10]
    if remaining_uses is not None and remaining_uses <= 0:
        raise HTTPException(409, "Voucher đã hết lượt sử dụng. Hãy chọn mã khác hoặc bỏ mã.")
    # One last order may exceed a positive balance. Only cancellation restores capacity.
    if remaining_budget is not None and remaining_budget <= 0:
        raise HTTPException(409, "Ngân sách voucher đã hết. Hãy chọn mã khác hoặc bỏ mã.")
    account_limit, used, required, bundle, size = rules[0][10:15]
    if account_limit and not customer:
        raise HTTPException(409, "Đăng nhập để sử dụng voucher giới hạn theo tài khoản.")
    if account_limit and used >= account_limit:
        raise HTTPException(409, "Tài khoản đã hết lượt sử dụng voucher này.")
    subtotal = sum(price * qty for price, qty in lines.values())
    if subtotal < minimum:
        threshold = f"{minimum:,}".replace(",", ".")
        missing = f"{ceil(minimum - subtotal):,}".replace(",", ".")
        raise HTTPException(409, f"Voucher áp dụng cho đơn từ {threshold} đ. Mua thêm {missing} đ tiền hàng để dùng mã.")
    eligible = [r[3] for r in rules if r[3] in lines] if scope == "items" else list(lines)
    if bundle and (size < 2 or len(eligible) != size):
        raise HTTPException(409, f"Cần đủ bộ {size} mặt hàng. Giỏ còn thiếu {size - len(eligible)} loại.")
    sets = min(lines[sku][1] for sku in eligible) if bundle else 0
    count = sets * size if bundle else sum(lines[sku][1] for sku in eligible)
    if count < required:
        raise HTTPException(409, f"Cần mua thêm {required - count} sản phẩm đủ điều kiện để đạt {required} sản phẩm.")
    if scope == "shipping":
        return Discount(promotion, {}, maximum, Decimal(rate))
    discounts = {}
    if scope == "items":
        for rule in rules:
            code, kind, value = rule[3:6]
            if code not in lines:
                continue
            price, qty = lines[code]
            if bundle:
                qty = sets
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
    return result


def public_vouchers(cursor, lines, customer, *, member_only=False):
    """One query for public codes. Quotes and checkout always recheck eligibility."""
    cursor.execute("EXEC dbo.sp_TraVoucherShop NULL, ?, ?", json.dumps(list(lines)), customer)
    grouped = {}
    for row in cursor.fetchall():
        grouped.setdefault(row[0], []).append(row)
    offers = []
    for rules in grouped.values():
        row = rules[0]
        if not _allowed(row, customer):
            continue
        tiers = _member_tiers(row)
        if member_only and (not tiers or any(v is not None and v <= 0 for v in row[8:10])
                            or (row[10] and row[11] >= row[10])):
            continue
        _, rate, scope = row[:3]
        reason = None
        try:
            discount = Discount(None, {}) if member_only else _evaluate(rules, lines, customer)
        except HTTPException as error:
            reason = error.detail
            discount = Discount(None, {})
        offers.append({
            "code": row[0], "name": row[15], "end_at": as_vietnam_time(row[16]), "scope": scope,
            "rate": rate, "minimum_subtotal": row[6], "max_discount": row[7],
            "member_tiers": tiers, "per_account_limit": row[10], "minimum_tier": row[18] if len(row) > 18 else 0,
            "account_uses_left": max(0, row[10] - row[11]) if customer and row[10] else None,
            "minimum_quantity": row[12], "require_bundle": bool(row[13]),
            "item_count": row[14], "products": [p["name"] for p in json.loads(row[17] or "[]")],
            "eligible": reason is None, "reason": reason,
            "saving": None if scope == "shipping" else discount.total,
            "line_discounts": discount.lines,
        })
    return sorted(offers, key=lambda o: (not o["eligible"], -(o["saving"] or 0), o["code"]))
