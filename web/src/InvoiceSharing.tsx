import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link2, MonitorSmartphone, Unlink, X } from "lucide-react";
import { apiRequest } from "./api";
import type { Lookups } from "./InvoicesPage";

export const invoiceDraftsUrl = "/api/v1/invoice-drafts";
export type Contents = {items: Record<string,number>; cash: string; promotion: string};
type Draft = Contents & {
  version: number; paired: boolean; accepting: boolean; slot: number; saving: boolean; mahd: string | null;
};
export type Connection = {handle: string; lookups: Lookups; draft: Draft};
type Field = "promotion" | "cash";
type Edit = {action:"add"; code:string} | {action:"quantity"; code:string; expected:number; quantity:number}
  | {action:Field; value:string; expected:string};

function post<T>(path: string, data?: unknown) {
  return apiRequest<T>(path, {method:"POST", body:JSON.stringify(data)});
}

export type Choice = {selection:string; slot:number; opened_at:string; quantity:number; product:string|null};

export function startInvoice(contents:Contents = {items:{},cash:"",promotion:""}) {
  return post<Connection>(invoiceDraftsUrl,contents);
}

export function joinInvoice(selection?:string) {
  return post<Connection|{choices:Choice[]}>(invoiceDraftsUrl+"/join",{selection});
}

export function ChooseInvoice({choices,join,close,busy}:{
  choices:Choice[]; join:(selection:string)=>void; close:()=>void; busy:boolean;
}) {
  return <div className="modal-backdrop" onKeyDown={e=>{if(e.key==="Escape"&&!busy)close();}}>
    <section role="dialog" aria-modal="true" aria-label="Chọn hóa đơn" className="business-modal invoice-join">
      <header className="modal-header">
        <h2>Chọn hóa đơn</h2>
        <button type="button" className="icon-button" aria-label="Đóng" onClick={close} disabled={busy}><X size={18}/></button>
      </header>
      <div className="invoice-join-body">
        <p>Chọn phiên đang mở trên máy kia.</p>
        {choices.map((item,i)=><button key={item.selection} type="button" className="secondary-button"
          autoFocus={i===0} disabled={busy} onClick={()=>join(item.selection)}>
          <strong>Phiên {item.slot} · {new Date(item.opened_at).toLocaleTimeString("vi-VN")}</strong>
          <span>{item.quantity ? item.quantity+" sản phẩm · "+item.product : "Giỏ hàng trống"}</span>
        </button>)}
      </div>
    </section>
  </div>;
}

export function DraftStatus({draft,connected,busy,allow,disconnect}:{
  draft:Draft; connected:boolean; busy:boolean; allow:()=>void; disconnect:()=>void;
}) {
  return <div className={"invoice-sharing"+(draft.paired?" paired":"")}>
    <MonitorSmartphone size={20}/>
    {draft.paired ? <>
      <span><strong>Đã ghép hai thiết bị</strong> · {draft.saving?"Đang lưu hóa đơn…":
        busy?"Đang đồng bộ…":connected?"Có thể chỉnh sửa và thanh toán trên cả hai máy.":"Đang kết nối lại…"}</span>
      <button className="secondary-button" type="button" disabled={busy}
        onClick={()=>{if(window.confirm("Ngắt máy kia và tiếp tục nhập hóa đơn trên máy này?"))disconnect();}}>
        <Unlink size={14}/>Ngắt ghép
      </button>
    </> : draft.accepting ? <>
      <span><strong>Phiên {draft.slot}</strong> · {connected
        ? <>Trên máy kia, chọn <b>Hóa đơn → Ghép thiết bị</b> bằng cùng tài khoản.</>
        : "Đang kết nối để ghép thiết bị…"}</span>
      <button className="secondary-button" type="button" disabled={busy} onClick={disconnect}>Tắt ghép</button>
    </> : <>
      <span>Đã tắt ghép thiết bị.</span>
      <button className="secondary-button" type="button" disabled={busy} onClick={allow}><Link2 size={14}/>Cho phép ghép</button>
    </>}
  </div>;
}

