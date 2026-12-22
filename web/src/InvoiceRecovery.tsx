import { apiRequest } from "./api";
import { draftStore, DraftRecovery } from "./DraftRecovery";
import { invoiceDraftsUrl, type Connection, type Contents } from "./InvoiceSharing";
import type { Lookups } from "./InvoicesPage";

export type LocalCart = {lookups:Lookups; contents:Contents};
const store=draftStore<Contents>("invoiceDrafts",d=>
  (d.payment_method===undefined || d.payment_method==="TIEN_MAT" || d.payment_method==="CHUYEN_KHOAN") &&
  typeof d.promotion==="string" && d.promotion.length<=32 &&
  typeof d.cash==="string" && d.cash.length<=40 &&
  d.items && typeof d.items==="object" && !Array.isArray(d.items) &&
  Object.keys(d.items).length>0 && Object.keys(d.items).length<=500 &&
  Object.values(d.items).every(n=>typeof n==="number" && Number.isInteger(n) && n>0 && n<=999999));

export function parkLocal(username:string, contents:Contents, product:string) {
  return store.park(username,contents,product,Object.values(contents.items).reduce((a,b)=>a+b,0));
}

export function InvoiceRecovery({username,close,resume}:{
  username:string; close:()=>void; resume:(connection:Connection|null,local:LocalCart|null)=>void;
}) {
  return <DraftRecovery username={username} close={close} store={store} url={invoiceDraftsUrl}
    title="Bản nháp hóa đơn" hint="Khi mở lại, hãy kiểm tra giá và khuyến mãi hiện tại."
    empty="Nếu máy kia vẫn đang nhập hóa đơn, hãy chọn Ghép thiết bị."
    resumeRemote={async path=>resume(await apiRequest<Connection>(path,{method:"POST"}),null)}
    resumeLocal={async contents=>{
      const lookups = await apiRequest<Lookups>("/api/v1/invoices/lookups");
      const stock = new Map(lookups.products.map(p=>[p.masp,p.stock]));
      for(const [code,n] of Object.entries(contents.items)){
        if(n>(stock.get(code)??0)) throw new Error("Sản phẩm "+code+" không đủ tồn kho.");
      }
      return ()=>resume(null,{lookups,contents});
    }}/>;
}
