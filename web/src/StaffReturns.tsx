import { ReturnPickup } from "./ReturnPickup";
import { QuantityInput } from "./QuantityInput";
import { useMemo, useState } from "react";
import { apiRequest } from "./api";
import { retryKeys } from "./checkoutRetry";
import { channels, ReturnHistory, type Returns, type ReturnItem } from "./OrderSupport";

type Props = {
  code: string;
  info: Returns;
  products: (ReturnItem & { product_name: string })[];
  canManage: boolean;
  saving: boolean;
  run: (action: () => Promise<string>) => Promise<boolean>;
};

export default function StaffReturns({ code, info, products, canManage, saving, run }: Props) {
  const [creating, setCreating] = useState(false);
  const [channel, setChannel] = useState("");
  const [reason, setReason] = useState("");
  const [quantities, setQuantities] = useState<Record<string, number>>({});
  const [decision, setDecision] = useState<{ id: number; approve: boolean } | null>(null);
  const [response, setResponse] = useState("");
  const retry = useMemo(() => retryKeys("lacviet.returns." + code), [code]);
  const base = "/api/v1/online-orders/" + encodeURIComponent(code) + "/returns";
  const items = products.filter(p => quantities[p.product_code] !== undefined)
    .map(({ product_code }) => ({ product_code, quantity: quantities[product_code] }));
  const valid = channel && reason.trim() && items.length > 0 && items.every(i =>
    Number.isInteger(i.quantity) && i.quantity > 0 && i.quantity <= info.remaining[i.product_code]);

  async function create() {
    if (!valid || saving) return;
    const body = JSON.stringify({ channel, reason: reason.trim(), items });
    const done = await run(async () => {
      const key = await retry.key(body);
      const result = await apiRequest<{ id: number }>(base, {
        method: "POST", headers: { "Idempotency-Key": key }, body,
      });
      retry.clear();
      return "Đã ghi nhận phiếu trả hàng #" + result.id + ".";
    });
    if (done) {
      setCreating(false);
      setChannel("");
      setReason("");
      setQuantities({});
    }
  }

  async function review() {
    if (!decision || saving || (!decision.approve && !response.trim())) return;
    const { id, approve } = decision;
    const done = await run(async () => {
      await apiRequest(base + "/" + id + "/review", { method: "POST", body: JSON.stringify({
        status: approve ? "CHO_NHAN_HANG" : "TU_CHOI", response: response.trim() || null,
      }) });
      return approve ? "Đã duyệt phiếu #" + id + ". Đang chờ nhận hàng trả." : "Đã từ chối phiếu #" + id + ".";
    });
    if (done) setDecision(null);
  }

  function controls(id: number) {
    if (decision?.id !== id) return <div className="return-actions">
      <button type="button" className="support-primary" disabled={saving || creating}
        onClick={() => { setResponse(""); setDecision({ id, approve: true }); }}>Duyệt phiếu</button>
      <button type="button" className="support-outline" disabled={saving || creating}
        onClick={() => { setResponse(""); setDecision({ id, approve: false }); }}>Từ chối</button>
    </div>;
    return <form className="return-form" onSubmit={e => { e.preventDefault(); void review(); }}>
      <b>{decision.approve ? "Duyệt toàn bộ phiếu" : "Từ chối toàn bộ phiếu"} #{id}</b>
      <small>Quyết định được lưu một lần. Tồn kho và thanh toán giữ nguyên.</small>
      <label>{decision.approve ? "Hướng dẫn gửi trả cho khách (nếu có)" : "Lý do từ chối"}
        <textarea autoFocus rows={2} maxLength={500} disabled={saving} required={!decision.approve}
          value={response} onChange={e => setResponse(e.target.value)} />
      </label>
      <small>Khách sẽ thấy nội dung này trong chi tiết đơn hàng.</small>
      <div className="return-actions">
        <button type="submit" className="support-primary" disabled={saving || (!decision.approve && !response.trim())}>
          {decision.approve ? "Xác nhận duyệt" : "Xác nhận từ chối"}
        </button>
        <button type="button" className="support-outline" disabled={saving} onClick={() => setDecision(null)}>Quay lại</button>
      </div>
    </form>;
  }

  return <section className="order-support">
    <ReturnHistory info={info} products={products} staff review={canManage ? controls : undefined}
      delivery={record => <ReturnPickup key={record.handoff?.reported_at || record.pickup?.tracking_code || String(record.pickup_pending)}
        base={base} record={record} saving={saving || creating || !!decision} run={run} />} />
    {!info.blocked && (!creating ?
      <button type="button" className="support-outline" disabled={saving}
        onClick={() => { setDecision(null); setCreating(true); }}>Lập phiếu trả hàng</button>
      : <form className="return-form" onSubmit={e => { e.preventDefault(); void create(); }}>
        <b>Tiếp nhận yêu cầu của khách</b>
        <small>Đối chiếu thông tin người đặt và xác nhận sản phẩm khách muốn trả trước khi lập phiếu.</small>
        <label>Kênh khách đã liên hệ
          <select required value={channel} disabled={saving} onChange={e => setChannel(e.target.value)}>
            <option value="">Chọn kênh liên hệ</option>
            {Object.entries(channels).map(([key, label]) => <option value={key} key={key}>{label}</option>)}
          </select>
        </label>
        {products.map(({ product_code: key, product_name: name, quantity }) => {
          const max = info.remaining[key];
          const selected = quantities[key] !== undefined;
          return <div className="return-line" key={key}>
            <label>
              <input type="checkbox" checked={selected} disabled={saving || !max}
                onChange={e => {
                  const next = { ...quantities };
                  if (e.target.checked) next[key] = 1; else delete next[key];
                  setQuantities(next);
                }} />
              <span>{name}<small>{key} · Còn được trả {max}/{quantity}</small></span>
            </label>
            {selected && <QuantityInput label={"Số lượng trả " + name} value={quantities[key]}
              max={max} disabled={saving} requireCorrection onChange={n => setQuantities({ ...quantities, [key]: n })} />}
            {selected && (quantities[key] < 1 || quantities[key] > max) &&
              <small role="alert">Nhập số lượng từ 1 đến {max}.</small>}
          </div>;
        })}
        <label>Lý do khách muốn trả
          <textarea required rows={3} maxLength={500} value={reason} disabled={saving} onChange={e => setReason(e.target.value)} />
        </label>
        <small>Khách sẽ thấy lý do này. Không ghi thông tin nội bộ.</small>
        <div className="return-actions">
          <button type="submit" className="support-primary" disabled={saving || !valid}>Gửi duyệt</button>
          <button type="button" className="support-outline" disabled={saving} onClick={() => setCreating(false)}>Quay lại</button>
        </div>
      </form>)}
  </section>;
}
