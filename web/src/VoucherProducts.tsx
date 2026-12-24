import { useEffect, useMemo, useState } from "react";
import { apiRequest } from "./api";
import "./voucher-products.css";

type Kind = "percent" | "amount";
type Rule = { kind: Kind; value: string };
export type VoucherLine = Rule & { product_code: string; name?: string; locked?: boolean };
type Product = {
  code: string; name: string; price: number; cost: number; barcode?: string; isbn?: string;
  stock?: number; age_one?: number; age_two?: number; makm?: string;
  categories: string[]; genres: string[]; authors: string[]; publisher?: string; brand?: string;
};
const labels = { categories: "Danh mục", genres: "Thể loại", authors: "Tác giả", publisher: "Nhà xuất bản", brand: "Thương hiệu" };
type Field = keyof typeof labels;
const money = (v: number) => v.toLocaleString("vi-VN") + " đ";
const fold = (value: string) => value.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/đ/g, "d");
function tags(product: Product, field: Field) {
  const values = product[field];
  return Array.isArray(values) ? values : values ? [values] : [];
}

function DiscountFields({ rule, label, onChange, bulk = false }: {
  rule: Rule; label: string; onChange: (rule: Rule) => void; bulk?: boolean;
}) {
  return <div className="voucher-discount">
    <input aria-label={"Mức giảm " + label} type="number" value={rule.value} required={!bulk}
      min={rule.kind === "percent" ? 0.01 : 1} step={rule.kind === "percent" ? 0.01 : 1}
      max={rule.kind === "percent" ? 99.99 : undefined}
      onChange={e => onChange({ ...rule, value: e.target.value })}/>
    <select aria-label={"Kiểu giảm " + label} value={rule.kind}
      onChange={e => onChange({ kind: e.target.value as Kind, value: e.target.value === "amount" ? "10000" : "10" })}>
      <option value="percent">%</option><option value="amount">đ/món</option>
    </select>
  </div>;
}

