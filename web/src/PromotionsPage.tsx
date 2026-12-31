import { Pagination, usePagedRows } from "./Pagination";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { AlertCircle, LoaderCircle, Pencil, Plus, RefreshCw, Search, Ban, X } from "lucide-react";
import { ModalBackdrop } from "./ModalDialog";
import { apiRequest } from "./api";
import { useLatestRequest } from "./useLatestRequest";
import { usePersistentState } from "./usePersistentState";
import { TimeInput } from "./TimeInput";
import { formatVietnamDateTime } from "./vietnamDates";

import { VoucherProducts, type VoucherLine } from "./VoucherProducts";

const tiers = ["Mọi khách hàng", "Đồng", "Bạc", "Vàng", "Kim cương"];
function audience(p?: Promotion) {
  return p?.member_tiers?.length ? p.member_tiers : p?.minimum_tier ? [1,2,3,4].filter(t => t >= p.minimum_tier!) : [];
}
const scopes = {
  direct: "Shop · Giảm tự động theo %",
  flash: "Shop · Flash Sale tự động",
  pos: "Tại quầy · Toàn hóa đơn", shop: "Shop · Toàn đơn",
  shipping: "Shop · Phí vận chuyển", items: "Shop · Theo mặt hàng", both: "Cả hai kênh · Toàn đơn",
};
type Scope = keyof typeof scopes;
const isAutomatic = (scope?: Scope) => scope === "flash" || scope === "direct";
type Promotion = {
  scope?: Scope;
  minimum_tier?: number;
  member_tiers?: number[];
  minimum_subtotal?: number;
  max_discount?: number;
  usage_limit?: number;
  budget?: number;
  per_account_limit?: number;
  minimum_quantity?: number;
  is_public?: boolean;
  require_bundle?: boolean;
  usage_count?: number;
  discount_committed?: number;
  used?: boolean;
  items?: VoucherLine[];
  makm: string;
  tenkm: string;
  tylegiam: number | string;
  ngaybd: string;
  ngaykt: string;
  is_deleted: boolean;
  trangthai: string;
};
type PromotionPermissions = { can_manage: boolean };
type PromotionResponse = { items: Promotion[]; permissions: PromotionPermissions };
type Direction = "asc" | "desc";
type SortKey = "makm" | "tenkm" | "scope" | "tylegiam" | "ngaybd" | "ngaykt" | "trangthai";

function compare(a: unknown, b: unknown): number {
  if (a == null || a === "") return b == null || b === "" ? 0 : 1;
  if (b == null || b === "") return -1;
  const left = String(a);
  const right = String(b);
  if (/^-?\d+(?:\.\d+)?$/.test(left) && /^-?\d+(?:\.\d+)?$/.test(right)) return Number(left) - Number(right);
  return new Intl.Collator("vi", { numeric: true, sensitivity: "base" }).compare(left, right);
}

function formatRate(value: number | string): string {
  return Number(value).toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + "%";
}

function promotionScope(promotion: Promotion) {
  return scopes[promotion.scope || "pos"];
}

function statusClass(item: Promotion) {
  if (item.is_deleted || item.trangthai.startsWith("Hết ")) return "supplier-status-inactive";
  if (item.trangthai === "Đã kết thúc") return "promotion-ended";
  if (item.trangthai === "Sắp diễn ra") return "promotion-upcoming";
  return "supplier-status-active";
}

function PromotionDateTime({ label, value, onChange }: {
  label: string; value: string; onChange: (value: string) => void;
}) {
  const [date, time] = value.split("T");
  return <fieldset className="promotion-datetime">
    <legend>Thời gian {label} (giờ Việt Nam) *</legend>
    <input type="date" aria-label={"Ngày " + label} value={date} required
      onChange={event => onChange(event.target.value + "T" + time)}/>
    <TimeInput label={"Giờ " + label} seconds value={time} onChange={next => onChange(date + "T" + next)}/>
  </fieldset>;
}

function SortHead({ label, active, direction, onClick }: {
  label: string; active: boolean; direction: Direction; onClick: () => void;
}) {
  return <button type="button" className="table-sort-button" onClick={onClick}>
    {label}<span aria-hidden="true">{active ? (direction === "asc" ? "↑" : "↓") : "↕"}</span>
  </button>;
}

function Modal({ title, children, onClose }: { title: string; children: React.ReactNode; onClose: () => void }) {
  return <ModalBackdrop onDismiss={onClose}>
    <section className="business-modal" role="dialog" aria-modal="true" aria-label={title}>
      <header className="modal-header"><h2>{title}</h2><button className="icon-button" onClick={onClose} aria-label="Đóng"><X size={18}/></button></header>
      {children}
    </section>
  </ModalBackdrop>;
}

