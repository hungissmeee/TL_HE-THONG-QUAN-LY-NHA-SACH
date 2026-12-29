import { useEffect, useLayoutEffect, useState } from "react";
import { apiRequest } from "./api";
import { DraftRecovery, draftStore } from "./DraftRecovery";
import { post, usePairedDraft, type Choice, type PairState } from "./PairedDraft";
import type { Product } from "./ProductPicker";
import type { Supplier } from "./SupplierPicker";

export const issueUrl = "/api/v1/stock-issues";
const draftsUrl = "/api/v1/issue-drafts";
export const kinds = {HUY:"Xuất hủy", TRA_NCC:"Trả nhà cung cấp", NOI_BO:"Dùng nội bộ", TANG:"Xuất tặng", KHAC:"Xuất khác"};
export type Kind = keyof typeof kinds;
export type Header = {kind:Kind; reason:string; supplier_code:string; supplier_search:string};
export type Line = {product_code:string; quantity:number};
type Contents = {request_id:string; header:Header; items:Line[]};
type Lookups = {products:Product[]; suppliers:Supplier[]; employee:{manv:string; tennv:string}};
type Draft = PairState & {contents:Contents; code:string|null};
export type Session = {lookups:Lookups} & (
  {handle:string; draft:Draft} | {handle:null; contents:Contents}
);
type EditHeader = {action:"header"; expected:Header; value:Header};
type Edit = EditHeader | {action:"add"; code:string} | {action:"quantity"; code:string; expected:number; quantity:number};

const store = draftStore<Contents>("issueDrafts", data =>
  typeof data.request_id==="string" && data.header && Object.hasOwnProperty.call(kinds,data.header.kind) &&
  typeof data.header.reason==="string" && typeof data.header.supplier_code==="string" &&
  typeof data.header.supplier_search==="string" && Array.isArray(data.items) &&
  data.items.length>0 && data.items.length<=500 && data.items.every(line=>line &&
    typeof line.product_code==="string" && Number.isInteger(line.quantity) && line.quantity>0 && line.quantity<=999999));

function newRequestId(){
  // Cả máy quầy dùng HTTP trong mạng nội bộ cũng có getRandomValues.
  const hex=Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,"0")).join("");
  return [hex.slice(0,8),hex.slice(8,12),hex.slice(12,16),hex.slice(16,20),hex.slice(20)].join("-");
}

export async function localIssue(header:Header,items:Line[],request_id=newRequestId()):Promise<Session>{
  const lookups = await apiRequest<Lookups>(issueUrl+"/lookups");
  return {handle:null,lookups,contents:{request_id,header,items}};
}

export async function startIssue():Promise<Session>{
  try {
    const session = await post<Session>(draftsUrl);
    if(session.handle)return session;
  } catch(e) {
    const status = (e as {status?:number}).status;
    if(status && status<500 && status!==404 && status!==429)throw e;
  }
  return localIssue({kind:"HUY",reason:"",supplier_code:"",supplier_search:""},[]);
}

export function joinIssue(selection?:string){
  return post<Session|{choices:Choice[]}>(draftsUrl+"/join",{selection});
}

export function IssueRecovery({username,close,resume}:{
  username:string;close:()=>void;resume:(session:Session)=>void;
}){
  return <DraftRecovery username={username} close={close} url={draftsUrl} store={store}
    title="Bản nháp phiếu xuất" hint="Kiểm tra lại tồn khả dụng và giá vốn trước khi xuất kho."
    empty="Để cùng lập phiếu trên máy khác, chọn Ghép thiết bị."
    resumeRemote={async path=>resume(await post<Session>(path))}
    resumeLocal={async data=>{
      const session=await localIssue(data.header,data.items,data.request_id);
      return ()=>resume(session);
    }}/>;
}

const savedCode = (draft:Draft)=>draft.code;

export function useIssueDraft(session:Session, username:string, editing:boolean, saved:(code:string)=>void){
  const path = session.handle ? draftsUrl+"/"+session.handle : "";
  const paired = usePairedDraft<Draft,Edit>(path, session.handle!==null?session.draft:undefined, savedCode, saved);
  const {change, draft, done, expired, leaveBody} = paired;
  const [local,setLocal] = useState(()=>session.handle===null ? session.contents : session.draft.contents);
  const [pendingHeader,setPendingHeader] = useState<EditHeader>();
  const [sending,setSending] = useState(false);
  const contents = draft?.contents ?? local;
  const header = pendingHeader?.value ?? contents.header;
  const items = contents.items;

  function updateHeader(value:Header){
    if(!draft)setLocal(old=>({...old,header:value}));
    else setPendingHeader(old=>({action:"header",expected:old?.expected??draft.contents.header,value}));
  }

  // Keep typing responsive while the server checks the previous header for conflicts.
  useLayoutEffect(()=>{
    leaveBody.current = pendingHeader ? JSON.stringify(pendingHeader) : "";
  },[pendingHeader,leaveBody]);
  useEffect(()=>{
    if(!pendingHeader || sending || expired)return;
    const timer=window.setTimeout(async ()=>{
      setSending(true);
      const result=await change(pendingHeader);
      setPendingHeader(current=>current && result && current!==pendingHeader
        ? {...current,expected:pendingHeader.value} : undefined);
      setSending(false);
    },180);
    return ()=>window.clearTimeout(timer);
  },[pendingHeader,sending,change,expired]);

  function park(){
    const code=items[0]?.product_code;
    const product=session.lookups.products.find(p=>p.masp===code)?.tensp??code;
    return store.park(username,local,product,items.reduce((sum,item)=>sum+item.quantity,0));
  }
  useEffect(()=>{
    if(draft||editing)return;
    function hide(e:PageTransitionEvent){
      if(!e.persisted&&!done.current)try{park();}catch{/* Storage unavailable during shutdown. */}
    }
    window.addEventListener("pagehide",hide);
    return ()=>window.removeEventListener("pagehide",hide);
  },[draft,editing,local,done,username,session]);

  async function leave(){
    if(editing||expired||done.current)return false;
    const parked=draft?await paired.leave():park();
    done.current=true;
    return parked;
  }
  function quantity(code:string,next:number,add=false){
    const line = items.find(x=>x.product_code===code);
    if(draft){
      const edit:Edit=add?{action:"add",code}:{action:"quantity",code,expected:line!.quantity,quantity:next};
      return change(edit).then(result=>result?.contents.items.find(x=>x.product_code===code)?.quantity);
    }
    setLocal(old=>{
      const updated = !next ? old.items.filter(x=>x.product_code!==code)
        : line ? old.items.map(x=>x.product_code===code?{...x,quantity:next}:x)
        : [...old.items,{product_code:code,quantity:next}];
      return {...old,items:updated};
    });
    return next;
  }
  async function save(payload:object,code?:string){
    try {
      const result = draft ? await post<{code:string}>(path+"/save",{version:draft.version})
        : code ? await apiRequest<{code:string}>(issueUrl+"/"+encodeURIComponent(code),{method:"PUT",body:JSON.stringify(payload)})
        : await post<{code:string}>(issueUrl,{...payload,request_id:local.request_id});
      if(!done.current){
        done.current=true;
        saved(result.code);
      }
    }catch(e){
      if(draft)await paired.refresh();
      throw e;
    }
  }
  return {...paired,header,items,updateHeader,quantity,save,leave,busy:!expired && (!!pendingHeader || paired.pending>0)};
}
