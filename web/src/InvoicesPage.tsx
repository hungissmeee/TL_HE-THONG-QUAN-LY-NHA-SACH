import { Pagination, usePagedRows } from "./Pagination";
import { InvoiceCamera } from "./InvoiceCamera";
import { formatVietnamDateTime as dateText } from "./vietnamDates";
import { DocumentDateFields, useDocumentList } from "./DocumentFilters";
import { CounterMemberField, type CounterMember, type MemberDetails } from "./CounterMember";
import { ProductPicker, productImage, productImageFallback, productAttributes, type Product } from "./ProductPicker";
import { QuantityInput } from "./QuantityInput";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { FileClock, Link2, MonitorSmartphone, ArrowLeft, Ban, LoaderCircle, Plus, Printer, RefreshCw, Search, X } from "lucide-react";
import { ModalBackdrop, ModalDialog } from "./ModalDialog";
import { apiRequest } from "./api";
import { usePersistentState } from "./usePersistentState";
import { InvoiceRecovery, parkLocal, type LocalCart } from "./InvoiceRecovery";
import { ChooseDraft, DraftStatus, type Choice } from "./PairedDraft";
import { joinInvoice, startInvoice, useInvoiceDraft, type Connection } from "./InvoiceSharing";

import { InvoicePayment, useVnpayWindow, PaymentPicker, paymentLabel, type PaymentMethod, type PaymentMode, type Payment, type CheckoutResult } from "./InvoicePayment";

type Promotion={code:string;name:string;discount_rate:number|string;minimum_subtotal?:number};
export type Lookups={vnpay_mode?:PaymentMode;employee:{manv:string|null;tennv:string};active_shift:{maca:number;soca:number;ngaylam:string;tgmo:string;tgdong:string}|null;products:Product[];promotions:Promotion[]};
type PaymentInfo={payment_method:PaymentMethod;transaction_no:string|null};
type Invoice=PaymentInfo & {mahd:string;ngaylap:string;manv:string|null;tennv:string|null;maca:number|null;soca:number|null;cash:number|string;total:number|string;status:number};
type Detail={header:PaymentInfo & {customer_name?:string;customer_code?:string;mahd:string;ngaylap:string;cash:number|string;status:number;manv:string|null;tennv:string|null;vaitro:string|null;maca:number|null;soca:number|null;ngaylam:string|null;tgmo:string|null;tgdong:string|null;makm:string|null;tenkm:string|null;discount_rate:number|string|null};items:{masp:string;tensp:string;dvt:string;price:number|string;quantity:number;vat:number|string;barcode?:string|null;isbn?:string|null;publication_year?:number|null;publisher?:string|null;manufactured_at?:string|null;brand?:string|null;brand_origin?:string|null;authors?:string|null;genres?:string|null;image_url?:string|null}[];permissions:{can_cancel:boolean}};
type Direction="asc"|"desc";
function detailAttributes(item:Detail["items"][number]){
 return (item.isbn?["ISBN "+item.isbn]:[]).concat(item.publication_year?["Năm XB "+item.publication_year]:[]).concat(item.publisher?[item.publisher]:[]).concat(item.authors?[item.authors]:[]).concat(item.genres?[item.genres]:[]).concat(item.brand?[item.brand]:[]).concat(item.brand_origin?[item.brand_origin]:[]).concat(item.manufactured_at?["Ngày SX "+String(item.manufactured_at).slice(0,10)]:[]).join(" · ");
}

function usePaperVoucher(code:string) {
  const [result,setResult]=useState<Promotion>();
  const [error,setError]=useState("");
  useEffect(()=>{
    setResult(undefined);
    setError("");
    if(!/^PHIEU-[A-Z0-9_-]{1,26}$/.test(code)) return;
    const controller=new AbortController();
    const {signal}=controller;
    const timer=window.setTimeout(async()=>{
      try {
        const offer=await apiRequest<Promotion>("/api/v1/invoices/paper-voucher",{
          method:"POST",body:JSON.stringify({code}),signal,
        });
        if(!signal.aborted)setResult(offer);
      } catch(reason) {
        if(!signal.aborted)setError(reason instanceof Error ? reason.message : "Không thể tra phiếu.");
      }
    },200);
    return ()=>{controller.abort();window.clearTimeout(timer)};
  },[code]);
  return {offer:result?.code===code ? result : undefined,error};
}

