import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Camera, Link2, MonitorSmartphone, ScanBarcode, X } from "lucide-react";
import { apiRequest } from "./api";
import { InvoiceCamera } from "./InvoiceCamera";
import type { ScanResult } from "./scanCodes";
import { beepOnScanSuccess, prepareScanSound } from "./scanSound";
import "./invoice-scanner.css";

type Scope = "imports" | "products" | "stock_issues";
type Target = "receipt" | "issue" | "barcode" | "isbn";
type Destination = {target:Target; slot:number};
type Link = Destination & {handle:string};
type Choice = Destination & {selection:string};
type Message = {closed?:boolean; paired?:boolean; id?:number; code?:string; upc?:boolean};
type Read = (code:string, upc:boolean)=>ScanResult|Promise<ScanResult>;

const labels = {issue:"Phiếu xuất", receipt:"Phiếu nhập", barcode:"Mã vạch", isbn:"ISBN"};
const base = (scope:Scope)=>"/api/v1/scan-links/"+scope;
function post<T>(path:string, data?:unknown) {
  return apiRequest<T>(path,{method:"POST",body:JSON.stringify(data),keepalive:path.endsWith("/leave")});
}
function leave(url:string) {
  void post(url+"/leave").catch(()=>{});
}

export function ScanDialog({title,close,children}:{title:string;close:()=>void;children:ReactNode}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useLayoutEffect(()=>{
    const element = dialog.current!;
    element.showModal();
    return ()=>element.close();
  },[]);
  return createPortal(<dialog ref={dialog} className="business-modal scan-dialog" aria-label={title}
    onCancel={event=>{event.preventDefault();close();}}>
    <header className="modal-header">
      <h2>{title}</h2>
      <button type="button" className="icon-button" aria-label="Đóng" onClick={close}><X size={18}/></button>
    </header>
    <div className="scan-dialog-body">{children}</div>
  </dialog>,document.body);
}

// A new form always gets a fresh channel. Never replay a barcode after reconnect.
function useLink(url:string,onMessage:(message:Message)=>void) {
  const receive = useRef(onMessage);
  useLayoutEffect(()=>{receive.current=onMessage;});
  const [online,setOnline] = useState(false);
  useEffect(()=>{
    if(!url) return;
    let stopped = false;
    const source = new EventSource(url+"/events");
    function stop() {
      if(stopped)return;
      stopped=true;
      source.close();
      setOnline(false);
    }
    source.onmessage = event=>{
      const message:Message = JSON.parse(event.data);
      if(message.closed)stop();
      else setOnline(true);
      receive.current(message);
    };
    source.onerror=()=>{
      setOnline(false);
      if(source.readyState===EventSource.CLOSED) {
        stop();
        receive.current({closed:true});
      }
    };
    function hide(event:PageTransitionEvent) {
      if(!event.persisted && !stopped){stop();leave(url);}
    }
    window.addEventListener("pagehide",hide);
    return ()=>{
      window.removeEventListener("pagehide",hide);
      stop();
    };
  },[url]);
  return online;
}

export function ScanReceiver({target,onRead,complete}:{target:Target;onRead:Read;complete?:()=>void}) {
  const scope = target==="receipt" ? "imports" : target==="issue" ? "stock_issues" : "products";
  const [link,setLink] = useState<Link|null>(null);
  const [enabled,setEnabled] = useState(true);
  const [paired,setPaired] = useState(false);
  const [error,setError] = useState("");
  const url = link ? base(scope)+"/"+link.handle : "";
  const online = useLink(url,async message=>{
    if(message.closed){setEnabled(false);return;}
    if(message.paired!==undefined){setPaired(message.paired);return;}
    if(!message.code || !message.id)return;
    const result = await onRead(message.code,!!message.upc);
    try {
      await post(url+"/reply",{id:message.id,error:result.error,text:result.text,aliases:result.aliases});
      setError("");
    } catch {
      setError("Chưa gửi được xác nhận. Kiểm tra mã vừa quét trước khi quét lại.");
    }
    if(!result.error)complete?.();
  });
  useEffect(()=>{
    if(!enabled)return;
    let stopped=false, channel="";
    const timer=window.setTimeout(()=>{
      post<Link>(base(scope)+"/start",{target}).then(result=>{
        if(!result.handle)throw new Error();
        channel=base(scope)+"/"+result.handle;
        if(stopped)leave(channel);
        else setLink(result);
      }).catch(()=>{
        if(!stopped){setEnabled(false);setError("Chưa kết nối được với điện thoại.");}
      });
    },0);
    return ()=>{
      stopped=true;
      window.clearTimeout(timer);
      if(channel)leave(channel);
    };
  },[scope,enabled,target]);
  function toggle(){
    setLink(null);
    setPaired(false);
    setError("");
    setEnabled(!enabled);
  }
  return <div className={"invoice-sharing scan-receiver"+(paired&&online?" paired":"")}>
    <MonitorSmartphone size={18}/>
    <span>{error || (!enabled ? "Đã tắt ghép thiết bị." : !online || !link ? "Đang kết nối để ghép thiết bị…" :
      paired ? "Đã ghép thiết bị · "+labels[target]+" · Phiên "+link.slot :
      <>Phiên {link.slot} · Trên điện thoại, chọn <b>{scope==="products"?"Sản phẩm":labels[target]} → Ghép thiết bị</b>.</>)}</span>
    <button type="button" className="secondary-button" onClick={toggle}>
      {enabled ? paired ? "Ngắt ghép" : "Tắt ghép" : "Cho phép ghép"}
    </button>
  </div>;
}