export function VoucherProducts({ lines, onChange, flash }: {
  lines: VoucherLine[]; onChange: (value: VoucherLine[]) => void; flash?: {rate: string; code: string};
}) {
  const [age, setAge] = useState("");
  const [stock, setStock] = useState("");
  const [available, setAvailable] = useState(false);
  const conflict = (p: Product) => Boolean(flash && p.makm && p.makm !== flash.code);
  const [catalog, setCatalog] = useState<Product[]>();
  const [error, setError] = useState("");
  const [field, setField] = useState<Field>("categories");
  const [tag, setTag] = useState("");
  const [keyword, setKeyword] = useState("");
  const [chosen, setChosen] = useState(false);
  const [bulk, setBulk] = useState<Rule>({ kind: "percent", value: "10" });
  const [limit, setLimit] = useState(50);
  useEffect(() => {
    const controller = new AbortController();
    apiRequest<{ items: Product[] }>("/api/v1/promotions/voucher/products", { signal: controller.signal })
      .then(data => setCatalog(data.items))
      .catch(e => { if (!controller.signal.aborted) setError(e.message); });
    return () => controller.abort();
  }, []);
  const selected = useMemo(() => new Map(lines.map(l => [l.product_code, l])), [lines]);
  const tagsList = useMemo(() => [...new Set(catalog?.flatMap(p => tags(p, field)))].sort((a,b) => a.localeCompare(b,"vi")), [catalog, field]);
  const byCode = useMemo(() => new Map(catalog?.map(p => [p.code,p])), [catalog]);
  const missing = lines.filter(l => !l.locked && !byCode.has(l.product_code));
  const search = fold(keyword.trim());
  const rows = (catalog || []).filter(p => (!chosen || selected.has(p.code)) && (!tag || tags(p,field).includes(tag))
    && (!age || Number(age === "1" ? p.age_one : p.age_two) > 0)
    && (!stock || Number(p.stock) >= Number(stock)) && (!flash || !available || !conflict(p))
    && (!search || fold([p.code,p.name,p.barcode,p.isbn,p.makm].join(" ")).includes(search)));
  const editable = rows.filter(p => !selected.get(p.code)?.locked && !conflict(p));
  const locked = lines.filter(line => line.locked).length;
  const belowCost = lines.filter(line => {
    const item = byCode.get(line.product_code);
    return item && afterDiscount(item,line) < item.cost;
  }).length;
  function afterDiscount(p: Product, rule: Rule) {
    if (flash) return p.price - Math.round(p.price * Number(flash.rate) / 100);
    return p.price - Math.round(rule.kind === "percent" ? p.price * Number(rule.value) / 100 : Number(rule.value));
  }
  function change(codes: string[], rule?: Rule) {
    const next = new Map(selected);
    for (const code of codes) {
      if (selected.get(code)?.locked) continue;
      if (rule) next.set(code, { product_code: code, kind: rule.kind, value: rule.value });
      else next.delete(code);
    }
    onChange([...next.values()]);
  }
  if (error) return <p role="alert" className="business-error">{error}</p>;
  if (!catalog) return <p role="status">Đang tải sản phẩm…</p>;
  return <div className="voucher-products">
    <div className="voucher-toolbar">
      <strong>Đã chọn {lines.length} mặt hàng</strong>
      <button type="button" className="secondary-button" onClick={() => {
        setChosen(!chosen); setKeyword(""); setTag(""); setLimit(50);
      }}>{chosen ? "Xem tất cả" : "Xem đã chọn"}</button>
    </div>
    <div className="voucher-filters">
      <select aria-label="Lọc theo" value={field} onChange={e => { setField(e.target.value as Field); setTag(""); setLimit(50); }}>
        {Object.entries(labels).map(([k,v]) => <option key={k} value={k}>{v}</option>)}
      </select>
      <select aria-label={labels[field]} value={tag} onChange={e => { setTag(e.target.value); setLimit(50); }}>
        <option value="">Tất cả {labels[field].toLowerCase()}</option>
        {tagsList.map(v => <option key={v}>{v}</option>)}
      </select>
      <input type="search" aria-label="Tìm mặt hàng" placeholder="Tên, mã, ISBN, mã vạch" value={keyword}
        onChange={e => { setKeyword(e.target.value); setLimit(50); }}/>
    </div>
    <div className="voucher-toolbar">
      <select aria-label="Tuổi tồn kho" value={age} onChange={e => setAge(e.target.value)}>
        <option value="">Mọi tuổi tồn</option><option value="1">Tồn từ 1 năm</option><option value="2">Tồn từ 2 năm</option>
      </select>
      <input type="number" aria-label="Số lượng tồn tối thiểu" min={0} placeholder="Tồn tối thiểu" value={stock} onChange={e => setStock(e.target.value)}/>
      {flash && <label className="voucher-option"><input type="checkbox" checked={available} onChange={e => setAvailable(e.target.checked)}/>Chưa gắn mã khác</label>}
    </div>
    <div className="voucher-toolbar">
      {!flash && <DiscountFields rule={bulk} label="hàng loạt" onChange={setBulk} bulk/>}
      <button type="button" className="secondary-button" disabled={!editable.length || !(Number(bulk.value) > 0) ||
        (bulk.kind === "percent" ? Number(bulk.value) >= 100 : !Number.isInteger(Number(bulk.value)))}
        onClick={() => change(editable.map(p => p.code),bulk)}>Áp dụng cho {editable.length} kết quả</button>
      <button type="button" className="text-button" disabled={!editable.some(p => selected.has(p.code))}
        onClick={() => change(editable.map(p => p.code))}>Bỏ chọn kết quả</button>
    </div>
    {!!locked && <small role="status">{locked} mặt hàng đã dùng mã được giữ nguyên. Bộ lọc này bỏ qua {rows.length - editable.length} mặt hàng đã khóa.</small>}
    <small>{flash ? "Tuổi tồn ước tính theo nhập trước, xuất trước. Mức giảm áp dụng cho toàn bộ số lượng của mã hàng, kể cả lô mới." :
      "Danh sách được chốt khi lưu. Bạn có thể kết hợp nhiều nhóm rồi chỉnh mức giảm từng món."}</small>
    {!!missing.length && <button type="button" className="secondary-button" onClick={() => change(missing.map(l => l.product_code))}>
      Bỏ {missing.length} mặt hàng đã ngừng bán online</button>}
    <div className="voucher-results">
      {rows.slice(0,limit).map(p => {
        const rule = selected.get(p.code);
        const price = rule ? afterDiscount(p,rule) : p.price;
        return <div key={p.code} className="voucher-row" data-checked={!!rule}>
          <label><input type="checkbox" disabled={rule?.locked || conflict(p)} checked={!!rule} onChange={e => change([p.code],e.target.checked ? bulk : undefined)}/>
            <span>{p.name}<small>{p.code} · {money(p.price)} · Tồn {p.stock ?? 0}
              {!!p.age_one && " · Từ 1 năm " + p.age_one + " · Từ 2 năm " + p.age_two}
              {p.makm && " · MAKM " + p.makm}</small></span></label>
          {rule?.locked && <small>Đã khóa · {rule.kind === "percent" ? Number(rule.value) + "%" : money(Number(rule.value)) + "/món"}</small>}
          {rule && !flash && !rule.locked && <DiscountFields rule={rule} label={p.code} onChange={r => change([p.code],r)}/>}
          {rule && <strong className={price < p.cost || price <= 0 ? "voucher-warning" : ""}>{money(price)}</strong>}
        </div>;
      })}
      {limit < rows.length && <button type="button" className="text-button" onClick={() => setLimit(n => n+50)}>Xem thêm</button>}
      {!rows.length && <p>Không có mặt hàng phù hợp.</p>}
    </div>
    {!!belowCost && <small className="voucher-warning" role="status">{belowCost} mặt hàng có giá sau giảm thấp hơn giá nhập hiện tại.</small>}
  </div>;
}
