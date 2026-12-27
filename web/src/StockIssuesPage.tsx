import { useEffect, useState } from "react";
import { ArrowLeft, PackageMinus, Plus, RefreshCw, Search, X } from "lucide-react";
import { apiRequest } from "./api";
import { ModalDialog } from "./ModalDialog";
import { ProductPicker, type Product } from "./ProductPicker";
import { QuantityInput } from "./QuantityInput";
import { SupplierPicker, type Supplier } from "./SupplierPicker";
import "./stock-issues.css";

const url="/api/v1/stock-issues";
const kinds={HUY:"Xuất hủy",TRA_NCC:"Trả nhà cung cấp",NOI_BO:"Dùng nội bộ",TANG:"Xuất tặng",KHAC:"Xuất khác"};
type Kind=keyof typeof kinds;
type Issue={
  code:string;kind:Kind;issued_at:string;employee_name:string;employee_code:string;
  supplier_name:string|null;reason:string;quantity:number;value:string|number;
  cancelled_at:string|null;cancel_reason:string|null;cancelled_by:string|null;
};
type Result={items:Issue[];permissions:{can_create:boolean;can_cancel:boolean}};
type Detail=Issue & {items:{product_code:string;name:string;quantity:number;unit:string;cost:string|number}[]};
type Lookups={products:Product[];suppliers:Supplier[]};
type Line={product:Product;quantity:number};
const amount=(value:number|string)=>Number(value).toLocaleString("vi-VN",{maximumFractionDigits:2})+" đ";
const dateTime=(value:string)=>new Date(value).toLocaleString("vi-VN",{dateStyle:"short",timeStyle:"short"});
const today=()=>new Intl.DateTimeFormat("sv-SE",{timeZone:"Asia/Ho_Chi_Minh"}).format(new Date());

function newRequestId(){
  // Cả máy quầy dùng HTTP trong mạng nội bộ cũng có getRandomValues.
  const hex=Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,"0")).join("");
  return [hex.slice(0,8),hex.slice(8,12),hex.slice(12,16),hex.slice(16,20),hex.slice(20)].join("-");
}

