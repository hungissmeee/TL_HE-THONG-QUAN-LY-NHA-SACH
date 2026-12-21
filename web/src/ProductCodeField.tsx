import { useId, useState } from "react";
import { Camera, Smartphone } from "lucide-react";
import { InvoiceCamera } from "./InvoiceCamera";
import { beepOnScanSuccess, prepareScanSound } from "./scanSound";
import { ScanDialog, ScanReceiver } from "./ScanLink";
import type { ScanResult } from "./scanCodes";

export function ProductCodeField({name,initial,disabled,onScan}:{
  name:"barcode"|"isbn";initial?:string|null;disabled:boolean;onScan?:()=>void;
}) {
  const id=useId();
  const [value,setValue]=useState(initial??"");
  const [mode,setMode]=useState<"phone"|"camera"|null>(null);
  const [error,setError]=useState("");
  const label=name==="isbn"?"ISBN":"Mã vạch";
  const target=name==="isbn"?"ISBN":"mã vạch";
  const max=name==="isbn"?20:50;

  function read(raw:string):ScanResult {
    const code=name==="isbn" ? raw.trim().replace(/^ISBN(?:-1[03])?[:\s]+/i,"").replace(/[\s-]/g,"").toUpperCase() : raw.trim();
    let issue="";
    if(!code||code.length>max||/[\x00-\x1f]/.test(code))issue=label+" không hợp lệ hoặc vượt quá "+max+" ký tự.";
    else if(name==="isbn"&&!/^(?:97[89]\d{10}|\d{9}[\dX])$/.test(code))issue="Hãy quét mã ISBN-10 hoặc ISBN-13 trên sách.";
    setError(issue);
    if(issue)return {error:true,text:issue};
    setValue(code);
    onScan?.();
    return {error:false,text:label+" · "+code};
  }
  function close(){setMode(null);setError("");}
  return <div className="product-code-field">
    <label htmlFor={id}>{label}</label>
    <div>
      <input id={id} name={name} value={value} maxLength={max} autoComplete="off"
        onFocus={event=>event.currentTarget.select()} onChange={event=>setValue(event.target.value)}
        onKeyDown={event=>{if(event.key==="Enter"&&!event.nativeEvent.isComposing){event.preventDefault();event.currentTarget.select();}}}/>
      <button type="button" className="icon-button" title={"Quét "+target+" bằng camera"}
        aria-label={"Quét "+target+" bằng camera"} disabled={disabled}
        onClick={()=>{prepareScanSound();setMode("camera");}}><Camera size={18}/></button>
      <button type="button" className="icon-button" title={"Dùng điện thoại quét "+target}
        aria-label={"Dùng điện thoại quét "+target} disabled={disabled} onClick={()=>setMode("phone")}><Smartphone size={17}/></button>
    </div>
    {mode&&<ScanDialog title={"Quét "+target} close={close}>
      {mode==="camera"?<InvoiceCamera onRead={raw=>{
        const result=read(raw);
        if(!result.error){beepOnScanSuccess();close();}
        return result;
      }} clearFeedback={()=>setError("")}
        close={close} backLabel="Đóng camera"/>:<ScanReceiver target={name} onRead={read} complete={close}/>}
      {error&&<div className="invoice-scan-feedback failed" role="alert">{error}</div>}
    </ScanDialog>}
  </div>;
}
