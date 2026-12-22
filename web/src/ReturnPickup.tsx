import { useState } from "react";
import { Check, FlaskConical, Truck } from "lucide-react";
import { apiRequest } from "./api";
import { canSelfShip, payerLabels, returnFee, SelfShipmentForm, type FeePayer, type ReturnRecord } from "./OrderSupport";

type Preview = {
  fee_payer: FeePayer;
  internal_shipping?: boolean;
  environment: "production" | "staging"; carrier_fee: number; expires: number; signature: string;
  from_name: string; from_phone: string; from_address: string;
  to_name: string; to_phone: string; to_address: string;
  weight: number; length: number; width: number; height: number; insurance_value: number;
};

type Props = {
  base: string; record: ReturnRecord; saving: boolean; run: (action: () => Promise<string>) => Promise<boolean>;
};

export function ReturnPickup({ base, record, saving, run }: Props) {
  const [mode, setMode] = useState<"self" | "receipt" | "preview" | "cancel" | "manual" | null>(null);
  const [selected, setSelected] = useState("");
  const [quote, setQuote] = useState<Preview | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const path = base + "/" + record.id;
  const busy = saving || loading;
  const { handoff, pickup, pickup_pending: pending } = record;

  async function preview(fee_payer: FeePayer = record.fee_payer ?? "seller") {
    if (busy) return;
    setError("");
    setLoading(true);
    try {
      const data = await apiRequest<Preview>(path + "/ghn/preview", {
        method: "POST", body: JSON.stringify({fee_payer}),
      });
      if (data.fee_payer !== fee_payer) throw new Error("Báo giá chưa khớp bên trả phí. Hãy xem lại cước.");
      setQuote(data);
      setMode("preview");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Chưa xem được cước vận chuyển.");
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
  const back = () => { setError(""); setMode(null); };
  const advance = (status: string, message: string) => void send("/internal/status", message, { status });

  if (handoff?.received_at) return null;
  if (pickup && !canSelfShip(record) && !handoff) {
    if (["delivered", "lost", "damage", "scrap"].includes(pickup.ghn_status)) return null;
    if (record.internal_shipping) {
      if (mode === "cancel" && pickup.ghn_status === "ready_to_pick") return <div className="pickup-preview">
        <b>Hủy lượt lấy hàng nội bộ?</b>
        <small>Sau khi hủy, khách có thể tự gửi hoặc mang hàng tới quầy.</small>
        <div className="return-actions">
          {action("Xác nhận hủy lấy hàng", () => advance("cancel", "Đã hủy lượt lấy hàng nội bộ."), true)}
          {action("Quay lại", back)}
        </div>
      </div>;
      return <div className="return-actions">
        {pickup.ghn_status === "ready_to_pick" && <>
          {action("Đã lấy hàng từ khách", () => advance("picked", "Đã lấy hàng từ khách."), true)}
          {action("Hủy lấy hàng", () => setMode("cancel"))}
        </>}
        {pickup.ghn_status === "picked" &&
          action("Bắt đầu giao về kho", () => advance("delivering", "Đang giao hàng về kho."), true)}
        {pickup.ghn_status === "delivering" &&
          action("Đã nhận tại kho", () => advance("delivered", "Kho đã nhận kiện trả, chờ kiểm nhận."), true)}
      </div>;
    }
    const steps = pickup.manual_steps ?? [];
    const next = steps.find(step => step.status === selected) ?? steps[0];
    if (mode === "manual" && next) return <div className="pickup-preview">
      <b>Chuyển trạng thái trên staging</b>
      <small>{pickup.manual ? "Chỉ cập nhật hành trình trả hàng trong BookHub." :
        "BookHub sẽ dừng đồng bộ vận đơn ngược này đến hết hành trình. Trạng thái bên GHN vẫn giữ nguyên."}</small>
      <select autoFocus aria-label="Trạng thái vận đơn ngược tiếp theo" disabled={busy} value={next.status}
        onChange={event => setSelected(event.target.value)}>
        {steps.map(step => <option key={step.status} value={step.status}>{step.label}</option>)}
      </select>
      {next.status === "delivered" && <small>Kho vẫn cần kiểm nhận trước khi nhập hàng và hoàn tiền.</small>}
      {["cancel", "returned"].includes(next.status) && <small>Khách có thể tự gửi lại hoặc trả tại quầy.</small>}
      <div className="return-actions">
        {action("Quay lại", back)}
        {action("Xác nhận chuyển", () => void run(async () => {
          await apiRequest(path + "/ghn/staging-status", {
            method: "PATCH", body: JSON.stringify({previous_status: pickup.ghn_status, status: next.status}),
          });
          setMode(null);
          return "Đã chuyển vận đơn ngược sang “" + next.label + "” trên staging.";
        }), true)}
      </div>
    </div>;
    return <div className="return-actions">
      {!pickup.manual && action("Đồng bộ vận đơn ngược", () => void send("/ghn/sync", "Đã kiểm tra hành trình lấy hàng."))}
      {next && <button type="button" className="support-outline" disabled={busy}
        onClick={() => { setSelected(""); setMode("manual"); }}>
        <FlaskConical size={15} /> Chuyển trạng thái
      </button>}
    </div>;
  }
  if (mode === "receipt" && !pending) return <div className="pickup-preview">
    <b>{handoff ? "Đã nhận đúng kiện " + handoff.tracking_code + "?" : "Khách đã giao hàng tại quầy?"}</b>
    <small>{record.internal_shipping ? "Mô phỏng nhận kiện và chuyển sang chờ kiểm nhận. Tồn kho và thanh toán giữ nguyên." :
      "Chỉ xác nhận khi đã cầm kiện hàng. Cần kiểm tra từng món trước khi nhập kho hoặc hoàn tiền."}</small>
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
    sampleId={record.internal_shipping ? record.id : undefined}
    submit={data => send("/self-shipment", "Đã ghi nhận mã khách tự gửi.", data)} />;
  if (mode === "preview" && quote && !pickup) {
    const { signature, expires, carrier_fee, internal_shipping: internal, fee_payer } = quote;
    const production = quote.environment === "production";
    const confirmation = internal ? { confirm_internal: true } : { confirm_ghn: true };
    return <div className="pickup-preview">
      <b>{internal ? "Vận đơn ngược nội bộ · Mô phỏng" : "Vận đơn ngược GHN · " + (production ? "Đơn thật" : "Thử nghiệm")}</b>
      <p><small>Điểm lấy hàng</small>{quote.from_name} · {quote.from_phone}<br />{quote.from_address}</p>
      <p><small>Điểm giao hàng</small>{quote.to_name}{!internal && <> · {quote.to_phone}<br />{quote.to_address}</>}</p>
      <p>{quote.weight} g · {quote.length} × {quote.width} × {quote.height} cm · Khai giá {returnFee(quote.insurance_value)}</p>
      <b>Ai trả phí gửi hàng về kho?</b>
      <div className="return-payer" role="group" aria-label="Bên trả phí gửi trả">
        {(["seller", "buyer"] as const).map(payer =>
          <button key={payer} type="button" aria-pressed={fee_payer === payer}
            disabled={busy || pending} onClick={() => void preview(payer)}>
            {fee_payer === payer && <Check size={15} aria-hidden="true" />}{payerLabels[payer]}
          </button>)}
      </div>
      {pending && <small>Đã gửi yêu cầu đến GHN nên không thể đổi bên trả phí.</small>}
      <p aria-live="polite">{loading ? "Đang cập nhật cước…" :
        <><strong>{internal ? "Cước nội bộ" : "Cước dự kiến"} {returnFee(carrier_fee)}</strong> · {payerLabels[fee_payer]} · COD 0 ₫</>}</p>
      {error && <p role="alert">{error}</p>}
      <small>{internal ? "BookHub tạo mã thử và cho bạn cập nhật từng bước lấy hàng. Không gửi yêu cầu đến GHN." :
        production ? "Xác nhận sẽ yêu cầu GHN đến lấy hàng thật tại địa chỉ khách." :
        "Đây là môi trường thử nghiệm. GHN sẽ không đến lấy hàng thật."}</small>
      <div className="return-actions">
        {!error && action(internal ? "Xác nhận tạo vận đơn nội bộ" : production ? "Xác nhận đặt lấy hàng thật" : "Xác nhận tạo vận đơn ngược",
          () => void send("/ghn", internal ? "Đã tạo vận đơn ngược nội bộ" : "Đã tạo vận đơn ngược GHN",
            { signature, expires, carrier_fee, fee_payer, ...confirmation }), true)}
        {action("Quay lại", back)}
      </div>
    </div>;
  }
  return <>
    {!pickup && !pending && <div className="return-delivery">
      {record.internal_shipping && <small>Giao nội bộ · Mô phỏng, không có người đến lấy hàng thật</small>}
      <p>Tạo vận đơn ngược để lấy hàng tại địa chỉ khách và giao về kho. Bạn sẽ xem cước trước khi xác nhận.</p>
    </div>}
    {pending && <small>Nếu GHN xác nhận chưa có mã, sau 60 giây có thể gửi lại cùng yêu cầu.</small>}
    <div className="return-actions">
      {pending && action("Kiểm tra mã GHN", () => void send("/ghn/recover", "Đã khôi phục vận đơn ngược"), true)}
      {!pickup && <button type="button" className={pending ? "support-outline" : "support-primary"}
        disabled={busy} onClick={() => void preview()}>
        <Truck size={15} />{loading ? "Đang xem cước…" : pending ? "Xem lại yêu cầu" : "Tạo vận đơn ngược"}
      </button>}
      {canSelfShip(record) && <>
        {action("Khách tự gửi", () => { setError(""); setMode("self"); })}
        {action("Nhận tại quầy", () => { setError(""); setMode("receipt"); })}
      </>}
    </div>
    {error && <p role="alert">{error}</p>}
  </>;
}