function CreateIssue({close,saved}:{close:()=>void;saved:(code:string)=>void}){
  const [lookups,setLookups]=useState<Lookups>();
  const [kind,setKind]=useState<Kind>("HUY");
  const [supplier,setSupplier]=useState<Supplier|string>("");
  const [reason,setReason]=useState("");
  const [cart,setCart]=useState<Record<string,Line>>({});
  const [error,setError]=useState("");
  const [review,setReview]=useState(false);
  const [busy,setBusy]=useState(false);
  const [requestId]=useState(newRequestId);
  useEffect(()=>{
    let active=true;
    apiRequest<Lookups>(url+"/lookups").then(x=>{if(active)setLookups(x)}).catch(e=>{if(active)setError(e.message)});
    return ()=>{active=false};
  },[]);
  const lines=Object.values(cart);
  const count=lines.reduce((sum,l)=>sum+l.quantity,0);
  const total=lines.reduce((sum,l)=>sum+Number(l.product.price)*l.quantity,0);
  function edit(product:Product,quantity:number){
    setCart(old=>{
      const next={...old};
      if(quantity)next[product.masp]={product,quantity};
      else delete next[product.masp];
      return next;
    });
  }
  function add(product:Product){
    const quantity=(cart[product.masp]?.quantity??0)+1;
    if(quantity>Math.min(product.stock,999999))return 0;
    if(quantity===1&&lines.length>=500){setError("Mỗi phiếu có tối đa 500 mặt hàng.");return 0}
    edit(product,quantity);
    return quantity;
  }
  function back(){
    if(!busy&&(!lines.length||window.confirm("Đóng và bỏ phiếu xuất đang lập?")))close();
  }
  const valid=lines.length>0&&reason.trim()&&(kind!=="TRA_NCC"||typeof supplier!=="string");
  async function save(){
    if(busy||!valid||!review)return;
    setBusy(true);setError("");
    try{
      const result=await apiRequest<{code:string}>(url,{method:"POST",body:JSON.stringify({
        request_id:requestId,kind,reason:reason.trim(),
        supplier_code:kind==="TRA_NCC"&&typeof supplier!=="string"?supplier.code:null,
        items:lines.map(({product,quantity})=>({product_code:product.masp,quantity})),
      })});
      saved(result.code);
    }catch(e){setError((e as Error).message);setReview(false);setBusy(false)}
  }
  return <section className="pos-page-shell stock-issue" aria-label="Lập phiếu xuất">
    <div className="pos-page-header"><h2>Lập phiếu xuất</h2>
      <button className="secondary-button" disabled={busy} onClick={back}><ArrowLeft size={16}/>Quay lại</button>
    </div>
    <div className="pos-page-content">
      {!lookups?<div className="business-loading">{error||"Đang tải hàng trong kho…"}</div>:
      <div className="business-form pos-layout">
        <div className="pos-main">
          <ProductPicker products={lookups.products} purpose="issue" cart={cart} add={add} saving={review||busy}/>
          <section className="pos-panel">
            <div className="pos-panel-heading"><h3>Hàng xuất kho</h3><span>{lines.length} mặt hàng</span></div>
            {!lines.length&&<div className="empty-cell">Chọn sản phẩm hoặc quét mã để thêm vào phiếu.</div>}
            {lines.map(({product:p,quantity:q})=><div className="issue-line" key={p.masp}>
              <div><strong>{p.tensp}</strong><small>{p.masp} · Khả dụng {p.stock} {p.dvt} · Giá vốn {amount(p.price)}</small></div>
              <QuantityInput label={"Số lượng xuất "+p.masp} value={q} max={Math.min(999999,p.stock)}
                disabled={review||busy} onChange={n=>edit(p,n)}/>
              <strong>{amount(Number(p.price)*q)}</strong>
              <button className="small-icon-button" aria-label={"Bỏ "+p.masp} disabled={review||busy} onClick={()=>edit(p,0)}><X size={16}/></button>
            </div>)}
          </section>
        </div>
        <aside className="pos-side">
          <section className="pos-panel pos-info-panel">
            <div className="pos-panel-heading"><h3>Thông tin xuất kho</h3></div>
            <div className="pos-fields">
              <label>Loại xuất<select value={kind} disabled={review||busy} onChange={e=>{setKind(e.target.value as Kind);setSupplier("")}}>
                {Object.entries(kinds).map(([k,v])=><option key={k} value={k}>{v}</option>)}
              </select></label>
              {kind==="TRA_NCC"&&<SupplierPicker suppliers={lookups.suppliers} value={supplier} disabled={busy||review} onChange={setSupplier}/>}
              <label>Lý do xuất<textarea maxLength={255} rows={3} value={reason} disabled={busy||review}
                placeholder="Ghi rõ lý do hoặc người nhận hàng" onChange={e=>setReason(e.target.value)}/></label>
              <div className="issue-total"><span>Số lượng xuất</span><b>{count}</b><span>Tổng giá vốn dự kiến</span><b>{amount(total)}</b></div>
              <small>Chỉ xuất lượng khả dụng sau khi trừ hàng đang giữ. Phiếu xuất không tính vào doanh thu.</small>
              {error&&<div className="business-error" role="alert">{error}</div>}
              <button className="primary-button" disabled={!valid||busy} onClick={()=>setReview(true)}><PackageMinus size={17}/>Kiểm tra phiếu</button>
            </div>
          </section>
        </aside>
      </div>}
    </div>
    {review&&<ModalDialog label="Xác nhận xuất kho" className="issue-dialog issue-review" onDismiss={()=>{if(!busy)setReview(false)}}>
      <h2>Xác nhận xuất kho</h2>
      <p><b>{kinds[kind]}</b>{typeof supplier!=="string"&&" · "+supplier.name}</p><p>{reason}</p>
      <ul>{lines.map(({product:p,quantity:q})=><li key={p.masp}>{p.masp} · {p.tensp} × <b>{q}</b></li>)}</ul>
      <p>Kho sẽ giảm <b>{count}</b> sản phẩm. Giá vốn được chốt khi ghi phiếu.</p>
      <div className="modal-actions"><button className="secondary-button" disabled={busy} onClick={()=>setReview(false)}>Sửa phiếu</button>
        <button className="primary-button" disabled={busy} onClick={()=>void save()}>{busy?"Đang lưu…":"Xác nhận xuất"}</button></div>
    </ModalDialog>}
  </section>;
}

