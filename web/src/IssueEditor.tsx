import { useMemo, useState } from "react";
import { ArrowLeft, PackageMinus, Trash2 } from "lucide-react";
import { kinds, useIssueDraft, type Kind, type Session } from "./IssueDraft";
import { DraftStatus } from "./PairedDraft";
import { ModalDialog } from "./ModalDialog";
import { ProductPicker, productAttributes, productImage, productImageFallback, type Product } from "./ProductPicker";
import { QuantityInput } from "./QuantityInput";
import { SupplierPicker } from "./SupplierPicker";

export type Issue = {
  code:string;kind:Kind;issued_at:string;employee_name:string;employee_code:string;
  supplier_name:string|null;supplier_code:string|null;reason:string|null;quantity:number;value:string|number;
  cancelled_at:string|null;cancel_reason:string|null;cancelled_by:string|null;version:number;
};
type DetailLine = Partial<Product> & {product_code:string;name:string;quantity:number;unit:string;cost:string|number};
export type Detail = Issue & {
  items:DetailLine[];
  permissions:{can_edit_header:boolean;can_edit_details:boolean;can_cancel:boolean;has_later_stock_movement:boolean};
};
export const amount=(value:number|string)=>Number(value).toLocaleString("vi-VN",{maximumFractionDigits:2})+" đ";

export function productFromLine(line:DetailLine):Product {
  return {...line,masp:line.product_code,tensp:line.name,dvt:line.unit,price:line.cost,stock:0,vat:0};
}

export function ProductInfo({product}:{product:Product}){
  const attrs = productAttributes(product);
  return <div className="catalog-cart-product">
    <img src={productImage(product)} alt="" loading="lazy" onError={productImageFallback}/>
    <span>{product.tensp}{attrs&&<small>{attrs}</small>}</span>
  </div>;
}