function PromotionForm({ code, editing, onClose, onSaved }: { code: string; editing?: Promotion; onClose: () => void; onSaved: () => void }) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [name, setName] = useState(editing?.tenkm || "");
  const [memberTiers, setMemberTiers] = useState(() => audience(editing));
  const [minimum, setMinimum] = useState(String(editing?.minimum_subtotal || ""));
  const [maximum, setMaximum] = useState(String(editing?.max_discount || ""));
  const [limit, setLimit] = useState(String(editing?.usage_limit || ""));
  const [budget, setBudget] = useState(String(editing?.budget || ""));
  const [accountLimit, setAccountLimit] = useState(String(editing?.per_account_limit || ""));
  const [quantity, setQuantity] = useState(String(editing?.minimum_quantity || ""));
  const [isPublic, setIsPublic] = useState(!!editing?.is_public);
  const [bundle, setBundle] = useState(!!editing?.require_bundle);
  const [scope, setScope] = useState<Scope>(editing?.scope || "pos");
  const automatic = isAutomatic(scope);
  const shopOnly = scope === "shop" || scope === "items" || scope === "shipping";
  const [voucher, setVoucher] = useState(code);
  const [lines, setLines] = useState<VoucherLine[]>(editing?.items || []);
  const [rate, setRate] = useState(String(editing?.tylegiam || 0));
  const [startAt, setStartAt] = useState(() => editing?.ngaybd.slice(0,19) || new Date(Date.now() + 7 * 3600000).toISOString().slice(0, 16) + ":00");
  const [endAt, setEndAt] = useState(() => editing?.ngaykt.slice(0,19) || new Date(Date.parse(startAt + "Z") + 30 * 86400000).toISOString().slice(0, 19));

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const items = lines.map(({product_code, kind, value}) => automatic
      ? { product_code, kind: "percent", value: rate } : {product_code, kind, value});
    if ((automatic || scope === "items") && !items.length) { setError("Chọn ít nhất một mặt hàng."); return; }
    if (scope === "items" && bundle && items.length < 2) { setError("Chọn ít nhất hai mặt hàng khác nhau để tạo bộ."); return; }
    if (editing?.used) {
      setSaving(true); setError("");
      try {
        await apiRequest("/api/v1/promotions/" + encodeURIComponent(code) + "/items", {
          method: "PATCH", body: JSON.stringify({ items }),
        });
        onSaved();
      } catch (e) { setError(e instanceof Error ? e.message : "Không thể cập nhật voucher."); }
      finally { setSaving(false); }
      return;
    }
    const cleanName = name.trim();
    const numericRate = scope === "items" ? 0 : Number(rate);
    if (!cleanName) { setError("Vui lòng nhập tên chương trình."); return; }
    if (scope !== "items" && (!Number.isFinite(numericRate) || numericRate < 0 || numericRate > 100 || !/^\d+(?:\.\d{1,2})?$/.test(rate))) {
      setError("Tỷ lệ giảm phải từ 0 đến 100%, tối đa 2 chữ số thập phân."); return;
    }
    if (!(Date.parse(endAt + "Z") > Date.parse(startAt + "Z"))) {
      setError("Thời gian kết thúc phải sau thời gian bắt đầu."); return;
    }
    setSaving(true); setError("");
    try {
      await apiRequest(editing ? "/api/v1/promotions/" + encodeURIComponent(code) : "/api/v1/promotions", {
        method: editing ? "PUT" : "POST",
        body: JSON.stringify({ name: cleanName, discount_rate: numericRate.toFixed(2), start_at: startAt, end_at: endAt,
          scope, member_tiers: shopOnly ? memberTiers : [], minimum_subtotal: automatic ? 0 : Number(minimum), max_discount: shopOnly ? Number(maximum) : 0,
          usage_limit: shopOnly ? Number(limit) : 0, budget: shopOnly ? Number(budget) : 0,
          per_account_limit: shopOnly ? Number(accountLimit) : 0, minimum_quantity: shopOnly ? Number(quantity) : 0,
          is_public: !automatic && scope !== "pos" && isPublic, require_bundle: scope === "items" && bundle,
          voucher_code: voucher.trim(), items: automatic || scope === "items" ? items : [] }),
      });
      onSaved();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể tạo chương trình khuyến mãi.");
    } finally { setSaving(false); }
  }

  return <Modal title={editing ? "Điều chỉnh khuyến mãi " + code : "Thêm chương trình khuyến mãi"} onClose={onClose}>
    <form className="business-form" onSubmit={submit}>
      {!editing?.used && <>
      <label>Phạm vi áp dụng<select value={scope} onChange={e => { const next = e.target.value as Scope;
        if (next === "shipping") setRate("100");
        else if (scope === "shipping") setRate("0");
        if (next !== scope && isAutomatic(next) !== automatic) setLines([]);
        setScope(next); setError(""); }}>
        {Object.entries(scopes).map(([key,label]) => <option key={key} value={key}>{label}</option>)}
      </select></label>
      <label>Mã khuyến mãi *
        <input required value={voucher} placeholder="Ví dụ SACH20" minLength={3} maxLength={32} pattern="[A-Z0-9_\-]{3,32}"
          title="3–32 ký tự gồm chữ không dấu, số, gạch ngang hoặc gạch dưới"
          onChange={e => setVoucher(e.target.value.trim().toUpperCase())}/></label>
      {scope==="pos" && <div className="voucher-paper">
        <button type="button" className="secondary-button" onClick={()=>{
          const suffix=Array.from(crypto.getRandomValues(new Uint8Array(6)), n=>n.toString(16).padStart(2,"0")).join("");
          setVoucher("PHIEU-"+suffix.toUpperCase());
        }}>Tạo mã phiếu giấy</button>
        <p>Mã bắt đầu bằng PHIEU- chỉ dùng khi nhập hoặc quét tại quầy, không hiện trong danh sách chọn nhanh.
          Sau khi lưu, mở chi tiết để tải mã vạch. Phiếu không yêu cầu hội viên và có thể dùng lại trong hạn.</p>
      </div>}
      <label>Tên chương trình *<input value={name} onChange={event => setName(event.target.value)} maxLength={100} required autoFocus/></label>
      {scope !== "items" && <label>{scope === "shipping" ? "Giảm phí vận chuyển (%) *" : "Tỷ lệ giảm (%) *"}<input type="number" min={scope === "pos" ? 0 : 0.01} max={scope === "pos" || scope === "shipping" ? 100 : 99.99} step="0.01" value={rate} onChange={event => setRate(event.target.value)} required/></label>}
      {!automatic && <label>Giá trị đơn tối thiểu (đ)
        <input type="number" min={0} step={1} max={9999999999999} inputMode="numeric" value={minimum}
          placeholder="Để trống nếu không giới hạn" onChange={e => setMinimum(e.target.value)}/>
        <small>{Number(minimum) > 0 ? "Áp dụng từ " + Number(minimum).toLocaleString("vi-VN") + " đ tiền hàng trước giảm, chưa tính phí giao." : "Để trống hoặc nhập 0 để áp dụng cho mọi giá trị đơn."}</small>
      </label>}
      {!automatic && scope !== "pos" && <label className="voucher-option"><input type="checkbox" checked={isPublic} onChange={e => setIsPublic(e.target.checked)}/>Công khai trong kho voucher Shop</label>}
      {scope === "items" && <label className="voucher-option"><input type="checkbox" checked={bundle} onChange={e => setBundle(e.target.checked)}/>Chỉ giảm khi mua đủ bộ</label>}
      {shopOnly ? <fieldset className="voucher-limits">
        <legend>Hạn mức voucher Shop</legend>
        <div className="promotion-tiers" role="group" aria-label="Hạng hội viên">
          <strong>Ai được xem và dùng voucher?</strong>
          <div>{tiers.map((name, n) => <button type="button" key={name}
            aria-pressed={n ? memberTiers.includes(n) : !memberTiers.length}
            onClick={() => setMemberTiers(current => !n ? [] : current.includes(n)
              ? current.filter(t => t !== n) : [...current, n].sort())}>{name}</button>)}</div>
          <small>{memberTiers.length
            ? "Chỉ dành cho hội viên hạng " + memberTiers.map(n=>tiers[n]).join(", ") + "."
            : "Áp dụng cả khách chưa đăng nhập. Chọn một hoặc nhiều hạng để giới hạn."}
            {!isPublic && " Mã chưa công khai, khách cần tự nhập mã."}</small>
        </div>
        <label>Giảm tối đa mỗi đơn (đ)
          <input type="number" min={0} step={1} max={9999999999999} inputMode="numeric" value={maximum}
            placeholder="Không giới hạn" onChange={e => setMaximum(e.target.value)}/>
        </label>
        <label>Tổng số lượt dùng
          <input type="number" min={0} step={1} max={2147483647} inputMode="numeric" value={limit}
            placeholder="Không giới hạn" onChange={e => setLimit(e.target.value)}/>
        </label>
        <label>Ngân sách chương trình (đ)
          <input type="number" min={0} step={1} max={9999999999999} inputMode="numeric" value={budget}
            placeholder="Không giới hạn" onChange={e => setBudget(e.target.value)}/>
        </label>
        <label>Lượt mỗi tài khoản
          <input type="number" min={0} step={1} max={2147483647} inputMode="numeric" value={accountLimit}
            placeholder="Không giới hạn" onChange={e => setAccountLimit(e.target.value)}/>
        </label>
        <label>Số lượng tối thiểu
          <input type="number" min={0} step={1} max={2147483647} inputMode="numeric" value={quantity}
            placeholder="Không giới hạn" onChange={e => setQuantity(e.target.value)}/>
        </label>
        <small>Để trống hoặc nhập 0 nếu không giới hạn. Đơn đã hủy được trả lại lượt và ngân sách.</small>
        {Number(accountLimit) > 0 && <small>Khách cần đăng nhập để dùng mã này.</small>}
        {scope === "items" && <small>{bundle ? "Mỗi bộ gồm một sản phẩm của từng mặt hàng đã chọn. Chỉ tính số lượng và giảm giá cho các bộ đủ, bỏ qua món lẻ." : "Chỉ đếm số lượng của các mặt hàng đã chọn."}</small>}
        {Number(maximum) > 0 && <small>Tổng tiền giảm không vượt quá {Number(maximum).toLocaleString("vi-VN")} đ cho cả đơn.</small>}
        {Number(budget) > 0 && <small>Với ngân sách {Number(budget).toLocaleString("vi-VN")} đ, đơn cuối vẫn được giảm đủ nếu còn ít nhất 1 đ. Khi hết ngân sách, Shop dừng nhận mã.</small>}
      </fieldset> : [maximum, limit, budget, accountLimit, quantity].some(value => Number(value) > 0) && <p className="supplier-filter" role="status">
        Khi lưu với phạm vi này, chương trình sẽ bỏ các hạn mức riêng của Shop.
      </p>}
      <PromotionDateTime label="bắt đầu" value={startAt} onChange={setStartAt}/>
      <PromotionDateTime label="kết thúc" value={endAt} onChange={setEndAt}/>
      </>}
      {scope === "items" && Number(maximum) > 0 && <p className="supplier-filter">Giá từng món dưới đây tính trước khi áp dụng giới hạn {Number(maximum).toLocaleString("vi-VN")} đ cho cả đơn.</p>}
      {automatic && <p className="supplier-filter">
        {scope === "flash" ? "Trang chủ hiển thị sản phẩm còn hàng trong mục Flash Sale với đồng hồ đếm ngược, tỷ lệ giảm và giá mới." : "Shop hiển thị số tiền tiết kiệm trên ảnh, giá mới màu đỏ và tỷ lệ giảm cạnh giá gốc gạch ngang."}
        {" "}Shop tự áp MAKM theo giờ Việt Nam. Khách vẫn có thể dùng một voucher riêng khi thanh toán.
      </p>}
      {(automatic || scope === "items") && <VoucherProducts lines={lines} onChange={setLines}
        flash={automatic ? { rate, code } : undefined}/>}
      {!automatic && <p className="supplier-filter">{scope === "items" ? "Chỉ áp dụng trên Shop. Điều chỉnh có hiệu lực cho lần đặt tiếp theo, giữ nguyên các đơn đã đặt." :
        scope === "shipping" ? "Giảm 100% và để trống mức giảm tối đa để miễn toàn bộ phí giao. Mỗi đơn chỉ dùng một mã." :
        scope === "pos" ? "Giảm trên toàn hóa đơn tại quầy. Sau khi phát sinh hóa đơn, chỉ được đổi tên." :
        "Shop chỉ cho nhập một mã mỗi đơn. Giảm trên tiền hàng, không giảm phí vận chuyển."}</p>}
      {error && <div className="business-error" role="alert"><AlertCircle size={15}/>{error}</div>}
      <div className="modal-actions">
        <button type="button" className="secondary-button" onClick={onClose}>Hủy</button>
        <button className="primary-button" disabled={saving}>{saving ? "Đang lưu..." : editing ? "Lưu điều chỉnh" : "Tạo khuyến mãi"}</button>
      </div>
    </form>
  </Modal>;
}