function IssueDetails({code,canCancel,close,cancelled}:{code:string;canCancel:boolean;close:()=>void;cancelled:()=>void}){
  const [data,setData]=useState<Detail>();
  const [error,setError]=useState("");
  const [reason,setReason]=useState<string|null>(null);
  const [busy,setBusy]=useState(false);
  const path=url+"/"+encodeURIComponent(code);
  useEffect(()=>{apiRequest<Detail>(path).then(setData).catch(e=>setError(e.message))},[path]);
  async function cancel(){
    if(!reason?.trim()||busy)return;
    setBusy(true);setError("");
    try{
      await apiRequest(path+"/cancel",{method:"POST",body:JSON.stringify({reason})});
      cancelled();
    }catch(e){setError((e as Error).message);setBusy(false)}
  }
  return <ModalDialog label={"Chi tiết phiếu xuất "+code} className="issue-dialog" onDismiss={()=>{if(!busy)close()}}>
    <div className="modal-header"><h2>Phiếu xuất {code}</h2>
      <button className="icon-button" aria-label="Đóng" disabled={busy} onClick={close}><X size={18}/></button></div>
    {data?<><p><strong>{kinds[data.kind]}</strong> · {dateTime(data.issued_at)} · {data.employee_name}</p>
      {data.supplier_name&&<p>Nhà cung cấp · {data.supplier_name}</p>}
      <p>Lý do · {data.reason}</p>
      {data.cancelled_at&&<div className="business-error">Đã hủy và hoàn kho · {dateTime(data.cancelled_at)} · {data.cancelled_by} · {data.cancel_reason}</div>}
      {data.items.map(l=><div key={l.product_code} className="issue-detail-line">
        <div><strong>{l.name}</strong><small>{l.product_code} · {l.quantity} {l.unit} × {amount(l.cost)}</small></div>
        <strong>{amount(l.quantity*Number(l.cost))}</strong></div>)}
      <div className="issue-total"><span>Tổng cộng · {data.quantity} sản phẩm</span><b>{amount(data.value)}</b></div>
      {canCancel&&!data.cancelled_at&&(reason===null?
        <button onClick={()=>setReason("")} className="danger-button">Hủy phiếu xuất</button>:
        <div className="issue-cancel">
          <label>Lý do hủy phiếu<textarea autoFocus rows={2} disabled={busy} maxLength={255} value={reason} onChange={e=>setReason(e.target.value)}/></label>
          <p>Chỉ xác nhận nếu {data.quantity} sản phẩm vẫn còn hoặc đã về lại kho.</p>
          <div className="modal-actions"><button className="secondary-button" disabled={busy} onClick={()=>setReason(null)}>Quay lại</button>
            <button className="danger-button" disabled={busy||!reason.trim()} onClick={()=>void cancel()}>Hủy và hoàn kho</button></div>
        </div>)}
    </>:!error&&<p>Đang tải phiếu…</p>}
    {error&&<div role="alert" className="business-error">{error}</div>}
  </ModalDialog>;
}

