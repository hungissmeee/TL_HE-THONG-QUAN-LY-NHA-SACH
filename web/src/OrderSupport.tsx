import type { ReactNode } from "react";
import "./order-support.css";

const stamp = (value: string) => new Date(value).toLocaleString("vi-VN", {
  hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", year: "numeric",
  timeZone: "Asia/Ho_Chi_Minh",
});

const states = { CHO_DUYET: "Chờ duyệt", CHO_NHAN_HANG: "Chờ nhận hàng trả", TU_CHOI: "Đã từ chối" };
export const channels = { CHAT: "Chat", DIEN_THOAI: "Điện thoại", TRUC_TIEP: "Trực tiếp" };
export type ReturnItem = { product_code: string; quantity: number };
type ReturnRecord = {
  id: number; reason: string; status: keyof typeof states; items: ReturnItem[];
  created_at: string; reviewed_at: string | null; response: string | null;
  created_by?: string; reviewed_by?: string; channel?: keyof typeof channels;
};
export type Returns = {
  window_days: number; deadline: string | null; blocked: string | null;
  requests: ReturnRecord[]; remaining: Record<string, number>;
};

export function ReturnHistory({ info, products, staff, review }: {
  info: Returns;
  products: { product_code: string; product_name?: string; name?: string }[];
  staff?: boolean;
  review?: (id: number) => ReactNode;
}) {
  const names = new Map(products.map(p => [p.product_code, p.product_name || p.name]));
  return <section className="return-history">
    <h3>Trả hàng sau giao</h3>
    {info.deadline && <p>Hạn tiếp nhận <b>{stamp(info.deadline)}</b> · {info.window_days} ngày kể từ khi giao thành công.</p>}
    {info.blocked ? <p>{info.blocked}</p> : !staff &&
      <p>Mở “Liên hệ nhân viên” và gửi mã đơn, tên sản phẩm, số lượng cùng lý do để nhân viên lập phiếu.</p>}
    {info.requests.map(r => <article key={r.id} className="return-record">
      <header><b>Phiếu #{r.id}</b><span className={"return-state " + r.status}>{states[r.status]}</span></header>
      <small>Tiếp nhận {stamp(r.created_at)}{staff && r.channel && " · " + channels[r.channel] + " · " + r.created_by}</small>
      <ul>{r.items.map(i => <li key={i.product_code}>{names.get(i.product_code) || i.product_code} × {i.quantity}</li>)}</ul>
      <p><b>Lý do</b> · {r.reason}</p>
      {r.reviewed_at && <small>Xét duyệt {stamp(r.reviewed_at)}{staff && " · " + r.reviewed_by}</small>}
      {r.response && <p><b>{r.status === "TU_CHOI" ? "Lý do từ chối" : "Phản hồi"}</b> · {r.response}</p>}
      {r.status === "CHO_NHAN_HANG" && <p>Phiếu đã được duyệt. Nhà sách đang chờ nhận hàng để kiểm tra.</p>}
      {r.status === "CHO_DUYET" && review?.(r.id)}
    </article>)}
  </section>;
}
