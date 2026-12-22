import { useEffect, useRef, useState } from "react";
import { apiRequest } from "./api";
import { draftStore, DraftRecovery } from "./DraftRecovery";
import type { Lookups, Line } from "./ImportsPage";

import type { PairState } from "./PairedDraft";

export const url="/api/v1/import-drafts";
export type Contents = {
  items:Line[]; supplier_code:string; supplier_search:string; supplier_invoice:string;
  import_type:string; product:string;
};
export type ReceiptState = PairState & {contents:Contents; mapn:string|null};
export type Receipt = {handle:string|null; contents?:Contents; draft?:ReceiptState; lookups?:Lookups};
type Restored = Receipt & {lookups:Lookups};

const store=draftStore<Contents>("importDrafts",data=>
  typeof data.product==="string" && typeof data.supplier_code==="string" &&
  typeof data.supplier_search==="string" && typeof data.supplier_invoice==="string" &&
  typeof data.import_type==="string" && Array.isArray(data.items) && data.items.length>0 &&
  data.items.length<=500 && data.items.every(line=>line && typeof line.product_code==="string" &&
    Number.isInteger(line.quantity) && line.quantity>0 && line.quantity<=999999 &&
    typeof line.price==="string" && typeof line.vat==="string"));

export async function startReceipt():Promise<Receipt>{
  try {
    const response=await apiRequest<Receipt>(url,{method:"POST"});
    return response.handle ? response : {handle:null};
  } catch(reason) {
    const status=(reason as {status?:number}).status;
    if(status && status<500 && status!==429 && status!==404)throw reason;
    return {handle:null};
  }
}

export function useReceiptDraft(username:string,receipt:Receipt|null,contents:Contents,saving:boolean) {
  const [warning,setWarning]=useState("");
  const version=useRef(0);
  const done=useRef(false);
  const path=receipt?.handle?url+"/"+receipt.handle:"";
  function body(){return JSON.stringify({version:++version.current,contents});}
  function parkLocal(){
    return store.park(username,contents,contents.product,contents.items.reduce((n,item)=>n+item.quantity,0));
  }
  useEffect(()=>{
    if(!receipt || saving)return;
    const timer=path?window.setTimeout(()=>{
      if(done.current)return;
      const payload=body();
      const sent=version.current;
      apiRequest(path+"/change",{method:"POST",body:payload}).then(()=>{
        if(sent===version.current)setWarning("");
      }).catch(e=>{
        if(sent===version.current)setWarning("Chưa đồng bộ được bản nháp. "+e.message);
      });
    },250):undefined;
    function hide(event:PageTransitionEvent){
      if(event.persisted || done.current)return;
      if(path){
        const payload=body();
        const fits=new Blob([payload]).size<64000;
        void apiRequest(path+"/leave",{method:"POST",keepalive:true,body:fits?payload:undefined}).catch(()=>{});
      }
      else try{parkLocal();}catch{/* Browser storage may be blocked during shutdown. */}
    }
    window.addEventListener("pagehide",hide);
    return ()=>{
      window.clearTimeout(timer);
      window.removeEventListener("pagehide",hide);
    };
  },[path,receipt,username,contents,saving]);
  async function leave(){
    if(!receipt||done.current)return false;
    const parked=path?(await apiRequest<{parked:boolean}>(path+"/leave",{method:"POST",body:body()})).parked:parkLocal();
    done.current=true;
    return parked;
  }
  async function save(){
    const {items,supplier_code,supplier_invoice,import_type}=contents;
    const payload={items,supplier_code,supplier_invoice:supplier_invoice.trim()||null,import_type};
    await apiRequest(path?path+"/save":"/api/v1/imports",{method:"POST",body:JSON.stringify(payload)});
    done.current=true;
  }
  return {leave,save,warning};
}

export function ImportRecovery({username,close,resume}:{
  username:string;close:()=>void;resume:(result:Restored)=>void;
}) {
  return <DraftRecovery username={username} close={close} store={store} url={url}
    title="Bản nháp phiếu nhập" hint="Kiểm tra nhà cung cấp, đơn giá nhập và VAT trước khi lập phiếu."
    empty="Nếu máy kia vẫn đang nhập phiếu, hãy chọn Ghép thiết bị."
    resumeRemote={async path=>resume(await apiRequest<Restored>(path,{method:"POST"}))}
    resumeLocal={async contents=>{
      const lookups = await apiRequest<Lookups>("/api/v1/imports/lookups");
      return ()=>resume({lookups,contents,handle:null});
    }}/>;
}
