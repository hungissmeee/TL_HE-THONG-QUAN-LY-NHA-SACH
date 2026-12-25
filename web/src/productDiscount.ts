type Amount = number | string;
type PricedItem = {
  makm?: string;
  flash_rate?: Amount;
  original_price?: Amount;
  unit_price?: Amount;
  price?: Amount;
};

// Đơn đã đặt chỉ lưu giá gốc và đơn giá sau khuyến mãi, trước khi trừ voucher.
export function productDiscount(item: PricedItem): string | null {
  if (!item.makm) return null;
  const original = Number(item.original_price);
  const price = Number(item.unit_price ?? item.price);
  const rate = Number(item.flash_rate) || (original > 0 ? (original - price) * 100 / original : 0);
  if (!(rate > 0 && rate <= 100)) return null;
  return rate.toLocaleString("vi-VN", {maximumFractionDigits: 2}) + "%";
}
