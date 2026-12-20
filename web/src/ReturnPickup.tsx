import { useState } from "react";
import { Truck } from "lucide-react";
import { apiRequest } from "./api";
import { canSelfShip, returnFee, SelfShipmentForm, type ReturnRecord } from "./OrderSupport";

type Preview = {
  environment: "production" | "staging"; carrier_fee: number; expires: number; signature: string;
  from_name: string; from_phone: string; from_address: string;
  to_name: string; to_phone: string; to_address: string;
  weight: number; length: number; width: number; height: number; insurance_value: number;
};

type Props = {
  base: string; record: ReturnRecord; saving: boolean; run: (action: () => Promise<string>) => Promise<boolean>;
};

export function ReturnPickup({ base, record, saving, run }: Props) {
  const [mode, setMode] = useState<"self" | "receipt" | "preview" | null>(null);
  const [quote, setQuote] = useState<Preview | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const path = base + "/" + record.id;
  const busy = saving || loading;
  const { handoff, pickup, pickup_pending: pending } = record;

  async function preview() {
    if (busy) return;
    setError("");
    setLoading(true);
    try {
      const data = await apiRequest<Preview>(path + "/ghn/preview", { method: "POST" });
      setQuote(data);
      setMode("preview");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Chưa xem được cước GHN.");
    } finally { setLoading(false); }
  }

  async function send(suffix: string, message: string, payload?: unknown) {
    if (busy) return;
    setError("");
    const done = await run(async () => {
      const result = await apiRequest<{ tracking_code?: string }>(path + suffix, {
        method: "POST", body: payload ? JSON.stringify(payload) : undefined,
      });
      return message + (result.tracking_code ? " · " + result.tracking_code : "");
    });
    if (done || suffix === "/ghn") setMode(null);
  }

  const action = (title: string, onClick: () => void, primary = false) =>
    <button type="button" className={primary ? "support-primary" : "support-outline"} disabled={busy}
      onClick={onClick}>{title}</button>;
  const back = () => setMode(null);

  if (handoff?.received_at) return null;
  if (pickup && !canSelfShip(record) && !handoff) {
    if (["delivered", "lost", "damage", "scrap"].includes(pickup.ghn_status)) return null;
    return <div className="return-actions">
      {action("Đồng bộ vận đơn ngược", () => void send("/ghn/sync", "Đã kiểm tra hành trình lấy hàng."))}
    </div>;
  }
  if (mode === "receipt" && !pending) return <div className="pickup-preview">
    <b>{handoff ? "Đã nhận đúng kiện " + handoff.tracking_code + "?" : "Khách đã giao hàng tại quầy?"}</b>
    <small>Chỉ xác nhận khi đã cầm kiện hàng. Cần kiểm tra từng món trước khi nhập kho hoặc hoàn tiền.</small>
    <div className="return-actions">
      {action("Xác nhận đã nhận", () => void send("/receipt", "Đã nhận kiện trả, chờ kiểm nhận.",
        { method: handoff ? "NHAN_KIEN" : "TAI_QUAY" }), true)}
      {action("Quay lại", back)}
    </div>
  </div>;
  if (handoff) return <div className="return-actions">
    {action("Nhận kiện khách gửi", () => setMode("receipt"), true)}
  </div>;
  if (mode === "self" && canSelfShip(record)) return <SelfShipmentForm staff disabled={saving} cancel={back}
    submit={data => send("/self-shipment", "Đã ghi nhận mã khách tự gửi.", data)} />;
  if (mode === "preview" && quote && !pickup) {
    const { signature, expires, carrier_fee } = quote;
    const production = quote.environment === "production";
    return <div className="pickup-preview">
      <b>Vận đơn ngược GHN · {production ? "Đơn thật" : "Thử nghiệm"}</b>
      <p><small>Lấy tại khách hàng</small>{quote.from_name} · {quote.from_phone}<br />{quote.from_address}</p>
      <p><small>Giao về nhà sách</small>{quote.to_name} · {quote.to_phone}<br />{quote.to_address}</p>
      <p>{quote.weight} g · {quote.length} × {quote.width} × {quote.height} cm · Khai giá {returnFee(quote.insurance_value)}</p>
      <p><strong>Cước dự kiến {returnFee(carrier_fee)}</strong> · Nhà sách trả · COD 0 ₫</p>
      <small>{production ? "Xác nhận sẽ yêu cầu GHN đến lấy hàng thật tại địa chỉ khách." :
        "Đây là môi trường thử nghiệm. GHN sẽ không đến lấy hàng thật."}</small>
      <div className="return-actions">
        {action(production ? "Xác nhận đặt lấy hàng thật" : "Xác nhận tạo vận đơn ngược",
          () => void send("/ghn", "Đã tạo vận đơn ngược GHN", { signature, expires, carrier_fee, confirm_ghn: true }), true)}
        {action("Quay lại", back)}
      </div>
    </div>;
  }
  return <>
    {pending && <small>Nếu GHN xác nhận chưa có mã, sau 60 giây có thể gửi lại cùng yêu cầu.</small>}
    <div className="return-actions">
      {pending && action("Kiểm tra mã GHN", () => void send("/ghn/recover", "Đã khôi phục vận đơn ngược"), true)}
      {!pickup && <button type="button" className={pending ? "support-outline" : "support-primary"}
        disabled={busy} onClick={() => void preview()}>
        <Truck size={15} />{loading ? "Đang xem cước…" : pending ? "Xem lại yêu cầu" : "Tạo vận đơn ngược"}
      </button>}
      {canSelfShip(record) && <>
        {action("Khách tự gửi", () => setMode("self"))}
        {action("Nhận tại quầy", () => setMode("receipt"))}
      </>}
    </div>
    {error && <p role="alert">{error}</p>}
  </>;
}
