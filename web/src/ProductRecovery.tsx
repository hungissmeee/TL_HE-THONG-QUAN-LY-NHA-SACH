import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { apiRequest } from "./api";
import { draftStore, DraftRecovery } from "./DraftRecovery";
import type { PendingAssetImage, PendingFileImage, Product, ProductPermissions, ProductWrite } from "./BusinessPages";

const url = "/api/v1/product-drafts";
type Options = {
  type:"book"|"other"; publisher:string; brand:string; authors:string[]; genres:string[]; bookCategories:string[];
  removedImageIds:number[]; assetPathInput:string; pendingAssets:PendingAssetImage[];
  primaryImageId:number|null; primaryPendingKey:string|null; primaryAssetKey:string|null;
};
type Contents = Options & {
  fields:Record<string,string>; description:string; files:{key:string;name:string;alt:string}[];
};
type Local = {code:string|null; data:Contents};
export type Parked = "server"|"local"|false;
export type ProductDraft = {
  handle:string|null; item:Product|null; contents?:Contents; pendingFiles?:PendingFileImage[]; warning?:string;
};
type Restored = ProductDraft & {permissions:ProductPermissions; contents:Contents; uploaded:string[]};
const store = draftStore<Local>("productDrafts", ({code,data}) =>
  (code===null || typeof code==="string") && data && (data.type==="book"||data.type==="other") &&
  typeof data.description==="string" && typeof data.fields?.tensp==="string" &&
  [data.files,data.pendingAssets,data.removedImageIds,data.authors,data.genres,data.bookCategories].every(Array.isArray));

export async function startProduct(item:Product|null):Promise<ProductDraft>{
  try {
    const {handle}=await apiRequest<{handle:string}>(url,{method:"POST",body:JSON.stringify({product_code:item?.masp??null})});
    return {handle:handle||null,item};
  } catch(reason) {
    const status=(reason as {status?:number}).status;
    if(status && status<500 && status!==429 && status!==404)throw reason;
    return {handle:null,item};
  }
}

export function productFileKey(){
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), b=>b.toString(16).padStart(2,"0")).join("");
}

function snapshot(form:HTMLFormElement, options:Options, files:PendingFileImage[]):Contents {
  const values=new FormData(form);
  const description=String(values.get("description")??"");
  values.delete("description");
  const fields=Object.fromEntries(values) as Record<string,string>;
  return {...options,fields,description,files:files.map(({key,file,alt})=>({key,name:file.name,alt}))};
}