const defaults=()=>({start_date:today().slice(0,8)+"01",end_date:today(),keyword:""});
export function StockIssuesPage(){
  const [filters,setFilters]=useState(defaults);
  const [query,setQuery]=useState(filters);
  const [result,setResult]=useState<Result>();
  const [creating,setCreating]=useState(false);
  const [selected,setSelected]=useState("");
  const [notice,setNotice]=useState("");
  const [error,setError]=useState("");
  const [loading,setLoading]=useState(true);
  const [kind,setKind]=useState("");
  useEffect(()=>{
    let active=true;
    setLoading(true);setError("");
    apiRequest<Result>(url+"?"+new URLSearchParams(query)).then(r=>{if(active)setResult(r)})
      .catch(e=>{if(active)setError(e.message)}).finally(()=>{if(active)setLoading(false)});
    return ()=>{active=false};
  },[query]);
  function refresh(){setQuery({...query})}
  function saved(code:string){
    setCreating(false);setSelected(code);setNotice("Đã xuất kho theo phiếu "+code+".");
    const next=defaults();
    setKind("");setFilters(next);setQuery(next);
  }
  if(creating)return <CreateIssue saved={saved} close={()=>setCreating(false)}/>;
  const rows=result?.items.filter(item=>!kind||kind===item.kind)??[];
  return <section className="business-page">
    <div className="business-toolbar">
      <p className="business-description">Theo dõi hàng xuất ngoài bán hàng và các phiếu đã hoàn kho.</p>
      <div className="toolbar-actions">
        {result?.permissions.can_create&&<button className="primary-button action-button" onClick={()=>setCreating(true)}><Plus size={16}/>Tạo phiếu xuất</button>}
        <button className="secondary-button action-button" onClick={refresh}><RefreshCw size={16}/>Làm mới</button>
      </div>
    </div>
    <form className="search-bar issue-search" onSubmit={e=>{e.preventDefault();setQuery({...filters})}}>
      <div className="search-input-wrap"><Search size={17}/><input placeholder="Tìm phiếu, sản phẩm, nhân viên, lý do…" maxLength={100}
        value={filters.keyword} onChange={e=>setFilters({...filters,keyword:e.target.value})}/></div>
      <label>Loại xuất<select value={kind} onChange={e=>setKind(e.target.value)}><option value="">Tất cả</option>
        {Object.entries(kinds).map(([key,v])=><option key={key} value={key}>{v}</option>)}</select></label>
      <label>Từ ngày<input type="date" required value={filters.start_date} onChange={e=>setFilters({...filters,start_date:e.target.value})}/></label>
      <label>Đến ngày<input type="date" required min={filters.start_date} value={filters.end_date} onChange={e=>setFilters({...filters,end_date:e.target.value})}/></label>
      <button className="secondary-button">Tìm kiếm</button>
    </form>
    {notice&&<div role="status" className="inline-notice">{notice}<button aria-label="Đóng thông báo" onClick={()=>setNotice("")}><X size={16}/></button></div>}
    {error?<div role="alert" className="business-error">{error}</div>:loading?<div className="business-loading">Đang tải phiếu xuất…</div>:
      <div className="table-card"><div className="table-scroll"><table className="data-table">
        <thead><tr>{["Mã phiếu","Ngày xuất","Loại xuất","Nhân viên","Số lượng","Giá vốn","Trạng thái"].map(label=><th key={label}>{label}</th>)}</tr></thead>
        <tbody>{rows.map(row=><tr key={row.code} className="interactive-row" onClick={()=>setSelected(row.code)}>
          <td><button className="table-link" onClick={()=>setSelected(row.code)}>{row.code}</button></td>
          <td>{dateTime(row.issued_at)}</td><td>{kinds[row.kind]}</td><td>{row.employee_name}</td><td>{row.quantity}</td><td>{amount(row.value)}</td>
          <td><span className={"supplier-status supplier-status-"+(row.cancelled_at?"inactive":"active")}>{row.cancelled_at?"Đã hủy":"Đã xuất"}</span></td>
        </tr>)}
        {!rows.length&&<tr><td colSpan={7} className="empty-cell">Chưa có phiếu xuất phù hợp.</td></tr>}</tbody>
      </table></div></div>}
    {selected&&<IssueDetails key={selected} code={selected} canCancel={!!result?.permissions.can_cancel}
      close={()=>setSelected("")} cancelled={()=>{setSelected("");setNotice("Đã hủy phiếu "+selected+" và hoàn kho.");refresh()}}/>}
  </section>;
}