function PromotionField({promotions,value,grossCents,disabled,change,camera,setCamera}:{
  camera:boolean;setCamera:(active:boolean)=>void;
  promotions:Promotion[];value:string;grossCents:number;disabled:boolean;change:(code:string)=>void;
}) {
  const [open,setOpen]=useState(false);
  function choose(code:string) {
    change(code);
    setCamera(false);
    setOpen(false);
  }
  return <div className="counter-promotion">
    <label htmlFor="counter-code">Khuyến mãi</label>
    <div className="counter-member-row">
      <input id="counter-code" placeholder="Nhập hoặc quét mã" maxLength={32}
        onFocus={e=>e.target.select()} onKeyDown={e=>{if(e.key==="Enter"){e.preventDefault();e.currentTarget.select()}}} disabled={disabled} value={value}
        onChange={e=>change(e.target.value.trim().toUpperCase())} autoComplete="off"/>
      <button type="button" className="secondary-button" aria-haspopup="dialog" disabled={disabled}
        onClick={()=>setOpen(true)}>Chọn mã</button>
    </div>
    <button type="button" className="text-button voucher-scan" disabled={disabled}
      onClick={()=>setCamera(true)}>Quét mã vạch voucher bằng camera</button>
    {camera&&!disabled&&<ModalDialog label="Quét phiếu khuyến mãi" className="counter-offers" onDismiss={()=>setCamera(false)}>
      <h3>Quét mã trên phiếu tại quầy</h3>
      <InvoiceCamera close={()=>setCamera(false)} clearFeedback={()=>{}} backLabel="Về nhập mã"
        onRead={raw=>{
          const code=raw.trim().toUpperCase();
          if(!/^[A-Z0-9_-]{3,32}$/.test(code))return {error:true,text:"Mã không hợp lệ"};
          choose(code);
          return {error:false,text:code};
        }}/>
    </ModalDialog>}
    {open&&<ModalDialog label="Chọn mã tại quầy" className="counter-offers" onDismiss={()=>setOpen(false)}>
      <header><h3>Chọn mã khuyến mãi</h3>
        <button type="button" className="small-icon-button" aria-label="Đóng" onClick={()=>setOpen(false)}><X size={18}/></button>
      </header>
      <p>Tiền hàng <strong>{money(grossCents/100)}</strong></p>
      <div className="counter-offer-list">
        <button type="button" disabled={disabled} aria-pressed={!value} onClick={()=>choose("")}>Không dùng mã</button>
        {!promotions.length&&<p>Chưa có chương trình tại quầy đang áp dụng.</p>}
        {promotions.map(p=>{
          const minimum=num(p.minimum_subtotal);
          const shortfall=Math.round(minimum*100)-grossCents;
          return <button type="button" key={p.code} disabled={disabled||shortfall>0}
            aria-pressed={value===p.code} onClick={()=>choose(p.code)}>
            <strong>{p.code} · Giảm {num(p.discount_rate)}%</strong>
            <span>{p.name}</span>
            <small>{minimum>0?"Đơn từ "+money(minimum):"Không yêu cầu giá trị tối thiểu"}</small>
            {shortfall>0&&<small className="offer-shortfall">Cần thêm {money(shortfall/100)}</small>}
          </button>;
        })}
      </div>
    </ModalDialog>}
  </div>;
}

function num(v:unknown){return Number(v||0)}
function money(v:unknown){return new Intl.NumberFormat("vi-VN",{style:"currency",currency:"VND",maximumFractionDigits:2}).format(num(v))}

function parseCash(raw:string){
 const value=raw.trim();
 // Accept both 10.000,50 and 10,000.50. Never discard arbitrary separators.
 let normalized:string;
 if(/^\d+(?:[.,]\d{1,2})?$/.test(value))normalized=value.replace(",",".");
 else if(/^\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?$/.test(value))normalized=value.replace(/\./g,"").replace(",",".");
 else if(/^\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?$/.test(value))normalized=value.replace(/,/g,"");
 else if(/^\d{1,3}(?:\s\d{3})+(?:[.,]\d{1,2})?$/.test(value))normalized=value.replace(/\s/g,"").replace(",",".");
 else return NaN;
 const amount=Number(normalized);
 return amount<1e13?amount:NaN;
}
function lineCents(price:unknown,quantity:number){
 return Math.round(num(price)*100)*quantity;
}
function invoiceTotals(lines:number[],rate:number){
 const subtotalCents=lines.reduce((sum,amount)=>sum+amount,0);
 // Both price and percentage have two decimal places. Match SQL ROUND and
 // Decimal.ROUND_HALF_UP even when the exact discount ends in half a cent.
 const basisPoints=Math.round(rate*100);
 const discountCents=Number((BigInt(subtotalCents)*BigInt(basisPoints)+5000n)/10000n);
 return {subtotal:subtotalCents/100,discount:discountCents/100,total:(subtotalCents-discountCents)/100};
}
function receiptMoney(value:unknown){return new Intl.NumberFormat("en-US",{maximumFractionDigits:2}).format(num(value))}
function allocateLineDiscounts(grossCents:number[],discount:number):number[]{
 const totalCents=grossCents.reduce((sum,value)=>sum+value,0);
 const targetCents=Math.max(0,Math.min(Math.round(discount*100),totalCents));
 if(!totalCents||!targetCents)return grossCents.map(()=>0);
 const shares=grossCents.map((gross,index)=>{
  const weighted=BigInt(targetCents)*BigInt(gross);
  const cents=Number(weighted/BigInt(totalCents));
  return {index,cents,remainder:Number(weighted%BigInt(totalCents))};
 });
 let remaining=targetCents-shares.reduce((sum,item)=>sum+item.cents,0);
 const order=[...shares].sort((a,b)=>b.remainder-a.remainder||a.index-b.index);
 for(let index=0;index<remaining;index+=1)shares[order[index].index].cents+=1;
 return shares.sort((a,b)=>a.index-b.index).map(item=>item.cents);
}

function Sort({label,active,direction,onClick}:{label:string;active:boolean;direction:Direction;onClick:()=>void}){return <button type="button" className="table-sort-button" onClick={onClick}>{label}<span>{active?(direction==="asc"?"↑":"↓"):"↕"}</span></button>}