export function IssueEditor({username,session,initial,close,saved}:{
  username:string;session:Session;initial?:Detail;close:(parked:boolean)=>void;saved:(code:string)=>void;
}){
  const shared = useIssueDraft(session,username,!!initial,saved);
  const {items,header,updateHeader,draft} = shared;
  const {kind,reason,supplier_code,supplier_search} = header;
  const {lookups} = session;
  const supplier = lookups.suppliers.find(s=>s.code===supplier_code) ?? supplier_search;
  const employee = initial ? {tennv:initial.employee_name,manv:initial.employee_code} : lookups.employee;
  const canEditLines = !initial || initial.permissions.can_edit_details;
  const [error,setError] = useState("");
  const [review,setReview] = useState<number|null>(null);
  const [busy,setBusy] = useState(false);
  const saving = busy || (!!draft?.saving && !shared.expired);
  const locked = saving || shared.expired || review!==null;
  const version = draft?.version ?? 0;
  const cart = useMemo(()=>Object.fromEntries(items.map(line=>[line.product_code,line])),[items]);
  const original = useMemo(()=>new Map(initial?.items.map(line=>[line.product_code,line])),[initial]);
  const products = useMemo(()=>{
    // The old issue has already deducted these units. Retain its recorded cost.
    const index = new Map(lookups.products.map(p=>[p.masp,p]));
    for(const [code,line] of original){
      const p = index.get(code) ?? productFromLine(line);
      index.set(code,{...p,stock:p.stock+line.quantity,price:line.cost});
    }
    return index;
  },[lookups.products,original]);
  const available = useMemo(()=>Array.from(products.values()),[products]);
  const lines = items.map(line=>({...line,product:products.get(line.product_code)}));
  const count = lines.reduce((sum,l)=>sum+l.quantity,0);
  const total = lines.reduce((sum,l)=>sum+Number(l.product?.price??0)*l.quantity,0);
  const invalidStock = lines.some(l=>!l.product||l.quantity>l.product.stock);
  const changedItems = !initial || items.length!==original.size ||
    items.some(l=>original.get(l.product_code)?.quantity!==l.quantity);
  const changed = !initial || changedItems || kind!==initial.kind || reason.trim()!==(initial.reason??"") ||
    supplier_code!==(initial.supplier_code??"");
  const valid = changed && !!lines.length && !invalidStock && (kind!=="KHAC"||!!reason.trim()) &&
    (kind!=="TRA_NCC"||typeof supplier!=="string");

  function add(product:Product){
    const quantity=(cart[product.masp]?.quantity??0)+1;
    if(locked||quantity>Math.min(product.stock,999999))return 0;
    if(quantity===1&&lines.length>=500){setError("Mỗi phiếu có tối đa 500 mặt hàng.");return 0;}
    setError("");
    return shared.quantity(product.masp,quantity,true);
  }
  async function back(){
    if(saving||shared.busy)return;
    if(initial&&changed&&!window.confirm("Bỏ các thay đổi chưa lưu trên phiếu xuất?"))return;
    setBusy(true);
    try{close(await shared.leave());}
    catch{
      if(window.confirm("Chưa thể lưu bản nháp. Bạn vẫn muốn thoát?"))close(false);
      else setBusy(false);
    }
  }
  async function save(){
    if(saving||shared.busy||shared.expired||!valid||review!==version)return;
    setBusy(true);setError("");
    try{
      await shared.save({
        kind,reason:reason.trim()||null,supplier_code:supplier_code||null,
        items:changedItems?items:undefined,version:initial?.version,
      },initial?.code);
    }catch(e){setError((e as Error).message);setReview(null);setBusy(false);}
  }
  const title = initial?"Chỉnh sửa phiếu xuất "+initial.code:"Lập phiếu xuất";
  const confirmation = initial?"Xác nhận sửa phiếu":"Xác nhận xuất kho";
  return <section className="pos-page-shell stock-issue" aria-label={title}>
    <div className="pos-page-header">
      <div><h2>{title}</h2><p>Chọn hàng và kiểm tra số lượng trước khi ghi phiếu</p></div>
      <button className="secondary-button" disabled={saving||shared.busy} onClick={back}><ArrowLeft size={16}/>Quay lại</button>
    </div>
    <div className="pos-page-content">
      {draft&&!shared.expired&&<DraftStatus documentName="Phiếu xuất" draft={draft} connected={shared.connected}
        busy={saving||shared.busy||review!==null} allow={()=>void shared.change("allow")} disconnect={()=>void shared.change("disconnect")}/>}
      {!initial&&!draft&&<div className="inline-notice">Khi đóng phiếu, bản nháp sẽ được lưu trên trình duyệt này.</div>}
      {shared.error&&<div role="alert" className="business-error">{shared.error}</div>}
      <div className="business-form pos-layout">
        <div className="pos-main">
          {canEditLines?<ProductPicker products={available} purpose="issue" shared={!!draft} cart={cart} add={add} saving={locked}/>:
            <div className="inline-notice">Sản phẩm đã có giao dịch kho tiếp theo. Chỉ có thể sửa thông tin chung.</div>}
          <section className="pos-panel">
            <div className="pos-panel-heading"><h3>Hàng xuất kho</h3><span className="pos-count">{lines.length} mặt hàng</span></div>
            {!lines.length&&<div className="empty-cell">Chọn sản phẩm hoặc quét mã để thêm vào phiếu.</div>}
            {lines.map(({product:p,product_code:code,quantity:q})=><div className="issue-line" key={code}>
              <div>
                {p&&<ProductInfo product={p}/>}
                <small>{code} · {p?((canEditLines?(initial?"Có thể xuất ":"Khả dụng ")+p.stock+" ":"")+p.dvt+" · Giá vốn "+amount(p.price)):"Không còn hàng khả dụng"}</small>
              </div>
              <QuantityInput label={"Số lượng xuất "+code} value={q} max={Math.min(999999,p?.stock??0)}
                commitOnBlur={!!draft} disabled={locked||!canEditLines} onChange={n=>void shared.quantity(code,n)}/>
              <strong>{p?amount(Number(p.price)*q):"—"}</strong>
              {canEditLines&&<button className="small-icon-button danger-icon" aria-label={"Bỏ "+code}
                disabled={locked||shared.busy} onClick={()=>void shared.quantity(code,0)}><Trash2 size={16}/></button>}
            </div>)}
          </section>
        </div>
        <aside className="pos-side">
          <section className="pos-panel pos-info-panel">
            <div className="pos-panel-heading"><h3>Thông tin phiếu xuất</h3></div>
            <div className="pos-fields">
              <label>Nhân viên lập<input value={employee?employee.tennv+" ("+employee.manv+")":username} readOnly/></label>
              <label>Loại xuất<select value={kind} disabled={locked} onChange={e=>
                updateHeader({...header,kind:e.target.value as Kind,supplier_code:"",supplier_search:""})}>
                {Object.entries(kinds).map(([k,v])=><option key={k} value={k}>{v}</option>)}
              </select></label>
              {kind==="TRA_NCC"&&<SupplierPicker suppliers={lookups.suppliers} value={supplier} disabled={locked}
                onChange={s=>updateHeader({...header,supplier_code:typeof s==="string"?"":s.code,
                  supplier_search:typeof s==="string"?s:s.name})}/>}
              {supplier_code&&typeof supplier==="string"&&<div role="alert" className="business-error">Nhà cung cấp không còn hoạt động. Hãy chọn lại.</div>}
              <label>Lý do xuất {kind==="KHAC"?"(bắt buộc)":"(không bắt buộc)"}
                <textarea maxLength={255} rows={3} value={reason} disabled={locked} required={kind==="KHAC"}
                  placeholder={kind==="KHAC"?"Ghi rõ lý do xuất khác":"Ghi chú thêm nếu cần"}
                  onChange={e=>updateHeader({...header,reason:e.target.value})}/>
              </label>
            </div>
          </section>
          <section className="pos-panel pos-checkout-panel">
            <div className="pos-panel-heading"><h3>Tổng kết phiếu xuất</h3></div>
            <div className="pos-summary-stat"><span>Số lượng xuất</span><strong>{count}</strong></div>
            <div className="pos-import-total"><span>Tổng giá vốn dự kiến</span><strong>{amount(total)}</strong></div>
            <small>Chỉ xuất lượng khả dụng sau khi trừ hàng đang giữ. Phiếu xuất không tính vào doanh thu.</small>
            {invalidStock&&<div className="business-error" role="alert">Tồn kho đã thay đổi. Hãy giảm số lượng hoặc bỏ mặt hàng không còn khả dụng.</div>}
            {error&&<div className="business-error" role="alert">{error}</div>}
            <div className="pos-actions pos-actions-stack">
              <button className="secondary-button" disabled={saving||shared.busy} onClick={back}>{!initial&&count&&!draft?.paired&&!shared.expired?"Lưu nháp và đóng":"Đóng"}</button>
              <button className="primary-button" disabled={!valid||locked||shared.busy} onClick={()=>setReview(version)}>
                <PackageMinus size={17}/>{initial?"Kiểm tra thay đổi":"Kiểm tra phiếu"}
              </button>
            </div>
          </section>
        </aside>
      </div>
    </div>
    {review!==null&&<ModalDialog label={confirmation} className="issue-dialog issue-review" onDismiss={()=>{if(!saving)setReview(null);}}>
      <h2>{confirmation}</h2>
      <p><b>{kinds[kind]}</b>{typeof supplier!=="string"&&" · "+supplier.name}</p>
      {reason.trim()&&<p>{reason.trim()}</p>}
      <ul>{lines.map(({product:p,product_code:code,quantity:q})=><li key={code}>{code} · {p?.tensp} × <b>{q}</b></li>)}</ul>
      {initial?<p>{changedItems?"Kho sẽ điều chỉnh theo chênh lệch từng mặt hàng.":"Chỉ thay đổi thông tin chung, giữ nguyên tồn kho."}</p>:
        <p>Kho sẽ giảm <b>{count}</b> sản phẩm. Giá vốn được chốt khi ghi phiếu.</p>}
      <p>Tổng giá vốn dự kiến · <b>{amount(total)}</b></p>
      {shared.expired&&<p role="alert" className="business-error">{shared.error}</p>}
      {!shared.expired&&review!==version&&!saving&&<p role="alert" className="business-error">Phiếu đã thay đổi trên máy khác. Hãy kiểm tra lại.</p>}
      <div className="modal-actions"><button className="secondary-button" disabled={saving} onClick={()=>setReview(null)}>Sửa phiếu</button>
        <button className="primary-button" disabled={saving||!valid||review!==version||shared.expired} onClick={()=>void save()}>
          {saving?"Đang lưu…":initial?"Lưu thay đổi":"Xác nhận xuất"}
        </button>
      </div>
    </ModalDialog>}
  </section>;
}
