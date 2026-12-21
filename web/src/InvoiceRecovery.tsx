import { useEffect, useState } from "react";
import { LoaderCircle, Trash2, X } from "lucide-react";
import { apiRequest } from "./api";
import { invoiceDraftsUrl, type Connection, type Contents } from "./InvoiceSharing";
import type { Lookups } from "./InvoicesPage";

type Summary = {id:string; product:string; updated_at:string; quantity:number};
type LocalDraft = Summary & {contents:Contents};
export type LocalCart = {lookups:Lookups; contents:Contents};
const day = 24*60*60*1000;

// Only the single-register fallback needs browser storage. A shared checkout
// must never be recreated from an old copy on the other device.
function storageKey(username:string) {
  return "bookhub.pageState.invoiceDrafts."+encodeURIComponent(username.toLowerCase());
}

function readLocal(username:string):LocalDraft[] {
  try {
    const raw = JSON.parse(localStorage.getItem(storageKey(username)) || "[]");
    if (!Array.isArray(raw)) return [];
    const valid = raw.filter(d=>d && typeof d.id==="string" && typeof d.product==="string" &&
      typeof d.updated_at==="string" && Date.parse(d.updated_at)>Date.now()-day && Number.isInteger(d.quantity) &&
      typeof d.contents?.promotion==="string" && d.contents.promotion.length<=32 &&
      typeof d.contents.cash==="string" && d.contents.cash.length<=40 &&
      d.contents.items && typeof d.contents.items==="object" && !Array.isArray(d.contents.items) &&
      Object.keys(d.contents.items).length>0 && Object.keys(d.contents.items).length<=500 &&
      Object.values(d.contents.items).every(n=>typeof n==="number" && Number.isInteger(n) && n>0 && n<=999999));
    if(valid.length!==raw.length){
      try {localStorage.setItem(storageKey(username),JSON.stringify(valid));} catch { /* Read-only storage. */ }
    }
    return valid;
  } catch {
    return [];
  }
}

export function parkLocal(username:string, contents:Contents, product:string) {
  const quantity = Object.values(contents.items).reduce((a,b)=>a+b,0);
  if (!quantity) return false;
  const draft = {id:crypto.getRandomValues(new Uint32Array(4)).join("-"),updated_at:new Date().toISOString(),product,quantity,contents};
  localStorage.setItem(storageKey(username),JSON.stringify([draft,...readLocal(username)].slice(0,20)));
  return true;
}

function removeLocal(username:string,id:string) {
  const current = readLocal(username);
  if (!current.some(d=>d.id===id)) throw new Error("Bản nháp đã được mở hoặc xóa ở tab khác.");
  localStorage.setItem(storageKey(username),JSON.stringify(current.filter(d=>d.id!==id)));
}

export function InvoiceRecovery({username,close,resume}:{
  username:string; close:()=>void; resume:(connection:Connection|null,local:LocalCart|null)=>void;
}) {
  const [rows,setRows] = useState<(Summary|LocalDraft)[]>([]);
  const [loading,setLoading] = useState(true);
  const [error,setError] = useState("");
  const [busy,setBusy] = useState("");
  const [reload,setReload] = useState(0);
  useEffect(()=>{
    let active = true;
    const local = readLocal(username);
    setLoading(true);
    setError("");
    apiRequest<{items:Summary[]}>(invoiceDraftsUrl).then(result=>{
      if(active) setRows([...result.items,...local].sort((a,b)=>Date.parse(b.updated_at)-Date.parse(a.updated_at)));
    }).catch(()=>{
      if(active){
        setRows(local);
        setError("Chưa tải được bản nháp từ máy chủ. Hãy kiểm tra kết nối và thử lại.");
      }
    }).finally(()=>{if(active)setLoading(false);});
    return ()=>{active=false;};
  },[username,reload]);

  async function select(row:Summary|LocalDraft,discard:boolean) {
    if (busy || (discard && !window.confirm("Xóa bản nháp có "+row.product+"?"))) return;
    setBusy(row.id);
    setError("");
    try {
      if ("contents" in row) {
        if(discard) removeLocal(username,row.id);
        else {
          const lookups = await apiRequest<Lookups>("/api/v1/invoices/lookups");
          const stock = new Map(lookups.products.map(p=>[p.masp,p.stock]));
          for(const [code,n] of Object.entries(row.contents.items)){
            if(n>(stock.get(code)??0)) throw new Error("Sản phẩm "+code+" không đủ tồn kho.");
          }
          removeLocal(username,row.id);
          resume(null,{lookups,contents:row.contents});
          return;
        }
      } else {
        const url = invoiceDraftsUrl+"/"+encodeURIComponent(row.id);
        if (!discard) {
          resume(await apiRequest<Connection>(url+"/resume",{method:"POST"}),null);
          return;
        }
        await apiRequest(url+"/discard",{method:"POST"});
      }
      setRows(old=>old.filter(d=>d.id!==row.id));
    } catch (e) {
      setError((e as Error).message);
    } finally {setBusy("");}
  }

  return <div className="modal-backdrop" onKeyDown={e=>{if(e.key==="Escape"&&!busy)close();}}>
    <section role="dialog" aria-modal="true" aria-label="Bản nháp hóa đơn" className="business-modal invoice-recovery">
      <header className="modal-header">
        <h2>Bản nháp hóa đơn</h2>
        <button autoFocus className="icon-button" aria-label="Đóng" onClick={close} disabled={!!busy}><X size={18}/></button>
      </header>
      <div className="invoice-recovery-body">
        <p>Giữ tối đa 20 bản nháp trong 24 giờ. Khi mở lại, hãy kiểm tra giá và khuyến mãi hiện tại.</p>
        {error&&<div role="alert" className="business-error">{error}<button onClick={()=>setReload(n=>n+1)}>Tải lại</button></div>}
        {loading?<div className="business-loading"><LoaderCircle size={18} className="spin"/>Đang tải bản nháp…</div>:
          !rows.length&&!error?<p>Chưa có bản nháp. Nếu máy kia vẫn đang nhập hóa đơn, hãy chọn <b>Ghép thiết bị</b>.</p>:
          rows.map(d=><div className="invoice-recovery-row" key={d.id}>
            <div>
              <strong>{d.product}</strong>
              <small>{d.quantity} sản phẩm · {new Date(d.updated_at).toLocaleString("vi-VN",{hour:"2-digit",minute:"2-digit",day:"2-digit",month:"2-digit"})}{"contents" in d?" · Trên máy này":""}</small>
            </div>
            <button className="primary-button" disabled={!!busy} onClick={()=>void select(d,false)}>Mở lại</button>
            <button className="icon-button" aria-label={"Xóa bản nháp "+d.product} title="Xóa bản nháp" disabled={!!busy}
              onClick={()=>void select(d,true)}><Trash2 size={16}/></button>
          </div>)}
      </div>
    </section>
  </div>;
}