function RenamePromotion({ promotion, onClose, onSaved }: { promotion: Promotion; onClose: () => void; onSaved: () => void }) {
  const [name, setName] = useState(promotion.tenkm);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!name.trim()) { setError("Tên chương trình không được để trống."); return; }
    setSaving(true); setError("");
    try {
      await apiRequest("/api/v1/promotions/" + encodeURIComponent(promotion.makm) + "/name", {
        method: "PATCH", body: JSON.stringify({ name: name.trim() }),
      });
      onSaved();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể đổi tên khuyến mãi.");
    } finally { setSaving(false); }
  }
  return <Modal title={"Đổi tên " + promotion.makm} onClose={onClose}>
    <form className="business-form" onSubmit={submit}>
      <label>Tên chương trình *<input value={name} onChange={event => setName(event.target.value)} maxLength={100} required autoFocus/></label>
      <label>Mức giảm<input value={promotion.scope === "items" ? "Theo từng mặt hàng" : formatRate(promotion.tylegiam)} readOnly/></label>
      <label>Thời gian áp dụng<input value={formatVietnamDateTime(promotion.ngaybd) + " – " + formatVietnamDateTime(promotion.ngaykt)} readOnly/></label>
      <p className="muted">Chỉ đổi tên. Tỷ lệ giảm và thời hạn áp dụng không thay đổi.</p>
      {error && <div className="business-error"><AlertCircle size={15}/>{error}</div>}
      <div className="modal-actions">
        <button type="button" className="secondary-button" onClick={onClose}>Hủy</button>
        <button className="primary-button" disabled={saving}>{saving ? "Đang lưu..." : "Lưu tên mới"}</button>
      </div>
    </form>
  </Modal>;
}

