import { useState } from "react";
import { apiRequest } from "./api";
import { QuantityInput } from "./QuantityInput";
import { returnFee, type ReturnItem } from "./OrderSupport";
import { refundMethods } from "./returnStatus";

type Props = {
  base: string; code: string; status: string; total: number; internal: boolean; paymentMethod?: string;
  products: (ReturnItem & { product_name: string })[];
  canManage: boolean; saving: boolean;
  run: (action: () => Promise<string>) => Promise<boolean>;
};

export function ReturnSettlement({ base, code, status, total, internal, paymentMethod, products, canManage, saving, run }: Props) {
  const [open, setOpen] = useState(false);
  const [damage, setDamage] = useState<Record<string, number>>({});
  const [note, setNote] = useState("");
  const [method, setMethod] = useState(internal ? "NOI_BO" : "");
  const [reference, setReference] = useState(internal ? "NB-HOAN-" + code : "");
  const [confirmed, setConfirmed] = useState(false);
  const inspecting = status === "CHO_KIEM_NHAN";
  if (status === "CHO_DOI_SOAT_COD") return <p>Chờ xác nhận đã thu COD trước khi hoàn {returnFee(total)} cho khách.</p>;
  if (!inspecting && status !== "CHO_HOAN_TIEN") return null;
  if (!inspecting && !canManage) return <p>Quản lý hoặc Admin sẽ xác nhận hoàn {returnFee(total)} cho khách.</p>;

  const lines = products.map(({ product_code, quantity }) => ({ product_code, quantity, damaged: damage[product_code] ?? 0 }));
  const valid = inspecting
    ? lines.length > 0 && lines.every(i => Number.isInteger(i.damaged) && i.damaged >= 0 && i.damaged <= i.quantity)
    : method && /^[A-Za-z0-9][A-Za-z0-9._/-]{2,99}$/.test(reference.trim());
  const good = lines.reduce((sum, i) => sum + i.quantity - i.damaged, 0);
  const broken = lines.reduce((sum, i) => sum + i.damaged, 0);
  const title = inspecting ? "Kiểm nhận và nhập kho" : internal ? "Mô phỏng hoàn tiền" : "Ghi nhận hoàn tiền";

  async function save() {
    if (saving || !valid || !confirmed) return;
    const body = inspecting ? {items: lines, note: note.trim() || null, confirmed}
      : {method, amount: total, reference: reference.trim(), confirmed};
    await run(async () => {
      await apiRequest(base + (inspecting ? "/inspect" : "/refund"), { method: "POST", body: JSON.stringify(body) });
      return inspecting ? "Đã kiểm đủ đơn. Nhập lại " + good + " sản phẩm, ghi nhận " + broken + " sản phẩm hỏng."
        : internal ? "Đã mô phỏng hoàn " + returnFee(total) + "." : "Đã ghi nhận hoàn " + returnFee(total) + " cho khách.";
    });
  }

  return <div className="settlement">
    <div className="settlement-total"><b>Hoàn toàn bộ đơn</b><strong>{returnFee(total)}</strong></div>
    <small>Gồm tiền hàng sau giảm và phí giao đã thu. Hàng hỏng vẫn được hoàn đủ tiền.</small>
    {!open ? <button type="button" className="support-primary" disabled={saving} onClick={() => setOpen(true)}>{title}</button>
      : <form className="return-form" onSubmit={e => { e.preventDefault(); void save(); }}>
        {inspecting ? <>
          <b>Kiểm đủ toàn bộ sản phẩm trên đơn gốc</b>
          <small>Chỉ nhập số lượng hỏng. Hàng còn lại sẽ được nhập lại kho.</small>
          {products.map(({ product_code: key, product_name: name, quantity }) => {
            const damaged = damage[key] ?? 0;
            return <div className="return-line" key={key}>
              <div>{name} × {quantity}
                <small>{key} · {damaged <= quantity ? "Nhập lại " + (quantity - damaged) : "Số lượng hỏng vượt số đã giao"}</small>
              </div>
              <div className="damage-count">Hỏng
                <QuantityInput label={"Số lượng hỏng " + name} min={0} max={quantity} value={damaged}
                  disabled={saving} requireCorrection onChange={n => { setConfirmed(false); setDamage(old => ({...old, [key]: n})); }} />
              </div>
            </div>;
          })}
          {valid && <b>Nhập lại kho {good} · Hỏng {broken}</b>}
          <label>Ghi chú nội bộ (nếu có)
            <textarea rows={2} maxLength={500} disabled={saving} value={note} onChange={e => setNote(e.target.value)} />
          </label>
        </> : <>
          {internal ? <b>Giao nội bộ · Không chuyển tiền thật</b> : <>
            <b>Đối chiếu chứng từ hoàn tiền</b>
            <small>Hoàn tiền cho khách bên ngoài BookHub trước khi xác nhận. Nút này chỉ lưu kết quả đối soát.</small>
            <label>Phương thức hoàn
              <select required disabled={saving} value={method} onChange={e => { setConfirmed(false); setMethod(e.target.value); }}>
                <option value="">Chọn phương thức</option>
                {Object.entries(refundMethods).filter(([k]) => k !== "NOI_BO" && (k !== "VNPAY" || paymentMethod === "VNPAY"))
                  .map(([k, label]) => <option key={k} value={k}>{label}</option>)}
              </select>
            </label>
          </>}
          <label>Mã chứng từ hoàn tiền
            <input type="text" required minLength={3} maxLength={100} disabled={saving}
              value={reference} onChange={e => { setConfirmed(false); setReference(e.target.value); }} />
          </label>
          {reference && !/^[A-Za-z0-9][A-Za-z0-9._/-]{2,99}$/.test(reference.trim()) &&
            <small role="alert">Nhập từ 3 ký tự, bắt đầu bằng chữ hoặc số. Có thể dùng . _ / -</small>}
        </>}
        <label className="settlement-check">
          <input type="checkbox" checked={confirmed} disabled={saving} onChange={e => setConfirmed(e.target.checked)} />
          {inspecting ? "Đã nhận đủ toàn bộ đơn và kiểm đúng số lượng hỏng" :
            internal ? "Xác nhận mô phỏng hoàn đủ tiền" : "Đã đối chiếu và hoàn đủ " + returnFee(total) + " cho khách"}
        </label>
        <div className="return-actions">
          <button type="submit" className="support-primary" disabled={saving || !confirmed || !valid}>
            {inspecting ? "Xác nhận kiểm nhận" : "Xác nhận hoàn tiền"}
          </button>
          <button type="button" className="support-outline" disabled={saving}
            onClick={() => { setOpen(false); setConfirmed(false); }}>Quay lại</button>
        </div>
      </form>}
  </div>;
}