export function useProductDraft(username:string,draft:ProductDraft,options:Options,files:PendingFileImage[],busy:boolean) {
  const form=useRef<HTMLFormElement>(null);
  const path=draft.handle?url+"/"+draft.handle:"";
  const version=useRef(0);
  const baseline=useRef<string>();
  const previous=useRef<string>();
  const done=useRef(false);
  const sending=useRef(new Map<string,Promise<void>>());
  const [warning,setWarning]=useState("");
  const timer=useRef<number>();
  const latest=useRef({options,files,busy});

  function read():Contents|null {
    if(!form.current || latest.current.busy)return draft.contents??null;
    const state=snapshot(form.current,latest.current.options,latest.current.files);
    return JSON.stringify(state)===baseline.current?null:state;
  }
  function body(contents:Contents|null){return JSON.stringify({version:++version.current,contents});}
  function local(data:Contents|null){
    if(!data)return false;
    const code=draft.item?.masp??null;
    const label=(code?"Sửa "+code:"Thêm mới")+" · "+(data.fields.tensp.trim()||"Chưa đặt tên");
    return store.park(username,{code,data},label,1);
  }
  async function sync(contents:Contents|null){
    const pending=latest.current.files;
    const payload=body(contents);
    const sent=version.current;
    const result=await apiRequest<{uploaded:string[]}>(path+"/change",{method:"POST",body:payload});
    if(sent!==version.current || done.current || !contents)return;
    for(const {key,file} of pending){
      if(sent!==version.current || done.current)return;
      if(result.uploaded.includes(key))continue;
      let upload=sending.current.get(key);
      if(!upload){
        const data=new FormData();
        data.append("file",file);
        upload=apiRequest<void>(path+"/files/"+key,{method:"POST",body:data}).finally(()=>sending.current.delete(key));
        sending.current.set(key,upload);
      }
      await upload;
    }
  }
  function changed(){
    window.clearTimeout(timer.current);
    if(!path || done.current)return;
    timer.current=window.setTimeout(async ()=>{
      if(done.current || latest.current.busy || !form.current)return;
      const contents=read();
      const serialized=JSON.stringify(contents);
      if(serialized===previous.current)return;
      previous.current=serialized;
      try {await sync(contents);setWarning("");}
      catch(e){
        previous.current=undefined;
        setWarning("Chưa đồng bộ được bản nháp. "+(e as Error).message);
      }
    },350);
  }
  useLayoutEffect(()=>{
    latest.current={options,files,busy};
    if(!form.current || busy || done.current)return;
    if(baseline.current===undefined){
      // A resumed form is already a draft. An untouched new or edit form can close silently.
      baseline.current=draft.contents?"":JSON.stringify(snapshot(form.current,options,files));
      previous.current=JSON.stringify(draft.contents??null);
    }
    changed();
  });
  useLayoutEffect(()=>{
    function hide(event?:PageTransitionEvent){
      if(event?.persisted || done.current || latest.current.busy)return;
      const contents=read();
      done.current=true;
      if(path){
        const payload=body(contents);
        const fits=new Blob([payload]).size<64000;
        void apiRequest(path+"/leave",{method:"POST",keepalive:true,body:fits?payload:undefined}).catch(()=>{});
      } else try {local(contents);} catch { /* Storage may be blocked during shutdown. */ }
    }
    window.addEventListener("pagehide",hide);
    return ()=>{
      window.clearTimeout(timer.current);
      window.removeEventListener("pagehide",hide);
      if(form.current)hide();
    };
  },[path,username]);
  useEffect(()=>{
    if(!path)return;
    // Keep a form left open for reference from going idle while the user is still here.
    const interval=window.setInterval(()=>{
      if(!document.hidden && form.current && !done.current && !latest.current.busy){
        previous.current=undefined;
        changed();
      }
    },10*60*1000);
    return ()=>window.clearInterval(interval);
  },[path]);

  async function leave(discard:boolean):Promise<Parked>{
    if(done.current)return false;
    window.clearTimeout(timer.current);
    const contents=discard?null:read();
    if(path){
      try {
        if(contents?.files.length)await sync(contents);
        const result=await apiRequest<{parked:boolean}>(path+"/leave",{method:"POST",body:body(contents)});
        done.current=true;
        return result.parked?"server":false;
      } catch(reason) {
        const status=(reason as {status?:number}).status;
        if(status && status!==404 && status<500)throw reason;
        // A failed network call must not trap the user in the form.
        if(discard && status!==404)throw reason;
      }
    }
    const parked=local(contents);
    done.current=true;
    return parked?"local":false;
  }
  async function save(payload:ProductWrite,savedCode:string) {
    window.clearTimeout(timer.current);
    const first=path && !done.current;
    const target=first?path+"/save":"/api/v1/products"+(savedCode?"/"+encodeURIComponent(savedCode):"");
    const result=await apiRequest<{product_code:string}>(target,{
      method:first||!savedCode?"POST":"PUT",body:JSON.stringify(payload)
    });
    // Product writes and image writes are separate. A retry must target the saved code.
    done.current=true;
    return savedCode || result.product_code;
  }
  return {form,changed,leave,save,warning,committed:done.current,dirty:()=>!!read()};
}

export function ProductRecovery({username,close,resume}:{
  username:string;close:()=>void;resume:(draft:ProductDraft,permissions:ProductPermissions)=>void;
}) {
  return <DraftRecovery username={username} close={close} store={store} url={url}
    title="Bản nháp sản phẩm" hint="Kiểm tra giá, ảnh và trạng thái hiển thị trước khi lưu."
    empty="Đóng biểu mẫu sau khi nhập thông tin để lưu nháp."
    resumeRemote={async path=>{
      const restored=await apiRequest<Restored>(path,{method:"POST"});
      const pendingFiles:PendingFileImage[]=[];
      const missing:string[]=[];
      for(const {key,alt,name} of restored.contents.files){
        try{
          if(!restored.uploaded.includes(key))throw new Error();
          const response=await fetch(url+"/"+restored.handle+"/files/"+key,{credentials:"include"});
          if(!response.ok)throw new Error();
          const file=new File([await response.blob()],name,{type:"application/octet-stream"});
          pendingFiles.push({key,alt,file});
        }catch{missing.push(name);}
      }
      resume({...restored,pendingFiles,warning:missing.length?"Cần chọn lại ảnh chưa đồng bộ: "+missing.join(", "):""},restored.permissions);
    }}
    resumeLocal={async ({code,data})=>{
      const {item,permissions}=code
        ?await apiRequest<{item:Product;permissions:ProductPermissions}>("/api/v1/products/"+encodeURIComponent(code)+"/edit")
        :{item:null,permissions:await apiRequest<ProductPermissions>("/api/v1/products/permissions")};
      if(!(code?permissions.can_edit:permissions.can_add))throw new Error("Bạn không có quyền mở bản nháp này.");
      const warning=data.files.length?"Hãy chọn lại ảnh từ máy: "+data.files.map(f=>f.name).join(", "):"";
      return ()=>resume({item,handle:null,contents:data,warning},permissions);
    }}/>;
}
