import { useEffect, useState } from "react";
import { TicketPercent } from "lucide-react";

type Offer = {
  code:string; name:string; scope:string; rate:number|string; max_discount:number; end_at:string;
  eligible:boolean; reason:string|null; saving:number|null; minimum_quantity:number; minimum_subtotal:number;
  require_bundle:boolean; products:string[]; item_count:number; per_account_limit:number;
};
type Catalog = {revision:string; items:Offer[]};
type Money = (value:number)=>string;

export function usePublicVouchers(api:<T>(path:string,init:RequestInit)=>Promise<T>, revision?:string, customer?:string) {
  const [catalog,setCatalog]=useState<Catalog & {customer?:string}>();
  const [failed,setFailed]=useState(false);
  const [retry,setRetry]=useState(0);
  useEffect(()=>{
    setCatalog(undefined);
    setFailed(false);
    if(!revision)return;
    const controller=new AbortController();
    api<Catalog>("/vouchers",{signal:controller.signal}).then(result=>{
      if(!controller.signal.aborted && result?.revision===revision && Array.isArray(result.items))
        setCatalog({...result,customer});
    }).catch(()=>{if(!controller.signal.aborted)setFailed(true);});
    return ()=>controller.abort();
  },[api,revision,customer,retry]);
  const offers=catalog && catalog.revision===revision && catalog.customer===customer ? catalog.items : [];
  return {offers,failed,reload:()=>setRetry(n=>n+1)};
}

function estimate(offer:Offer,fee?:number){
  if(offer.scope!=="shipping" || fee===undefined)return offer.saving;
  const saving=Math.round(fee*Math.round(Number(offer.rate)*100)/10000);
  return offer.max_discount ? Math.min(saving,offer.max_discount) : saving;
}

export function VoucherShelf({offers,fee,selected,onSelect,busy,money}:{
  offers:Offer[]; fee?:number; selected:string; onSelect:(code:string)=>void; busy:boolean; money:Money;
}){
  const [expanded,setExpanded]=useState(false);
  if(!offers.length)return null;
  const ranked=offers.map(offer=>({...offer,saving:estimate(offer,fee)})).sort((a,b)=>
    Number(b.eligible)-Number(a.eligible)||(b.saving||0)-(a.saving||0));
  const best=ranked[0];
  const shown=expanded ? ranked : ranked.filter(o=>o===best||o.code===selected);
  return <section className="voucher-shelf" aria-label="Kho voucher">
    <header><TicketPercent size={18}/>Kho voucher
      {ranked.length>shown.length || expanded ? <button type="button" aria-expanded={expanded}
        onClick={()=>setExpanded(!expanded)}>{expanded?"Thu gọn":"Xem tất cả ("+ranked.length+")"}</button> : null}
    </header>
    {shown.map(o=>{
      const active=selected===o.code;
      const shipping=o.scope==="shipping";
      const conditions=[
        o.minimum_subtotal && "Đơn từ "+money(o.minimum_subtotal),
        o.minimum_quantity && "Từ "+o.minimum_quantity+" sản phẩm",
        o.require_bundle && "Đủ bộ "+o.item_count+" mặt hàng",
        o.max_discount && "Tối đa "+money(o.max_discount),
        o.per_account_limit && o.per_account_limit+" lượt/tài khoản",
      ].filter(Boolean);
      return <article key={o.code} data-active={active}>
        {o===best && o.eligible && !!o.saving && <strong>Tiết kiệm nhất · {money(o.saving)}</strong>}
        <div><b>{o.code}</b>
          <button type="button" disabled={busy||(!active&&(!o.eligible||o.saving===0))} aria-pressed={active}
            aria-label={(active?"Bỏ mã ":"Chọn mã ")+o.code} onClick={()=>onSelect(active?"":o.code)}>
            {active?"Bỏ mã":selected?"Thay mã":"Chọn mã"}
          </button>
        </div>
        <span>{o.name}</span>
        {shipping && <span>Giảm {Number(o.rate).toLocaleString("vi-VN")}% phí vận chuyển</span>}
        {o!==best && o.eligible && !!o.saving && <strong>Tiết kiệm {money(o.saving)}</strong>}
        {!!conditions.length && <small>{conditions.join(" · ")}</small>}
        {!!o.products.length && <small>{o.products.join(", ")}{o.item_count>o.products.length?"…":""}</small>}
        <small>Hết hạn {new Date(o.end_at).toLocaleString("vi-VN",{dateStyle:"short",timeStyle:"short"})}</small>
        {o.reason ? <small className="voucher-reason">{o.reason}</small> :
          shipping && o.saving===0 && <small className="voucher-reason">Phí giao hiện tại chưa được giảm.</small>}
      </article>;
    })}
    <small>Mỗi đơn dùng một mã.{offers.some(o=>o.scope==="shipping"&&o.eligible) &&
      (fee===undefined?" Sẽ so sánh thêm mã vận chuyển khi có phí GHN.":" Mức giảm phí giao tạm tính theo báo giá hiện tại.")}</small>
  </section>;
}