function CreateInvoice({close,saved,initial,local,username}:{
 close:(parked:boolean)=>void;saved:(code:string)=>void;initial:Connection|null;local:LocalCart|null;username:string
}){
 const shared=useInvoiceDraft(initial,saved);
 const {draft}=shared;
 const [localMember,setLocalMember]=useState<CounterMember|null>(null);
 const [checkingMember,setCheckingMember]=useState(false);
 const member=draft?draft.member??null:localMember;
 useEffect(()=>{setCheckingMember(false)},[member?.code]);
 async function chooseMember(details:MemberDetails|null){
  if(draft)return shared.chooseMember(details);
  const result=details?await apiRequest<{member:CounterMember|null}>("/api/v1/invoices/member",{
   method:"POST",body:JSON.stringify(details),
  }):{member:null};
  setLocalMember(result.member);
  return result.member;
 }
 const [leaving,setLeaving]=useState(false);
 const [localMethod,setMethod]=useState<PaymentMethod>(local?.contents.payment_method??"TIEN_MAT");
 const [localRef,setLocalRef]=useState("");
 const paymentWindow=useVnpayWindow();
 const paymentRef=draft?.payment_ref||localRef;
 const method=draft?draft.payment_method??"TIEN_MAT":localMethod;
 const transfer=method==="CHUYEN_KHOAN";
 function chooseMethod(value:PaymentMethod){
  setError("");
  if(method===value)return;
  if(draft)void shared.change({action:"payment_method",expected:method,value});
  else setMethod(value);
 }
 const [localLook,setLook]=useState<Lookups|null>(local?.lookups??null),[loading,setLoading]=useState(!initial&&!local),[submitting,setSaving]=useState(false),[error,setError]=useState("");
 const [localPromotion,setPromotion]=useState(local?.contents.promotion??""),[localCash,setCash]=useState(local?.contents.cash??"");
 const [localCart,setCart]=useState<Record<string,{product:Product;quantity:number}>>(()=>{
  if(!local)return {};
  const products=new Map(local.lookups.products.map(p=>[p.masp,p]));
  return Object.fromEntries(Object.entries(local.contents.items).map(([code,quantity])=>[code,{product:products.get(code)!,quantity}]));
 });
 const look=shared.lookups??localLook;
 const mode=look?.vnpay_mode??"manual";
 const gateway=transfer&&mode!=="manual";
 const saving=submitting||!!draft?.saving;
 const locked=!!paymentRef||leaving||saving||shared.expired||(!draft&&shared.busy);
 const promotion=draft?shared.promotion.value:localPromotion, cash=draft?shared.cash.value:localCash;
 const products=useMemo(()=>new Map(look?.products.map(p=>[p.masp,p])),[look]);
 const cart=useMemo(()=>draft?Object.fromEntries(Object.entries(draft.items).map(([code,quantity])=>
  [code,{product:products.get(code)!,quantity}])):localCart,[draft,products,localCart]);

 useEffect(()=>{
  if(initial||local)return;
  let live=true;
  apiRequest<Lookups>("/api/v1/invoices/lookups").then(x=>{if(live)setLook(x)})
   .catch(e=>{if(live)setError(e.message||"Không thể tải dữ liệu lập hóa đơn.")})
   .finally(()=>{if(live)setLoading(false)});
  return()=>{live=false};
 },[initial,local]);
 const localContents=useMemo(()=>({
  items:Object.fromEntries(Object.entries(localCart).map(([code,x])=>[code,x.quantity])),
  promotion:localPromotion,cash:localCash,payment_method:localMethod,
 }),[localCart,localPromotion,localCash,localMethod]);
 const backup=useCallback(()=>parkLocal(username,localContents,Object.values(localCart)[0]?.product.tensp??""),
  [username,localContents,localCart]);
 useEffect(()=>{
  if(paymentRef||draft||submitting||shared.busy)return;
  function hide(event:PageTransitionEvent){
   if(!event.persisted)try{backup()}catch{/* Storage is unavailable during close. */}
  }
  window.addEventListener("pagehide",hide);
  return()=>window.removeEventListener("pagehide",hide);
 },[backup,draft,submitting,shared.busy,paymentRef]);
 function share(){
  setError("");
  if(member||checkingMember){setError("Hãy bỏ chọn hội viên trước khi ghép lại, rồi tra trên hóa đơn đã ghép.");return}
  void shared.start(localContents);
 }
 async function leave(){
  if(leaving)return;
  setLeaving(true);
  try{
   close(draft?await shared.leave():paymentRef?false:backup());
  }catch{
   if(window.confirm("Chưa thể xác nhận lưu bản nháp. Bạn vẫn muốn thoát?"))close(false);
   else setLeaving(false);
  }
 }
 const [voucherCamera,setVoucherCamera]=useState(false);
 useEffect(()=>{if(locked)setVoucherCamera(false)},[locked]);
 const paper=usePaperVoucher(promotion);
 const selectedPromotion=paper.offer??look?.promotions.find(p=>p.code===promotion);
 const grossLines=Object.values(cart).map(x=>lineCents(x.product.price,x.quantity));
 const grossCents=grossLines.reduce((sum,line)=>sum+line,0);
 const invalidPromotion=!!promotion&&!selectedPromotion;
 const missing=Math.max(0,Math.round(num(selectedPromotion?.minimum_subtotal)*100)-grossCents)/100;
 const rate=missing?0:num(selectedPromotion?.discount_rate);
 const {subtotal,discount,total}=invoiceTotals(grossLines,rate);
 const cashNum=parseCash(cash),change=Math.max(0,cashNum-total);
 function add(p:Product){
  const quantity=num(cart[p.masp]?.quantity)+1;
  if(locked || quantity>Math.min(p.stock,999999))return 0;
  setError("");
  if(draft)return shared.change({action:"add",code:p.masp}).then(next=>next?.items[p.masp]);
  setCart(old=>({...old,[p.masp]:{product:p,quantity}}));
  return quantity;
 }
 function qty(code:string,quantity:number){
  setError("");
  if(draft){void shared.change({action:"quantity",code,quantity,expected:cart[code].quantity});return}
  setCart(old=>({...old,[code]:{...old[code],quantity}}));
 }
 function removeCartLine(code:string){if(draft){qty(code,0);return}setCart(old=>{const next={...old};delete next[code];return next});setError("");}
 function validateCart():boolean{
  for(const [code,line] of Object.entries(cart)){
   const quantity=Number(line.quantity);
   if(!Number.isInteger(quantity)||quantity<1){
    setError("Số lượng sản phẩm "+code+" phải là số nguyên lớn hơn hoặc bằng 1.");
    return false;
   }
   if(quantity>line.product.stock){
    setError("Sản phẩm "+code+" không đủ tồn kho.");
    return false;
   }
  }
  return true;
 }
 async function submit(e:FormEvent){
  e.preventDefault();
  if(locked||shared.busy||checkingMember)return;
  setError("");
  if(!Object.keys(cart).length){setError("Hóa đơn chưa có sản phẩm.");return}
  if(!validateCart()||invalidPromotion||missing>0)return;
  if(transfer&&total<=0){setError("Chỉ chuyển khoản khi tổng thanh toán lớn hơn 0.");return}
  if(transfer&&!gateway&&!window.confirm("Bạn đã kiểm tra tài khoản cửa hàng và nhận đủ "+money(total)+" chuyển khoản?"))return;
  if(!transfer&&(!Number.isFinite(cashNum)||cashNum<total)){
   setError("Tiền khách đưa không hợp lệ hoặc chưa đủ thanh toán.");
   return;
  }
  setSaving(true);
  try{
   if(gateway)paymentWindow.prepare();
   const items=Object.entries(cart).map(([product_code,{product,quantity}])=>({
    product_code,quantity,expected_price:product.price,expected_vat:product.vat,
   }));
   const invoice={items,...(member?{customer_code:member.code}:{}),promotion_code:promotion||null,expected_discount_rate:rate,
    ...(transfer?{payment_method:method,transfer_confirmed:!gateway}:{cash:cashNum.toFixed(2)})};
   if(draft){
    const ref=await shared.save(invoice);
    if(ref)setLocalRef(ref);else paymentWindow.close();
    return;
   }
   const r=await apiRequest<CheckoutResult>("/api/v1/invoices",{method:"POST",body:JSON.stringify(invoice)});
   if(r.payment_ref!==undefined)setLocalRef(r.payment_ref);
   else saved(r.mahd);
  }catch(e){
   paymentWindow.close();
   setError(e instanceof Error?e.message:"Không thể tạo hóa đơn.");
  }finally{setSaving(false)}
 }
 return <section className="pos-page-shell invoice-pos-page" aria-label="Lập hóa đơn">
 <div className="pos-page-header">
  <div><h2>Lập hóa đơn bán hàng</h2><p>Tìm sản phẩm, thêm vào giỏ và hoàn tất thanh toán</p></div>
  <div className="invoice-share-actions">
   <button type="button" className="secondary-button" onClick={leave} disabled={leaving||(!shared.expired&&(saving||shared.busy))}><ArrowLeft size={16}/>Quay lại</button>
  </div>
 </div>
 {draft&&!shared.expired&&<DraftStatus draft={draft} connected={shared.connected} busy={shared.busy||saving||leaving}
  allow={()=>void shared.change("allow")} disconnect={()=>void shared.change("disconnect")}/>}
 {look&&!draft&&<div className="invoice-sharing">
  <MonitorSmartphone size={20}/><span>Chưa thể ghép thiết bị. Bạn vẫn có thể bán hàng trên máy này.</span>
  <button type="button" className="secondary-button" onClick={share} disabled={locked}>Thử ghép lại</button>
 </div>}
 {shared.error&&<div className="business-error" role="alert">{shared.error}</div>}
 <div className="pos-page-content">
 {loading?<div className="business-loading"><LoaderCircle className="spin" size={18}/>Đang tải dữ liệu...</div>:look&&<form className="business-form invoice-create-form pos-layout" onSubmit={submit}
  onKeyDown={event=>{
   // Hậu tố Enter từ đầu đọc không được tự lưu hóa đơn khi con trỏ ở ô tiền.
   if(event.key==="Enter" && event.target instanceof HTMLInputElement)event.preventDefault();
  }}>
 <section className="pos-main">
  <ProductPicker products={look.products} cart={cart} saving={locked||voucherCamera} add={add}/>
  <section className="pos-panel pos-cart-panel">
   <div className="pos-panel-heading"><div><h3>Giỏ hàng</h3><p>Điều chỉnh số lượng hoặc bỏ sản phẩm trước khi thanh toán</p></div><span className="pos-count">{Object.values(cart).reduce((n,x)=>n+num(x.quantity),0)} sản phẩm</span></div>
   <div className="table-card pos-cart-card"><div className="table-scroll"><table className="data-table invoice-cart-table"><thead><tr><th>Mã SP</th><th>Sản phẩm</th><th>Đơn giá (đã gồm VAT)</th><th>VAT</th><th>Số lượng</th><th>Thành tiền</th><th></th></tr></thead><tbody>
   {Object.entries(cart).map(([code,x])=><tr key={code}><td className="code-cell">{code}</td><td><div className="catalog-cart-product"><img src={productImage(x.product)} alt="" loading="lazy" onError={productImageFallback}/><span>{x.product.tensp}{productAttributes(x.product)&&<small>{productAttributes(x.product)}</small>}</span></div></td><td data-label="Đơn giá (đã gồm VAT)">{money(x.product.price)}</td><td data-label="VAT">{num(x.product.vat)}%</td>
    <td data-label="Số lượng"><QuantityInput key={draft?x.quantity:code} commitOnBlur={!!draft} label={"Số lượng "+code} value={x.quantity}
      max={Math.min(999999,x.product.stock)} disabled={locked} onChange={n=>qty(code,n)}/></td>
    <td data-label="Thành tiền">{money(lineCents(x.product.price,x.quantity)/100)}</td>
    <td className="line-remove"><button type="button" className="small-icon-button" disabled={locked} onClick={()=>removeCartLine(code)} aria-label={"Bỏ "+code} title="Bỏ"><X size={15}/></button></td></tr>)}
   {!Object.keys(cart).length&&<tr><td colSpan={7} className="empty-cell">Chưa có sản phẩm trong giỏ hàng.</td></tr>}</tbody></table></div></div>
  </section>
 </section>
 <aside className="pos-side">
  <section className="pos-panel pos-info-panel">
   <div className="pos-panel-heading"><div><h3>Thông tin hóa đơn</h3><p>Nhân viên, ca làm việc, hội viên và ưu đãi</p></div></div>
   <div className="pos-fields">
    <label>Nhân viên<input readOnly value={look.employee.tennv+" ("+(look.employee.manv||"Admin")+")"}/></label>
    <label>Ca làm việc<input readOnly value={look.active_shift?"Ca "+look.active_shift.soca+" · "+look.active_shift.ngaylam+" · "+look.active_shift.tgmo+"–"+look.active_shift.tgdong:"Tài khoản Admin – không giới hạn ca"}/></label>
    <CounterMemberField key={member?.code??"guest"} member={member} disabled={locked||shared.busy}
      choose={chooseMember} blockCheckout={setCheckingMember}/>
    <PromotionField camera={voucherCamera} setCamera={setVoucherCamera} promotions={look.promotions} value={promotion} grossCents={grossCents}
      disabled={locked} change={draft?shared.promotion.set:setPromotion}/>
    {invalidPromotion&&<small role="alert" className="business-error">{paper.error || (/^PHIEU-[A-Z0-9_-]{1,26}$/.test(promotion) ? "Đang tra phiếu…" : "Mã chưa hợp lệ tại quầy. Hãy kiểm tra hoặc xóa mã.")}</small>}
    {selectedPromotion&&<small>{selectedPromotion.name} · Giảm {num(selectedPromotion.discount_rate)}%</small>}
    {missing>0&&<small role="alert" className="business-error">Cần thêm {money(missing)} tiền hàng để dùng khuyến mãi. Xóa mã để tiếp tục với đơn hiện tại.</small>}
   </div>
  </section>
  <section className="pos-panel pos-checkout-panel">
   <div className="pos-panel-heading"><div><h3>Thanh toán</h3><p>Kiểm tra số tiền trước khi lưu hóa đơn</p></div></div>
   <div className="invoice-totals pos-totals">
    <div><span>Tiền hàng (đã gồm VAT)</span><strong>{money(subtotal)}</strong></div>
    <div><span>Giảm giá ({rate}%)</span><strong>− {money(discount)}</strong></div>
    <div className="invoice-grand-total"><span>Khách cần trả</span><strong>{money(total)}</strong></div>
   </div>
   <PaymentPicker method={method} mode={mode} disabled={locked||shared.busy} change={chooseMethod}/>
   {!transfer&&<><label className="pos-cash-field">Tiền khách đưa<input aria-label="Tiền khách đưa" disabled={locked} maxLength={40} value={cash} onChange={e=>(draft?shared.cash.set:setCash)(e.target.value)} inputMode="decimal" placeholder="Nhập số tiền khách đưa"/></label>
   <div className="pos-change-row"><span>Tiền thừa</span><strong>{money(change)}</strong></div></>}
   {error&&<div className="business-error pos-error" role="alert">{error}</div>}
   <div className="pos-actions">
    <button type="button" className="secondary-button" disabled={leaving||(!shared.expired&&(saving||shared.busy))} onClick={leave}>Đóng</button>
    <button className="primary-button" disabled={locked||shared.busy||checkingMember||invalidPromotion||missing>0||!Object.keys(cart).length}>
     {saving?"Đang xử lý…":gateway?"Thanh toán qua VNPAY":transfer?"Xác nhận đã nhận tiền":"Lưu hóa đơn"}
    </button>
   </div>
  </section>
 </aside>
 </form>}
 {error&&!look&&<div className="business-error" role="alert">{error}</div>}</div>
 {paymentRef&&<InvoicePayment key={paymentRef} reference={paymentRef} showPayment={paymentWindow.show} close={()=>void leave()}
  paid={code=>{if(draft)void shared.leave().catch(()=>{});saved(code)}}
  retry={async()=>{if(!draft||await shared.refresh())setLocalRef("")}}/>}
 </section>
}

