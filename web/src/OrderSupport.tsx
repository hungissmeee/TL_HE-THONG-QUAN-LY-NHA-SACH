import { vietnamTimeOptions } from "./vietnamDates";
import { useState, type ReactNode } from "react";
import { refundMethods } from "./returnStatus";
import "./order-support.css";

const stamp = (value: string) => new Date(value).toLocaleString("vi-VN", {
  hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", year: "numeric",
  ...vietnamTimeOptions,
});

export const channels = { CHAT: "Chat", DIEN_THOAI: "Điện thoại", TRUC_TIEP: "Trực tiếp" };
export type ReturnItem = { product_code: string; quantity: number };
export type SelfShipment = { carrier: string; tracking_code: string };
export type FeePayer = "seller" | "buyer";
export const payerLabels = { seller: "Người bán trả", buyer: "Người mua trả" };
export type ReturnRecord = {
  internal_shipping?: boolean;
  fee_payer?: FeePayer;
  pickup_pending?: boolean;
  pickup?: {
    tracking_code: string; ghn_status: string; description: string; synced_at: string | null;
    shipping_fee?: number; created_by?: string;
    manual?: boolean; manual_steps?: {status: string; label: string}[];
  };
  handoff?: {
    carrier: string | null; tracking_code: string | null; reported_at: string; received_at: string | null;
    reported_by?: string; received_by?: string;
  };
  id: number; reason: string; status: "CHO_DUYET" | "CHO_NHAN_HANG" | "TU_CHOI"; items: ReturnItem[];
  created_at: string; reviewed_at: string | null; response: string | null;
  created_by?: string; reviewed_by?: string; channel?: keyof typeof channels;
};
export type Returns = {
  inspection?: {at: string; by?: string; note?: string; items?: {product_code: string; damaged: number; restocked: number}[]};
  refund?: {at: string; amount: number; method: keyof typeof refundMethods; by?: string; reference?: string};
  window_days: number; deadline: string | null; blocked: string | null;
  requests: ReturnRecord[]; remaining: Record<string, number>;
};

export const returnFee = (value: number) => value.toLocaleString("vi-VN") + " ₫";

export function canSelfShip(r: ReturnRecord) {
  return !r.handoff && !r.pickup_pending && (!r.pickup || ["cancel", "returned"].includes(r.pickup.ghn_status));
}

export function SelfShipmentForm({ staff, disabled, submit, cancel, sampleId }: {
  sampleId?: number;
  staff?: boolean; disabled?: boolean; submit: (value: SelfShipment) => Promise<unknown>; cancel: () => void;
}) {
  const [carrier, setCarrier] = useState(sampleId ? "BookHub nội bộ" : "");
  const [tracking, setTracking] = useState(sampleId ? "NB-GUI-" + sampleId : "");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const busy = sending || disabled;
  const validTracking = /^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$/.test(tracking.trim());
  const valid = !!carrier.trim() && validTracking;
  async function save() {
    if (!valid || busy) return;
    setSending(true);
    setError("");
    try {
      await submit({ carrier: carrier.trim(), tracking_code: tracking.trim() });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Chưa lưu được mã gửi trả.");
    } finally { setSending(false); }
  }
  return <form className="return-form" onSubmit={e => { e.preventDefault(); void save(); }}>
    <b>{staff ? "Khách đã tự gửi trả" : "Thông tin kiện bạn đã gửi"}</b>
    <small>{sampleId ? "Giao nội bộ · Bạn có thể sửa thông tin mẫu trước khi xác nhận gửi thử." :
      "Chỉ nhập mã sau khi đã bàn giao hàng cho đơn vị vận chuyển. Nhà sách sẽ không đặt thêm lượt lấy hàng."}</small>
    <label>Đơn vị vận chuyển
      <input type="text" required maxLength={100} disabled={busy} value={carrier}
        onChange={e => setCarrier(e.target.value)} placeholder="Ví dụ, Viettel Post" />
    </label>
    <label>Mã vận đơn gửi trả
      <input type="text" required maxLength={100} disabled={busy} value={tracking}
        onChange={e => setTracking(e.target.value)} placeholder="Mã trên biên nhận" />
    </label>
    {!!tracking.trim() && !validTracking &&
      <small role="alert">Mã phải bắt đầu bằng chữ hoặc số, chỉ gồm chữ, số và các dấu . _ / -</small>}
    {error && <p role="alert">{error}</p>}
    <div className="return-actions">
      <button type="submit" className="support-primary" disabled={busy || !valid}>Xác nhận đã gửi</button>
      <button type="button" className="support-outline" disabled={busy} onClick={cancel}>Quay lại</button>
    </div>
  </form>;
}

function PickupFee({record, staff}: {record: ReturnRecord; staff?: boolean}) {
  const pickup = record.pickup;
  if (!pickup || ["cancel", "returned"].includes(pickup.ghn_status)) return null;
  return <small>Phí gửi trả · {payerLabels[record.fee_payer ?? "seller"]}
    {pickup.shipping_fee != null && (staff || record.fee_payer === "buyer") && " " + returnFee(pickup.shipping_fee)}
    {staff && <> · COD 0 ₫ · {pickup.created_by}</>}
  </small>;
}