function CounterBarcode({code}:{code:string}) {
  const [image,setImage]=useState("");
  const [failed,setFailed]=useState(false);
  useEffect(()=>{
    let live=true;
    setImage("");
    setFailed(false);
    import("jsbarcode").then(({default:encode})=>{
      if(!live)return;
      const canvas=document.createElement("canvas");
      encode(canvas,code,{format:"CODE128",width:3,height:160,margin:36,fontSize:32});
      setImage(canvas.toDataURL("image/png"));
    }).catch(()=>{if(live)setFailed(true)});
    return ()=>{live=false};
  },[code]);
  return <div className="counter-barcode">
    {failed ? <p role="alert">Không tạo được mã vạch. Vui lòng kiểm tra mã khuyến mãi.</p> :
      image && <><img src={image} alt={"Mã vạch "+code} width="320" style={{maxWidth:"100%"}}/>
      <a download={code+".png"} href={image}>Tải mã vạch để in phiếu</a></>}
  </div>;
}

function PromotionDetail({ promotion, canManage, error, onClose, onRename, onEdit, onDeactivate }: {
  promotion: Promotion; canManage: boolean; error: string; onClose: () => void; onRename: () => void; onEdit: () => void; onDeactivate: () => void;
}) {
  const fields: Array<[string, string]> = [
    ["Mã khuyến mãi", promotion.makm],
    ["Tên chương trình", promotion.tenkm],
    ["Phạm vi", promotionScope(promotion)],
    ["Đơn tối thiểu", promotion.minimum_subtotal ? promotion.minimum_subtotal.toLocaleString("vi-VN") + " đ" : "Không giới hạn"],
    ["Mức giảm", promotion.scope === "items" ? "Theo từng mặt hàng" : formatRate(promotion.tylegiam)],
    ["Bắt đầu", formatVietnamDateTime(promotion.ngaybd)],
    ["Kết thúc", formatVietnamDateTime(promotion.ngaykt)],
    ["Trạng thái", promotion.trangthai],
  ];
  if (audience(promotion).length) fields.push(["Hạng hội viên", audience(promotion).map(n=>tiers[n]).join(", ")]);
  if (isAutomatic(promotion.scope)) fields.push(["Áp dụng", "Tự động trên Shop, được dùng thêm voucher"]);
  else if (promotion.scope && promotion.scope !== "pos") fields.push(["Kho voucher Shop", promotion.is_public ? "Công khai" : "Chỉ nhập mã"]);
  if (promotion.scope === "items" || promotion.scope === "shop" || promotion.scope === "shipping") {
    const uses = (promotion.usage_count ?? 0).toLocaleString("vi-VN");
    const committed = (promotion.discount_committed ?? 0).toLocaleString("vi-VN");
    fields.push(
      ["Lượt mỗi tài khoản", promotion.per_account_limit ? promotion.per_account_limit.toLocaleString("vi-VN") : "Không giới hạn"],
      ["Số lượng tối thiểu", promotion.minimum_quantity ? promotion.minimum_quantity.toLocaleString("vi-VN") : "Không giới hạn"],
      ["Giảm tối đa mỗi đơn", promotion.max_discount ? promotion.max_discount.toLocaleString("vi-VN") + " đ" : "Không giới hạn"],
      ["Lượt đã dùng", uses + (promotion.usage_limit ? " / " + promotion.usage_limit.toLocaleString("vi-VN") : " · Không giới hạn")],
      ["Ngân sách đã dùng", committed + " đ" + (promotion.budget ? " / " + promotion.budget.toLocaleString("vi-VN") + " đ" : " · Không giới hạn")],
    );
  }
  if (promotion.require_bundle) fields.push(["Điều kiện", "Chỉ giảm các bộ đủ mặt hàng"]);
  if (promotion.budget) {
    const balance = promotion.budget - (promotion.discount_committed ?? 0);
    fields.push(["Ngân sách còn lại", Math.max(0, balance).toLocaleString("vi-VN") + " đ"]);
    if (balance < 0) fields.push(["Chi vượt ngân sách", (-balance).toLocaleString("vi-VN") + " đ"]);
  }
  return <Modal title="Chi tiết chương trình khuyến mãi" onClose={onClose}>
    <div className="detail-content voucher-overview">
      {error&&<div className="business-error" role="alert"><AlertCircle size={15}/>{error}</div>}
      <div className="detail-grid">
        {fields.map(([label, value]) => <div className="detail-field" key={label}><span>{label}</span><strong>{value}</strong></div>)}
      </div>
      {canManage && !promotion.is_deleted && (promotion.scope==="pos" || promotion.scope==="both") &&
        <CounterBarcode code={promotion.makm}/>}
      {!!(promotion.usage_limit || promotion.budget) && <p className="muted">
        Đã tính đơn chờ xử lý và đã loại các đơn hủy.
        {!!promotion.usage_limit && (promotion.usage_count ?? 0) >= promotion.usage_limit && " Đã hết lượt sử dụng."}
        {!!promotion.budget && (promotion.discount_committed ?? 0) >= promotion.budget && " Đã hết ngân sách."}
      </p>}
      {promotion.used && <p className="muted">Đã có chứng từ. Chỉ có thể đổi tên{isAutomatic(promotion.scope) ? " hoặc ngừng áp dụng" : promotion.scope === "items" ? " và điều chỉnh các mặt hàng chưa được giảm bằng mã này" : ""}.</p>}
      {promotion.items && <div className="voucher-detail">
        {promotion.items.map(l => <div key={l.product_code}>{l.product_code} · {l.name} <strong>−{Number(l.value).toLocaleString("vi-VN")}{l.kind === "percent" ? "%" : " đ/món"}</strong>{l.locked && " · Đã dùng mã"}</div>)}
      </div>}
      <div className="modal-actions">
        {canManage && !promotion.is_deleted && (!promotion.used || promotion.scope === "items") &&
          <button className="primary-button" onClick={onEdit}>{promotion.used ? "Điều chỉnh mặt hàng" : "Sửa khuyến mãi"}</button>}
        {canManage && !promotion.is_deleted && <>
          <button className="secondary-button" onClick={onRename}><Pencil size={15}/>Đổi tên</button>
          {(!promotion.used || isAutomatic(promotion.scope)) && <button className="danger-button" onClick={onDeactivate}><Ban size={15}/>Ngừng áp dụng</button>}
        </>}
        <button className="secondary-button" onClick={onClose}>Đóng</button>
      </div>
    </div>
  </Modal>;
}