function ReceiptHeader({header}:{header:Detail["header"]}) {
 const issued = new Date(header.ngaylap);
 const valid = !Number.isNaN(issued.getTime());
 return <>
  <header className="receipt-header">
   <h1>NHÀ SÁCH LẠC VIỆT</h1>
   <div>82 Hùng Vương, Thành phố Huế</div>
   <div>MST: 3301042457</div>
   <div>Website: nhasachlacviet.com.vn</div>
   <div>ĐT: 0931921628</div>
   <h2>PHIẾU TÍNH TIỀN</h2>
   {header.status !== 1 && <strong>HÓA ĐƠN ĐÃ HỦY</strong>}
  </header>
  <div className="receipt-meta">
   <div>Nhân viên: {header.tennv || header.manv || "Admin"}</div>
   <div className="receipt-meta-line">
    <span>Ngày: {valid ? issued.toLocaleDateString("vi-VN",{day:"2-digit",month:"2-digit",year:"numeric"}) : header.ngaylap}</span>
    {valid && <span>Giờ: {issued.toLocaleTimeString("vi-VN",{hourCycle:"h23",hour:"2-digit",minute:"2-digit",second:"2-digit"})}</span>}
   </div>
   <div className="receipt-meta-line">
    <span>Số HĐ: {header.mahd}</span>
    {header.soca != null && <span>Ca: {header.soca}</span>}
   </div>
   {header.customer_code&&<div>Hội viên {header.customer_code} · {header.customer_name}</div>}
   <div>Thanh toán: {paymentLabel(header)}</div>
   {header.transaction_no&&<div>Mã VNPAY: {header.transaction_no}</div>}
   {header.makm && <div>Khuyến mãi: {[header.makm,header.tenkm].filter(Boolean).join(" · ")} ({receiptMoney(header.discount_rate)}%)</div>}
  </div>
 </>
}