function ReturnDelivery({ record: r, staff }: { record: ReturnRecord; staff?: boolean }) {
  const { pickup, handoff } = r;
  const waiting = !pickup && !handoff && !r.pickup_pending;
  if (staff && waiting) return null;
  return <div className="return-delivery">
    {r.internal_shipping && <small>Giao nội bộ · Mô phỏng, không có người đến lấy hàng thật</small>}
    {pickup && <>
      <b>Vận đơn ngược {r.internal_shipping ? "nội bộ" : "GHN"} · {pickup.tracking_code}</b>
      <p>{pickup.description}</p>
      <PickupFee record={r} staff={staff} />
      {pickup.manual && <small>Mô phỏng trên BookHub · Đã dừng đồng bộ GHN</small>}
      {pickup.synced_at && <small>Cập nhật {stamp(pickup.synced_at)}</small>}
      {!staff && !r.internal_shipping && !pickup.manual && ["ready_to_pick", "picking"].includes(pickup.ghn_status) &&
        <p>Vui lòng đóng gói đúng các sản phẩm trên phiếu. GHN sẽ liên hệ để lấy hàng tại địa chỉ nhận đơn ban đầu.</p>}
    </>}
    {r.pickup_pending && <p>Nhà sách đang kiểm tra mã lấy hàng với GHN. Vui lòng chờ xác nhận trước khi gửi.</p>}
    {handoff && <>
      <b>{handoff.tracking_code ? "Khách tự gửi · " + handoff.carrier + " · " + handoff.tracking_code : "Trả trực tiếp tại quầy"}</b>
      {handoff.tracking_code && <small>Báo gửi {stamp(handoff.reported_at)}{staff && " · " + (handoff.reported_by || "Khách hàng")}</small>}
      {handoff.received_at
        ? <p>Nhà sách đã nhận lúc {stamp(handoff.received_at)}{staff && " · " + handoff.received_by}. Đang chờ kiểm nhận.</p>
        : <p>Nhà sách đang chờ nhận kiện hàng.</p>}
    </>}
    {waiting && <p>Hãy liên hệ nhân viên để thống nhất cách gửi và địa chỉ trả hàng.</p>}
  </div>;
}

export function ReturnHistory({ info, products, staff, review, delivery }: {
  info: Returns;
  products: { product_code: string; product_name?: string; name?: string }[];
  staff?: boolean;
  review?: (id: number) => ReactNode;
  delivery?: (record: ReturnRecord) => ReactNode;
}) {
  const names = new Map(products.map(p => [p.product_code, p.product_name || p.name]));
  const active = info.requests.some(r => r.status !== "TU_CHOI");
  const {inspection, refund} = info;
  return <section className="return-history">
    {!active && info.deadline && <p>Hạn tiếp nhận <b>{stamp(info.deadline)}</b> · {info.window_days} ngày kể từ khi giao thành công.</p>}
    {!active && (info.blocked ? <p>{info.blocked}</p> : !staff &&
      <p>Mở “Liên hệ nhân viên”, gửi mã đơn và lý do để yêu cầu trả toàn bộ đơn.</p>)}
    {info.requests.map(r => <article key={r.id} className="return-record">
      <header><b>Yêu cầu trả hàng #{r.id}</b>
        {r.status === "TU_CHOI" && <span className="return-state TU_CHOI">Đã từ chối</span>}
      </header>
      <small>Tiếp nhận {stamp(r.created_at)}{staff && r.channel && " · " + channels[r.channel] + " · " + r.created_by}</small>
      <ul>{r.items.map(i => <li key={i.product_code}>{names.get(i.product_code) || i.product_code} × {i.quantity}</li>)}</ul>
      <p><b>Lý do</b> · {r.reason}</p>
      {r.reviewed_at && <small>Xét duyệt {stamp(r.reviewed_at)}{staff && " · " + r.reviewed_by}</small>}
      {r.response && <p><b>{r.status === "TU_CHOI" ? "Lý do từ chối" : "Phản hồi"}</b> · {r.response}</p>}
      {inspection && r.pickup && <>
        <small>Vận đơn ngược · {r.pickup.tracking_code}</small>
        <PickupFee record={r} staff={staff} />
      </>}
      {inspection && r.handoff && <small>{r.handoff.tracking_code
        ? "Khách tự gửi · " + r.handoff.carrier + " · " + r.handoff.tracking_code : "Nhận tại quầy"}</small>}
      {r.status === "CHO_NHAN_HANG" && !inspection && <>
        <ReturnDelivery record={r} staff={staff} />
        {delivery?.(r)}
      </>}
      {r.status === "CHO_DUYET" && review?.(r.id)}
    </article>)}
    {inspection && <div className="return-delivery">
      <b>Đã nhận đủ toàn bộ đơn</b>
      <small>{stamp(inspection.at)}{inspection.by && " · " + inspection.by}</small>
      {staff && inspection.items?.map(i => <p key={i.product_code}>
        {names.get(i.product_code) || i.product_code} · Nhập lại {i.restocked} · Hỏng {i.damaged}
      </p>)}
      {staff && inspection.note && <p>{inspection.note}</p>}
      {refund ? <>
        <strong>Đã hoàn {returnFee(refund.amount)} · {refundMethods[refund.method]}</strong>
        <small>{stamp(refund.at)}{refund.by && " · " + refund.by}{refund.reference && " · " + refund.reference}</small>
      </> : !staff && <p>Nhà sách sẽ hoàn toàn bộ tiền hàng và phí giao đã thu, kể cả hàng hỏng.</p>}
    </div>}
  </section>;
}
