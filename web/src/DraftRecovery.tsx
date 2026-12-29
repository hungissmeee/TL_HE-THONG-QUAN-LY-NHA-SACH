import { vietnamTimeOptions } from "./vietnamDates";
import { useEffect, useState } from "react";
import { LoaderCircle, Trash2, X } from "lucide-react";
import { apiRequest } from "./api";

type Summary = {id:string; product:string; supplier?:string; updated_at:string; quantity:number};
type LocalDraft<T> = Summary & {contents:T};
const day = 24*60*60*1000;

export function draftStore<T>(name:string, validContents:(data:T)=>boolean) {
  function storageKey(username:string) {
    return "bookhub.pageState."+name+"."+encodeURIComponent(username.toLowerCase());
  }
  function readLocal(username:string):LocalDraft<T>[] {
    try {
      const raw = JSON.parse(localStorage.getItem(storageKey(username)) || "[]");
      if (!Array.isArray(raw)) return [];
      const valid = raw.filter(d=>d && typeof d.id==="string" && typeof d.product==="string" &&
        typeof d.updated_at==="string" && Date.parse(d.updated_at)>Date.now()-day && Number.isInteger(d.quantity) &&
        d.contents && validContents(d.contents));
      if(valid.length!==raw.length){
        try {localStorage.setItem(storageKey(username),JSON.stringify(valid));} catch { /* Read-only storage. */ }
      }
      return valid;
    } catch {
      return [];
    }
  }
  function park(username:string,contents:T,product:string,quantity:number) {
    if(!quantity) return false;
    if(!validContents(contents)) throw new Error("Dữ liệu bản nháp không hợp lệ.");
    const draft = {id:crypto.getRandomValues(new Uint32Array(4)).join("-"),updated_at:new Date().toISOString(),product,quantity,contents};
    localStorage.setItem(storageKey(username),JSON.stringify([draft,...readLocal(username)].slice(0,20)));
    return true;
  }
  function removeLocal(username:string,id:string) {
    const current = readLocal(username);
    if (!current.some(d=>d.id===id)) throw new Error("Bản nháp đã được mở hoặc xóa ở tab khác.");
    localStorage.setItem(storageKey(username),JSON.stringify(current.filter(d=>d.id!==id)));
  }
  return {readLocal,park,removeLocal};
}

export function DraftRecovery<T>({username,close,url,title,hint,empty,store,resumeLocal,resumeRemote}:{
  username:string;close:()=>void;url:string;title:string;hint:string;empty:string;
  store:ReturnType<typeof draftStore<T>>;
  resumeLocal:(contents:T)=>Promise<()=>void>;
  resumeRemote:(path:string)=>Promise<void>;
}) {
  const {readLocal,removeLocal}=store;
  const [rows,setRows] = useState<(Summary|LocalDraft<T>)[]>([]);
  const [loading,setLoading] = useState(true);
  const [error,setError] = useState("");
  const [busy,setBusy] = useState("");
  const [reload,setReload] = useState(0);
  useEffect(()=>{
    let active = true;
    const local = readLocal(username);
    setLoading(true);
    setError("");
    apiRequest<{items:Summary[]}>(url).then(result=>{
      if(active) setRows([...result.items,...local].sort((a,b)=>Date.parse(b.updated_at)-Date.parse(a.updated_at)));
    }).catch(()=>{
      if(active){
        setRows(local);
        setError("Chưa tải được bản nháp từ máy chủ. Hãy kiểm tra kết nối và thử lại.");
      }
    }).finally(()=>{if(active)setLoading(false);});
    return ()=>{active=false;};
  },[username,reload,url,readLocal]);

  async function select(row:Summary|LocalDraft<T>,discard:boolean) {
    if (busy || (discard && !window.confirm("Xóa bản nháp có "+row.product+"?"))) return;
    setBusy(row.id);
    setError("");
    try {
      if ("contents" in row) {
        if(discard) removeLocal(username,row.id);
        else {
          const open = await resumeLocal(row.contents);
          removeLocal(username,row.id);
          open();
          return;
        }
      } else {
        const path = url+"/"+encodeURIComponent(row.id);
        if (!discard) {
          await resumeRemote(path+"/resume");
          return;
        }
        await apiRequest(path+"/discard",{method:"POST"});
      }
      setRows(old=>old.filter(d=>d.id!==row.id));
    } catch (e) {
      setError((e as Error).message);
    } finally {setBusy("");}
  }

  return <div className="modal-backdrop" onKeyDown={e=>{if(e.key==="Escape"&&!busy)close();}}>
    <section role="dialog" aria-modal="true" aria-label={title} className="business-modal invoice-recovery">
      <header className="modal-header">
        <h2>{title}</h2>
        <button autoFocus className="icon-button" aria-label="Đóng" onClick={close} disabled={!!busy}><X size={18}/></button>
      </header>
      <div className="invoice-recovery-body">
        <p>Giữ tối đa 20 bản nháp trong 24 giờ. {hint}</p>
        {error&&<div role="alert" className="business-error">{error}<button onClick={()=>setReload(n=>n+1)}>Tải lại</button></div>}
        {loading?<div className="business-loading"><LoaderCircle size={18} className="spin"/>Đang tải bản nháp…</div>:
          !rows.length&&!error?<p>Chưa có bản nháp. {empty}</p>:
          rows.map(d=><div className="invoice-recovery-row" key={d.id}>
            <div>
              <strong>{d.product}</strong>
              {d.supplier&&<small>{d.supplier}</small>}
              <small>{d.quantity} sản phẩm · {new Date(d.updated_at).toLocaleString("vi-VN",{...vietnamTimeOptions,hour:"2-digit",minute:"2-digit",day:"2-digit",month:"2-digit"})}{"contents" in d?" · Trên máy này":""}</small>
            </div>
            <button className="primary-button" disabled={!!busy} onClick={()=>void select(d,false)}>Mở lại</button>
            <button className="icon-button" aria-label={"Xóa bản nháp "+d.product} title="Xóa bản nháp" disabled={!!busy}
              onClick={()=>void select(d,true)}><Trash2 size={16}/></button>
          </div>)}
      </div>
    </section>
  </div>;
}
