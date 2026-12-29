import { vietnamTime } from "./vietnamDates";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link2, MonitorSmartphone, Unlink, X } from "lucide-react";
import { apiRequest } from "./api";

export type PairState = {version: number; paired: boolean; accepting: boolean; slot: number; saving: boolean};
export type Choice = {selection:string; slot:number; opened_at:string; quantity:number; product:string|null};

export function post<T>(path: string, data?: unknown) {
  return apiRequest<T>(path, {method:"POST", body:JSON.stringify(data)});
}

export function ChooseDraft({choices,join,close,busy,documentName="Hóa đơn"}:{
  documentName?:"Phiếu nhập"|"Phiếu xuất"|"Hóa đơn";
  choices:Choice[]; join:(selection:string)=>void; close:()=>void; busy:boolean;
}) {
  const title = "Chọn "+documentName.toLowerCase();
  return <div className="modal-backdrop" onKeyDown={e=>{if(e.key==="Escape"&&!busy)close();}}>
    <section role="dialog" aria-modal="true" aria-label={title} className="business-modal invoice-join">
      <header className="modal-header">
        <h2>{title}</h2>
        <button type="button" className="icon-button" aria-label="Đóng" onClick={close} disabled={busy}><X size={18}/></button>
      </header>
      <div className="invoice-join-body">
        <p>Chọn phiên đang mở trên máy kia.</p>
        {choices.map((item,i)=><button key={item.selection} type="button" className="secondary-button"
          autoFocus={i===0} disabled={busy} onClick={()=>join(item.selection)}>
          <strong>Phiên {item.slot} · {vietnamTime.format(new Date(item.opened_at))}</strong>
          <span>{item.quantity ? item.quantity+" sản phẩm · "+item.product : "Giỏ hàng trống"}</span>
        </button>)}
      </div>
    </section>
  </div>;
}

export function DraftStatus({draft,connected,busy,allow,disconnect,documentName="Hóa đơn"}:{
  documentName?:"Phiếu nhập"|"Phiếu xuất"|"Hóa đơn";
  draft:PairState; connected:boolean; busy:boolean; allow:()=>void; disconnect:()=>void;
}) {
  const receipt = documentName!=="Hóa đơn";
  return <div className={"invoice-sharing"+(draft.paired?" paired":"")}>
    <MonitorSmartphone size={20}/>
    {draft.paired ? <>
      <span><strong>Đã ghép hai thiết bị</strong> · {draft.saving?"Đang lưu "+documentName.toLowerCase()+"…":
        busy?"Đang đồng bộ…":connected?(receipt?"Có thể chỉnh sửa và lập phiếu trên cả hai máy.":"Có thể chỉnh sửa và thanh toán trên cả hai máy."):"Đang kết nối lại…"}</span>
      <button className="secondary-button" type="button" disabled={busy}
        onClick={()=>{if(window.confirm(receipt?"Ngắt máy kia và tiếp tục nhập phiếu trên máy này?":"Ngắt máy kia và tiếp tục nhập hóa đơn trên máy này?"))disconnect();}}>
        <Unlink size={14}/>Ngắt ghép
      </button>
    </> : draft.accepting ? <>
      <span><strong>Phiên {draft.slot}</strong> · {connected
        ? <>Trên máy kia, chọn <b>{documentName} → Ghép thiết bị</b> bằng cùng tài khoản.</>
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
export function usePairedDraft<Draft extends PairState, Edit>(
  url:string, initial:Draft|undefined, savedCode:(draft:Draft)=>string|null, saved:(code:string)=>void,
) {
  const [draft,setDraft] = useState(initial);
  const latest = useRef(draft);
  const [error,setError] = useState("");
  const [pending,setPending] = useState(0);
  const [connected,setConnected] = useState(false);
  const [expired,setExpired] = useState(false);
  const done = useRef(false);
  const leaveBody = useRef("");
  const apply = useCallback((next:Draft)=>{
    if (!latest.current || next.version > latest.current.version) {
      latest.current = next;
      setDraft(next);
    }
  },[]);
  useEffect(()=>{
    const code = draft && savedCode(draft);
    if (code && !done.current) {
      done.current = true;
      saved(code);
    }
  },[draft,saved,savedCode]);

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
    if (!url || expired || done.current) return;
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
        void apiRequest(url+"/leave",{method:"POST",keepalive:true,body:leaveBody.current || undefined}).catch(()=>{});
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

  async function leave() {
    if (!url || expired) return false;
    const result = await apiRequest<{parked:boolean}>(url+"/leave",{method:"POST",keepalive:true});
    return result.parked;
  }
  return {draft,apply,change,refresh,leave,leaveBody,done,connected,error,setError,expired,pending,setPending};
}