// Keep the last server revision. Responses can arrive out of order when both
// scanners are active, or when an SSE notification races a local response.
export function useInvoiceDraft(initial:Connection|null, saved:(code:string)=>void) {
  const [connection,setConnection] = useState(initial);
  const [draft,setDraft] = useState(initial?.draft);
  const latest = useRef(draft);
  const [error,setError] = useState("");
  const [pending,setPending] = useState(0);
  const [connected,setConnected] = useState(false);
  const [expired,setExpired] = useState(false);
  const done = useRef(false);
  const leaveBody = useRef("");
  const url = connection ? invoiceDraftsUrl+"/"+connection.handle : "";
  const apply = useCallback((next:Draft)=>{
    if (!latest.current || next.version > latest.current.version) {
      latest.current = next;
      setDraft(next);
    }
  },[]);
  useEffect(()=>{
    if (draft?.mahd && !done.current) {
      done.current = true;
      saved(draft.mahd);
    }
  },[draft,saved]);

  const refresh = useCallback(async ()=>{
    try {
      apply(await apiRequest<Draft>(url));
      return true;
    } catch (e) {
      const issue = e as Error & {status?:number};
      if (issue.status === 404 || issue.status === 403) setExpired(true);
      setError(issue.message);
      return false;
    }
  },[apply,url]);

  useEffect(()=>{
    if (!url || expired) return;
    const source = new EventSource(url+"/events");
    let timer = 0, stopped = false;
    async function sync() {
      const ok = await refresh();
      if (stopped) return;
      const online = ok && source.readyState === EventSource.OPEN;
      setConnected(online);
      if (!online) schedule(4000);
    }
    function schedule(delay:number) {
      window.clearTimeout(timer);
      timer = window.setTimeout(sync,delay);
    }
    source.onmessage = event=>{
      setConnected(true);
      window.clearTimeout(timer);
      // Allow the originating POST to return its own snapshot first.
      timer = window.setTimeout(()=>{
        if (Number(event.data) > (latest.current?.version ?? -1)) void sync();
      },50);
    };
    source.onerror = ()=>{
      setConnected(false);
      schedule(100);
    };
    function resume() { if (!document.hidden) schedule(0); }
    function onPageHide(event:PageTransitionEvent) {
      if (!event.persisted && !done.current) {
        void apiRequest(url+"/leave",{method:"POST",keepalive:true,body:leaveBody.current}).catch(()=>{});
      }
    }
    window.addEventListener("pagehide",onPageHide);
    document.addEventListener("visibilitychange",resume);
    return ()=>{
      source.close();
      stopped = true;
      window.clearTimeout(timer);
      window.removeEventListener("pagehide",onPageHide);
      document.removeEventListener("visibilitychange",resume);
    };
  },[url,refresh,expired]);

  async function start(contents:Contents) {
    setError("");
    setPending(n=>n+1);
    try {
      const result = await startInvoice(contents);
      setConnection(result);
      apply(result.draft);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setPending(n=>n-1);
    }
  }

  const change = useCallback(async (edit:Edit|"allow"|"disconnect")=>{
    setError("");
    setPending(n=>n+1);
    try {
      const next = typeof edit === "string"
        ? await post<Draft>(url+"/"+edit)
        : await post<Draft>(url+"/change",edit);
      apply(next);
      return next;
    } catch (e) {
      setError((e as Error).message);
      await refresh();
    } finally {
      setPending(n=>n-1);
    }
  },[url,apply,refresh]);

  const cash = useSharedField("cash",draft?.cash,change);
  const promotion = useSharedField("promotion",draft?.promotion,change);
  useLayoutEffect(()=>{
    leaveBody.current = JSON.stringify({fields:[cash.pending,promotion.pending].filter(Boolean)});
  },[cash.pending,promotion.pending]);
  const busy = pending > 0 || cash.dirty || promotion.dirty;
  async function save(invoice:unknown) {
    if (!draft || busy || expired) return;
    setError("");
    try {
      const result = await post<{mahd:string}>(url+"/save",{version:draft.version,invoice});
      if (!done.current) {
        done.current = true;
        saved(result.mahd);
      }
    } catch (e) {
      setError((e as Error).message);
      await refresh();
    }
  }
  async function leave() {
    if (!url || expired) return false;
    const result = await apiRequest<{parked:boolean}>(url+"/leave",{method:"POST",keepalive:true});
    return result.parked;
  }
  return {draft,lookups:connection?.lookups,start,change,save,leave,cash,promotion,busy,connected,error,expired};
}

// Debounce typing without losing keystrokes while a previous write is in flight.
// A change on the other device must match the original value, or the server
// rejects the stale edit and the input returns to the shared value.
function useSharedField(action:Field, value:string|undefined, change:(edit:Edit)=>Promise<Draft|undefined>) {
  const [edit,setEdit] = useState<{value:string; expected:string}|null>(null);
  const [sending,setSending] = useState(false);
  useEffect(()=>{
    if (!edit || sending) return;
    const timer = window.setTimeout(async ()=>{
      setSending(true);
      const result = await change({action,...edit});
      setEdit(current=>!result || !current || current === edit ? null : {...current,expected:edit.value});
      setSending(false);
    },200);
    return ()=>window.clearTimeout(timer);
  },[edit,sending,action,change]);
  return {value:edit?.value ?? value ?? "", dirty:!!edit, pending:edit && {action,...edit},
    set:(next:string)=>setEdit(old=>({expected:old?.expected ?? value ?? "", value:next}))};
}