function InvoiceDetail({code,close,cancelled}:{code:string;close:()=>void;cancelled:()=>void}){
 const [data,setData]=useState<Detail|null>(null),[loading,setLoading]=useState(true),[error,setError]=useState(""),[busy,setBusy]=useState(false),[confirm,setConfirm]=useState(false),[previewOpen,setPreviewOpen]=useState(false);
 const load=useCallback(async()=>{setLoading(true);try{setData(await apiRequest<Detail>("/api/v1/invoices/"+encodeURIComponent(code)))}catch(e){setError(e instanceof Error?e.message:"Không thể tải chi tiết.")}finally{setLoading(false)}},[code]);
 useEffect(()=>{void load()},[load]);
 const grossLineCents=data?.items.map(item=>lineCents(item.price,item.quantity))||[];
 const rate=num(data?.header.discount_rate);
 const {subtotal,discount,total}=invoiceTotals(grossLineCents,rate);
 const change=num(data?.header.cash)-total;
 const lineDiscountCents=allocateLineDiscounts(grossLineCents,discount);
 async function cancel(){setBusy(true);setError("");try{await apiRequest("/api/v1/invoices/"+encodeURIComponent(code)+"/cancel",{method:"POST"});cancelled()}catch(e){setError(e instanceof Error?e.message:"Không thể hủy hóa đơn.")}finally{setBusy(false)}}
 return <>
 <ModalBackdrop onDismiss={busy ? undefined : close}><section className="business-modal business-modal-wide invoice-modal" role="dialog" aria-modal="true" aria-label={"Chi tiết hóa đơn "+code}>
 <header className="modal-header"><h2>Chi tiết hóa đơn {code}</h2><button className="icon-button no-print" onClick={close} aria-label="Đóng"><X size={19}/></button></header>
 {loading?<div className="business-loading"><LoaderCircle size={18} className="spin"/>Đang tải...</div>:data&&<div className="invoice-detail-content">
 <div className="invoice-info-grid"><div><span>Ngày lập</span><strong>{dateText(data.header.ngaylap)}</strong></div><div><span>Nhân viên</span><strong>{data.header.tennv||"Admin"} ({data.header.manv||"—"})</strong></div><div><span>Vai trò</span><strong>{data.header.vaitro||"—"}</strong></div><div><span>Ca làm việc</span><strong>{data.header.maca===null?"Không có ca":"Ca "+data.header.soca+" · Mã "+data.header.maca+" · "+(data.header.ngaylam||"")+" · "+(data.header.tgmo||"")+"–"+(data.header.tgdong||"")}</strong></div><div><span>Hình thức thanh toán</span><strong>{paymentLabel(data.header)}</strong></div>
 {data.header.customer_code&&<div><span>Hội viên</span><strong>{data.header.customer_name} · {data.header.customer_code}</strong></div>}
 {data.header.transaction_no&&<div><span>Mã giao dịch VNPAY</span><strong>{data.header.transaction_no}</strong></div>}
 <div><span>Trạng thái</span><strong>{data.header.status===1?"Đã thanh toán":"Đã hủy"}</strong></div>{data.header.makm&&<div><span>Khuyến mãi</span><strong>{[data.header.makm,data.header.tenkm].filter(Boolean).join(" · ")} ({rate}%)</strong></div>}</div>
 <div className="table-card"><div className="table-scroll"><table className="data-table invoice-detail-table"><thead><tr><th>Mã SP</th><th>Sản phẩm</th><th>ĐVT</th><th>Đơn giá (đã gồm VAT)</th><th>VAT</th><th>Số lượng</th><th>Thành tiền</th></tr></thead><tbody>{data.items.map(x=><tr key={x.masp}><td className="code-cell">{x.masp}</td><td><div className="catalog-cart-product"><img src={x.image_url||("/assets/products/"+encodeURIComponent(x.masp)+".webp")} alt="" loading="lazy" onError={productImageFallback}/><span>{x.tensp}{detailAttributes(x)&&<small>{detailAttributes(x)}</small>}</span></div></td><td>{x.dvt||"—"}</td><td>{money(x.price)}</td><td>{num(x.vat)}%</td><td>{x.quantity}</td><td>{money(num(x.price)*x.quantity)}</td></tr>)}{!data.items.length&&<tr><td colSpan={7} className="empty-cell">Không có chi tiết hóa đơn.</td></tr>}</tbody></table></div></div>
 <div className="invoice-totals"><div><span>Tiền hàng (đã gồm VAT)</span><strong>{money(subtotal)}</strong></div><div><span>Giảm giá</span><strong>− {money(discount)}</strong></div><div className="invoice-grand-total"><span>Tổng thanh toán</span><strong>{money(total)}</strong></div>{data.header.payment_method!=="CHUYEN_KHOAN"&&<><div><span>Tiền khách đưa</span><strong>{money(data.header.cash)}</strong></div><div><span>Tiền thừa</span><strong>{money(change)}</strong></div></>}</div>
 </div>}
 {error&&<div className="business-error" role="alert">{error}</div>}{data&&<div className="modal-actions no-print">{data.permissions.can_cancel&&<button className="danger-button" onClick={()=>setConfirm(true)}><Ban size={15}/>Hủy hóa đơn</button>}<button className="secondary-button" onClick={()=>setPreviewOpen(true)}><Printer size={15}/>Xem trước hóa đơn</button><button className="secondary-button" onClick={close}>Đóng</button></div>}


 </section>
 </ModalBackdrop>
 {previewOpen&&data&&!loading&&createPortal(<ModalBackdrop className="invoice-preview-backdrop" onDismiss={()=>setPreviewOpen(false)}>
  <section className="invoice-preview-dialog" role="dialog" aria-modal="true" aria-label="Xem trước hóa đơn">
   <header className="invoice-preview-header">
    <div><h2>Xem trước hóa đơn</h2><p>Khổ giấy nhiệt 80mm · Kiểm tra nội dung trước khi in</p></div>
    <button type="button" className="icon-button" aria-label="Đóng xem trước" onClick={()=>setPreviewOpen(false)}><X size={18}/></button>
   </header>
   <div className="invoice-preview-scroll">
    <article className="invoice-print-receipt invoice-preview-paper" aria-label={"Bản in hóa đơn 80mm "+code}>
  <ReceiptHeader header={data.header}/>
  <table className="receipt-items">
   <thead><tr><th>Mã hàng</th><th>Đơn giá</th><th>SL</th><th>Thành tiền</th></tr></thead>
    {data.items.map((item,index)=>{
     const gross=(grossLineCents[index]||0)/100;
     const lineDiscount=(lineDiscountCents[index]||0)/100;
     return <tbody key={item.masp}>
      <tr><td colSpan={4} className="receipt-product-name"><strong>{item.tensp}</strong>{item.dvt && " · "+item.dvt}</td></tr>
      <tr>
       <td>{item.barcode || item.isbn || item.masp}</td>
       <td>{receiptMoney(item.price)}</td>
       <td>{item.quantity}</td>
       <td>{receiptMoney(gross-lineDiscount)}</td>
      </tr>
      {lineDiscount > 0 && <tr><td colSpan={4}>Đã giảm {receiptMoney(lineDiscount)}</td></tr>}
     </tbody>;
    })}
    {!data.items.length && <tbody><tr><td colSpan={4}>Không có sản phẩm</td></tr></tbody>}
  </table>
   <table className="receipt-summary">
    <tbody>
     <tr><td>Tiền hàng ({data.items.reduce((n,item)=>n+item.quantity,0)} sản phẩm):</td><td>{receiptMoney(subtotal)}</td></tr>
     <tr><td>Giảm giá:</td><td>{receiptMoney(discount)}</td></tr>
     <tr className="receipt-total"><td>Tổng cộng:</td><td>{receiptMoney(total)}</td></tr>
     <tr><td colSpan={2}>Đã bao gồm thuế GTGT</td></tr>
     {data.header.payment_method!=="CHUYEN_KHOAN"&&<><tr><td>Tiền khách đưa:</td><td>{receiptMoney(data.header.cash)}</td></tr>
     <tr><td>Tiền trả khách:</td><td>{receiptMoney(change)}</td></tr></>}
    </tbody>
   </table>
  <footer className="receipt-footer">
   <div>Giờ mở cửa từ 7h00 đến 22h00</div>
   <strong>Cảm ơn Quý khách và hẹn gặp lại!</strong>
   <div>Vui lòng kiểm tra tiền và hàng trước khi rời quầy.</div>
  </footer>
 </article>
   </div>
   <footer className="invoice-preview-actions">
    <button type="button" className="secondary-button" onClick={()=>setPreviewOpen(false)}>Quay lại</button>
    <button type="button" className="primary-button" onClick={()=>window.print()}><Printer size={15}/>In hóa đơn</button>
   </footer>
  </section>
 </ModalBackdrop>,document.body)}
  {confirm&&<div className="modal-backdrop confirm-overlay"><section className="business-modal" role="dialog" aria-modal="true" aria-label="Xác nhận hủy hóa đơn"><header className="modal-header"><h2>Xác nhận hủy hóa đơn</h2><button className="icon-button" onClick={()=>setConfirm(false)}><X size={18}/></button></header><div className="confirm-content"><p>Bạn có chắc muốn hủy hóa đơn <strong>{code}</strong>?</p><p>SQL Server sẽ kiểm tra phiếu đổi trả và hoàn tồn kho trong cùng giao dịch.</p>{data?.header.payment_method==="CHUYEN_KHOAN"&&<p><strong>Hủy hóa đơn không tự hoàn tiền chuyển khoản. Cần đối soát và hoàn tiền cho khách riêng.</strong></p>}<div className="modal-actions"><button className="secondary-button" onClick={()=>setConfirm(false)} disabled={busy}>Không</button><button className="danger-button" onClick={()=>void cancel()} disabled={busy}>{busy?"Đang xử lý...":"Xác nhận hủy"}</button></div></div></section></div>}
 </>
}

