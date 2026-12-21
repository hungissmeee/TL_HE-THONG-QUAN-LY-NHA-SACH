import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link2, MonitorSmartphone, RefreshCw, Unlink, X } from "lucide-react";
import { apiRequest } from "./api";
import type { Lookups } from "./InvoicesPage";

const base = "/api/v1/invoice-drafts";
type Contents = {items: Record<string,number>; cash: string; promotion: string};
type Draft = Contents & {
  version: number; paired: boolean; code: string; remaining: number; saving: boolean; mahd: string | null;
};
export type Connection = {handle: string; lookups: Lookups; draft: Draft};
type Field = "promotion" | "cash";
type Edit = {action:"add"; code:string} | {action:"quantity"; code:string; expected:number; quantity:number}
  | {action:Field; value:string; expected:string};

function post<T>(path: string, data?: unknown) {
  return apiRequest<T>(path, {method:"POST", body:JSON.stringify(data)});
}

export function JoinInvoice({open, close}: {open:(connection:Connection)=>void; close:()=>void}) {
  const [code,setCode] = useState("");
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  async function join(e:FormEvent) {
    e.preventDefault();
    if (busy || code.length !== 6) return;
    setBusy(true);
    try {
      open(await post<Connection>(base+"/join",{code}));
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }
  return <div className="modal-backdrop" onKeyDown={e=>{if(e.key==="Escape"&&!busy)close();}}>
    <form role="dialog" aria-modal="true" aria-label="Ghép hóa đơn" className="business-modal invoice-join" onSubmit={join}>
      <header className="modal-header">
        <h2>Ghép hóa đơn</h2>
        <button type="button" className="icon-button" aria-label="Đóng" onClick={close} disabled={busy}><X size={18}/></button>
      </header>
      <div className="invoice-join-body">
        <label htmlFor="invoice-pair-code">Mã ghép 6 chữ số</label>
        <input autoFocus id="invoice-pair-code" inputMode="numeric" autoComplete="off" maxLength={6}
          placeholder="000000" value={code} disabled={busy}
          onChange={e=>{setError("");setCode(e.target.value.replace(/\D/g,""));}}/>
        <p>Trên máy kia, mở <b>Tạo hóa đơn</b> và chọn <b>Ghép thiết bị</b>. Dùng cùng tài khoản nhân viên trên hai máy.</p>
        {error && <div role="alert" className="business-error">{error}</div>}
        <button className="primary-button" disabled={busy||code.length!==6}><Link2 size={16}/>{busy?"Đang ghép…":"Tham gia hóa đơn"}</button>
      </div>
    </form>
  </div>;
}

export function DraftStatus({draft,connected,busy,renew,disconnect}:{
  draft:Draft; connected:boolean; busy:boolean; renew:()=>void; disconnect:()=>void;
}) {
  const [seconds,setSeconds] = useState(draft.remaining);
  useEffect(()=>{
    const until = Date.now() + draft.remaining * 1000;
    setSeconds(draft.remaining);
    if (!draft.code) return;
    const timer = window.setInterval(()=>setSeconds(Math.max(0, Math.ceil((until-Date.now())/1000))),1000);
    return ()=>window.clearInterval(timer);
  },[draft.code,draft.remaining]);
  return <div className={"invoice-sharing"+(draft.paired?" paired":"")}>
    <MonitorSmartphone size={20}/>
    {draft.paired ? <>
      <span><strong>Đã ghép hai thiết bị</strong> · {draft.saving?"Đang lưu hóa đơn…":
        busy?"Đang đồng bộ…":connected?"Có thể chỉnh sửa và thanh toán trên cả hai máy.":"Đang kết nối lại…"}</span>
      <button className="secondary-button" type="button" disabled={busy}
        onClick={()=>{if(window.confirm("Ngắt máy kia và tiếp tục nhập hóa đơn trên máy này?"))disconnect();}}>
        <Unlink size={14}/>Ngắt ghép
      </button>
    </>
    : seconds > 0 && draft.code ? <>
      <span className="invoice-pair-code" aria-label="Mã ghép">{draft.code}</span>
      <span>Trên máy kia, vào <b>Hóa đơn → Nhập mã</b> bằng cùng tài khoản. Mã còn {seconds} giây.</span>
    </> : <>
      <span>Chưa ghép thiết bị. Tạo mã mới để tiếp tục.</span>
      <button className="secondary-button" type="button" disabled={busy} onClick={renew}><RefreshCw size={14}/>Tạo mã mới</button>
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
  const url = connection ? base+"/"+connection.handle : "";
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
    document.addEventListener("visibilitychange",resume);
    return ()=>{
      source.close();
      stopped = true;
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange",resume);
    };
  },[url,refresh,expired]);

  async function start(contents:Contents) {
    setError("");
    setPending(n=>n+1);
    try {
      const result = await post<Connection>(base,contents);
      setConnection(result);
      apply(result.draft);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setPending(n=>n-1);
    }
  }

  const change = useCallback(async (edit:Edit|"invite"|"disconnect")=>{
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
  function leave() {
    if (url && !expired) void post(url+"/leave").catch(()=>{});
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
  return {value:edit?.value ?? value ?? "", dirty:!!edit,
    set:(next:string)=>setEdit(old=>({expected:old?.expected ?? value ?? "", value:next}))};
}