export function PromotionsPage() {
  const [editing, setEditing] = useState<Promotion>();
  const [channel, setChannel] = useState("");
  const [status, setStatus] = useState("");
  const [items, setItems] = useState<Promotion[]>([]);
  const [canManage, setCanManage] = useState(false);
  const [keyword, setKeyword] = usePersistentState("bookhub.pageState.promotions.keyword", "");
  const [showInactive, setShowInactive] = usePersistentState("bookhub.pageState.promotions.showInactive", true);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [creating, setCreating] = useState(false);
  const [viewing, setViewing] = useState<Promotion | null>(null);
  const [renaming, setRenaming] = useState<Promotion | null>(null);
  const [sortKey, setSortKey] = usePersistentState<SortKey>("bookhub.pageState.promotions.sortKey", "ngaybd");
  const [direction, setDirection] = usePersistentState<Direction>("bookhub.pageState.promotions.direction", "desc");

  const sorted = useMemo(() => {
    const sortValue = (item: Promotion) => sortKey === "scope" ? promotionScope(item) : item[sortKey];
    return items.filter(item => (!channel || (item.scope || "pos") === channel)
      && (!status || item.trangthai === status))
      .sort((a, b) => compare(sortValue(a), sortValue(b)) * (direction === "asc" ? 1 : -1));
  }, [items, sortKey, direction, channel, status]);

  const pages = usePagedRows(sorted, [keyword,showInactive,channel,status,sortKey,direction]);
  const beginRequest = useLatestRequest();
  const load = useCallback(async (term: string, includeInactive: boolean) => {
    const signal = beginRequest();
    setLoading(true); setError("");
    try {
      const result = await apiRequest<PromotionResponse>(
        "/api/v1/promotions?keyword=" + encodeURIComponent(term) + "&show_inactive=" + String(includeInactive),
        { signal },
      );
      if (signal.aborted) return;
      setItems(result.items);
      setCanManage(result.permissions.can_manage);
    } catch (reason) {
      if (!signal.aborted) setError(reason instanceof Error ? reason.message : "Không thể tải danh sách khuyến mãi.");
    } finally { if (!signal.aborted) setLoading(false); }
  }, [beginRequest]);

  useEffect(() => { void load(keyword.trim(), showInactive); }, [load]);

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void load(keyword.trim(), showInactive);
  }

  function addPromotion() {
    setError(""); setNotice("");
    setCreating(true);
  }

  async function openDetail(code: string) {
    setError("");
    try {
      const result = await apiRequest<{ item: Promotion }>("/api/v1/promotions/" + encodeURIComponent(code));
      setViewing(result.item);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể tải chi tiết khuyến mãi.");
    }
  }

  async function deactivate(promotion: Promotion) {
    if (!window.confirm("Ngừng áp dụng chương trình " + promotion.tenkm + " (" + promotion.makm + ")? Các hóa đơn cũ vẫn được giữ nguyên.")) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await apiRequest("/api/v1/promotions/" + encodeURIComponent(promotion.makm) + "/status", {
        method: "PATCH", body: JSON.stringify({ inactive: true }),
      });
      setViewing(null);
      setNotice("Đã ngừng áp dụng chương trình " + promotion.makm + ".");
      await load(keyword.trim(), showInactive);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể ngừng áp dụng khuyến mãi.");
    } finally { setBusy(false); }
  }

  function changeSort(key: SortKey) {
    if (sortKey === key) setDirection(old => old === "asc" ? "desc" : "asc");
    else { setSortKey(key); setDirection("asc"); }
  }

  return <section className="business-page">
    <div className="business-toolbar">
      <label className="muted promotion-inactive"><input type="checkbox" checked={showInactive} onChange={event => { setShowInactive(event.target.checked); if (!event.target.checked && status === "Ngừng áp dụng") setStatus(""); void load(keyword.trim(), event.target.checked); }}/>Hiện cả khuyến mãi đã ngừng áp dụng</label>
      <div className="toolbar-actions">
        <button className="secondary-button" onClick={() => void load(keyword.trim(), showInactive)} disabled={loading}><RefreshCw size={15}/>Làm mới</button>
        {canManage && <button className="primary-button" onClick={() => void addPromotion()}><Plus size={16}/>Thêm khuyến mãi</button>}
      </div>
    </div>

    <form className="search-bar promotion-search" onSubmit={search}>
      <div className="search-input-wrap"><Search size={16}/><input aria-label="Tìm khuyến mãi" maxLength={200} value={keyword} onChange={event => setKeyword(event.target.value)} placeholder="Tìm theo mã hoặc tên khuyến mãi..."/></div>
      <select aria-label="Lọc phạm vi" value={channel} onChange={e => setChannel(e.target.value)}>
        <option value="">Tất cả phạm vi</option>
        {Object.entries(scopes).map(([key,label]) => <option key={key} value={key}>{label}</option>)}
      </select>
      <select aria-label="Lọc trạng thái" value={status} onChange={e => {
        setStatus(e.target.value);
        if (e.target.value === "Ngừng áp dụng" && !showInactive) {
          setShowInactive(true);
          void load(keyword.trim(), true);
        }
      }}>
        <option value="">Tất cả trạng thái</option>
        {["Đang áp dụng","Sắp diễn ra","Đã kết thúc","Hết lượt","Hết ngân sách","Ngừng áp dụng"].map(text => <option key={text}>{text}</option>)}
      </select>
      <button className="secondary-button" type="submit">Tìm kiếm</button>
      <button type="button" className="text-button" onClick={() => {setKeyword("");setChannel("");setStatus("");void load("",showInactive);}}>Xóa tìm kiếm</button>
    </form>

    {notice && <div className="inline-notice" role="status">{notice}<button type="button" onClick={() => setNotice("")} aria-label="Đóng thông báo"><X size={14}/></button></div>}
    {error && <div className="business-error"><AlertCircle size={15}/>{error}</div>}

    <div className="table-card">
      <div className="table-footer promotion-count"><strong>Danh sách khuyến mãi</strong><span>{sorted.length} chương trình</span></div>
      <Pagination {...pages.pagination}>
      <div className="table-scroll">
        <table className="data-table promotion-list-table">
          <thead><tr>
            <th><SortHead label="Mã khuyến mãi" active={sortKey === "makm"} direction={direction} onClick={() => changeSort("makm")}/></th>
            <th><SortHead label="Tên chương trình" active={sortKey === "tenkm"} direction={direction} onClick={() => changeSort("tenkm")}/></th>
            <th><SortHead label="Loại khuyến mãi" active={sortKey === "scope"} direction={direction} onClick={() => changeSort("scope")}/></th>
            <th><SortHead label="Tỷ lệ giảm" active={sortKey === "tylegiam"} direction={direction} onClick={() => changeSort("tylegiam")}/></th>
            <th><SortHead label="Bắt đầu" active={sortKey === "ngaybd"} direction={direction} onClick={() => changeSort("ngaybd")}/></th>
            <th><SortHead label="Kết thúc" active={sortKey === "ngaykt"} direction={direction} onClick={() => changeSort("ngaykt")}/></th>
            <th><SortHead label="Trạng thái" active={sortKey === "trangthai"} direction={direction} onClick={() => changeSort("trangthai")}/></th>
          </tr></thead>
          <tbody>
            {loading ? <tr><td colSpan={7} className="empty-cell"><LoaderCircle size={16}/> Đang tải dữ liệu...</td></tr>
              : sorted.length === 0 ? <tr><td colSpan={7} className="empty-cell">Không có chương trình khuyến mãi phù hợp.</td></tr>
              : pages.visible.map(item => <tr key={item.makm} onClick={() => void openDetail(item.makm)} className="interactive-row">
                <td><button className="table-link" onClick={event => { event.stopPropagation(); void openDetail(item.makm); }}>{item.makm}</button></td>
                <td>{item.tenkm}
                  {!!item.minimum_subtotal && <small className="voucher-code">Đơn từ {item.minimum_subtotal.toLocaleString("vi-VN")} đ</small>}</td>
                <td>{promotionScope(item)}</td>
                <td>{item.scope === "items" ? "Theo món" : formatRate(item.tylegiam)}
                  {!!item.max_discount && <small className="voucher-code">Tối đa {item.max_discount.toLocaleString("vi-VN")} đ/đơn</small>}</td>
                <td>{formatVietnamDateTime(item.ngaybd)}</td><td>{formatVietnamDateTime(item.ngaykt)}</td>
                <td><span className={"supplier-status " + statusClass(item)}>{item.trangthai}</span></td>
              </tr>)}
          </tbody>
        </table>
      </div>
      </Pagination>
      <p className="muted promotion-policy-note">Mỗi đơn có thể dùng thêm một voucher sau khi giảm giá sản phẩm. Khi có chứng từ đầu tiên, hệ thống khóa các điều kiện chung. Bạn vẫn có thể đổi tên và điều chỉnh mặt hàng chưa được giảm bằng mã này.</p>
    </div>

    {editing && <PromotionForm code={editing.makm} editing={editing} onClose={() => setEditing(undefined)}
      onSaved={() => { setEditing(undefined); setNotice("Đã cập nhật chương trình khuyến mãi."); void load(keyword.trim(), showInactive); }}/>}
    {creating && <PromotionForm code="" onClose={() => setCreating(false)} onSaved={() => { setCreating(false); setNotice("Đã tạo chương trình khuyến mãi."); void load(keyword.trim(), showInactive); }}/>}
    {renaming && <RenamePromotion promotion={renaming} onClose={() => setRenaming(null)} onSaved={() => { setRenaming(null); setViewing(null); setNotice("Đã đổi tên chương trình khuyến mãi."); void load(keyword.trim(), showInactive); }}/>}
    {viewing && <PromotionDetail promotion={viewing} canManage={canManage && !busy} error={error} onClose={() => setViewing(null)} onRename={() => { setRenaming(viewing); setViewing(null); }} onEdit={() => { setEditing(viewing); setViewing(null); }} onDeactivate={() => void deactivate(viewing)}/>}
  </section>;
}
