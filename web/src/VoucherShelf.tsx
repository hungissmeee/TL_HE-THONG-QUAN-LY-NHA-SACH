import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ArrowLeft, BookOpen, Check, ChevronRight, CircleAlert, CircleHelp, LockKeyhole, TicketPercent, Truck } from "lucide-react";
import { ModalDialog } from "./ModalDialog";
import "./voucher-shelf.css";

type Offer = {
  code:string; name:string; scope:string; rate:number|string; max_discount:number; end_at:string;
  eligible:boolean; reason:string|null; saving:number|null; minimum_quantity:number; minimum_subtotal:number;
  require_bundle:boolean; products:string[]; item_count:number; per_account_limit:number; account_uses_left?:number|null;
  line_discounts?:Record<string,number>;
};
export type VoucherQuote = {
  voucher_code?:string; discount?:number; shipping_discount?:number; shipping_fee:number;
  line_discounts?:Record<string,number>;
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

function benefit(offer:Offer, money:Money) {
  const rate=Number(offer.rate).toLocaleString("vi-VN");
  const cap=offer.max_discount ? "tối đa "+money(offer.max_discount) : "";
  if (offer.scope==="items") {
    if (offer.saving) return "Giảm "+money(offer.saving);
    return cap ? "Giảm "+cap : offer.require_bundle ? "Giảm khi mua đủ bộ" : "Giảm theo sản phẩm";
  }
  if (offer.scope==="shipping" && Number(offer.rate)===100)
    return cap ? "Giảm "+cap : "Miễn phí vận chuyển";
  return "Giảm "+rate+"%"+(cap?" · "+cap:"");
}

function expiry(value:string) {
  // SQL stores the promotion's wall-clock time in Vietnam, without an offset.
  const date = new Date(/(Z|[+-]\d\d:\d\d)$/i.test(value) ? value : value+"+07:00");
  const options = { timeZone:"Asia/Ho_Chi_Minh" };
  return {
    date: date.toLocaleDateString("vi-VN",{...options,day:"2-digit",month:"2-digit",year:"numeric"}).split("/").join("."),
    time: date.toLocaleTimeString("vi-VN",{...options,hour:"2-digit",minute:"2-digit"}),
  };
}

function unavailable(offer:Offer) {
  return !offer.eligible || offer.saving===0;
}

function shippingTerms(offer:Offer,money:Money) {
  const rate=Number(offer.rate).toLocaleString("vi-VN");
  return "Giảm "+rate+"% phí vận chuyển"+(offer.max_discount?", tối đa "+money(offer.max_discount):"");
}

function VoucherMark({checked,disabled=false}:{checked:boolean;disabled?:boolean}) {
  if (disabled) return <LockKeyhole size={20} aria-hidden="true"/>;
  return <span className="voucher-check" data-checked={checked} aria-hidden="true">
    {checked && <Check size={18} strokeWidth={3.2}/>}
  </span>;
}

function VoucherTicket({offer,active,busy,money,toggle}:{
  offer:Offer; active:boolean; busy:boolean; money:Money; toggle:()=>void;
}) {
  const [expanded,setExpanded] = useState(false);
  const shipping = offer.scope==="shipping";
  const items = offer.scope==="items";
  const reason = offer.reason || (shipping && offer.saving===0 ? "Phí giao hiện tại chưa được giảm." : "");
  const disabled = unavailable(offer);
  const end = expiry(offer.end_at);
  const left = offer.account_uses_left;
  const used = left!=null && offer.per_account_limit>0 ? offer.per_account_limit-left : 0;
  const Icon = shipping ? Truck : items ? BookOpen : TicketPercent;
  const scope = shipping ? "Vận chuyển" : items ? "Sản phẩm" : "Toàn đơn";
  const title = benefit(offer,money);
  const conditions = [
    shipping && "Giảm "+Number(offer.rate).toLocaleString("vi-VN")+"% phí vận chuyển theo báo giá GHN.",
    items && "Áp dụng cho "+offer.item_count+" sản phẩm trong chương trình.",
    !shipping && !items && "Áp dụng cho toàn bộ tiền hàng, chưa gồm phí vận chuyển.",
    !!offer.max_discount && "Giảm tối đa "+money(offer.max_discount)+" mỗi đơn.",
    !!offer.minimum_quantity && "Mua ít nhất "+offer.minimum_quantity+" sản phẩm đủ điều kiện.",
    offer.require_bundle && "Cần đủ bộ "+offer.item_count+" mặt hàng. Chỉ giảm cho bộ đầy đủ.",
    !!offer.per_account_limit && "Mỗi tài khoản được dùng "+offer.per_account_limit+" lượt.",
    "Hết hạn lúc "+end.time+" ngày "+end.date+" (giờ Việt Nam).",
  ].filter(Boolean);

  return <article className={"voucher-ticket"+(shipping?" freight":"")} data-active={active} data-disabled={disabled}>
    <div className="voucher-face">
      <button type="button" className="voucher-choice" disabled={busy||disabled}
        aria-label={(active?"Bỏ mã ":"Chọn mã ")+offer.code} aria-pressed={active}
        aria-describedby={"offer-"+offer.code+(reason?" reason-"+offer.code:"")} onClick={toggle}>
        <span className="voucher-stub"><Icon size={32} strokeWidth={1.7}/>{scope}</span>
        <span className="voucher-copy" id={"offer-"+offer.code}>
          <strong>{title}</strong>
          <span>{offer.minimum_subtotal ? "Đơn tối thiểu "+money(offer.minimum_subtotal) : "Không yêu cầu đơn tối thiểu"}</span>
          <b>{offer.code}</b>
          {used>0 && <span className="voucher-usage">
            <span><i style={{width:(100*used/offer.per_account_limit)+"%"}}/></span>
            Bạn đã dùng {used}/{offer.per_account_limit} lượt
          </span>}
          {offer.eligible && !!offer.saving && <em>Tiết kiệm {money(offer.saving)}</em>}
          {offer.eligible && shipping && offer.saving===null && <em>Tính khi có phí giao hàng</em>}
        </span>
        <span className="voucher-toggle" aria-hidden="true">
          <VoucherMark checked={active} disabled={disabled}/>
          {!disabled && (active ? "Đã chọn" : "Chọn")}
        </span>
      </button>
      {left!=null && left>0 && <span className="voucher-quantity" aria-label={"Tài khoản còn "+left+" lượt"} title={"Tài khoản còn "+left+" lượt"}>×{left}</span>}
      <div className="voucher-meta">
        <span>HSD {end.date}</span>
        <button type="button" aria-expanded={expanded} aria-controls={"terms-"+offer.code}
          aria-label={"Điều kiện "+offer.code} onClick={()=>setExpanded(!expanded)}>{expanded?"Thu gọn":"Điều kiện"}</button>
      </div>
    </div>
    {reason && <p className="voucher-reason" id={"reason-"+offer.code}>{reason}</p>}
    <div className="voucher-terms" id={"terms-"+offer.code} hidden={!expanded}>
      <strong>{offer.name}</strong>
      <ul>{conditions.map(line=><li key={String(line)}>{line}</li>)}</ul>
      {!!offer.products.length && <p>{offer.products.join(", ")}{offer.item_count>offer.products.length?"…":""}</p>}
    </div>
  </article>;
}

type PickerProps = {
  offers:Offer[]; selected:string; onSelect:(code:string)=>void; busy:boolean; money:Money;
  subtotal:number; fee?:number;
};

function VoucherPicker({offers,selected,onSelect,busy,money,subtotal,fee,close}:PickerProps & {close:()=>void}) {
  const [draft,setDraft] = useState(selected);
  const [help,setHelp] = useState(false);
  const list=useRef<HTMLDivElement>(null);
  useLayoutEffect(()=>{
    list.current?.querySelector('[data-active="true"]')?.scrollIntoView({block:"nearest"});
  },[]);
  const chosen = offers.find(o=>o.code===draft);
  const blocked = chosen && unavailable(chosen);
  const shipping = chosen?.scope==="shipping";
  const original = shipping ? fee : subtotal;
  const benefitText = chosen?.saving
    ? "Dự kiến giảm "+money(chosen.saving)+(shipping?" phí vận chuyển":" tiền hàng")
    : shipping ? shippingTerms(chosen,money)+". Tính khi có phí giao hàng." : "Mã sẽ được kiểm tra khi thanh toán.";
  return <ModalDialog label="Chọn voucher" className="voucher-picker" onDismiss={close}>
    <header>
      <button type="button" aria-label="Quay lại" onClick={close}><ArrowLeft/></button>
      <h2>Chọn voucher</h2>
      <button type="button" aria-label="Hướng dẫn dùng voucher" aria-expanded={help}
        onClick={()=>{if(!help) list.current?.scrollTo(0,0); setHelp(!help);}}><CircleHelp/></button>
    </header>
    <div className="voucher-list" ref={list}>
      {help&&<p className="voucher-help">Mỗi đơn dùng một mã, kể cả mã vận chuyển. Chọn lại mã để bỏ chọn. Bấm “Đồng ý” để xác nhận hoặc quay lại để giữ nguyên lựa chọn trước đó.</p>}
      {offers.map(offer=><VoucherTicket key={offer.code} offer={offer} busy={busy}
        active={draft===offer.code} money={money} toggle={()=>setDraft(draft===offer.code?"":offer.code)}/>)}
    </div>
    <footer>
      <div className="voucher-selection" data-selected={!!draft && !blocked}>
        {blocked ? <CircleAlert size={24} aria-hidden="true"/> : draft ? <VoucherMark checked/> : <TicketPercent size={24} aria-hidden="true"/>}
        <div role="status">
          {draft ? <><b>Đã chọn 1 voucher · {draft}</b>
            <span>{blocked ? "Mã này chưa đủ điều kiện." : benefitText}</span>
            {!blocked && !!chosen?.saving && original!==undefined &&
              <span className="voucher-preview-price"><del>{money(original)}</del> → <strong>{money(original-chosen.saving)}</strong></span>}
          </>
            : <><b>Chưa chọn voucher</b>{selected && <span>Sẽ bỏ mã {selected} khi xác nhận.</span>}</>}
        </div>
        {draft && <button type="button" disabled={busy} onClick={()=>setDraft("")}>Bỏ mã</button>}
      </div>
      <button type="button" className="voucher-accept" disabled={busy||blocked} onClick={()=>{
        if (draft || selected) onSelect(draft);
        close();
      }}>Đồng ý</button>
    </footer>
  </ModalDialog>;
}

export function VoucherShelf({offers,subtotal,quote,selected,onSelect,busy,money,failed}:Omit<PickerProps,"fee"> & {
  quote:VoucherQuote|null; failed:boolean;
}) {
  const [open,setOpen] = useState(false);
  if(!offers.length)return null;
  const fee=quote ? quote.shipping_fee+(quote.shipping_discount||0) : undefined;
  const applied=quote?.voucher_code===selected ? quote : null;
  const confirmedSaving=applied ? (applied.shipping_discount||applied.discount||0) : undefined;
  const priced=offers.map(offer=>({...offer,saving:offer.code===selected && confirmedSaving!==undefined
    ? confirmedSaving : estimate(offer,fee)}));
  const chosen=priced.find(o=>o.code===selected);
  const blocked=!!selected && (failed || (chosen && unavailable(chosen)));
  const saving=confirmedSaving ?? chosen?.saving;
  const shipping=applied ? !!applied.shipping_discount : chosen?.scope==="shipping";
  return <section className="voucher-shelf" aria-label="Kho voucher">
    <button type="button" className="voucher-launch" data-selected={!!selected && !blocked}
      aria-haspopup="dialog" disabled={busy} onClick={()=>setOpen(true)}>
      {blocked ? <CircleAlert size={24} aria-hidden="true"/> : selected ? <VoucherMark checked/> : <TicketPercent size={24} aria-hidden="true"/>}
      <span>
        <b>{selected ? "Đã chọn "+selected : "Chưa chọn voucher"}</b>
        {blocked ? <span>{failed ? "Chưa thể xác nhận mức giảm." : "Mã này chưa đủ điều kiện."}</span>
          : saving ? <strong>{applied?"Giảm ":"Dự kiến giảm "}{money(saving)} {shipping?"phí vận chuyển":"tiền hàng"}</strong>
          : chosen?.scope==="shipping" && <span>{shippingTerms(chosen,money)}. Tính khi có phí giao hàng.</span>}
        <span className="voucher-action">{selected?"Đổi voucher":"Chọn voucher"} ({offers.length}) <ChevronRight size={16}/></span>
      </span>
    </button>
    {chosen && <button className="voucher-remove" type="button" disabled={busy} onClick={()=>onSelect("")}>Bỏ mã {chosen.code}</button>}
    {open && <VoucherPicker offers={priced} selected={selected} onSelect={onSelect} busy={busy} subtotal={subtotal} fee={fee}
      money={money} close={()=>setOpen(false)}/>}
  </section>;
}
