import { useState } from "react";
import { History } from "lucide-react";
import { apiRequest } from "./api";

type Value = string | number | boolean | null;
type Entry = {
  id: number; actor: string; time: string; action: string; product_code: string | null;
  changes: {field: string; before: Value; after: Value}[];
};
const actions: Record<string, string> = {
  create: "Tạo chương trình", edit: "Chỉnh sửa", stop: "Ngừng áp dụng",
  add_item: "Thêm mặt hàng", remove_item: "Bỏ mặt hàng", edit_item: "Sửa mức giảm",
};
const labels: Record<string, string> = {
  TENKM: "Tên chương trình", TYLEGIAM: "Tỷ lệ (%)", NGAYBD: "Bắt đầu", NGAYKT: "Kết thúc",
  IS_DELETED: "Đã ngừng", MAKM: "Mã khuyến mãi", PHAM_VI: "Phạm vi", DON_TOI_THIEU: "Đơn tối thiểu (đ)",
  GIAM_TOI_DA: "Trần mỗi đơn (đ)", GIOI_HAN_LUOT: "Tổng lượt", NGAN_SACH: "Ngân sách (đ)",
  GIOI_HAN_TAI_KHOAN: "Lượt mỗi tài khoản", CONG_KHAI: "Công khai", SL_TOI_THIEU: "Số lượng tối thiểu",
  DU_BO: "Mua đủ bộ", LOAI: "Loại giảm", GIA_TRI: "Mức giảm",
};
const meanings: Record<string, string> = {
  pos: "Tại quầy", shop: "Toàn đơn Shop", both: "Cả hai kênh", items: "Theo mặt hàng",
  shipping: "Phí vận chuyển", amount: "Số tiền (đ)", percent: "Tỷ lệ (%)",
};
function display(field: string, value: Value) {
  if (value == null) return "—";
  if (typeof value === "boolean") return value ? "Có" : "Không";
  if (typeof value === "number") return value.toLocaleString("vi-VN");
  if (field === "NGAYBD" || field === "NGAYKT") return new Date(value).toLocaleString("vi-VN");
  return field === "PHAM_VI" || field === "LOAI" ? meanings[value] ?? value : value;
}

export function PromotionHistory({code}: {code: string}) {
  const [entries, setEntries] = useState<Entry[]>([]);
  const [next, setNext] = useState<number | null>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  async function load() {
    if (loading || next === null) return;
    setLoading(true);
    setError(false);
    try {
      const page = await apiRequest<{items: Entry[]; next_before: number | null}>(
        "/api/v1/promotions/" + encodeURIComponent(code) + "/history" + (next ? "?before=" + next : "")
      );
      setEntries(old => [...old, ...page.items]);
      setNext(page.next_before);
    } catch { setError(true); }
    finally { setLoading(false); }
  }
  return <details className="promotion-history" onToggle={e => {
    if (e.currentTarget.open && next === undefined) void load();
  }}>
    <summary><History size={16}/> Nhật ký chỉnh sửa</summary>
    {entries.map(entry => <article key={entry.id}>
      <strong>{actions[entry.action] || entry.action} {entry.product_code}</strong>
      <div className="muted">{entry.actor} · {new Date(entry.time).toLocaleString("vi-VN")} (giờ Việt Nam)</div>
      {entry.changes.map(c => <div key={c.field}>{labels[c.field] ?? c.field} · {display(c.field, c.before)} → <b>{display(c.field, c.after)}</b></div>)}
    </article>)}
    {next === null && !entries.length && <p>Chưa ghi nhận thay đổi kể từ khi bật nhật ký.</p>}
    {error && <p role="alert">Không thể tải nhật ký.</p>}
    {loading ? <p>Đang tải…</p> : next !== null && <button type="button" className="secondary-button" onClick={load}>{error ? "Thử lại" : "Xem thêm"}</button>}
  </details>;
}