export function InvoicesPage({username}:{username:string}){
 const [recovering,setRecovering]=useState(false);
 const [payment,setPayment]=useState("");
 const [local,setLocal]=useState<LocalCart|null>(null);
 function resume(connection:Connection|null,cart:LocalCart|null){
  setInitial(connection);
  setLocal(cart);
  setRecovering(false);
  setError("");
  setNotice("");
  setCreating(true);
 }
 const [opening,setOpening]=useState<"create"|"join"|null>(null);
 const [choices,setChoices]=useState<Choice[]>([]);
 const [initial,setInitial]=useState<Connection|null>(null);
 async function openDraft(mode:"create"|"join",selection?:string){
  if(opening)return;
  setOpening(mode);
  setError("");
  setNotice("");
  try{
   // Start only on the button click. StrictMode can mount the form twice.
   const result=mode==="create"?await startInvoice():await joinInvoice(selection);
   if("choices" in result){setChoices(result.choices);return}
   setChoices([]);
   setInitial(result);
   setCreating(true);
  }catch(e){
   setChoices([]);
   const issue=e as Error & {status?:number};
   if(mode==="create" && (issue.status===429||issue.status===404||!issue.status||issue.status>=500)){
    // Only fall back before entering a draft. Never fork a shared checkout.
    setInitial(null);
    setCreating(true);
   }else setError(issue.message);
  }finally{setOpening(null)}
 }
 function closeDraft(parked=false){
  setCreating(false);
  setInitial(null);
  setLocal(null);
  if(!parked)refresh();
  if(parked)setNotice("Đã lưu bản nháp. Chọn Bản nháp để mở lại.");
 }
 const [error,setError]=useState(""),[creating,setCreating]=useState(false),[selected,setSelected]=useState(""),[notice,setNotice]=useState("");
 const {data,loading,keyword,setKeyword,dates,appliedFilters,search,clear,refresh}=useDocumentList<{
  items:Invoice[]; open_payments?:Payment[]; permissions:{can_create:boolean};
 }>("invoices",setError);
 const items=data?.items??[],payments=data?.open_payments??[],canCreate=data?.permissions.can_create;
 const [sortKey,setSortKey]=usePersistentState<keyof Invoice>("bookhub.pageState.invoices.sortKey","ngaylap"),[direction,setDirection]=usePersistentState<Direction>("bookhub.pageState.invoices.direction","desc");
 const sorted=useMemo(()=>[...items].sort((a,b)=>{const x=a[sortKey],y=b[sortKey];const n=typeof x==="number"&&typeof y==="number"?x-y:new Intl.Collator("vi",{numeric:true,sensitivity:"base"}).compare(String(x??""),String(y??""));return n*(direction==="asc"?1:-1)}),[items,sortKey,direction]);
 const pages = usePagedRows(sorted, [appliedFilters,sortKey,direction]);
 function sort(key:keyof Invoice){if(sortKey===key)setDirection(x=>x==="asc"?"desc":"asc");else{setSortKey(key);setDirection("asc")}}
 function saved(code:string){
  setPayment("");
  closeDraft();
  setNotice("Đã tạo hóa đơn "+code+".");
  setSelected(code);
 }
 return <section className="business-page">{creating?<CreateInvoice username={username} local={local} initial={initial} close={closeDraft} saved={saved}/>:<><div className="business-toolbar"><p className="business-description">Quản lý hóa đơn bán hàng. Giá bán, VAT, khuyến mãi, ca làm việc và tồn kho được SQL Server xác nhận lại khi lưu.</p><div className="toolbar-actions">{canCreate&&<>
 <button className="primary-button action-button" disabled={!!opening} onClick={()=>void openDraft("create")}><Plus size={16}/>{opening==="create"?"Đang mở…":"Tạo hóa đơn"}</button>
 <button className="secondary-button action-button" disabled={!!opening} onClick={()=>void openDraft("join")}><Link2 size={16}/>{opening==="join"?"Đang ghép…":"Ghép thiết bị"}</button>
 <button className="secondary-button action-button" disabled={!!opening} onClick={()=>setRecovering(true)}><FileClock size={16}/>Bản nháp</button>
 </>}<button className="secondary-button action-button" onClick={refresh}><RefreshCw size={15}/>Làm mới</button></div></div>
 {payments.length>0&&<div className="pos-open-payments">{payments.map(p=>
  <button key={p.reference} type="button" className={p.status==="CAN_DOI_SOAT"?"danger-button":"secondary-button"} onClick={()=>setPayment(p.reference)}>
   VNPAY · {p.status==="CAN_DOI_SOAT"?"Cần đối soát":"Chờ thanh toán"} · {money(p.amount)} · {p.username} · {p.reference.slice(-6)}
  </button>)}</div>}
 {payment&&<InvoicePayment reference={payment} paid={saved} close={()=>{setPayment("");refresh()}}/>}
 <form className="search-bar invoice-search-bar" onSubmit={search}><div className="search-input-wrap"><Search size={17}/><input value={keyword} onChange={e=>setKeyword(e.target.value)} placeholder="Tìm hóa đơn, mã VNPAY, nhân viên, ca, khuyến mãi hoặc sản phẩm..."/></div>
  <DocumentDateFields dates={dates} className="invoice-quick-filter"/>
  <button className="secondary-button">Tìm kiếm</button>
  <button type="button" className="text-button" onClick={clear}>Xóa lọc</button>
 </form>
 {error&&<div className="business-error" role="alert">{error}</div>}{notice&&<div className="inline-notice" role="status">{notice}<button type="button" onClick={()=>setNotice("")} aria-label="Đóng thông báo"><X size={14}/></button></div>}
 <div className="table-card"><Pagination {...pages.pagination}>{loading?<div className="business-loading"><LoaderCircle size={19} className="spin"/>Đang tải dữ liệu...</div>:<div className="table-scroll"><table className="data-table invoice-list-table"><thead><tr>
 <th><Sort label="Mã hóa đơn" active={sortKey==="mahd"} direction={direction} onClick={()=>sort("mahd")}/></th><th><Sort label="Ngày lập" active={sortKey==="ngaylap"} direction={direction} onClick={()=>sort("ngaylap")}/></th><th><Sort label="Nhân viên" active={sortKey==="tennv"} direction={direction} onClick={()=>sort("tennv")}/></th><th><Sort label="Mã ca" active={sortKey==="maca"} direction={direction} onClick={()=>sort("maca")}/></th><th><Sort label="Số ca" active={sortKey==="soca"} direction={direction} onClick={()=>sort("soca")}/></th><th><Sort label="Tổng thanh toán" active={sortKey==="total"} direction={direction} onClick={()=>sort("total")}/></th><th><Sort label="Thanh toán" active={sortKey==="payment_method"} direction={direction} onClick={()=>sort("payment_method")}/></th><th><Sort label="Tiền khách đưa" active={sortKey==="cash"} direction={direction} onClick={()=>sort("cash")}/></th><th><Sort label="Trạng thái" active={sortKey==="status"} direction={direction} onClick={()=>sort("status")}/></th></tr></thead><tbody>
 {pages.visible.map(x=><tr key={x.mahd} onClick={()=>setSelected(x.mahd)} className="interactive-row"><td className="code-cell"><button className="table-link" onClick={event=>{event.stopPropagation();setSelected(x.mahd);}}>{x.mahd}</button></td><td>{dateText(x.ngaylap)}</td><td>{x.tennv||"Admin"} ({x.manv||"—"})</td><td>{x.maca??"—"}</td><td>{x.soca??"—"}</td><td>{money(x.total)}</td><td>{paymentLabel(x)}</td><td>{x.payment_method==="CHUYEN_KHOAN"?"—":money(x.cash)}</td><td><span className={"supplier-status "+(x.status===1?"supplier-status-active":"supplier-status-inactive")}>{x.status===1?"Đã thanh toán":"Đã hủy"}</span></td></tr>)}
 {!sorted.length&&<tr><td colSpan={9} className="empty-cell">Không có hóa đơn phù hợp.</td></tr>}</tbody></table></div>}</Pagination><footer className="table-footer">Tổng số hóa đơn: {items.length}</footer></div>
 
 {recovering&&<InvoiceRecovery username={username} close={()=>setRecovering(false)} resume={resume}/>}
 {choices.length>0&&<ChooseDraft choices={choices} join={id=>void openDraft("join",id)} close={()=>setChoices([])} busy={!!opening}/>}
 {selected&&<InvoiceDetail code={selected} close={()=>setSelected("")} cancelled={()=>{setSelected("");setNotice("Đã hủy hóa đơn "+selected+" và hoàn tồn kho.");refresh()}}/>}
 </>}</section>
}