function Phone({scope,link,close}:{scope:Scope;link:Link;close:()=>void}) {
  const url = base(scope)+"/"+link.handle;
  const [camera,setCamera]=useState(false);
  const [code,setCode]=useState("");
  const [result,setResult]=useState<ScanResult|null>(null);
  const [busy,setBusy]=useState(false);
  const [closed,setClosed]=useState(false);
  const online=useLink(url,message=>{if(message.closed){setClosed(true);setCamera(false);}});
  const done=scope==="products" && result && !result.error;
  async function send(raw:string,upc=false) {
    if(!online || busy || !raw.trim() || done)return;
    if(!camera)prepareScanSound();
    setBusy(true);
    setCode("");
    setResult(null);
    try {
      const reply=await post<ScanResult>(url+"/scan",{code:raw.trim(),upc});
      setResult(reply);
      if(reply.error===false)beepOnScanSuccess();
      return reply;
    } catch (error) {
      setResult({error:true,text:(error as Error).message});
    } finally {setBusy(false);}
  }
  return <ScanDialog title={labels[link.target]+" · Phiên "+link.slot} close={close}>
    {done||closed ? <p>{done?"Đã điền mã vào biểu mẫu trên máy kia.":"Máy kia đã đóng phiên quét."}</p> :
      !online ? <p>Đang kết nối…</p> : <>
      <p>Đã ghép thiết bị. Mã quét sẽ được gửi đến máy đang mở {scope==="products"?"ô "+labels[link.target]:labels[link.target].toLowerCase()}.</p>
      <div className="invoice-input-modes">
        <button type="button" aria-pressed={!camera} disabled={busy} onClick={()=>setCamera(false)}><ScanBarcode size={17}/>Máy quét</button>
        <button type="button" aria-pressed={camera} disabled={busy} onClick={()=>{prepareScanSound();setCamera(true);}}><Camera size={17}/>Camera</button>
      </div>
      {camera ? <InvoiceCamera onRead={send} close={()=>setCamera(false)} clearFeedback={()=>setResult(null)}
        waiting={busy} backLabel="Đóng camera"/> :
        <div className="invoice-code-entry">
          <div className="pos-search-control"><ScanBarcode size={17}/>
            <input aria-label="Quét mã vạch" placeholder="Mã vạch hoặc ISBN" autoComplete="off"
              autoFocus={!window.matchMedia("(pointer: coarse)").matches} value={code} readOnly={busy}
              onChange={e=>setCode(e.target.value)} onKeyDown={e=>{
                if(!e.nativeEvent.isComposing && (e.key==="Enter" || (e.key==="Tab"&&!e.shiftKey&&code.trim()))){
                  e.preventDefault();void send(e.currentTarget.value);
                }
              }}/>
          </div>
          <button type="button" className="secondary-button" disabled={busy||!code.trim()} onClick={()=>void send(code)}>Gửi</button>
        </div>}
    </>}
    {busy&&<p role="status">Đang gửi mã…</p>}
    {result&&<div className={"invoice-scan-feedback"+(result.error?" failed":"")} role={result.error?"alert":"status"}>{result.text}</div>}
    <button type="button" className="secondary-button scan-back" onClick={close}>Quay lại</button>
  </ScanDialog>;
}

export function JoinScanner({scope,label="Ghép thiết bị"}:{scope:Scope;label?:string}) {
  const [link,setLink]=useState<Link|null>(null);
  const [choices,setChoices]=useState<Choice[]>([]);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  useEffect(()=>{
    if(!link)return;
    return ()=>leave(base(scope)+"/"+link.handle);
  },[link,scope]);
  function close(){
    setLink(null);setChoices([]);setError("");
  }
  async function join(selection?:string){
    if(busy)return;
    setBusy(true);setError("");
    try {
      const response=await post<Link|{choices:Choice[]}>(base(scope)+"/join",{selection});
      if("choices" in response)setChoices(response.choices);
      else {setChoices([]);setLink(response);}
    } catch(e) {
      setChoices([]);setError((e as Error).message);
    } finally {setBusy(false);}
  }
  return <>
    <button type="button" className="secondary-button action-button" disabled={busy} onClick={()=>void join()}>
      <Link2 size={16}/>{busy?"Đang ghép…":label}
    </button>
    {link&&<Phone scope={scope} link={link} close={close}/>}
    {(!!choices.length||error)&&<ScanDialog title="Ghép thiết bị" close={close}>
      {error ? <><p role="alert">{error}</p><p>{scope==="imports" ? "Mở phiếu nhập" : scope==="stock_issues" ? "Mở phiếu xuất" :
        "Chọn biểu tượng điện thoại cạnh ô Mã vạch hoặc ISBN"} trên máy kia bằng cùng tài khoản nhân viên.</p>
        <button type="button" className="primary-button" disabled={busy} onClick={()=>void join()}>Thử lại</button></> :
        <><p>Chọn số phiên hiển thị trên máy kia.</p>
          {choices.map(c=><button type="button" key={c.selection} className="secondary-button" disabled={busy}
            onClick={()=>void join(c.selection)}>{labels[c.target]} · Phiên {c.slot}</button>)}</>}
    </ScanDialog>}
  </>;
}
