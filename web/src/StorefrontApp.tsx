import { MoneyInput } from "./MoneyInput";
import { parseVietnamDate, vietnamIso, vietnamTimeOptions } from "./vietnamDates";
import { MemberCard, type Membership } from "./MemberCard";
import { productDiscount } from "./productDiscount";
import { Description, descriptionExcerpt } from "./Description";
import { returnStatuses, returnEvents, isReturning } from "./returnStatus";
import { ShopHomeBanner } from "./ShopHomeBanner";
import { Cover, ShopBookVote } from "./ShopBookVote";
import { VoucherShelf, usePublicVouchers, type VoucherQuote } from "./VoucherShelf";
import { QuantityInput } from "./QuantityInput";
import { PasswordField } from "./PasswordField";
import { useLatestRequest } from "./useLatestRequest";
import { imageSource, refreshCovers, useProductImageRevision } from "./productImages";
import { useEffect, useRef, useState, type FormEvent, type ReactNode, type SyntheticEvent } from "react";
import { SupportChat } from "./SupportChat";
import { canSelfShip, ReturnHistory, SelfShipmentForm, type Returns } from "./OrderSupport";
import { BookstoreBrand } from "./BookstoreBrand";
import { apiErrorMessage } from "./api";
import { checkoutKey, clearCheckoutKey } from "./checkoutRetry";
import {
  AlarmClock, ArrowLeft, ArrowRight, BookOpen, Check, ChevronDown, ChevronLeft, ChevronRight, CreditCard,
  ClipboardList, Home, LogOut, MapPin, Package, Pencil,
  Plus, Search, ShieldCheck, ShoppingBag, ShoppingCart, Trash2, RefreshCw,
  SlidersHorizontal, Store, TrendingUp, Flame, Trophy, Truck, UserRound, X, Zap,
} from "lucide-react";

type Flash = {offer_scope?:"direct"|"flash";makm?:string;original_price?:number|string;flash_rate?:number|string;flash_end?:string};
type Highlights = {trending?:boolean; best_seller?:boolean};
type Product = Flash & Highlights & {
  product_code:string; name:string; url:string; description:string|null;
  price:number|string; vat:number|string; stock_quantity:number; image_url:string|null;
  publisher:string|null; authors:string|null; unit:string|null; product_type:string|null;
  brand:string|null; brand_origin:string|null; manufactured_at:string|null;
  isbn?:string|null; publication_year?:number|null; genre_names?:string|null;
  category_name?:string|null; flash_sold?:number; group_flash?:boolean; group_size?:number; max_price?:number|string;
};
type Variant = Flash & Pick<Product,"name"|"product_code"|"url"|"price"|"stock_quantity"|"image_url"> & {is_book:boolean};

function variantLabel(name:string, group:string){
  // Compare whole words, but slice the original so accents and volume numbers survive.
  const words=(text:string)=>Array.from(text.matchAll(/[\p{L}\p{M}\p{N}]+/gu), match=>({
    key:match[0].normalize("NFKD").toLowerCase().replace(/\p{M}/gu,"").replace(/đ/g,"d"),
    start:match.index, end:match.index+match[0].length,
  }));
  const title=words(name), series=words(group);
  if(!series.length)return name;
  const start=title.findIndex((_,i)=>series.every((word,j)=>title[i+j]?.key===word.key));
  if(start<0||title.length===series.length)return name;
  const end=start+series.length;
  const before=start ? name.slice(0,title[start].start).replace(/[\s\p{Pd}\p{Ps}\p{Pi}:|·•/,._]+$/u,"") : "";
  const after=end<title.length ? name.slice(title[end-1].end).replace(/^[\s\p{Pd}\p{Pe}\p{Pf}:|·•/,._!?]+/u,"") : "";
  return [before,after].filter(Boolean).join(" ")||name;
}

type ProductDetail = Omit<Product,"authors"> & {
  group?:{name:string;description:string|null;items:Variant[]}|null;
  isbn:string|null; publication_year:number|null;
  authors:string[]; genres:string[]; images:{url:string;alt:string|null;is_primary:boolean}[];
};
type CartItem = Flash & {
  product_code:string; name:string; url:string; unit_price:number|string;
  quantity:number; image_url:string|null; available_quantity:number; line_total:number|string;
  isbn?:string|null; publication_year?:number|null; publisher?:string|null;
  authors?:string|null; genre_names?:string|null; brand?:string|null;
  brand_origin?:string|null; manufactured_at?:string|null;
   description?:string|null;
};
class GhnPreviewOffered extends Error {
  constructor(message:string, readonly ticket:string){super(message);}
}
type GhnQuote = VoucherQuote & {shipping_method?:"GHN"|"INTERNAL";max_discount?:number;quote:string;total:number;weight:number};
type FeeResult = {key:string;quote?:GhnQuote;offer?:GhnPreviewOffered;error?:string};
type Cart = {ghn_available:boolean;internal_shipping_fee?:number;cart_id:number;revision:string;items:CartItem[];subtotal:number|string;item_count:number};

function LineTotal({item,discount,estimated}:{item:CartItem;discount?:number;estimated:boolean}) {
  if (!discount) return <strong>{money(item.line_total)}</strong>;
  return <span className="line-discount">
    <del>{money(item.line_total)}</del>
    <strong>{money(Number(item.line_total)-discount)}</strong>
    <small>{estimated?"Dự kiến giảm ":"Giảm "}{money(discount)}</small>
  </span>;
}

function flashSaving(cart:Cart) {
  return cart.items.reduce((sum,item)=>sum+(Number(item.original_price??item.unit_price)-Number(item.unit_price))*item.quantity,0);
}

function FlashLabel({item,full=false}:{item:Flash & {price?:number|string;unit_price?:number|string};full?:boolean}) {
  if(!item.makm)return null;
  const percent=productDiscount(item);
  const flash=item.offer_scope==="flash"||(!item.offer_scope&&!!item.flash_rate);
  return <span className={flash?"shop-flash-price":"shop-flash-price product-discount"}>
    {Number(item.original_price)>0&&<del>{money(item.original_price)}</del>}
    {flash?<span>Flash Sale{percent&&" −"+percent}</span>:percent&&<span>Giảm {percent}</span>}
    {full&&<small>{item.makm}{item.flash_end&&" · Đến "+dateTime(item.flash_end)+" (giờ Việt Nam)"}</small>}
  </span>;
}

function CheckoutBreakdown({cart,quote,quoting}:{cart:Cart;quote:GhnQuote|null;quoting:boolean}){
  const saved=flashSaving(cart);
  const rates=new Set(cart.items.map(productDiscount));
  const rate=rates.size===1?rates.values().next().value:null;
  return <div className="checkout-total-breakdown">
      {saved>0&&<div className="voucher-saving"><span>{rate?"Giảm "+rate+" trên sản phẩm":"Tổng giảm giá sản phẩm"}</span><b>{money(saved)}</b></div>}
      <div><span>Tổng tiền hàng ({cart.item_count} sản phẩm)</span><b>{money(cart.subtotal)}</b></div>
      {!!quote?.discount&&<div className="voucher-saving"><span>Giảm tiền hàng · {quote.voucher_code}</span><b>−{money(quote.discount)}</b></div>}
      <div><span>Phí vận chuyển</span><b>{quote?money(quote.shipping_fee+(quote.shipping_discount||0)):quoting?"Đang tính…":"Chưa có báo giá"}</b></div>
      {!!quote?.shipping_discount&&<div className="voucher-saving"><span>Giảm phí giao · {quote.voucher_code}</span><b>−{money(quote.shipping_discount)}</b></div>}
    </div>;
}

function cartItemAttributes(item:CartItem):string {
  return [
    item.isbn?("ISBN "+item.isbn):null,
    item.publication_year?("Năm XB "+item.publication_year):null,
    item.publisher,
    item.authors,
    item.genre_names,
    item.brand,
    item.brand_origin,
    item.manufactured_at?("Ngày SX "+productionDate(item.manufactured_at)):null,
  ].filter(Boolean).join(" · ");
}

function orderItemAttributes(item:OrderDetail["items"][number]):string {
  return [
    item.isbn?("ISBN "+item.isbn):null,
    item.publication_year?("Năm XB "+item.publication_year):null,
    item.publisher,item.authors,item.genre_names,item.brand,item.brand_origin,
    item.manufactured_at?("Ngày SX "+productionDate(item.manufactured_at)):null,
  ].filter(Boolean).join(" · ");
}
type Customer = {membership?:Membership;customer_code:string;full_name:string;email:string;phone:string|null};
type Genre = {code:string;name:string};
type ProductTypeOption = {code:"book"|"other";name:string};
type CatalogChoices = {categories:Genre[];publishers:Genre[];brands:Genre[];origins:Genre[]};
const extraFields = ["category", "publisher_code", "brand_code", "min_price", "max_price", "author", "publisher", "brand", "year", "year_from", "in_stock", "flash_only", "trending", "best_seller", "origin", "min_discount"] as const;
type CatalogFilters = {productType:ProductTypeOption["code"]|"";genre:string} & Partial<Record<typeof extraFields[number],string>>;
function addFilters(params:URLSearchParams,filters:CatalogFilters){
  for(const key of extraFields) if(filters[key]?.trim()) params.set(key,filters[key]!.trim());
}
type Address = {
  address_id:number;full_name:string;phone:string;province:string;commune:string;
  province_id:number|null;ward_id:number|null;requires_update:boolean;
  address_detail:string;is_default:boolean;
};
type AddressForm = {
  full_name:string;phone:string;
  address_detail:string;is_default:boolean;
};
type GhnRegion = {_id:number;name:string};
type GhnSelection = {province:number|null;ward:number|null};
const emptyLocation:GhnSelection={province:null,ward:null};
function savedLocation(address:Address):GhnSelection{
  return address.requires_update?emptyLocation:{province:address.province_id,ward:address.ward_id};
}
type FormFeedback = {type:"success"|"error";message:string};
type PurchaseChannel = "all"|"online"|"pos";
type OrderSummary = {
  channel:Exclude<PurchaseChannel,"all">;
  subtotal?:number|string;discount?:number|string;refund?:number|string;
  order_code:string;created_at:string;status:string;payment_status:string;
  total:number|string;line_count:number;payment_method:string|null;
  carrier:string|null;tracking_code:string|null;tracking_url:string|null;
  shipment_status:string|null;ghn_status?:string|null;
  items:Pick<OrderDetail["items"][number],"product_code"|"name"|"quantity"|"unit_price"|"line_total"|
    "image_url"|"publisher"|"publication_year"|"brand">[];
};
type PaymentStatus = {
  transaction_ref:number;
  order_code:string;
  status:"success"|"failed"|"processing"|"refunded"|"expired";
  payment_status:string;
};
type OrderDetail = {
  returns?:Returns|null;
  order_code:string;created_at:string;status:string;payment_status:string;
  subtotal:number|string;discount:number|string;shipping_discount?:number|string;shipping_fee:number|string;total:number|string;
  voucher_code?:string|null;
  receiver:{
    name:string;phone:string;province:string;ward:string;address:string;
    province_id:number;ward_id:number;
  };
  note:string|null;payment_method:string|null;cancellation_reason?:string|null;
  items:(Flash & {product_code:string;name:string;unit_price:number|string;vat:number|string;
    quantity:number;line_total:number|string;image_url?:string|null;isbn?:string|null;
    discount?:number|string;
    publication_year?:number|null;publisher?:string|null;authors?:string|null;
    genre_names?:string|null;brand?:string|null;brand_origin?:string|null;
    manufactured_at?:string|null;description?:string|null})[];
  status_history:{previous_status:string|null;status:string;source:string;
    updated_by:string|null;note:string|null;created_at:string}[];
  tracking:null|{ghn_status?:string|null;carrier:string;tracking_code:string|null;tracking_url:string|null;
    status:string;delivered_at:string|null;
    history:{status:string;description:string|null;location:string|null;created_at:string}[]};
};

const API="/api/v1/storefront";
const PAGE_SIZE=24;
const ORDER_PAGE_SIZE=20;
const localProductImageUrl=(productCode:string)=>`/assets/products/${encodeURIComponent(productCode)}.webp`;
const productImageUrl=(productCode:string,imageUrl?:string|null)=>
  imageUrl?.trim()||localProductImageUrl(productCode);
const handleProductImageError=(event:SyntheticEvent<HTMLImageElement>)=>{
  const placeholder="/assets/products/placeholder.svg";
  if(event.currentTarget.getAttribute("src")!==placeholder)event.currentTarget.src=placeholder;
};
const orderStatusOptions=[
  ["CHO_XAC_NHAN","Chờ xác nhận"],
  ["DA_XAC_NHAN","Đã xác nhận"],
  ["DANG_CHUAN_BI","Đang chuẩn bị"],
  ["DANG_GIAO","Đang giao"],
  ["DA_GIAO","Đã giao"],
  ["DA_HUY","Đã hủy"],
  ["YEU_CAU_HOAN_TRA","Chờ kiểm nhận hàng hoàn"],
  ["DA_HOAN_TAT","Hoàn tất"],
  ...Object.entries(returnStatuses),
] as const;
const counterStatuses:Record<string,string>={
  DA_THANH_TOAN:"Đã thanh toán",DA_DOI:"Đã đổi hàng",HOAN_MOT_PHAN:"Đã hoàn một phần",
};
const counterStatusOptions=[...Object.entries(counterStatuses),["DA_HOAN_TIEN","Đã hoàn tiền"],["DA_HUY","Đã hủy"]];
const historyStatuses={
  all:[...orderStatusOptions,...Object.entries(counterStatuses)],online:orderStatusOptions,pos:counterStatusOptions,
};
const emptyAddress:AddressForm={
  full_name:"",phone:"",
  address_detail:"",is_default:false,
};
const money=(v:number|string|null|undefined)=>new Intl.NumberFormat("vi-VN",{style:"currency",currency:"VND",maximumFractionDigits:0}).format(Number(v||0));
const productionDate=(v:string)=>v.slice(0,10).split("-").reverse().join("/");
const dateTime=(v:string|null|undefined)=>{
  if(!v)return "Đang cập nhật";
  const d=parseVietnamDate(v);
  return Number.isNaN(d.getTime())?String(v):new Intl.DateTimeFormat("vi-VN",{...vietnamTimeOptions,dateStyle:"medium",timeStyle:"short"}).format(d);
};
const labels:Record<string,string>={
  ...returnEvents, ...returnStatuses, ...counterStatuses,
  CHO_XAC_NHAN:"Chờ xác nhận",DA_XAC_NHAN:"Đã xác nhận",DANG_CHUAN_BI:"Đang chuẩn bị",
  DANG_GIAO:"Đang giao",DA_GIAO:"Đã giao",DA_HUY:"Đã hủy",YEU_CAU_HOAN_TRA:"Chờ kiểm nhận hàng hoàn",
  DA_HOAN_TAT:"Hoàn tất",CHUA_THANH_TOAN:"Chưa thanh toán",CHO_THANH_TOAN:"Chờ thanh toán",
  THANH_CONG:"Đã thanh toán",THAT_BAI:"Thanh toán thất bại",HET_HAN:"Đã hết hạn",CHO_HOAN_TIEN:"Chờ hoàn tiền",
  DA_HOAN_TIEN:"Đã hoàn tiền",COD_CHO_THU:"Thu tiền khi nhận hàng",COD_DA_THU:"Đã thu tiền",
  CHO_LAY_HANG:"Chờ lấy hàng",DA_LAY_HANG:"Đã lấy hàng thành công",DANG_LUU_KHO:"Đang lưu kho",
  GIAO_THANH_CONG:"Giao thành công",GIAO_THAT_BAI:"Giao chưa thành công",DA_HOAN_VE:"Đã hoàn về",
};
const statusLabel=(v:string)=>labels[v]||v.replace(/_/g," ");
const paymentLabel=(order:OrderSummary|OrderDetail)=>
  order.status==="DA_HUY"&&order.payment_method==="COD"&&order.payment_status==="THAT_BAI"
    ?"Không thu COD":statusLabel(order.payment_status);
const shipmentLabel=(status:string,ghnStatus?:string|null)=>
  status==="DA_HOAN_VE"&&ghnStatus==="cancel"?"Đã hủy vận đơn":statusLabel(status);
// The order enters DANG_GIAO at pickup, before the parcel is out for delivery.
const inTransitSteps=new Set(["DA_LAY_HANG","DANG_LUU_KHO","DANG_GIAO","GIAO_THAT_BAI"]);
function customerOrderStatus(order:OrderSummary|OrderDetail){
  const step="tracking" in order?order.tracking?.status:order.shipment_status;
  return order.status==="DANG_GIAO"&&step&&inTransitSteps.has(step)?step:order.status;
}
const timelineDateTime=(v:string|null|undefined)=>{
  if(!v)return "Đang cập nhật";
  const d=parseVietnamDate(v);
  return Number.isNaN(d.getTime())?String(v):
    new Intl.DateTimeFormat("vi-VN",{...vietnamTimeOptions,hour:"2-digit",minute:"2-digit",day:"2-digit",month:"2-digit",year:"numeric"}).format(d).replace(/\//g,"-");
};
const cookie=(name:string)=>{
  const prefix=encodeURIComponent(name)+"=";
  const item=document.cookie.split(";").map(x=>x.trim()).find(x=>x.startsWith(prefix));
  return item?decodeURIComponent(item.slice(prefix.length)):"";
};
async function api<T>(path:string,init:RequestInit={}):Promise<T>{
  const method=(init.method||"GET").toUpperCase();
  const headers=new Headers(init.headers);
  if(init.body&&!headers.has("Content-Type"))headers.set("Content-Type","application/json");
  if(!["GET","HEAD","OPTIONS"].includes(method)){
    const token=cookie("bookstore_store_csrf");
    if(token)headers.set("X-CSRF-Token",token);
  }
  let response:Response;
  try{
    response=await fetch(API+path,{...init,method,headers,credentials:"include"});
  }catch{
    throw new Error("Không thể kết nối máy chủ cửa hàng. Vui lòng kiểm tra kết nối mạng và thử lại.");
  }
  const payload=await response.json().catch(()=>null) as unknown;
  if(!response.ok){
    if(response.status===422&&path==="/shipping/ghn/quote"){
      const detail=(payload as {detail?:{message?:string;preview_ticket?:string}}|null)?.detail;
      if(typeof detail?.message==="string"&&typeof detail.preview_ticket==="string"){
        throw new GhnPreviewOffered(detail.message,detail.preview_ticket);
      }
    }
    const error=new Error(apiErrorMessage(payload,response.status)) as Error&{status?:number};
    error.status=response.status;
    throw error;
  }
  return (payload??{}) as T;
}
function go(path:string){window.location.assign(path);}
function Field({
  label,value,onChange,required=false,type="text",wide=false,placeholder="",minLength,autoComplete,
}:{
  label:string;value:string;onChange:(v:string)=>void;required?:boolean;
  type?:string;wide?:boolean;placeholder?:string;minLength?:number;
  autoComplete?:"current-password"|"new-password";
}){
  const caption=<span>{label}{required&&<i> *</i>}</span>;
  if(type==="password") return <PasswordField className="field" label={caption} value={value}
    onChange={onChange} minLength={minLength} placeholder={placeholder} autoComplete={autoComplete ?? "new-password"}/>;
  return <label className={wide?"field field-wide":"field"}>
    {caption}
    <input type={type} value={value} required={required} placeholder={placeholder}
      minLength={minLength}
      onChange={e=>onChange(e.target.value)}
      maxLength={type==="email"?254:255}/>
  </label>;
}
// Other tabs send only a notification. Fetch the cart with our own session.
function cartChannel(){
  try{return new BroadcastChannel("bookhub.cart");}
  catch{return null;} // Storage may be unavailable. Also recheck when the tab becomes visible.
}
function notifyCartChanged(){
  const channel=cartChannel();
  channel?.postMessage("changed");
  channel?.close();
}

function useCheckoutCartRefresh(enabled:boolean,cartId:number|undefined,setCart:(cart:Cart)=>void){
  const [checking,setChecking]=useState(false);
  useEffect(()=>{
    if(!enabled||!cartId)return;
    let pending:AbortController|undefined;
    const refresh=async()=>{
      if(document.hidden)return;
      pending?.abort();
      pending=new AbortController();
      const {signal}=pending;
      setChecking(true);
      try{
        const fresh=await api<Cart>("/cart",{signal});
        if(signal.aborted)return;
        // A sign-in or account change in another tab must not reuse this recipient.
        if(fresh.cart_id!==cartId){window.location.reload();return;}
        setCart(fresh);
      }catch{
        // A transient background read must not drop the basket. Checkout still
        // verifies revision, stock and amount before creating any order.
      }finally{
        if(!signal.aborted)setChecking(false);
      }
    };
    const restored=(event:PageTransitionEvent)=>{if(event.persisted)void refresh();};
    const channel=cartChannel();
    if(channel)channel.onmessage=event=>{if(event.data==="changed")void refresh();};
    document.addEventListener("visibilitychange",refresh);
    window.addEventListener("pageshow",restored);
    return ()=>{
      pending?.abort();
      channel?.close();
      document.removeEventListener("visibilitychange",refresh);
      window.removeEventListener("pageshow",restored);
      setChecking(false);
    };
  },[enabled,cartId,setCart]);
  return checking;
}

// Only forward contact details for a route preview explicitly requested by the shopper.
function useGhnFee(request:string, contact:string, subtotal:number, setCart:(cart:Cart)=>void, internalFee?:number){
  const [result,setResult]=useState<FeeResult|null>(null);
  const [consent,setConsent]=useState<{request:string;contact:string;ticket:string}|null>(null);
  const [attempt,setAttempt]=useState(0);
  const ticket=!internalFee&&consent?.request===request&&consent.contact===contact?consent.ticket:null;
  const body=ticket?JSON.stringify({...JSON.parse(request),preview:{...JSON.parse(contact),ticket}}):request;
  // Invalidate synchronously, including during the debounce window.
  const key=(internalFee??"GHN")+":"+body;
  const current=result?.key===key?result:null;
  useEffect(()=>{
    if(!ticket)setConsent(null);
  },[ticket]);
  useEffect(()=>{
    setResult(null);
    if(!body)return;
    const controller=new AbortController();
    const {signal}=controller;
    const timer=window.setTimeout(async()=>{
      try{
        const quote=await api<GhnQuote>("/shipping/ghn/quote",{method:"POST",body,signal});
        if(signal.aborted)return;
        if(!quote.quote||!Number.isSafeInteger(quote.shipping_fee)||quote.shipping_fee<0||
           quote.voucher_code!==JSON.parse(body).voucher_code||
           !Number.isSafeInteger(quote.discount??0)||(quote.discount??0)<0||
           !Number.isSafeInteger(quote.shipping_discount??0)||(quote.shipping_discount??0)<0||
           (!!quote.shipping_discount&&!!quote.discount)||
           quote.total!==subtotal-(quote.discount??0)+quote.shipping_fee){
          throw new Error("Phí vận chuyển chưa khớp với giỏ hàng. Vui lòng thử lại.");
        }
        setResult({key,quote});
      }catch(reason){
        if(signal.aborted)return;
        if(reason instanceof GhnPreviewOffered){
          setResult({key,offer:reason});
          return;
        }
        if((reason as {status?:number}).status===409){
          try{
            const fresh=await api<Cart>("/cart",{signal});
            if(!signal.aborted)setCart(fresh);
          }catch{
            if(!signal.aborted)setResult({key,error:"Không thể cập nhật giỏ hàng. Vui lòng tải lại trang."});
            return;
          }
        }
        if(!signal.aborted)setResult({key,error:reason instanceof Error?reason.message:"Không thể tính phí vận chuyển."});
      }
    },ticket?0:550);
    return ()=>{window.clearTimeout(timer);controller.abort();};
  },[body,key,attempt,subtotal,setCart]);

  function retry(){
    setResult(null);
    setConsent(null);
    setAttempt(n=>n+1);
  }
  return {
    quote:current?.quote??null,quoting:Boolean(body&&!current),feeError:current?.error,
    preview:current?.offer,retry,
    allowPreview:()=>{if(current?.offer)setConsent({request,contact,ticket:current.offer.ticket});},
  };
}

function useGhnRegions(enabled:boolean,selection:GhnSelection){
  const [provinces,setProvinces]=useState<GhnRegion[]>([]);
  const [result,setResult]=useState<{province_id:number;wards:GhnRegion[]}|null>(null);
  const [error,setError]=useState("");
  const [attempt,reload]=useState(0);
  const provinceId=provinces.find(item=>item._id===selection.province)?._id;
  const wards=result?.province_id===provinceId?result?.wards||[]:[];
  const wardId=wards.find(item=>item._id===selection.ward)?._id;
  useEffect(()=>{
    if(!enabled||provinces.length)return;
    setError("");
    let active=true;
    api<{provinces:GhnRegion[]}>("/shipping/ghn/provinces").then(data=>{
      if(!data.provinces?.length)throw new Error("GHN chưa trả danh sách tỉnh/thành.");
      if(active)setProvinces(data.provinces);
    }).catch(reason=>{if(active)setError(reason.message);});
    return()=>{active=false;};
  },[enabled,attempt,provinces.length]);
  useEffect(()=>{
    setResult(null);
    if(!enabled||!provinces.length)return;
    setError("");
    if(!provinceId)return;
    let active=true;
    api<{province_id:number;wards:GhnRegion[]}>("/shipping/ghn/wards?province_id="+provinceId).then(data=>{
      if(data.province_id!==provinceId||!data.wards?.length)throw new Error("GHN chưa trả phường/xã cho tỉnh này.");
      if(active)setResult(data);
    }).catch(reason=>{if(active)setError(reason.message);});
    return()=>{active=false;};
  },[enabled,provinces.length,provinceId,attempt]);
  const unmatched=Boolean((selection.province&&provinces.length&&!provinceId)||(selection.ward&&wards.length&&!wardId));
  return {provinces,provinceId,wards,wardId,unmatched,error,
    retry:()=>reload(n=>n+1)};
}

function LocationFields({regions,onSelect}:{
  regions:ReturnType<typeof useGhnRegions>;onSelect:(location:GhnSelection)=>void;
}){
  const {provinces,provinceId,wards,wardId,error}=regions;
  return <>
    <label className="field">
      <span>Tỉnh / Thành phố<i> *</i></span>
      <select aria-label="Tỉnh / Thành phố" required value={provinceId||""} disabled={!provinces.length}
        onChange={event=>onSelect({province:Number(event.target.value)||null,ward:null})}>
        <option value="">{!provinces.length&&!error?"Đang tải tỉnh/thành…":"Chọn tỉnh / thành phố"}</option>
        {provinces.map(item=><option key={item._id} value={item._id}>{item.name}</option>)}
      </select>
    </label>
    <label className="field">
      <span>Phường / Xã / Đặc khu<i> *</i></span>
      <select aria-label="Phường / Xã / Đặc khu" required value={wardId||""}
        disabled={!provinceId||!wards.length}
        onChange={event=>onSelect({province:provinceId||null,ward:Number(event.target.value)||null})}>
        <option value="">{provinceId&&!wards.length&&!error?"Đang tải phường/xã…":"Chọn phường / xã / đặc khu"}</option>
        {wards.map(item=><option key={item._id} value={item._id}>{item.name}</option>)}
      </select>
    </label>
    <LocationWarning regions={regions}/>
  </>;
}
function LocationWarning({regions}:{regions:ReturnType<typeof useGhnRegions>}){
  const {error}=regions;
  return <>
    {error&&<small className="location-data-error" role="alert">{error}{" "}
      <button type="button" className="shop-text-button" onClick={regions.retry}>Tải lại địa chỉ GHN</button>
    </small>}
    {!error&&regions.unmatched&&<small role="alert" className="location-data-error">
      Địa chỉ đã lưu chưa khớp danh mục GHN. Hãy chọn lại tỉnh/thành và phường/xã.
    </small>}
  </>;
}
function Header({
  customer,count,keyword,onSearch,productType,
}:{
  customer:Customer|null;count:number;productType:string;keyword:string;onSearch:(e:FormEvent<HTMLFormElement>)=>void;
}){
  return <header className="shop-header">
    <div className="shop-topline">
      <span>NHÀ SÁCH LẠC VIỆT</span>
      <span><Truck size={14}/> Giao hàng tận nơi · Hỗ trợ khách hàng</span>
      <span className="shop-topline-support">Mua sắm an tâm mỗi ngày</span>
    </div>
    <div className="shop-header-main">
      <a className="shop-brand" href="/" aria-label="Nhà sách Lạc Việt - Trang chủ">
        <BookstoreBrand/>
      </a>
      <form className="shop-search" onSubmit={onSearch}>
        <input type="search" name="q" aria-label="Tìm kiếm sản phẩm" maxLength={150}
          defaultValue={keyword} placeholder="Tìm sách, văn phòng phẩm…"/>
        <button type="submit" aria-label="Tìm kiếm"><Search size={18}/></button>
      </form>
      <div className="shop-header-actions">
        <a className="shop-header-action" href="/orders/lookup" aria-label="Tra cứu đơn"><ClipboardList size={19}/><span>Tra cứu đơn</span></a>
        <a className="shop-header-action" href="/account" aria-label="Tài khoản"><UserRound size={19}/><span>{customer?customer.full_name.split(" ").slice(-1)[0]:"Tài khoản"}</span></a>
        <a className="shop-header-action shop-cart-link" href="/cart" aria-label={"Giỏ hàng"+(count?" ("+count+")":"")}><ShoppingCart size={20}/><span>Giỏ hàng</span>{count>0&&<b>{count}</b>}</a>
      </div>
    </div>
    <nav className="shop-nav">
      <a className={window.location.pathname==="/"&&!productType&&!new URLSearchParams(window.location.search).has("flash_only")?"shop-nav-featured":""} href="/"><Home size={15}/> Trang chủ</a>
      <a className={productType==="book"?"shop-nav-featured":""} href="/?type=book">Sách</a><a className={productType==="other"?"shop-nav-featured":""} href="/?type=other">Sản phẩm khác</a>
      <a className={new URLSearchParams(window.location.search).has("flash_only")?"shop-nav-featured":""} href="/?flash_only=1#store-products">Flash Sale</a>
      <a className={window.location.pathname==="/binh-chon"?"shop-nav-featured":""} href="/binh-chon"><Trophy size={15}/> Bình chọn</a>
      <span className="shop-nav-trust"><ShieldCheck size={15}/> Thanh toán an toàn</span>
    </nav>
  </header>;
}
function FilterGroup({label,children}:{label:string;children:ReactNode}){
  return <div className="catalog-group" role="group" aria-label={label}>
    <b>{label}</b>
    <div className="catalog-pills">{children}</div>
  </div>;
}

function CatalogOptions({label,all,items,value,custom,onChange}:{
  label:string;all:string;items:Genre[];value?:string;custom?:string;onChange:(code:string)=>void;
}){
  if(!items.length&&!value&&!custom)return null;
  return <FilterGroup label={label}>
    <button type="button" aria-pressed={!value&&!custom} onClick={()=>onChange("")}>{all}</button>
    {value&&!items.some(item=>item.code===value)&&
      <button type="button" aria-pressed onClick={()=>onChange("")}>{value}</button>}
    {items.map(item=><button type="button" key={item.code} aria-pressed={item.code===value}
      onClick={()=>onChange(item.code===value?"":item.code)}>{item.name}</button>)}
  </FilterGroup>;
}

const priceBands = [
  ["Dưới 50.000 đ","","49999"],["50.000 – 100.000 đ","50000","100000"],
  ["100.000 – 200.000 đ","100000","200000"],["Từ 200.000 đ","200000",""],
] as const;

function PriceFilter({min="",max="",invalid,onChange}:{
  min?:string;max?:string;invalid:boolean;onChange:(min:string,max:string)=>void;
}){
  const band=priceBands.find(([,low,high])=>min===low&&max===high);
  const [custom,setCustom]=useState(Boolean((min||max)&&!band));
  const fields=useRef<HTMLDivElement>(null);
  function select(low:string,high:string){
    setCustom(false);
    onChange(low,high);
  }
  return <div>
    <FilterGroup label="Khoảng giá">
      <button type="button" aria-pressed={!custom&&!min&&!max} onClick={()=>select("","")}>Mọi mức giá</button>
      {priceBands.map(([label,low,high])=>{
        const selected=!custom&&band?.[0]===label;
        return <button key={label} type="button" aria-pressed={selected}
          onClick={()=>selected?select("",""):select(low,high)}>{label}</button>;
      })}
      <button type="button" aria-pressed={custom} aria-expanded={custom} onClick={()=>{
        setCustom(true);
        requestAnimationFrame(()=>fields.current?.scrollIntoView({block:"nearest"}));
      }}>Tùy chỉnh</button>
    </FilterGroup>
    {custom&&<div ref={fields} className="shop-filter-fields catalog-price">
      <label>Giá từ (đ)<MoneyInput value={min} placeholder="0" onChange={value=>onChange(value,max)}/></label>
      <label>Giá đến (đ)<MoneyInput value={max} placeholder="Không giới hạn" onChange={value=>onChange(min,value)}/></label>
      {invalid&&<span role="alert">Giá từ phải nhỏ hơn hoặc bằng giá đến.</span>}
    </div>}
  </div>;
}

const quickFilters = [
  ["in_stock","Còn hàng"],["flash_only","Flash Sale"],["trending","Xu hướng"],["best_seller","Phổ biến"],
] as const;

function AppliedFilters({filters, choices, genres, onApply}: {
  filters:CatalogFilters; choices:CatalogChoices; genres:Genre[]; onApply:(next:CatalogFilters)=>void;
}) {
  const names = (items:Genre[],code?:string)=>items.find(i=>i.code===code)?.name||code;
  const labels:Partial<Record<keyof CatalogFilters,string>> = {
    productType:filters.productType==="book"?"Sách":"Sản phẩm khác",
    genre:names(genres,filters.genre), category:names(choices.categories,filters.category),
    publisher_code:names(choices.publishers,filters.publisher_code),brand_code:names(choices.brands,filters.brand_code),
    origin:"Xuất xứ "+filters.origin, in_stock:"Còn hàng",flash_only:"Flash Sale",trending:"Xu hướng",best_seller:"Phổ biến",
    min_discount:filters.min_discount==="0"?"Đang giảm giá":"Giảm từ "+filters.min_discount+"%",
    year:"Năm "+filters.year,year_from:"Từ năm "+filters.year_from,
    author:"Tác giả "+filters.author, publisher:filters.publisher,brand:filters.brand,
    min_price:"Từ "+money(filters.min_price||0),max_price:"Đến "+money(filters.max_price||0),
  };
  const keys = (Object.keys(labels) as (keyof CatalogFilters)[]).filter(key=>filters[key]);
  if (!keys.length) return null;
  return <div className="shop-applied" role="group" aria-label="Bộ lọc đang áp dụng">
    {keys.map(key=><button type="button" key={key} aria-label={"Bỏ lọc "+labels[key]}
      onClick={()=>onApply({...filters,[key]:""})}>{labels[key]}<X size={14}/></button>)}
    {keys.length>1&&<button type="button" className="clear-applied" onClick={()=>onApply({productType:"",genre:""})}>Xóa tất cả</button>}
  </div>;
}

function CatalogFilterMenu({filters,productTypes,genres,choices,onApply}:{
  choices:CatalogChoices;
  filters:CatalogFilters;productTypes:ProductTypeOption[];genres:Genre[];onApply:(next:CatalogFilters)=>void;
}){
  const [draft,setDraft]=useState<CatalogFilters|null>(null);
  const root=useRef<HTMLDivElement>(null);
  const panel=useRef<HTMLFormElement>(null);
  const trigger=useRef<HTMLButtonElement>(null);
  const open=draft!==null;
  const showGenre=draft?.productType!=="other";
  const active=Object.values(filters).some(Boolean);
  function choose(change:Partial<CatalogFilters>){
    if(!draft)return;
    const next={...draft,...change};
    if(change.productType==="other"||change.brand_code||change.brand||change.origin){
      Object.assign(next,{genre:"",category:"",publisher:"",publisher_code:"",author:"",year:"",year_from:""});
    }else if(change.productType==="book"||change.genre||change.category||change.publisher_code||change.publisher||change.author||change.year||change.year_from){
      Object.assign(next,{brand:"",brand_code:"",origin:""});
    }
    setDraft(next);
  }
  const invalidPrice=!!draft?.min_price&&!!draft.max_price&&Number(draft.min_price)>Number(draft.max_price);

  useEffect(()=>{panel.current?.scrollIntoView({block:"nearest"});},[open,showGenre]);
  useEffect(()=>{
    if(!open)return;
    let pressedOutside = false;
    function outside(event: Event) {
      return event.target instanceof Node && !root.current?.contains(event.target);
    }
    function rememberPress(event: PointerEvent) {
      pressedOutside = event.isPrimary && event.button === 0 && outside(event);
    }
    // Closing on focus or pointer down moves the product link before its click.
    function dismissOutside(event:MouseEvent){
      if ((pressedOutside || event.detail === 0) && outside(event)) setDraft(null);
      pressedOutside = false;
    }
    function dismissOnEscape(event:KeyboardEvent){
      if(event.key==="Escape"){event.preventDefault();close();}
    }
    document.addEventListener("pointerdown", rememberPress, true);
    document.addEventListener("click",dismissOutside);
    document.addEventListener("keydown",dismissOnEscape);
    return()=>{
      document.removeEventListener("pointerdown", rememberPress, true);
      document.removeEventListener("click",dismissOutside);
      document.removeEventListener("keydown",dismissOnEscape);
    };
  },[open]);

  function close(){
    setDraft(null);
    trigger.current?.focus({preventScroll:true});
  }

  return <div className="catalog-filter" ref={root}>
    <button type="button" className={active?"catalog-filter-toggle active":"catalog-filter-toggle"} ref={trigger} aria-expanded={open}
      aria-controls={open?"catalog-filter-panel":undefined} onClick={()=>setDraft(open?null:filters)}>
      <SlidersHorizontal size={16}/>Bộ lọc
      <ChevronDown size={15}/>
    </button>
    {draft&&<form ref={panel} id="catalog-filter-panel" className="catalog-filter-panel" aria-label="Lọc sản phẩm"
      onSubmit={event=>{event.preventDefault();if(!invalidPrice){onApply(draft);close();}}}>
      <div className="catalog-types catalog-pills" role="group" aria-label="Loại sản phẩm">
        <button type="button" aria-pressed={!draft.productType} onClick={()=>setDraft({...draft,productType:"",genre:""})}>
          <ShoppingBag size={17}/><span>Tất cả sản phẩm</span>
        </button>
        {productTypes.map(item=><button key={item.code} type="button" aria-pressed={draft.productType===item.code}
          onClick={()=>choose({productType:item.code})}>
          {item.code==="book"?<BookOpen size={17}/>:<Package size={17}/>}
          <span>{item.name}</span>
        </button>)}
      </div>
      <div className="catalog-filter-body">
        <FilterGroup label="Lọc nhanh">
          <button type="button" aria-pressed={quickFilters.every(([key])=>!draft[key])}
            onClick={()=>choose({in_stock:"",flash_only:"",trending:"",best_seller:""})}>Tất cả</button>
          {quickFilters.map(([key,label])=><button key={key} type="button" aria-pressed={!!draft[key]}
            onClick={()=>choose({[key]:draft[key]?"":"1"})}>{label}</button>)}
        </FilterGroup>
        {showGenre&&<>
          <CatalogOptions label="Thể loại sách" all="Tất cả thể loại" items={genres} value={draft.genre}
            onChange={genre=>choose({genre})}/>
          <CatalogOptions label="Danh mục" all="Tất cả danh mục" items={choices.categories} value={draft.category}
            onChange={category=>choose({category})}/>
          <CatalogOptions label="Nhà xuất bản" all="Tất cả nhà xuất bản" items={choices.publishers} value={draft.publisher_code}
            custom={draft.publisher} onChange={publisher_code=>choose({publisher_code,publisher:""})}/>
        </>}
        {draft.productType!=="book"&&<>
          <CatalogOptions label="Thương hiệu" all="Tất cả thương hiệu" items={choices.brands} value={draft.brand_code}
            custom={draft.brand} onChange={brand_code=>choose({brand_code,brand:""})}/>
          <CatalogOptions label="Xuất xứ thương hiệu" all="Tất cả xuất xứ" items={choices.origins} value={draft.origin}
            onChange={origin=>choose({origin})}/>
        </>}
        <PriceFilter min={draft.min_price} max={draft.max_price} invalid={invalidPrice}
          onChange={(min_price,max_price)=>choose({min_price,max_price})}/>
        <FilterGroup label="Ưu đãi">
          <button type="button" aria-pressed={!draft.min_discount} onClick={()=>choose({min_discount:""})}>Tất cả ưu đãi</button>
          {["0","10","20","30","50"].map(rate=><button key={rate} type="button" aria-pressed={draft.min_discount===rate}
            onClick={()=>choose({min_discount:draft.min_discount===rate?"":rate})}>{rate==="0"?"Đang giảm giá":"Từ "+rate+"%"}</button>)}
        </FilterGroup>
        {(showGenre||!draft.brand_code)&&<details className="shop-filter-more" open={Boolean(draft.author||draft.publisher||draft.year||draft.year_from||draft.brand)}>
          <summary>{showGenre?"Bộ lọc khác":"Tìm theo tên thương hiệu"}</summary>
          <div className="shop-filter-fields">
            {showGenre&&<>
              <label>Tác giả<input maxLength={100} value={draft.author??""} onChange={e=>choose({author:e.target.value})}/></label>
              <label>Năm xuất bản<input type="number" min={1} max={9999} value={draft.year||draft.year_from||""}
                onChange={e=>choose(draft.year_from?{year_from:e.target.value}:{year:e.target.value})}/></label>
              {!draft.publisher_code&&<label>Tên nhà xuất bản<input maxLength={100} value={draft.publisher??""} onChange={e=>choose({publisher:e.target.value})}/></label>}
            </>}
            {draft.productType!=="book"&&!draft.brand_code&&<label>Tên thương hiệu<input maxLength={100} value={draft.brand??""} onChange={e=>choose({brand:e.target.value})}/></label>}
          </div>
          {showGenre&&(draft.year||draft.year_from)&&<FilterGroup label="Lọc theo năm">
            <button type="button" aria-pressed={!!draft.year}
              onClick={()=>choose({year:draft.year||draft.year_from,year_from:""})}>Đúng năm</button>
            <button type="button" aria-pressed={!!draft.year_from}
              onClick={()=>choose({year_from:draft.year_from||draft.year,year:""})}>Từ năm này trở đi</button>
          </FilterGroup>}
        </details>}
      </div>
      <div className="catalog-filter-actions">
        <button type="button" className="shop-text-button" onClick={()=>{onApply({productType:"",genre:""});close();}}>Xóa bộ lọc</button>
        <button className="shop-button shop-button-primary" type="submit" disabled={invalidPrice}>Áp dụng</button>
      </div>
    </form>}
  </div>;
}

function offerEnd(item:Flash){
  return item.flash_end ? parseVietnamDate(item.flash_end).getTime() : NaN;
}

function FlashShelf({version}:{version:string}){
  const [items,setItems]=useState<Product[]>([]);
  const [now,setNow]=useState(Date.now);
  const rail=useRef<HTMLDivElement>(null);
  useEffect(()=>{
    const controller=new AbortController();
    let timer:number;
    let running=false;
    async function refresh(){
      if(running||controller.signal.aborted)return;
      window.clearTimeout(timer);
      if(document.hidden||!navigator.onLine)return;
      running=true;
      let delay=60000;
      try{
        const result=await api<{items:Product[]}>("/flash-sale",{signal:controller.signal});
        if(controller.signal.aborted)return;
        const current=Date.now();
        const live=result.items.filter(item=>item.offer_scope==="flash"&&item.stock_quantity>0&&offerEnd(item)>current);
        setItems(live);
        setNow(current);
        delay=Math.min(delay,...live.map(item=>offerEnd(item)-current+250));
      }catch{
        // Sự cố riêng của khu Flash Sale không làm gián đoạn danh mục.
        if(!controller.signal.aborted)setItems([]);
      }
      running=false;
      if(!controller.signal.aborted)timer=window.setTimeout(refresh,Math.max(delay,1000));
    }
    void refresh();
    document.addEventListener("visibilitychange",refresh);
    window.addEventListener("online",refresh);
    return ()=>{
      controller.abort();window.clearTimeout(timer);
      document.removeEventListener("visibilitychange",refresh);
      window.removeEventListener("online",refresh);
    };
  },[]);
  useEffect(()=>{
    if(!items.length)return;
    const timer=window.setInterval(()=>{if(!document.hidden)setNow(Date.now());},1000);
    return ()=>window.clearInterval(timer);
  },[items]);
  const live=items.filter(p=>offerEnd(p)>now);
  const [canGoBack,setCanGoBack]=useState(false);
  const [canGoNext,setCanGoNext]=useState(false);
  useEffect(()=>{
    const list=rail.current;
    if(!list)return;
    function update(){
      if(!list)return;
      setCanGoBack(list.scrollLeft>1);
      setCanGoNext(list.scrollLeft+list.clientWidth<list.scrollWidth-1);
    }
    const observer=new ResizeObserver(update);
    observer.observe(list);
    list.addEventListener("scroll",update);
    return ()=>{observer.disconnect();list.removeEventListener("scroll",update);};
  },[live.length]);
  if(!live.length)return null;
  const deadline=Math.min(...live.map(offerEnd));
  const seconds=Math.ceil((deadline-now)/1000);
  const clock=[Math.floor(seconds/3600),Math.floor(seconds/60)%60,seconds%60]
    .map(n=>String(n).padStart(2,"0"));
  const multiple=live.some(item=>offerEnd(item)!==deadline);
  function scroll(direction:number){
    const list=rail.current;
    if(list)list.scrollBy({left:direction*list.clientWidth,behavior:"smooth"});
  }
  return <section className="flash-shelf" aria-label="Flash Sale hôm nay">
    <header>
      <h2><AlarmClock size={22} strokeWidth={2.5}/><span>Flash</span> Sale</h2>
      <div className="flash-timer" role="timer" aria-label={(multiple?"Ưu đãi kết thúc sớm nhất":"Flash Sale")+" còn "+clock.join(":")}>
        {multiple&&<small>Kết thúc gần nhất</small>}
        {clock.map((value,i)=><span key={i}>{value}</span>)}
      </div>
      <a href="/?flash_only=1&in_stock=1#store-products">Xem tất cả <ChevronRight size={16}/></a>
    </header>
    <div className="flash-slider">
      <div ref={rail} className="flash-rail">
        {live.map(item=>{
          const image=imageSource(productImageUrl(item.product_code,item.image_url),version);
          const sold=item.flash_sold??0;
          const fill=100*sold/(sold+item.stock_quantity);
          const progress="Đã bán "+sold.toLocaleString("vi-VN");
          const end=dateTime(item.flash_end);
          const percent=productDiscount(item);
          return <a key={item.product_code} href={item.url} aria-label={item.name+" · Flash Sale"}
            aria-description={money(item.price)+(percent?", giảm "+percent:"")+", đến "+end+". "+progress}
            title={item.name+" · "+progress+" · Đến "+end}>
            <div className="flash-image">
              {item.product_type==="Sách"
                ? <Cover book={{code:item.product_code,name:item.name,image}}/>
                : <img src={image} alt="" onError={handleProductImageError}/>}
              {percent&&<em><Zap size={14} fill="currentColor"/>−{percent}</em>}
            </div>
            <strong>{money(item.price)}</strong>
            <span className="flash-progress">
              <i style={{width:fill+"%"}}/><b>{progress}</b>
            </span>
          </a>;
        })}
      </div>
      {canGoBack&&<button type="button" aria-label="Ưu đãi trước" onClick={()=>scroll(-1)}><ChevronLeft size={20}/></button>}
      {canGoNext&&<button type="button" className="flash-next" aria-label="Ưu đãi sau" onClick={()=>scroll(1)}><ChevronRight size={20}/></button>}
    </div>
  </section>;
}

function ProductHighlights({item}:{item:Highlights}){
  if(!item.trending&&!item.best_seller)return null;
  return <span className="product-highlights">
    {item.trending&&<span title="Xu hướng tại nhà sách"><TrendingUp aria-hidden="true"/>Xu hướng</span>}
    {item.best_seller&&<span className="best-seller" title="Sản phẩm phổ biến tại nhà sách"><Flame aria-hidden="true"/>Phổ biến</span>}
  </span>;
}

function ProductCard({product,version}:{product:Product;version:string}){
  const image=imageSource(productImageUrl(product.product_code,product.image_url),version);
  const key=product.url||("/products/"+product.product_code.toLowerCase());
  const isBook=product.product_type==="Sách";
  const grouped=Boolean(product.group_size);
  const saving=product.offer_scope==="direct"&&product.makm
    ? Number(product.original_price)-Number(product.price) : 0;
  const direct=saving>0;
  const percent=direct?productDiscount(product):null;
  const typeLabel=grouped ? product.group_size+" lựa chọn" : product.product_type||"Chưa phân loại";
  const authorsText=Array.isArray(product.authors)?product.authors.join(", "):product.authors;
  const supportingText=isBook
    ? [authorsText,product.publisher].filter(Boolean).join(" · ")
    : [product.brand,product.brand_origin,product.unit].filter(Boolean).join(" · ");
  const metadataText=isBook
    ? [product.category_name,product.genre_names,!grouped&&product.publication_year?("Năm XB "+product.publication_year):null,!grouped&&product.isbn?("ISBN "+product.isbn):null].filter(Boolean).join(" · ")
    : product.manufactured_at?("Ngày sản xuất "+productionDate(product.manufactured_at)):"";
  return <a className={"book-card product-card"+(direct?" direct-offer":"")} href={key}
    aria-label={grouped?product.name+" · "+typeLabel:product.name}
    aria-description={[product.trending&&"Xu hướng",product.best_seller&&"Phổ biến",
      direct&&money(product.price)+(percent?", giảm "+percent:"")+", tiết kiệm "+money(saving)+" so với giá gốc "+money(product.original_price)].filter(Boolean).join(" · ")||undefined}>
    <div className="book-cover">
      {isBook
        ? <Cover book={{code:product.product_code,name:product.name,image}}/>
        : <img src={image} alt=""
            loading="lazy" onError={handleProductImageError}/>}
      <span className="product-type-tag">{typeLabel}</span>
      {direct&&<span className="direct-saving">
        <Zap aria-hidden="true" fill="currentColor"/><small>Tiết kiệm</small><b>{money(saving)}</b>
      </span>}
    </div>
    <div className="book-card-body">
      <ProductHighlights item={product}/>
      <span className="book-title">{product.name}</span>
      <span className="book-author">{supportingText||descriptionExcerpt(product.description)||"Sản phẩm tại Lạc Việt"}</span>
      {metadataText&&<span className="product-card-metadata">{metadataText}</span>}
      {product.group_flash&&<span className="shop-flash-price"><span>Có phiên bản Flash Sale</span></span>}
      {!direct&&<FlashLabel item={product}/>}
      <strong className="book-price">
        {grouped&&Number(product.max_price)>Number(product.price)?"Từ ":""}{money(product.price)}
      </strong>
      {direct&&<span className="direct-original">
        <del>{money(product.original_price)}</del>{percent&&<span>−{percent}</span>}
      </span>}
      <div className="book-card-actions">
        <span className={product.stock_quantity>0?"in-stock":"out-stock"}>{product.stock_quantity>0?"Còn hàng":"Hết hàng"}</span>
        <span className="book-detail-link">{grouped?"Xem nhóm":"Chi tiết"} <ChevronRight size={15}/></span>
      </div>
    </div>
  </a>;
}

const counterMethods:Record<string,string>={TIEN_MAT:"Tiền mặt",CHUYEN_KHOAN:"Chuyển khoản",VNPAY:"VNPay"};

function CounterReceipt({order}:{order:OrderSummary}){
  return <section className="counter-receipt" aria-label={"Chi tiết hóa đơn "+order.order_code}>
    <div><b>Hóa đơn tại quầy</b><span>{order.order_code}</span><span>{dateTime(order.created_at)}</span></div>
    <dl>
      <div><dt>Tiền hàng</dt><dd>{money(order.subtotal)}</dd></div>
      <div><dt>Giảm giá</dt><dd>{Number(order.discount)>0?"−":""}{money(order.discount)}</dd></div>
      <div><dt>Giá trị hóa đơn</dt><dd>{money(order.total)}</dd></div>
      {Number(order.refund)>0&&<div><dt>Tiền đã hoàn</dt><dd>−{money(order.refund)}</dd></div>}
      <div><dt>Thực trả</dt><dd>{money(order.status==="DA_HUY"?0:Math.max(0,Number(order.total)-Number(order.refund||0)))}</dd></div>
    </dl>
  </section>;
}

function OrderCard({order,onContact}:{order:OrderSummary;onContact:()=>void}){
  const [adding,setAdding]=useState(false);
  const [expanded,setExpanded]=useState(false);
  const [error,setError]=useState("");
  const counter=order.channel==="pos";
  const status=counter?order.status:customerOrderStatus(order);
  const delivered=!counter&&(order.status==="DA_GIAO"||order.status==="DA_HOAN_TAT"||isReturning(order.status));
  const detailUrl="/orders/"+encodeURIComponent(order.order_code);
  async function buyAgain(){
    setAdding(true);
    setError("");
    try{
      await api(detailUrl+"/reorder",{method:"POST"});
      notifyCartChanged();
      go("/cart");
    }catch(reason){
      setError(reason instanceof Error?reason.message:"Không thể thêm đơn hàng vào giỏ.");
      setAdding(false);
    }
  }

  const lines=order.items?.length?order.items.map(item=>{
    const info=[item.publisher,item.publication_year,item.brand].filter(Boolean).join(" · ");
    return <div className="purchase-line" key={item.product_code}>
      <img src={productImageUrl(item.product_code,item.image_url)} onError={handleProductImageError} loading="lazy" alt=""/>
      <div>
        <b>{item.name}</b>
        <small>{info||"Mã sản phẩm: "+item.product_code}</small>
        <span>{counter&&item.quantity>1&&money(item.unit_price)+" "}×{item.quantity}</span>
      </div>
      <strong>{money(item.line_total)}</strong>
    </div>;
  }):<span className="purchase-count">{order.line_count} sản phẩm</span>;

  return <article className="purchase-card" aria-label={(counter?"Hóa đơn tại quầy ":"Đơn hàng ")+order.order_code}>
    <header className="purchase-header">
      <div className="purchase-shop">
        {counter?<span className="purchase-channel pos"><Store size={15}/>Tại quầy</span>:
          <span className="purchase-channel online"><ShoppingBag size={15}/>Online</span>}
        <b>Nhà sách Lạc Việt</b><a href="/">Xem shop</a>
      </div>
      <div className="purchase-state">
        {!counter&&!isReturning(status)&&order.shipment_status&&order.shipment_status!==status&&
          <span><Truck size={17}/>{shipmentLabel(order.shipment_status,order.ghn_status)}</span>}
        <strong>{statusLabel(status)}</strong>
      </div>
    </header>
    {counter?<div className="purchase-lines">{lines}</div>:
      <a className="purchase-lines" href={detailUrl} aria-label={"Sản phẩm trong đơn "+order.order_code}>{lines}</a>}
    <footer className="purchase-footer">
      <div className="purchase-meta">
        <span>{counter?"Mã hóa đơn":"Mã đơn"} <b>{order.order_code}</b></span>
        <span>{dateTime(order.created_at)} · {counter?counterMethods[order.payment_method||""]||"Tại quầy":paymentLabel(order)}</span>
        {counter&&Number(order.refund)>0&&<span>Đã hoàn {money(order.refund)}</span>}
        {!counter&&order.carrier&&<span className="purchase-shipping">{order.carrier}{order.tracking_code&&" · "+order.tracking_code}
          {order.tracking_url&&<a href={order.tracking_url} target="_blank" rel="noopener noreferrer">Tra cứu vận đơn</a>}
        </span>}
      </div>
      <div className="purchase-total">{counter?"Giá trị hóa đơn":"Thành tiền"} <strong>{money(order.total)}</strong></div>
      <div className="purchase-actions">
        {counter?<button type="button" className="shop-button shop-button-primary" aria-expanded={expanded}
          onClick={()=>setExpanded(value=>!value)}>{expanded?"Thu gọn":"Xem hóa đơn"}<ChevronDown size={16}/></button>:
          <a className="shop-button shop-button-primary" href={detailUrl}>Xem chi tiết</a>}
        <button type="button" className="shop-button shop-button-outline" onClick={onContact}>Liên hệ nhà sách</button>
        {delivered&&<button type="button" className="shop-button shop-button-outline" disabled={adding}
          onClick={()=>void buyAgain()}>{adding?"Đang thêm…":"Mua lại"}</button>}
      </div>
      {error&&<p className="purchase-error" role="alert">{error}</p>}
    </footer>
    {counter&&expanded&&<CounterReceipt order={order}/>}
  </article>;
}

function OrderView({
  order,onRefresh,refreshing=false,
}:{
  order:OrderDetail;onRefresh?:()=>void;refreshing?:boolean;
}){
  const [selfShipment, setSelfShipment] = useState<number | null>(null);
  type DeliveryTimelineEvent={
    key:string;kind:"order"|"shipment";status:string;
    description:string|null;location:string|null;created_at:string;
  };
  const shipmentHistory=order.tracking?.history||[];
  const hasTransitStep=shipmentHistory.some(item=>inTransitSteps.has(item.status));
  const hasDeliverySuccess=shipmentHistory.some(item=>item.status==="GIAO_THANH_CONG");
  const timelineStatusLabel=(event:DeliveryTimelineEvent)=>{
    if(event.kind==="shipment"&&event.status==="GIAO_THANH_CONG")return "Đã giao";
    if(event.kind==="shipment"&&event.status==="DANG_GIAO")return "Đang vận chuyển";
    return event.kind==="shipment"?shipmentLabel(event.status,order.tracking?.ghn_status):statusLabel(event.status);
  };
  const timelineEvents:DeliveryTimelineEvent[]=[
    ...order.status_history
      .filter(item=>!(item.status==="DANG_GIAO"&&hasTransitStep)
        &&!(item.status==="DA_GIAO"&&hasDeliverySuccess))
      .map((item,i)=>({
        key:"order-"+item.status+"-"+item.created_at+"-"+i,
        kind:"order" as const,
        status:item.status,
        description:item.note,
        location:null,
        created_at:item.created_at,
      })),
    ...shipmentHistory.map((item,i)=>({
      key:"shipment-"+item.status+"-"+item.created_at+"-"+i,
      kind:"shipment" as const,
      status:item.status,
      description:item.description,
      location:item.location,
      created_at:item.created_at,
    })),
  ].sort((a,b)=>(Date.parse(b.created_at)||0)-(Date.parse(a.created_at)||0));

  return <div className="order-detail-page">
    <div className="order-detail-heading">
      <div><span className="shop-kicker">ĐƠN HÀNG ONLINE</span><h1>Đơn hàng {order.order_code}</h1><p>Đặt ngày {dateTime(order.created_at)}</p></div>
      <span className="status-pill status-large">{statusLabel(customerOrderStatus(order))}</span>
    </div>
    {order.status==="DA_HUY"&&order.cancellation_reason&&
      <section className="order-panel order-cancel-reason">
        <h2>Lý do hủy đơn hàng</h2>
        <p>{order.cancellation_reason}</p>
        {order.payment_status==="CHO_HOAN_TIEN"&&<p>Nhà sách đang xử lý hoàn tiền cho bạn.</p>}
        <small>Nếu vẫn muốn mua, bạn có thể đặt đơn hàng mới.</small>
      </section>}
    <div className="order-detail-grid">
      <section className="order-panel order-delivery-panel">
          <div className="delivery-panel-topline">
            <h2>Địa chỉ nhận hàng</h2>
            <div className="delivery-shipment-meta">
              {order.tracking?
                <div className="delivery-carrier-details">
                  {order.tracking.carrier&&<b>{order.tracking.carrier}</b>}
                  <span>{order.tracking.tracking_code?"Mã vận đơn: "+order.tracking.tracking_code:"Chưa có mã vận đơn"}</span>
                  {order.tracking.tracking_url&&<a href={order.tracking.tracking_url} target="_blank" rel="noopener noreferrer">Tra cứu vận đơn <ArrowRight size={12}/></a>}
                </div>
                :<div className="delivery-carrier-details"><span>Chưa có vận đơn</span></div>}
              {onRefresh&&<button
                type="button"
                className="tracking-refresh-button"
                onClick={onRefresh}
                disabled={refreshing}
                aria-label="Làm mới hành trình"
              >
                <RefreshCw size={13} className={refreshing?"tracking-refresh-spin":""}/>
                {refreshing?"Đang cập nhật...":"Làm mới"}
              </button>}
            </div>
          </div>
          <div className="delivery-panel-body">
            <div className="delivery-recipient">
              <b>{order.receiver.name}</b>
              <span>{order.receiver.phone}</span>
              <p>{order.receiver.address}, {order.receiver.ward}, {order.receiver.province}</p>
              {order.note&&<small>Ghi chú: {order.note}</small>}
            </div>
            <div className="delivery-timeline-column">
              {timelineEvents.length?<ol className="delivery-timeline">
                {timelineEvents.map((event,i)=><li className="delivery-timeline-event" key={event.key}>
                  <span className={"delivery-event-dot "+(i===0?"is-latest ":"")+(event.kind==="shipment"?"is-shipment":"is-order")}>
                    {event.status==="GIAO_THANH_CONG"||event.status==="DA_HOAN_TAT"||event.status==="DA_HOAN_TIEN"
                      ?<Check size={12}/>
                      :event.kind==="shipment"?<Truck size={12}/>:<Package size={12}/>}
                  </span>
                  <time>{timelineDateTime(event.created_at)}</time>
                  <div className="delivery-event-content">
                    <b>{timelineStatusLabel(event)}</b>
                    {(event.description||(event.status==="GIAO_THANH_CONG"?"Giao hàng thành công":null))&&
                      <p>{event.description||(event.status==="GIAO_THANH_CONG"?"Giao hàng thành công":null)}</p>}
                    {event.location&&<small>{event.location}</small>}
                  </div>
                </li>)}
              </ol>:<p className="order-muted">Đơn hàng chưa có cập nhật tiến trình.</p>}
              {order.status==="DA_GIAO"&&<p className="delivery-completion-note">Bạn có thể chủ động bấm Hoàn tất đơn sau khi đã nhận đủ hàng. Nếu chưa thao tác, hệ thống sẽ tự động hoàn tất sau 24 giờ kể từ thời điểm giao thành công.</p>}
            </div>
          </div>
        {order.returns && <section className="order-support">
          <ReturnHistory info={order.returns} products={order.items} delivery={record =>
            onRefresh && canSelfShip(record) && (selfShipment === record.id
              ? <SelfShipmentForm sampleId={record.internal_shipping ? record.id : undefined}
                cancel={() => setSelfShipment(null)} submit={async data => {
                  await api("/orders/" + encodeURIComponent(order.order_code) + "/returns/" + record.id + "/self-shipment",
                    { method: "POST", body: JSON.stringify(data) });
                  setSelfShipment(null);
                  onRefresh();
                }} />
              : <div className="return-actions">
                  <button type="button" className="support-outline" disabled={refreshing}
                    onClick={() => setSelfShipment(record.id)}>Tôi đã tự gửi hàng</button>
                </div>)
          }/>
        </section>}
      </section>
      <div className="order-detail-main">
        {!order.returns && ["DA_GIAO","DA_HOAN_TAT"].includes(order.status) &&
          <section className="order-support">Để được hỗ trợ trả hàng, vui lòng liên hệ nhân viên và cung cấp mã đơn {order.order_code}.</section>}
        <section className="order-panel"><h2>Sản phẩm đã đặt</h2>
          {order.items.map(item=><div className="order-item" key={item.product_code}>
            <div className="order-item-product">
              <img src={productImageUrl(item.product_code,item.image_url)} alt={item.name} loading="lazy" onError={handleProductImageError}/>
              <span><b>{item.name}</b><small>Mã sản phẩm: {item.product_code} · Số lượng: {item.quantity}</small>
                <FlashLabel item={item} full/>
                {Number(item.discount)>0&&<small>Đã giảm {money(item.discount!)}</small>}
                {orderItemAttributes(item)&&<small>{orderItemAttributes(item)}</small>}
              </span>
            </div><strong>{money(item.line_total)}</strong>
          </div>)}
        </section>
      </div>
      <aside className="order-detail-side">
        <section className="order-panel"><h2>Thanh toán</h2>
          <div><span>Phương thức</span><b>{order.payment_method||"Chưa cập nhật"}</b></div>
          <div><span>Trạng thái</span><b>{paymentLabel(order)}</b></div>
          <div><span>Tạm tính</span><b>{money(order.subtotal)}</b></div>
          {!Number(order.shipping_discount)&&<div><span style={{overflowWrap:"anywhere"}}>{order.voucher_code?"Voucher "+order.voucher_code:"Giảm giá"}</span><b>{money(order.discount)}</b></div>}
          <div><span>Vận chuyển</span><b>{money(Number(order.shipping_fee)+Number(order.shipping_discount||0))}</b></div>
          {!!Number(order.shipping_discount)&&<div><span>Giảm phí giao · {order.voucher_code}</span><b>−{money(order.shipping_discount)}</b></div>}
          <div className="order-detail-total"><span>Tổng thanh toán</span><strong>{money(order.total)}</strong></div>
        </section>
      </aside>
    </div>
  </div>;
}
function storefrontPath(){
  try{return decodeURIComponent(window.location.pathname.replace(/\/+$/,"")||"/");}
  catch{return null;}
}
function StorefrontApp(){
  const pathname=storefrontPath()??"";
  const queryParams=new URLSearchParams(window.location.search);
  const keyword=(queryParams.get("q")||"").trim().slice(0,150);
  const page=pathname==="/search"||(pathname==="/"&&keyword)?"search":
    pathname==="/"?"home":pathname==="/binh-chon"?"vote":pathname==="/cart"?"cart":pathname==="/checkout"?"checkout":
    pathname==="/account"?"account":pathname==="/account/addresses"?"addresses":
    pathname==="/orders"?"orders":pathname==="/orders/lookup"?"lookup":pathname==="/payment-result"?"payment":
    pathname.startsWith("/products/")?"product":pathname.startsWith("/orders/")?"order":"not-found";
  // Sau lần tải đầu, nút phiên bản cập nhật nội dung và địa chỉ ngay trên trang.
  const initialProductKey=useRef(page==="product"?pathname.slice("/products/".length):"").current;
  const orderKey=page==="order"?pathname.slice("/orders/".length):"";
  const isCatalog=page==="home"||page==="search";
  const [ready,setReady]=useState(false);
  const [sessionFailure,setSessionFailure]=useState("");
  const [accountPending,setAccountPending]=useState(true);
  const [accountFailed,setAccountFailed]=useState(false);
  const [cartFailed,setCartFailed]=useState(false);
  const [editError,setEditError]=useState("");
  const cartEdit=useRef<Promise<Cart|null>|null>(null);
  const beginCatalogRequest=useLatestRequest();
  const [catalogError,setCatalogError]=useState("");
  const [customer,setCustomer]=useState<Customer|null>(null);
  const [cart,setCart]=useState<Cart|null>(null);
  const [genres,setGenres]=useState<Genre[]>([]);
  const [choices,setChoices]=useState<CatalogChoices>({categories:[],publishers:[],brands:[],origins:[]});
  const [productTypes,setProductTypes]=useState<ProductTypeOption[]>([]);
  const [products,setProducts]=useState<Product[]>([]);
  const [detail,setDetail]=useState<ProductDetail|null>(null);
  const [addresses,setAddresses]=useState<Address[]>([]);
  const [location,setLocation]=useState<GhnSelection>(emptyLocation);
  const [showAddressForm,setShowAddressForm]=useState(false);
  const [selectedAddress,setSelectedAddress]=useState<number|null>(null);
  const [addressesFailed,setAddressesFailed]=useState(false);
  const activeAddress=addresses.find(a=>a.address_id===selectedAddress);
  const fromBook=page==="checkout" && customer && !showAddressForm;
  const regions=useGhnRegions(page==="checkout"||(page==="addresses"&&showAddressForm),
    fromBook ? (activeAddress?savedLocation(activeAddress):emptyLocation) : location);
  const deliveryIds={province_id:regions.provinceId,ward_id:regions.wardId};
  const [addressToConfirm,setAddressToConfirm]=useState<Address|null>(null);
  const [chatOpen,setChatOpen]=useState(false);
  const [orders,setOrders]=useState<OrderSummary[]>([]);
  const [ordersError,setOrdersError]=useState("");
  const [ordersTotal,setOrdersTotal]=useState(0);
  const [ordersPage,setOrdersPage]=useState(0);
  const [ordersChannel,setOrdersChannel]=useState<PurchaseChannel>("all");
  const [ordersStatus,setOrdersStatus]=useState("");
  const [ordersKeyword,setOrdersKeyword]=useState("");
  const [order,setOrder]=useState<OrderDetail|null>(null);
  const [refreshingOrder,setRefreshingOrder]=useState(false);
  const [sort,setSort]=useState(()=>{
    const order=queryParams.get("sort");
    return order&&["price_asc","price_desc","discount_desc","name"].includes(order)?order:"newest";
  });
  const [filters,setFilters]=useState<CatalogFilters>(()=>{
    const type=queryParams.get("type");
    return {
      ...Object.fromEntries(extraFields.map(key=>[key,queryParams.get(key)||""])),
      productType:type==="book"||type==="other"?type:"",
      genre:type==="other"?"":queryParams.get("genre")||"",
      ...(type==="other"?{category:"",publisher:"",publisher_code:"",author:"",year:"",year_from:""}:
          type==="book"?{brand:"",brand_code:"",origin:""}:{}),
    };
  });
  const {productType,genre}=filters;
  function applyCatalog(next:CatalogFilters,order=sort){
    // Preserve the applied selection on refresh, without saving unfinished edits.
    const url=new URL(window.location.href);
    const params=url.searchParams;
    for(const key of ["type","genre","sort",...extraFields]) params.delete(key);
    if(next.productType)params.set("type",next.productType);
    if(next.genre)params.set("genre",next.genre);
    if(order!=="newest")params.set("sort",order);
    addFilters(params,next);
    window.history.replaceState(window.history.state,"",url);
    setSort(order);
    setFilters(next);
  }
  const [detailQuantity,setDetailQuantity]=useState(1);
  const [activeImage,setActiveImage]=useState<string|null>(null);
  const [nextProductCode,setNextProductCode]=useState<string|null>(null);
  const [loading,setLoading]=useState(isCatalog||["product","order","orders","addresses"].includes(page));
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [authFeedback,setAuthFeedback]=useState<FormFeedback|null>(null);
  const [authMode,setAuthMode]=useState<"login"|"register"|"forgot">("login");
  const [auth,setAuth]=useState({full_name:"",email:"",phone:"",password:""});
  const [authAction,setAuthAction]=useState<{kind:"verify-email"|"reset-password";token:string}|null>(null);
  const [authActionForm,setAuthActionForm]=useState({new_password:"",confirm_password:""});
  const [profileForm,setProfileForm]=useState({full_name:"",phone:""});
  const [profileFeedback,setProfileFeedback]=useState<FormFeedback|null>(null);
  const [passwordFeedback,setPasswordFeedback]=useState<FormFeedback|null>(null);
  const [passwordForm,setPasswordForm]=useState({
    current_password:"",new_password:"",confirm_password:"",
  });
  const [checkout,setCheckout]=useState({
    receiver_name:"",receiver_phone:"",receiver_email:"",
    address_detail:"",note:"",payment_method:"COD" as "COD"|"VNPAY",
  });
  const checkingCart=useCheckoutCartRefresh(page==="checkout"&&!busy,cart?.cart_id,setCart);
  const unavailable=(cart?.items||[]).some(item=>item.quantity>item.available_quantity);
  // The editor holds a draft. Quotes and orders only use a saved recipient for accounts.
  const contact=customer
    ? {receiver_name:activeAddress?.full_name??"",receiver_phone:activeAddress?.phone??""}
    : {receiver_name:checkout.receiver_name.trim(),receiver_phone:checkout.receiver_phone.trim()};
  const street=customer ? activeAddress?.address_detail??"" : checkout.address_detail.trim();
  const pendingAddress=showAddressForm || !!(customer && (!activeAddress || activeAddress.requires_update));
  const [voucherDraft,setVoucherDraft]=useState("");
  const [voucher,setVoucher]=useState("");
  const {offers,failed:offersFailed,reload:reloadOffers}=usePublicVouchers(api,(page==="cart"||page==="checkout")&&cart?.items.length?cart.revision:undefined,customer?.customer_code);
  const selectedOffer=offers.find(o=>o.eligible&&o.code===voucher);
  function chooseVoucher(code:string){setVoucher(code);setVoucherDraft(code);}
  // Only pass an explicitly selected public code to this tab's next checkout.
  const transferKey="bookhub.cart.voucher";
  const restoredVoucher=useRef(false);
  useEffect(()=>{
    if(page!=="checkout"||!cart?.revision||restoredVoucher.current)return;
    restoredVoucher.current=true;
    try{
      const saved=JSON.parse(sessionStorage.getItem(transferKey)||"null");
      sessionStorage.removeItem(transferKey);
      if(saved?.revision===cart.revision&&typeof saved.code==="string"&&/^[A-Z0-9_-]{3,32}$/.test(saved.code))chooseVoucher(saved.code);
    }catch{/* Storage is optional. */}
  },[page,cart?.revision]);
  const draftCode=voucherDraft.trim().toUpperCase();
  const changedVoucher=draftCode!==voucher;
  const validVoucher=/^[A-Z0-9_-]{3,32}$/.test(draftCode);
  const voucherField=voucher?{voucher_code:voucher}:{};
  const feeRequest=page==="checkout"&&cart?.ghn_available&&cart.items.length&&cart.revision&&!unavailable&&
      regions.provinceId&&regions.wardId&&!pendingAddress&&street
    ?JSON.stringify({...deliveryIds,...voucherField,address_detail:street,payment_method:checkout.payment_method,cart_revision:cart.revision})
    :"";
  const {quote,quoting,feeError,preview,retry,allowPreview}=useGhnFee(
    feeRequest,JSON.stringify(contact),Number(cart?.subtotal||0),setCart,cart?.internal_shipping_fee,
  );
  const internalShipping=quote?quote.shipping_method==="INTERNAL":!preview&&!!cart?.internal_shipping_fee;
  const saving=(quote?.discount||0)+(quote?.shipping_discount||0);
  const lineDiscounts=quote ? quote.line_discounts : !feeError ? selectedOffer?.line_discounts : undefined;
  const shelf=offersFailed?<section className="voucher-shelf"><small>Chưa tải được kho voucher. Bạn vẫn có thể nhập mã khi thanh toán.</small>
    <button type="button" onClick={reloadOffers}>Tải lại kho voucher</button></section>:<VoucherShelf offers={offers} selected={page==="cart"?selectedOffer?.code||"":voucher}
    quote={quote} failed={!!feeError} onSelect={chooseVoucher} busy={busy} money={money}/>;
  const validContact=contact.receiver_name.length>=2&&contact.receiver_phone.length<=15&&/^\+?[0-9]{9,15}$/.test(contact.receiver_phone);
  const [addressForm,setAddressForm]=useState<AddressForm>(emptyAddress);
  const [editingAddress,setEditingAddress]=useState<number|null>(null);
  const [lookupForm,setLookupForm]=useState({order_code:"",receiver_phone:""});
  const [lookupResult,setLookupResult]=useState<OrderDetail|null>(null);
  const [paymentResult,setPaymentResult]=useState<PaymentStatus|null>(null);
  const [paymentChecking,setPaymentChecking]=useState(false);
  const [paymentError,setPaymentError]=useState("");
  const [paymentRetry,setPaymentRetry]=useState(0);
  const [paymentReturnStatus,setPaymentReturnStatus]=useState("processing");

  useEffect(()=>{
    const consumeActionFragment=()=>{
      const fragment=window.location.hash.slice(1);
      const match=fragment.match(/^(verify-email|reset-password)=([A-Za-z0-9_-]{30,128})$/);
      if(match){
        setAuthAction({
          kind:match[1] as "verify-email"|"reset-password",
          token:match[2],
        });
        window.history.replaceState(null,"",window.location.pathname+window.location.search);
      }
    };
    consumeActionFragment();
    window.addEventListener("hashchange",consumeActionFragment);
    return ()=>window.removeEventListener("hashchange",consumeActionFragment);
  },[]);

  useEffect(()=>{
    if(customer){
      setProfileForm({full_name:customer.full_name,phone:customer.phone||""});
    }
  },[customer]);

  const count=cart?.item_count||0;
  const subtotal=Number(cart?.subtotal||0);

  async function loadCart(){const result=await api<Cart>("/cart");setCart(result);return result;}
  async function loadAddresses(){const result=await api<{items:Address[]}>("/addresses");setAddresses(result.items);return result.items;}
  async function loadAccount(){const result=await api<{authenticated:boolean;customer:Customer|null}>("/auth/me");setCustomer(result.customer);return result.customer;}
  function catalogParams(offset:number,limit=PAGE_SIZE){
    const params=new URLSearchParams({keyword,sort,limit:String(limit),offset:String(offset)});
    if(productType)params.set("product_type",productType);
    if(genre&&productType!=="other")params.set("genre",genre);
    addFilters(params,filters);
    return params;
  }
  const imageVersion=useProductImageRevision(isCatalog||page==="product",async signal=>{
    if(detail){
      const {item}=await api<{item:ProductDetail}>(detail.url,{signal});
      if(signal.aborted)return;
      setDetail(current=>current===detail?{...current,images:item.images,group:item.group,image_url:item.image_url}:current);
    }else if(isCatalog&&products.length){
      // Preserve the current filters, loaded pages and scroll position.
      const covers=await refreshCovers(products.map(item=>item.product_code),params=>
        api("/product-covers?"+params,{signal}));
      if(signal.aborted)return;
      setProducts(current=>current===products?current.map(item=>covers.has(item.product_code)
        ?{...item,image_url:covers.get(item.product_code)??null}:item):current);
    }
  });
  async function loadProducts(append=false){
    const signal=beginCatalogRequest();
    setLoading(true);
    setCatalogError("");
    const loaded=append?[...products]:[];
    const target=loaded.length+PAGE_SIZE;
    const seen=new Set(loaded.map(item=>item.product_code));
    let expected=append?nextProductCode:null;
    let refreshed=false;
    try{
      while(loaded.length<target){
        // Đọc trước một mã để biết còn trang sau và phát hiện thay đổi ở ranh giới trang.
        const take=Math.min(target-loaded.length,2*PAGE_SIZE);
        const params=catalogParams(loaded.length,take+1);
        const {items}=await api<{items:Product[]}>("/products?"+params.toString(),{signal});
        if(signal.aborted)return;
        if((expected && items[0]?.product_code!==expected) || items.some(item=>seen.has(item.product_code))){
          // Nhập hàng hoặc bán hàng có thể đổi thứ tự giữa hai lần tải. Chỉ đọc lại một lượt.
          if(refreshed)throw new Error("Danh sách sản phẩm vừa thay đổi. Vui lòng thử lại.");
          loaded.length=0;
          seen.clear();
          expected=null;
          refreshed=true;
          continue;
        }
        for(const item of items.slice(0,take)){
          loaded.push(item);
          seen.add(item.product_code);
        }
        expected=items[take]?.product_code??null;
        if(!expected)break;
      }
      setProducts(loaded);
      setNextProductCode(loaded.length<=10000?expected:null);
    }catch(reason){
      if(!signal.aborted)setCatalogError(reason instanceof Error?reason.message:"Không tải được sản phẩm.");
    }finally{
      if(!signal.aborted)setLoading(false);
    }
  }
  async function loadOrder(key:string){
    const result=await api<OrderDetail>("/orders/"+encodeURIComponent(key));
    setOrder(result);
    return result;
  }
  async function refreshOrderDetails(){
    if(!order||refreshingOrder)return;
    setRefreshingOrder(true);
    setError("");
    try{
      await loadOrder(order.order_code);
      setNotice("Đã cập nhật trạng thái và hành trình vận chuyển.");
    }catch(reason){
      setError(reason instanceof Error?reason.message:"Không thể cập nhật hành trình đơn hàng.");
    }finally{
      setRefreshingOrder(false);
    }
  }
  useEffect(()=>{
    let active=true;
    (async()=>{
      // Establish the guest session first. Product loading must not depend on
      // optional cart, account, address, or category requests.
      try{
        await api("/session");
        if(!active)return;
        setReady(true);
      }catch(reason){
        if(active)setSessionFailure(reason instanceof Error?reason.message:"Không thể khởi tạo phiên cửa hàng.");
        return;
      }

      void api<Cart>("/cart").then(result=>{
        // A slow initial read must not overwrite the cart refreshed after sign-in.
        if(active)setCart(current=>current??result);
      }).catch(reason=>{
        if(!active)return;
        setCartFailed(true);
        setError(old=>old||(reason instanceof Error?reason.message:"Không tải được giỏ hàng."));
      });

      if(isCatalog){
        void api<{items:Genre[];product_types?:ProductTypeOption[]}&Partial<CatalogChoices>>("/genres").then(result=>{
          if(!active)return;
          setGenres(result.items);
          setChoices({categories:result.categories??[],publishers:result.publishers??[],brands:result.brands??[],origins:result.origins??[]});
          setProductTypes(result.product_types||[
            {code:"book",name:"Sách"},
            {code:"other",name:"Sản phẩm khác"},
          ]);
        }).catch(reason=>{
          if(active)setError(old=>old||(reason instanceof Error?reason.message:"Không tải được danh mục sản phẩm."));
        });
      }

      try{
        const account=await api<{authenticated:boolean;customer:Customer|null}>("/auth/me");
        if(!active)return;
        setCustomer(account.customer);
        if(account.customer&&page==="checkout"){
          try{
            const addressData=await api<{items:Address[]}>("/addresses");
            if(!active)return;
            setAddresses(addressData.items);
            const primary=addressData.items.find(item=>item.is_default)??addressData.items[0];
            setSelectedAddress(primary?.address_id??null);
          }catch{
            if(active)setAddressesFailed(true);
          }
        }
      }catch(reason){
        if(!active)return;
        setAccountFailed(true);
        setError(old=>old||(reason instanceof Error?reason.message:"Không thể kiểm tra tài khoản khách hàng."));
      }finally{
        if(active)setAccountPending(false);
      }
    })();
    return()=>{active=false;};
  },[]);
  useEffect(()=>{
    if(!ready||!isCatalog)return;
    setProducts([]);
    setNextProductCode(null);
    void loadProducts();
  },[ready,isCatalog,keyword,sort,filters,beginCatalogRequest]);
  useEffect(()=>{
    if(!ready)return;
    let active=true;
    if(page==="product"&&initialProductKey){
      setLoading(true);
      api<{item:ProductDetail}>("/products/"+encodeURIComponent(initialProductKey))
        .then(result=>{if(active){setDetail(result.item);setDetailQuantity(1);setActiveImage(null);}})
        .catch(reason=>{if(active)setError(reason instanceof Error?reason.message:"Không tìm thấy sản phẩm.");})
        .finally(()=>{if(active)setLoading(false);});
    }
    return()=>{active=false;};
  },[ready,page,initialProductKey]);
  useEffect(()=>{
    if(!ready)return;
    let active=true;
    if(page==="addresses"&&customer){
      setLoading(true);loadAddresses().catch(reason=>{if(active)setError(reason instanceof Error?reason.message:"Không tải được địa chỉ.");})
        .finally(()=>{if(active)setLoading(false);});
    }
    if(page==="orders"&&customer){
      const controller=new AbortController();
      setOrdersError("");
      setLoading(true);
      const params=new URLSearchParams({
        limit:String(ORDER_PAGE_SIZE),
        offset:String(ordersPage*ORDER_PAGE_SIZE),
        keyword:ordersKeyword.trim(),
      });
      if(ordersChannel!=="all")params.set("channel",ordersChannel);
      if(ordersStatus)params.set("status",ordersStatus);
      api<{items:OrderSummary[];total:number;limit:number;offset:number}>(
        "/orders?"+params.toString(),{signal:controller.signal},
      ).then(result=>{
        if(!active)return;
        // Orders can leave a status filter between two page requests.
        // Keep the loading state until the last remaining page has loaded.
        if(result.total>0 && ordersPage*ORDER_PAGE_SIZE>=result.total){
          setOrdersPage(Math.ceil(result.total/ORDER_PAGE_SIZE)-1);
          return;
        }
        setOrders(result.items);
        setOrdersTotal(result.total);
        setLoading(false);
      }).catch(reason=>{
        if(!active)return;
        setOrdersError(reason instanceof Error?reason.message:"Không tải được đơn hàng.");
        setLoading(false);
      });
      return()=>{active=false;controller.abort();};
    }
    return()=>{active=false;};
  },[ready,page,customer,ordersPage,ordersStatus,ordersKeyword,ordersChannel]);
  useEffect(()=>{
    if(!ready||page!=="order"||!orderKey)return;
    const controller=new AbortController();
    const {signal}=controller;
    api<OrderDetail>("/orders/"+encodeURIComponent(orderKey),{signal})
      .then(result=>{if(!signal.aborted)setOrder(result);})
      .catch(reason=>{if(!signal.aborted)setError(reason instanceof Error?reason.message:"Không tìm thấy đơn hàng.");})
      .finally(()=>{if(!signal.aborted)setLoading(false);});
    return()=>controller.abort();
  },[ready,page,orderKey]);
  useEffect(()=>{
    if(page!=="order"||!orderKey||!order||busy||refreshingOrder||loading||
        (!["CHO_XAC_NHAN","DA_XAC_NHAN","DANG_CHUAN_BI","DANG_GIAO","YEU_CAU_HOAN_TRA"].includes(order.status)
          && !(isReturning(order.status)&&order.status!=="DA_HOAN_TIEN")))return;
    const controller=new AbortController();
    let pending=false;
    const timer=window.setInterval(async()=>{
      if(document.hidden||!navigator.onLine||pending)return;
      pending=true;
      try{
        const latest=await api<OrderDetail>("/orders/"+encodeURIComponent(orderKey),{signal:controller.signal});
        if(!controller.signal.aborted)setOrder(latest);
      }catch{
        // A failed background check should not replace the last visible timeline.
      }finally{pending=false;}
    },30000);
    return()=>{controller.abort();window.clearInterval(timer);};
  },[page,orderKey,order,busy,refreshingOrder,loading]);
  useEffect(()=>{
    if(!ready||page!=="payment")return;
    const params=new URLSearchParams(window.location.search);
    const transaction=params.get("transaction")||"";
    const returnStatus=params.get("payment")||"invalid";
    setPaymentResult(null);
    setPaymentError("");
    setPaymentReturnStatus(returnStatus);
    if(!/^\d+$/.test(transaction)){
      setPaymentError("Thông tin giao dịch trả về không hợp lệ. Vui lòng tra cứu đơn hàng.");
      setPaymentChecking(false);
      return;
    }

    let active=true;
    const checkUntilConfirmed=async()=>{
      setPaymentChecking(true);
      for(let attempt=0;attempt<15&&active;attempt++){
        try{
          const result=await api<PaymentStatus>("/payments/"+encodeURIComponent(transaction));
          if(!active)return;
          setPaymentResult(result);
          setPaymentError("");
          if(result.status!=="processing"||result.payment_status==="CHO_HOAN_TIEN"){
            setPaymentChecking(false);
            return;
          }
        }catch(reason){
          if(!active)return;
          setPaymentError(reason instanceof Error?reason.message:"Chưa thể kiểm tra trạng thái giao dịch.");
          setPaymentChecking(false);
          return;
        }
        if(attempt<14)await new Promise<void>(resolve=>window.setTimeout(resolve,2000));
      }
      if(active)setPaymentChecking(false);
    };
    void checkUntilConfirmed();
    return()=>{active=false;};
  },[ready,page,paymentRetry]);

  function openAddressEditor(address?:Address){
    if(!customer||busy)return;
    setError("");setNotice("");
    setLocation(address?savedLocation(address):emptyLocation);
    setEditingAddress(address?.address_id??null);
    setAddressToConfirm(address?.requires_update?address:null);
    setAddressForm(address?{
      full_name:address.full_name,phone:address.phone,
      address_detail:address.address_detail,is_default:address.is_default,
    }:{...emptyAddress,full_name:customer.full_name,phone:customer.phone||"",is_default:!addresses.length});
    setShowAddressForm(true);
  }
  function closeAddressEditor(){
    setShowAddressForm(false);
    setEditingAddress(null);
    setAddressToConfirm(null);
    setAddressForm(emptyAddress);
    setError("");
  }
  async function selectVariant(variant:Variant){
    if(busy||loading||variant.product_code===detail?.product_code)return;
    setLoading(true);setError("");setNotice("");
    try{
      const {item}=await api<{item:ProductDetail}>(variant.url);
      window.history.replaceState(window.history.state,"",item.url);
      setDetail(item);setDetailQuantity(1);setActiveImage(null);
    }catch(reason){
      setError(reason instanceof Error?reason.message:"Không thể tải phiên bản này.");
    }finally{setLoading(false);}
  }
  async function addToCart(code:string,quantity:number){
    setBusy(true);setError("");setNotice("");
    try{setCart(await api<Cart>("/cart/items",{method:"POST",body:JSON.stringify({product_code:code,quantity})}));setDetailQuantity(1);notifyCartChanged();setNotice("Đã thêm sản phẩm vào giỏ hàng.");}
    catch(reason){setError(reason instanceof Error?reason.message:"Không thể thêm sản phẩm vào giỏ.");}
    finally{setBusy(false);}
  }
  async function changeQuantity(code:string,quantity:number):Promise<Cart|null>{
    setBusy(true);setEditError("");
    try{
      const result=await api<Cart>("/cart/items/"+encodeURIComponent(code),quantity<1
        ?{method:"DELETE"}:{method:"PATCH",body:JSON.stringify({product_code:code,quantity})});
      setCart(result);
      notifyCartChanged();
      return result;
    }catch(reason){
      const message=reason instanceof Error?reason.message:"Không thể cập nhật giỏ hàng.";
      if((reason as {status?:number})?.status===409){
        // Read the server's remaining stock without automatically changing the customer's order.
        try{await loadCart();}
        catch{setEditError(message+" Chưa tải được tồn mới. Vui lòng tải lại trang.");return null;}
      }
      setEditError(message);
      return null;
    }
    finally{setBusy(false);}
  }
  async function proceedToCheckout(event:React.MouseEvent<HTMLAnchorElement>){
    // Clicking the link first blurs an edited quantity, which starts its PATCH.
    const pending=cartEdit.current;
    try{
      sessionStorage.removeItem(transferKey);
      if(selectedOffer&&cart)sessionStorage.setItem(transferKey,JSON.stringify({revision:cart.revision,code:selectedOffer.code}));
    }catch{/* Checkout also supports direct entry. */}
    if(!pending)return;
    event.preventDefault();
    const updated=await pending;
    if(cartEdit.current!==pending)return;
    cartEdit.current=null;
    if(updated?.items.length&&updated.items.every(item=>item.quantity<=item.available_quantity))go("/checkout");
  }
  async function submitAuth(event:FormEvent<HTMLFormElement>){
    event.preventDefault();setBusy(true);setError("");setNotice("");setAuthFeedback(null);
    try{
      if(authMode==="forgot"){
        const result=await api<{accepted:boolean;message:string}>("/auth/password/forgot",{
          method:"POST",body:JSON.stringify({email:auth.email.trim()}),
        });
        setAuthFeedback({type:"success",message:result.message});
        setAuthMode("login");
        return;
      }
      if(authMode==="register"){
        const result=await api<{registered:boolean;verification_required:boolean;verification_resent?:boolean;email_sent:boolean;message:string}>(
          "/auth/register",{method:"POST",body:JSON.stringify(auth)},
        );
        const email=auth.email.trim();
        let message=result.message;
        if(result.verification_resent){
          message=message.replace(
            "Đã gửi một liên kết xác minh mới đến hộp thư của bạn.",
            "Đã gửi một liên kết xác minh mới đến "+email+".",
          );
        }else{
          message=message.replace(
            "Hệ thống đã gửi email xác minh.",
            "Email xác minh đã được gửi đến "+email+".",
          );
        }
        if(!result.email_sent){
          message=message
            .replace("Hiện chưa gửi được email xác minh.", "Hiện chưa gửi được email xác minh đến "+email+".")
            .replace("email xác minh chưa gửi được.", "email xác minh đến "+email+" chưa gửi được.")
            .replace("chưa gửi được email xác minh", "chưa gửi được email xác minh đến "+email);
        }
        setAuth(old=>({...old,full_name:"",phone:"",password:""}));
        setAuthMode("login");
        setAuthFeedback({
          type:result.email_sent?"success":"error",
          message,
        });
        return;
      }

      await api("/auth/login",{
        method:"POST",body:JSON.stringify({email:auth.email,password:auth.password}),
      });
      await loadAccount();
      await loadCart();
      setAuth({full_name:"",email:"",phone:"",password:""});
      setAuthFeedback(null);
      if(queryParams.get("next")==="binh-chon"){go("/binh-chon");return;}
      setNotice("Đăng nhập thành công. Giỏ hàng của tài khoản đã được tải.");
    }catch(reason){
      const authError=reason instanceof Error?reason.message:"Không thể xác thực tài khoản.";
      const status=(reason as Error&{status?:number})?.status;
      if(authMode==="register"&&status===409){
        setAuth(old=>({...old,full_name:"",phone:"",password:""}));
        setAuthMode("login");
      }
      setAuthFeedback({type:"error",message:authError});
    }finally{setBusy(false);}
  }
  async function resendCustomerVerification(){
    const email=auth.email.trim();
    setError("");setNotice("");setAuthFeedback(null);
    if(!email){
      setAuthFeedback({type:"error",message:"Vui lòng nhập email đã đăng ký trước khi yêu cầu gửi lại liên kết xác minh."});
      return;
    }
    const atPosition=email.indexOf("@");
    const domain=email.slice(atPosition+1);
    if(atPosition<=0||!domain.includes(".")||domain.startsWith(".")||domain.endsWith(".")){
      setAuthFeedback({type:"error",message:"Email chưa đúng định dạng. Vui lòng kiểm tra lại địa chỉ email."});
      return;
    }
    setBusy(true);
    try{
      const result=await api<{accepted:boolean;message:string}>("/auth/verification/resend",{
        method:"POST",body:JSON.stringify({email}),
      });
      setAuthFeedback({type:"success",message:result.message});
    }catch(reason){
      setAuthFeedback({type:"error",message:reason instanceof Error?reason.message:"Không thể gửi lại email xác minh."});
    }finally{setBusy(false);}
  }
  async function completeCustomerAuthAction(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(!authAction)return;
    setBusy(true);setError("");setNotice("");setAuthFeedback(null);
    try{
      if(authAction.kind==="verify-email"){
        await api("/auth/verify-email",{
          method:"POST",body:JSON.stringify({token:authAction.token}),
        });
        setAuthFeedback({type:"success",message:"Email đã được xác minh. Bạn có thể đăng nhập."});
        setAuthMode("login");
      }else{
        await api("/auth/password/reset",{
          method:"POST",
          body:JSON.stringify({...authActionForm,token:authAction.token}),
        });
        setAuthActionForm({new_password:"",confirm_password:""});
        setAuth({full_name:"",email:auth.email,phone:"",password:""});
        setAuthFeedback({type:"success",message:"Đã đặt lại mật khẩu. Các phiên đăng nhập cũ đã bị thu hồi. Vui lòng đăng nhập lại."});
        setAuthMode("login");
      }
      setAuthAction(null);
    }catch(reason){
      setAuthFeedback({type:"error",message:reason instanceof Error?reason.message:"Không thể hoàn tất yêu cầu tài khoản."});
    }finally{setBusy(false);}
  }
  async function saveCustomerProfile(event:FormEvent<HTMLFormElement>){
    event.preventDefault();setProfileFeedback(null);setBusy(true);setError("");
    try{
      const result=await api<{updated:boolean;customer:Customer}>("/auth/profile",{
        method:"PUT",
        body:JSON.stringify({
          full_name:profileForm.full_name.trim(),
          phone:profileForm.phone.trim(),
        }),
      });
      setCustomer({...result.customer,membership:customer?.membership});
      setProfileFeedback({type:"success",message:"Đã cập nhật thông tin tài khoản."});
    }catch(reason){
      setProfileFeedback({type:"error",message:reason instanceof Error?reason.message:"Không thể cập nhật thông tin tài khoản."});
    }finally{
      setBusy(false);
    }
  }
  async function changeCustomerPassword(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    setPasswordFeedback(null);
    if(passwordForm.new_password.length<8){
      setPasswordFeedback({type:"error",message:"Mật khẩu mới phải có ít nhất 8 ký tự."});
      return;
    }
    if(passwordForm.new_password!==passwordForm.confirm_password){
      setPasswordFeedback({type:"error",message:"Mật khẩu mới và xác nhận mật khẩu không khớp."});
      return;
    }
    if(passwordForm.new_password===passwordForm.current_password){
      setPasswordFeedback({type:"error",message:"Mật khẩu mới phải khác mật khẩu hiện tại."});
      return;
    }
    setBusy(true);setError("");
    try{
      await api<{updated:boolean;other_sessions_revoked:boolean}>("/auth/password",{
        method:"PUT",
        body:JSON.stringify(passwordForm),
      });
      setPasswordForm({current_password:"",new_password:"",confirm_password:""});
      setPasswordFeedback({
        type:"success",
        message:"Đổi mật khẩu thành công. Các phiên đăng nhập khác đã được đăng xuất; phiên đăng nhập hiện tại vẫn được giữ.",
      });
    }catch(reason){
      setPasswordFeedback({
        type:"error",
        message:reason instanceof Error?reason.message:"Không thể đổi mật khẩu. Vui lòng kiểm tra lại thông tin.",
      });
    }finally{
      setBusy(false);
    }
  }
  async function logout(){
    setBusy(true);setError("");
    try{
      await api("/auth/logout",{method:"POST"});
      clearCheckoutKey();
      setCustomer(null);setAddresses([]);setOrders([]);setCart(null);
      setSelectedAddress(null);
      await loadCart();setNotice("Bạn đã đăng xuất. Giỏ hàng khách vãng lai được giữ riêng.");
    }catch(reason){setError(reason instanceof Error?reason.message:"Không thể đăng xuất.");}
    finally{setBusy(false);}
  }
  async function placeOrder(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(pendingAddress||!quote||quoting||checkingCart||busy||unavailable||changedVoucher)return;
    setBusy(true);setError("");setNotice("");
    try{
      const purchase={
        ...checkout,...contact,address_detail:street,...deliveryIds,...voucherField,
        shipping_method:quote.shipping_method??"GHN",
        receiver_email:customer?.email||checkout.receiver_email.trim()||null,
        expected_total:quote.total,
        cart_revision:cart?.revision,
        save_address:false};
      // Renewing an identical quote must not generate a second checkout key.
      const body=JSON.stringify({...purchase,ghn_quote:quote.quote});
      const result=await api<{order_code:string;total:number;payment_url?:string}>("/orders",{
        method:"POST",headers:{"Idempotency-Key":await checkoutKey(JSON.stringify(purchase))},body,
      });
      notifyCartChanged();
      // The server confirmed order creation; a later intentional order gets a fresh key.
      clearCheckoutKey();
      if(result.payment_url){window.location.assign(result.payment_url);return;}
      go("/orders/"+result.order_code);
    }catch(reason){
      setError(reason instanceof Error?reason.message:"Không thể đặt hàng.");
      if((reason as Error&{status?:number})?.status===409){
        clearCheckoutKey();
        retry();
        // Only the customer can submit again after reviewing the updated cart.
        try{await loadCart();}catch{setError("Không thể cập nhật giỏ hàng. Hãy tải lại trang trước khi đặt.");}
      }
    }
    finally{setBusy(false);}
  }
  async function saveAddress(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(busy||!regions.wardId||!regions.provinceId)return;
    setBusy(true);setError("");setNotice("");
    try{
      const editing=editingAddress!==null;
      const result=await api<{item:Address}>(editing?"/addresses/"+editingAddress:"/addresses",{
        method:editing?"PUT":"POST",body:JSON.stringify({...addressForm,...deliveryIds}),
      });
      if(page==="checkout"){
        const saved=result.item;
        setAddresses(current=>{
          const list=current.map(a=>a.address_id===saved.address_id?saved:
            saved.is_default?{...a,is_default:false}:a);
          return editing?list:[...list,saved];
        });
        setSelectedAddress(saved.address_id);
      }else await loadAddresses();
      closeAddressEditor();
      setNotice(editing?"Đã cập nhật địa chỉ.":"Đã lưu địa chỉ mới.");
    }catch(reason){setError(reason instanceof Error?reason.message:"Không thể lưu địa chỉ.");}
    finally{setBusy(false);}
  }
  async function deleteAddress(address:Address){
    if(!window.confirm("Bạn có chắc muốn xóa địa chỉ này?"))return;
    setBusy(true);setError("");
    try{
      await api("/addresses/"+address.address_id,{method:"DELETE"});
      await loadAddresses();
      setNotice("Đã xóa địa chỉ.");
    }catch(reason){setError(reason instanceof Error?reason.message:"Không thể xóa địa chỉ.");}
    finally{setBusy(false);}
  }
  async function setDefault(address:Address){
    setBusy(true);setError("");
    try{await api("/addresses/"+address.address_id+"/default",{method:"POST"});await loadAddresses();setNotice("Đã đặt địa chỉ mặc định.");}
    catch(reason){setError(reason instanceof Error?reason.message:"Không thể đổi địa chỉ mặc định.");}
    finally{setBusy(false);}
  }
  async function cancelCustomerOrder(){
    if(!order)return;
    if(!window.confirm("Bạn có chắc muốn hủy đơn hàng "+order.order_code+"?"))return;
    setBusy(true);setError("");setNotice("");
    try{
      await api("/orders/"+encodeURIComponent(order.order_code)+"/cancel",{method:"POST"});
      const refreshed=await loadOrder(order.order_code);
      setOrder(refreshed);
      setNotice("Đã hủy đơn hàng "+order.order_code+". Phần giữ hàng đã được giải phóng.");
    }catch(reason){
      setError(reason instanceof Error?reason.message:"Không thể hủy đơn hàng.");
    }finally{setBusy(false);}
  }

  async function completeCustomerOrder(){
    if(!order)return;
    if(!window.confirm("Xác nhận bạn đã nhận đủ hàng và muốn hoàn tất đơn "+order.order_code+"?"))return;
    setBusy(true);setError("");setNotice("");
    try{
      await api("/orders/"+encodeURIComponent(order.order_code)+"/complete",{method:"POST"});
      const refreshed=await loadOrder(order.order_code);
      setOrder(refreshed);
      setNotice("Đơn hàng đã được hoàn tất. Cảm ơn bạn đã mua sắm tại Lạc Việt!");
    }catch(reason){
      setError(reason instanceof Error?reason.message:"Không thể hoàn tất đơn hàng.");
    }finally{setBusy(false);}
  }

  async function submitLookup(event:FormEvent<HTMLFormElement>){
    event.preventDefault();setBusy(true);setError("");setLookupResult(null);
    try{
      const result=await api<{item:OrderDetail}>("/orders/lookup",{method:"POST",body:JSON.stringify(lookupForm)});
      setLookupResult(result.item);setOrder(result.item);
    }catch(reason){setError(reason instanceof Error?reason.message:"Không tìm thấy đơn hàng.");}
    finally{setBusy(false);}
  }
  function submitSearch(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    const q=String(new FormData(event.currentTarget).get("q")||"").trim();
    if(!q)return;
    const params=new URLSearchParams({q});
    if(productType)params.set("type",productType);
    if(genre&&productType!=="other")params.set("genre",genre);
    addFilters(params,filters);
    go("/search?"+params.toString());
  }

  const title=page==="vote"?"Bình chọn sách":page==="home"?"Khám phá sản phẩm":page==="search"?"Kết quả tìm kiếm":page==="product"?(detail?.name||"Chi tiết sản phẩm"):
    page==="cart"?"Giỏ hàng":page==="checkout"?"Thanh toán":page==="account"?"Tài khoản":
    page==="addresses"?"Sổ địa chỉ":page==="orders"?"Đơn hàng của tôi":
    page==="lookup"?"Tra cứu đơn hàng":page==="order"?"Chi tiết đơn hàng":page==="payment"?"Kết quả thanh toán":"Không tìm thấy trang";

  const inCart=cart?.items.find(item=>item.product_code===detail?.product_code)?.quantity??0;
  const addLimit=Math.max(0,(detail?.stock_quantity??0)-inCart);
  const quantityToAdd=Math.min(detailQuantity,addLimit);
  const detailIsBook=detail?.product_type==="Sách";
  const detailGroup=detail?.group;
  const detailImages=detail?.images||[];
  const selectedProductImage=detailImages.find(image=>image.url===activeImage)||detailImages[0];
  const detailImageUrl=detail
    ?imageSource(productImageUrl(detail.product_code,selectedProductImage?.url||detail.image_url),imageVersion)
    :"";

  const addressEditor=showAddressForm&&<form className="address-editor" onSubmit={saveAddress}>
    <div className="account-panel-heading"><h3>{editingAddress?"Chỉnh sửa địa chỉ":"Thêm địa chỉ mới"}</h3><button type="button" className="shop-text-button" disabled={busy} onClick={closeAddressEditor}>Đóng</button></div>
    <fieldset disabled={busy} className="checkout-fields"><Field label="Tên người nhận" required value={addressForm.full_name} onChange={v=>setAddressForm(old=>({...old,full_name:v}))}/>
      <Field label="Số điện thoại" required value={addressForm.phone} onChange={v=>setAddressForm(old=>({...old,phone:v}))}/>
      {addressToConfirm&&<div className="address-legacy-warning" role="alert">
        Địa chỉ đã lưu ở {addressToConfirm.commune}, {addressToConfirm.province}. Hãy chọn lại địa chỉ theo danh mục GHN đang dùng.
      </div>}
      <LocationFields regions={regions} onSelect={setLocation}/>
      <Field label="Số nhà, tên đường, thôn/ấp hoặc tòa nhà" required wide
        placeholder="Ví dụ: 12 Nguyễn Văn Linh, căn hộ 08.05"
        value={addressForm.address_detail} onChange={v=>setAddressForm(old=>({...old,address_detail:v}))}/>
    </fieldset>
    <label className="checkout-save-address"><input type="checkbox" disabled={busy} checked={addressForm.is_default} onChange={e=>setAddressForm(old=>({...old,is_default:e.target.checked}))}/> Đặt làm địa chỉ mặc định</label>
    {page==="checkout"&&error&&<p className="shop-inline-error" role="alert">{error}</p>}
    <div className="address-editor-actions"><button type="button" className="shop-button shop-button-outline" disabled={busy} onClick={closeAddressEditor}>Hủy</button>
      <button className="shop-button shop-button-primary" disabled={busy||!regions.wardId}>{busy?"Đang lưu...":"Lưu địa chỉ"} <Check size={16}/></button></div>
  </form>;

  const retryPage=<button type="button" className="shop-button shop-button-outline" onClick={()=>window.location.reload()}>Thử lại</button>;
  const needsAccount=["account","addresses","orders","checkout","vote"].includes(page);
  const cartPlaceholder=cartFailed
    ?<div className="shop-empty shop-empty-card"><b>Chưa tải được giỏ hàng</b>{retryPage}</div>
    :<div className="shop-loading" role="status">Đang tải giỏ hàng...</div>;

  return <div className={page==="orders"?"shop-shell purchase-page":"shop-shell"}>
    <Header productType={page==="home"?productType:""} customer={customer} count={count} keyword={keyword} onSearch={submitSearch}/>
    <SupportChat api={api} customer={customer?.customer_code} open={chatOpen} setOpen={setChatOpen}/>
    {error&&<div className="shop-global-message shop-error" role="alert"><span>{error}</span><button aria-label="Đóng thông báo" onClick={()=>setError("")}><X size={16}/></button></div>}
    {notice&&<div className="shop-global-message shop-success" role="status"><span>{notice}</span><button aria-label="Đóng thông báo" onClick={()=>setNotice("")}><X size={16}/></button></div>}
    <main className="shop-main">
      {page!=="home"&&<div className="shop-breadcrumb"><a href="/">Trang chủ</a><ChevronRight size={14}/><span>{title}</span></div>}

      {sessionFailure?<div className="shop-empty shop-empty-card" role="alert"><b>{sessionFailure}</b>{retryPage}</div>:
       needsAccount&&accountPending?<div className="shop-loading" role="status">Đang tải thông tin tài khoản...</div>:
       needsAccount&&accountFailed?<div className="shop-empty shop-empty-card"><b>Chưa kiểm tra được tài khoản</b>{retryPage}</div>:<>
      {page==="vote"&&<ShopBookVote api={api} loggedIn={Boolean(customer)}/>}
      {isCatalog&&<div className={page==="home"?"shop-home":"shop-results"}>
        {page==="home"&&!queryParams.get("type")&&!filters.flash_only&&<>
        <ShopHomeBanner api={api} ready={ready}/>
        {ready&&<FlashShelf version={imageVersion}/>}
        <section className="shop-benefits">
          <div><Truck size={22}/><span><b>Giao hàng tận nơi</b><small>Nhận hàng tiện lợi</small></span></div>
          <div><CreditCard size={22}/><span><b>Thanh toán linh hoạt</b><small>COD hoặc VNPay</small></span></div>
          <div><Package size={22}/><span><b>Nhiều nhóm sản phẩm</b><small>Sách và hàng hóa tiện ích</small></span></div>
          <div><ShieldCheck size={22}/><span><b>Mua sắm an tâm</b><small>Thông tin đơn hàng minh bạch</small></span></div>
        </section>
        </>}
        <section className="shop-products-section" id="store-products">
          <div className="shop-products-heading">
            {page==="search"
              ?<h1>{keyword?<>Kết quả tìm kiếm cho <span>“{keyword}”</span></>:"Tất cả sản phẩm"}</h1>
              :<h2>{filters.flash_only?"Flash Sale":genre?(genres.find(x=>x.code===genre)?.name||"Sách theo thể loại"):productType==="book"?"Khám phá sách":productType==="other"?"Sản phẩm khác":"Sản phẩm nổi bật"}</h2>}
            <CatalogFilterMenu filters={filters} productTypes={productTypes} genres={genres} choices={choices} onApply={applyCatalog}/>
            <label className="shop-sort"><span>Sắp xếp</span>
              <select aria-label="Sắp xếp" value={sort} onChange={e=>applyCatalog(filters,e.target.value)}>
                <option value="newest">Nổi bật</option><option value="price_asc">Giá thấp đến cao</option>
                <option value="discount_desc">Giảm nhiều nhất</option><option value="price_desc">Giá cao đến thấp</option><option value="name">Tên A–Z</option>
              </select>
            </label>
          </div>
          <AppliedFilters filters={filters} choices={choices} genres={genres} onApply={applyCatalog}/>
          {loading&&products.length===0?<div className="shop-loading">Đang tải sản phẩm...</div>:
            products.length?<div className="book-grid">{products.map(item=><ProductCard key={item.product_code} product={item} version={imageVersion}/>)}</div>:
              catalogError?null:<div className="shop-empty"><Package size={35}/><b>Chưa tìm thấy sản phẩm phù hợp</b><span>Thử từ khóa khác hoặc xem tất cả sản phẩm.</span><a className="shop-button shop-button-outline" href="/#store-products">Xem tất cả sản phẩm</a></div>}
          {catalogError?<div className="shop-empty" role="alert"><b>{catalogError}</b>
            <button className="shop-button shop-button-outline" onClick={()=>void loadProducts(products.length>0)}>Thử lại</button>
          </div>:nextProductCode&&<div className="shop-load-more"><button className="shop-button shop-button-outline" disabled={loading} onClick={()=>void loadProducts(true)}>{loading?"Đang tải...":"Xem thêm sản phẩm"} <ChevronDown size={17}/></button></div>}
        </section>
      </div>}

      {page==="product"&&<section className="shop-page product-page">
        {loading&&!detail?<div className="shop-loading">Đang tải thông tin sản phẩm...</div>:detail?
          <div className="product-detail-layout">
            <div className="product-gallery">
              <div className="product-main-image">
                {detailIsBook
                  ? <Cover key={detail.product_code+detailImageUrl} alt={selectedProductImage?.alt||detail.name}
                      book={{code:detail.product_code,name:detail.name,image:detailImageUrl}}/>
                  : <img src={detailImageUrl} alt={selectedProductImage?.alt||detail.name} onError={handleProductImageError}/>}
              </div>
              {detail.images.length>1&&<div className="product-thumbnails">{detail.images.map((im,i)=>
                <button type="button" className={selectedProductImage===im?"active":""} key={im.url+i} onClick={()=>setActiveImage(i?im.url:null)}>
                  <img src={imageSource(im.url,imageVersion)} alt={im.alt||detail.name} onError={handleProductImageError}/>
                </button>)}</div>}
            </div>
            <div className="product-detail-info">
              <div className="product-badges">
                <span className="product-detail-type">{detailGroup?.name||detail.product_type||"Chưa phân loại"}</span>
                <ProductHighlights item={detail}/>
              </div>
              <h1 aria-live="polite">{detail.name}</h1>
              {detailIsBook&&<p className="product-authors">{detail.authors.join(", ")||detail.publisher||"Thông tin tác giả đang cập nhật"}</p>}
              {!detailIsBook&&detail.brand&&<p className="product-authors">Thương hiệu: {detail.brand}</p>}
              {detailGroup&&<div className="product-options" role="group" aria-label="Phiên bản" aria-busy={loading}>
                <span>Phiên bản</span>
                <div className={detailGroup.items.every(item=>item.is_book)?"product-variants product-volumes":"product-variants"}>
                  {detailGroup.items.map(item=>{
                    const label=variantLabel(item.name,detailGroup.name);
                    const percent=productDiscount(item);
                    const soldOut=item.stock_quantity<=0;
                    const selected=item.product_code===detail.product_code;
                    return <button type="button" key={item.product_code}
                      aria-pressed={selected} disabled={busy||loading}
                      aria-label={soldOut?label+" · Hết hàng":undefined}
                      className={item.is_book&&soldOut?"volume-sold-out":undefined}
                      title={item.name+" · "+money(item.price)+(soldOut?" · Hết hàng":"")}
                      onClick={()=>void selectVariant(item)}>
                      {!item.is_book&&<img src={imageSource(productImageUrl(item.product_code,item.image_url),imageVersion)} alt="" loading="lazy"
                        onError={handleProductImageError}/>}
                      <span>{label}{percent&&<small className="variant-discount">−{percent}</small>}{!item.is_book&&soldOut&&<small>Hết hàng</small>}</span>
                      {!item.is_book&&selected&&<i aria-hidden="true"><Check size={11} strokeWidth={3}/></i>}
                    </button>;
                  })}
                </div>
              </div>}
              <FlashLabel item={detail} full/>
              <strong className="product-detail-price">{money(detail.price)}</strong>
              <span className={detail.stock_quantity>0?"product-stock in-stock":"product-stock out-stock"}>{detail.stock_quantity>0?"Còn hàng · "+detail.stock_quantity+" sản phẩm":"Tạm hết hàng"}</span>
              {!cart&&cartFailed&&<div className="shop-inline-error">Chưa tải được giỏ hàng. {retryPage}</div>}
              {addLimit>0?<div className="product-purchase-row">
                <div className="product-detail-quantity"><span>Số lượng</span>
                  <QuantityInput label="Số lượng sản phẩm" value={quantityToAdd} max={addLimit}
                    disabled={busy||loading} onChange={setDetailQuantity}/>
                </div>
                <button type="button" className="shop-button shop-button-primary product-add-button" disabled={busy||loading||!cart}
                  onClick={()=>addToCart(detail.product_code,quantityToAdd)}><ShoppingCart size={18}/> {busy?"Đang thêm...":"Thêm vào giỏ hàng"}</button>
              </div>:detail.stock_quantity>0&&<p className="product-stock">Bạn đã thêm hết số hàng còn lại vào giỏ.</p>}
              {detailGroup
                ? detailGroup.description&&<section className="group-description"><h2>Chi tiết sản phẩm</h2>
                    <Description className="product-description" text={detailGroup.description}/></section>
                : detail.description
                  ? <Description className="product-description" text={detail.description}/>
                  : <p className="product-description">Thông tin giới thiệu đang được cập nhật.</p>}
              <dl className="product-meta">
                {detail.unit&&<div><dt>Đơn vị tính</dt><dd>{detail.unit}</dd></div>}
                {detailIsBook&&detail.isbn&&<div><dt>ISBN</dt><dd>{detail.isbn}</dd></div>}
                {detailIsBook&&detail.publication_year&&<div><dt>Năm xuất bản</dt><dd>{detail.publication_year}</dd></div>}
                {detailIsBook&&detail.publisher&&<div><dt>Nhà xuất bản</dt><dd>{detail.publisher}</dd></div>}
                {detailIsBook&&detail.category_name&&<div><dt>Danh mục sách</dt><dd>{detail.category_name}</dd></div>}
                {detailIsBook&&detail.genres.length>0&&<div><dt>Thể loại</dt><dd>{detail.genres.join(", ")}</dd></div>}
                {!detailIsBook&&detail.brand_origin&&<div><dt>Xuất xứ</dt><dd>{detail.brand_origin}</dd></div>}
                {!detailIsBook&&detail.manufactured_at&&<div><dt>Ngày sản xuất</dt><dd>{productionDate(detail.manufactured_at)}</dd></div>}
              </dl>
              <a className="shop-text-button" href="/#store-products"><ArrowLeft size={15}/> Tiếp tục mua sắm</a>
            </div>
          </div>:<div className="shop-empty"><b>Không tìm thấy sản phẩm</b><a href="/">Về trang chủ</a></div>}
      </section>}

      {page==="cart"&&<section className="shop-page cart-page">
        <div className="shop-page-heading"><span className="shop-kicker">GIỎ HÀNG LẠC VIỆT</span><h1>Giỏ hàng</h1>{cart&&<p>{count} sản phẩm đang có trong giỏ.</p>}</div>
        {!cart?cartPlaceholder:!cart.items.length?<div className="shop-empty shop-empty-card"><ShoppingCart size={40}/><b>Giỏ hàng đang trống</b><span>Chọn sản phẩm bạn yêu thích để bắt đầu mua sắm.</span><a className="shop-button shop-button-primary" href="/#store-products">Tiếp tục mua sắm <ArrowRight size={16}/></a></div>:
          <div className="cart-layout"><div className="cart-lines" aria-busy={busy}>
            <div className="cart-table-head"><span>Thông tin sản phẩm</span><span>Đơn giá</span><span>Số lượng</span><span>Thành tiền</span><span/></div>
            {cart.items.map(item=><article className="cart-line" key={item.product_code}>
            <div className="cart-line-product">
              <a className="cart-line-cover" href={item.url}><img src={productImageUrl(item.product_code,item.image_url)} alt={item.name} onError={handleProductImageError}/></a>
              <div className="cart-line-info"><a className="cart-line-title" href={item.url}>{item.name}</a>
                <small>Mã sản phẩm: {item.product_code}</small>
                <FlashLabel item={item} full/>
                {cartItemAttributes(item)&&<small className="cart-product-metadata">{cartItemAttributes(item)}</small>}
                <small>{item.available_quantity>0?"Còn "+item.available_quantity+" sản phẩm":"Tạm hết hàng"}</small>
                {item.available_quantity>0&&item.quantity>item.available_quantity&&
                  <button type="button" className="shop-text-button" disabled={busy}
                    onClick={()=>{cartEdit.current=changeQuantity(item.product_code,item.available_quantity);}}>
                    Giảm còn {item.available_quantity} sản phẩm
                  </button>}
              </div>
            </div>
            <strong className="cart-line-price">{money(item.unit_price)}</strong>
            <QuantityInput label={"Số lượng "+item.name} value={item.quantity}
              max={item.available_quantity} disabled={busy} commitOnBlur
              onChange={n=>{cartEdit.current=changeQuantity(item.product_code,n);}}/>
            <span className="cart-line-total" aria-live="polite">
              <LineTotal item={item} discount={selectedOffer?.line_discounts?.[item.product_code]} estimated/>
            </span>
            <button className="cart-remove" aria-label={"Xóa "+item.name} disabled={busy} onClick={()=>{cartEdit.current=changeQuantity(item.product_code,0);}}><Trash2 size={17}/></button>
          </article>)}<a className="shop-text-button" href="/#store-products"><ArrowLeft size={15}/> Tiếp tục mua sắm</a></div>
          <aside className="cart-summary"><h2>Thông tin đơn hàng</h2><div><span>Tạm tính</span><b>{money(subtotal)}</b></div>
            <div><span>Vận chuyển</span><span>{cart.internal_shipping_fee
              ? "Giao nội bộ · "+money(cart.internal_shipping_fee)+"/đơn" : "GHN tính phí khi thanh toán"}</span></div>
            {shelf}
            {!!selectedOffer?.saving&&<div className="voucher-saving"><span>Giảm tiền hàng dự kiến</span><b>−{money(selectedOffer.saving)}</b></div>}
            <div className="cart-total"><span>Tổng tiền hàng</span><strong>
              {!!selectedOffer?.saving&&<del>{money(subtotal)}</del>} {money(subtotal-(selectedOffer?.saving||0))}
            </strong></div>
            {editError&&<p className="shop-inline-error" role="alert">{editError} Vui lòng kiểm tra lại số lượng trước khi thanh toán.</p>}
            {unavailable&&<p className="shop-inline-error">Vui lòng giảm số lượng hoặc xóa sản phẩm hết hàng.</p>}
            <a className={"shop-button shop-button-primary shop-button-block "+(unavailable?"disabled-link":"")} aria-disabled={unavailable} aria-busy={busy} href={unavailable?undefined:"/checkout"} onClick={proceedToCheckout}>Tiến hành thanh toán <ArrowRight size={17}/></a>
            <small>Tồn kho và tổng tiền cuối cùng được máy chủ kiểm tra khi đặt hàng.</small>
          </aside></div>}
      </section>}

      {page==="checkout"&&<section className="shop-page checkout-page">
        <div className="shop-page-heading">
          <span className="shop-kicker">HOÀN TẤT ĐẶT HÀNG</span>
          <h1>Thanh toán</h1>
          <p>Kiểm tra địa chỉ nhận hàng, sản phẩm và phương thức thanh toán trước khi đặt đơn.</p>
        </div>
        {!cart?cartPlaceholder:!cart.items.length?<div className="shop-empty shop-empty-card"><ShoppingCart size={35}/><b>Giỏ hàng chưa có sản phẩm</b><a className="shop-button shop-button-primary" href="/">Chọn sản phẩm</a></div>:
          <div className="checkout-layout">
            {customer&&<section className="checkout-panel checkout-recipient-panel">
              <div className="checkout-section-heading">
                <MapPin size={19}/>
                <div><h2>Địa chỉ nhận hàng</h2></div>
                <a className="shop-text-button" href="/account/addresses">Sổ địa chỉ</a>
              </div>
              {addressesFailed?<div role="alert">Chưa tải được sổ địa chỉ. {retryPage}</div>:
                showAddressForm?addressEditor:<>
                  {addresses.length>0?<div className="checkout-addresses">{addresses.map(address=>
                    <label className={"checkout-address "+(activeAddress===address?"selected":"")} key={address.address_id}>
                      <input type="radio" name="saved-address" checked={activeAddress===address} disabled={busy}
                        onChange={()=>{setSelectedAddress(address.address_id);setError("");setNotice("");}}/>
                      <span><b>{address.full_name} · {address.phone}</b><small>{address.address_detail}, {address.commune}, {address.province}</small>
                        {address.is_default&&<em>Mặc định</em>}{address.requires_update&&<em className="address-update-label">Cần xác nhận</em>}
                      </span>
                    </label>)}</div>:<p>Bạn chưa có địa chỉ nhận hàng. Thêm địa chỉ vào sổ để tiếp tục.</p>}
                  {activeAddress?.requires_update&&<p role="alert" className="address-legacy-warning">
                    Bấm Chỉnh sửa để xác nhận lại tỉnh/thành và phường/xã.
                  </p>}
                  {activeAddress&&<LocationWarning regions={regions}/>}
                  <div className="checkout-address-actions">
                    {activeAddress&&<button type="button" className="shop-button shop-button-outline" disabled={busy}
                      onClick={()=>openAddressEditor(activeAddress)}><Pencil size={15}/> Chỉnh sửa</button>}
                    <button type="button" className="shop-text-button" disabled={busy} onClick={()=>openAddressEditor()}>
                      <Plus size={16}/> Thêm địa chỉ
                    </button>
                  </div>
                  {activeAddress&&!internalShipping&&<small>Shop tự gửi địa chỉ giao hàng cho GHN để tính phí.</small>}
                </>}
            </section>}
            <form className="checkout-order-form" onSubmit={placeOrder}>
            {!customer&&<section className="checkout-panel checkout-recipient-panel">
              <div className="checkout-section-heading">
                <MapPin size={19}/>
                <div><h2>Địa chỉ nhận hàng</h2><p>Thông tin người nhận và địa chỉ giao đơn hàng.</p></div>
              </div>
              <div className="checkout-fields checkout-address-fields">
                <Field label="Họ và tên người nhận" required value={checkout.receiver_name} onChange={v=>setCheckout(old=>({...old,receiver_name:v}))}/>
                <Field label="Số điện thoại" required value={checkout.receiver_phone} onChange={v=>setCheckout(old=>({...old,receiver_phone:v}))}/>
                <Field label="Email nhận thông báo" type="email" value={checkout.receiver_email} onChange={v=>setCheckout(old=>({...old,receiver_email:v}))}/>
                <LocationFields regions={regions} onSelect={setLocation}/>
                <Field label="Số nhà, tên đường, thôn/ấp hoặc tòa nhà" required wide
                  placeholder="Ví dụ: 12 Nguyễn Văn Linh, căn hộ 08.05"
                  value={checkout.address_detail} onChange={v=>setCheckout(old=>({...old,address_detail:v}))}/>
              </div>
              {!internalShipping&&<small>Shop tự gửi địa chỉ giao hàng cho GHN để tính phí.</small>}
              <p className="checkout-guest-note">Bạn đang đặt hàng với tư cách khách. <a href="/account">Đăng nhập</a> để lưu địa chỉ và xem lịch sử mua hàng.</p>
            </section>}

            <section className="checkout-panel checkout-products-panel">
              <div className="checkout-section-heading checkout-products-heading">
                <ShoppingBag size={19}/>
                <div><h2>Sản phẩm</h2><p>{cart.item_count} sản phẩm trong đơn hàng</p></div>
              </div>
              <div className="checkout-product-table-wrap">
                <table className="checkout-product-table">
                  <thead><tr><th>Sản phẩm</th><th>Đơn giá</th><th>Số lượng</th><th>Thành tiền</th></tr></thead>
                  <tbody>{cart.items.map(item=><tr key={item.product_code}>
                    <td><div className="checkout-product-info">
                      <img src={productImageUrl(item.product_code,item.image_url)} alt={item.name} loading="lazy" onError={handleProductImageError}/>
                      <span><b>{item.name}</b><small>Mã sản phẩm: {item.product_code}</small>{cartItemAttributes(item)&&<small>{cartItemAttributes(item)}</small>}</span>
                    </div></td>
                    <td data-label="Đơn giá"><FlashLabel item={item}/>{money(item.unit_price)}</td>
                    <td data-label="Số lượng">{item.quantity}</td>
                    <td data-label="Thành tiền"><LineTotal item={item} discount={lineDiscounts?.[item.product_code]} estimated={!quote}/></td>
                  </tr>)}</tbody>
                </table>
              </div>
            </section>

            <section className="checkout-panel checkout-delivery-panel">
              <div className="checkout-delivery-summary">
                <strong>Phương thức vận chuyển</strong>
                <div className={"checkout-delivery-title"+(quote?" quoted":"")}><Truck size={20}/><div>
                  <h2>{internalShipping?"Giao hàng nội bộ":"Giao Hàng Nhanh (GHN)"}</h2>
                  <p>{internalShipping?"Đơn thử nghiệm áp dụng một mức phí cho mọi địa chỉ.":
                    quote?"Mã vận đơn sẽ hiện trong chi tiết đơn khi nhà sách chuẩn bị hàng.":"Phí được tính theo địa chỉ, kiện hàng và cách thanh toán."}</p>
                </div>
                  {quote&&<span className="checkout-freight">
                    <strong aria-label={internalShipping?"Phí vận chuyển nội bộ":"Phí vận chuyển GHN"}>
                      {!!quote.shipping_discount&&<del>{money(quote.shipping_fee+quote.shipping_discount)}</del>}
                      {money(quote.shipping_fee)} <Check size={16}/>
                    </strong>
                    {!!quote.shipping_discount&&<small>Giảm {money(quote.shipping_discount)} phí vận chuyển</small>}
                  </span>}
                </div>
                {cart.ghn_available?<div className="ghn-quote" aria-live="polite">
                  {preview&&<div className="ghn-preview-offer">
                    <strong>{preview.message}</strong>
                    <small>Nếu địa chỉ đã đúng, bạn có thể thử xem trước vận đơn. Khi bấm nút dưới đây, Shop sẽ gửi tên, số điện thoại và địa chỉ người nhận cho GHN để tính phí. Thao tác này không tạo đơn.</small>
                    <button type="button" className="shop-button shop-button-secondary"
                      disabled={busy||!validContact} onClick={allowPreview}>
                      Cho phép xem trước với GHN
                    </button>
                  </div>}
                  {preview&&!validContact&&<small>Nhập tên và số điện thoại hợp lệ để xem trước.</small>}
                  {feeError?<><small role="alert" className="shop-inline-error">{feeError}</small>
                    <button type="button" className="shop-text-button" disabled={busy} onClick={retry}>Thử lại</button></>
                    :!preview&&<small>{quote?`Kiện ước tính ${quote.weight} g`:
                      quoting?"Đang tính phí giao hàng…":
                      showAddressForm?"Lưu địa chỉ để tính lại phí giao hàng.":
                      customer?"Chọn địa chỉ hợp lệ trong sổ để tính phí giao hàng.":
                      "Phí sẽ tự cập nhật khi bạn nhập đủ địa chỉ giao hàng."}</small>}
                </div>:<div className="ghn-quote" role="alert">
                  <small>GHN tạm thời chưa sẵn sàng. Giỏ hàng của bạn vẫn được giữ.</small>
                  <button type="button" className="shop-text-button" disabled={busy}
                    onClick={async()=>{setBusy(true);setError("");try{await loadCart();}
                      catch{setError("Không thể tải lại giỏ hàng.");}finally{setBusy(false);}}}>Kiểm tra lại GHN</button>
                </div>}
              </div>
              <label className="field checkout-note-field"><span>Lời nhắn cho nhà sách</span><textarea rows={3} value={checkout.note} onChange={e=>setCheckout(old=>({...old,note:e.target.value}))} placeholder="Ghi chú về đơn hàng hoặc thời gian nhận hàng..."/></label>
            </section>

            <section className="checkout-panel checkout-payment-panel">
              <div className="checkout-section-heading">
                <CreditCard size={19}/>
                <div><h2>Phương thức thanh toán</h2><p>Chọn cách thanh toán phù hợp cho đơn hàng.</p></div>
              </div>
              <div className="checkout-payments">
                <label className={checkout.payment_method==="COD"?"selected":""}>
                  <input type="radio" name="payment" checked={checkout.payment_method==="COD"} onChange={()=>setCheckout(old=>({...old,payment_method:"COD"}))}/>
                  <span><b>Thanh toán khi nhận hàng</b><small>Thanh toán trực tiếp cho nhân viên giao hàng.</small></span><Truck size={22}/>
                </label>
                <label className={checkout.payment_method==="VNPAY"?"selected":""}>
                  <input type="radio" name="payment" checked={checkout.payment_method==="VNPAY"} onChange={()=>setCheckout(old=>({...old,payment_method:"VNPAY"}))}/>
                  <span><b>Thanh toán trực tuyến qua VNPay</b><small>Thẻ ngân hàng, ứng dụng ngân hàng hoặc VNPay-QR.</small></span><CreditCard size={22}/>
                </label>
              </div>
            </section>

            <section className="checkout-panel checkout-voucher">
              <label htmlFor="voucher-code">Mã voucher</label>
              <div>
                <input id="voucher-code" placeholder="Nhập mã giảm giá" value={voucherDraft} maxLength={32}
                  autoComplete="off" disabled={busy} onChange={e=>setVoucherDraft(e.target.value.toUpperCase())}
                  onKeyDown={e=>{if(e.key==="Enter"){e.preventDefault();if(validVoucher&&changedVoucher)setVoucher(draftCode);}}}/>
                <button type="button" className="shop-button shop-button-secondary" disabled={busy||!validVoucher||!changedVoucher}
                  onClick={()=>setVoucher(draftCode)}>{voucher&&changedVoucher?"Thay mã":"Áp dụng"}</button>
                {(voucher||voucherDraft)&&(!selectedOffer||changedVoucher)&&<button type="button" disabled={busy} className="shop-text-button"
                  onClick={()=>{setVoucher("");setVoucherDraft("");}}>Bỏ mã</button>}
              </div>
              <small role="status">{changedVoucher ? (!validVoucher ?
                "Nhập 3–32 chữ cái không dấu, số, dấu gạch ngang hoặc gạch dưới, hoặc bấm Bỏ mã." :
                "Áp dụng mã để cập nhật số tiền trước khi đặt hàng.") :
                voucher&&quote?.voucher_code ? "Đã áp dụng "+voucher+" · Giảm "+money(saving)+(quote.shipping_discount?" phí vận chuyển":" tiền hàng")+
                  (quote.max_discount ? saving===quote.max_discount ? " (đã đạt mức tối đa)" :
                    " · Tối đa "+money(quote.max_discount)+"/đơn" : "") :
                voucher&&feeError ? feeError : voucher&&!feeRequest ? "Nhập đủ địa chỉ để kiểm tra mã và phí giao hàng." :
                "Mỗi đơn chỉ dùng một mã, kể cả mã giảm phí giao hàng."}</small>
              {shelf}
            </section>
            <section className="checkout-summary checkout-total-panel">
              <a className="shop-text-button" href="/cart"><ArrowLeft size={15}/> Quay lại giỏ hàng</a>
              <CheckoutBreakdown cart={cart} quote={quote} quoting={quoting}/>
              {unavailable&&<p className="shop-inline-error">Có sản phẩm vượt tồn kho. Vui lòng quay lại giỏ hàng để điều chỉnh số lượng.</p>}
              {!showAddressForm&&error&&<p className="shop-inline-error">{error}</p>}
            </section>
            <div className="checkout-footer-actions">
              <div className="checkout-total-final" aria-live="polite">
                <span>Tổng thanh toán <strong>{quote?money(quote.total):"—"}</strong></span>
                {saving+flashSaving(cart)>0&&<b>Tiết kiệm {money(saving+flashSaving(cart))}</b>}
              </div>
              <button className="shop-button shop-button-primary" disabled={pendingAddress||busy||checkingCart||unavailable||quoting||!quote||changedVoucher}>{busy?"Đang xử lý...":checkout.payment_method==="VNPAY"?"Tiếp tục đến VNPay":"Đặt hàng"} <ArrowRight size={17}/></button>
            </div>
            </form>
          </div>}
      </section>}

      {page==="account"&&<section className="shop-page account-page">
        <div className="shop-page-heading"><span className="shop-kicker">KHÔNG GIAN CỦA BẠN</span><h1>{customer?"Tài khoản của tôi":"Đăng nhập Lạc Việt"}</h1><p>Quản lý thông tin cá nhân, địa chỉ và lịch sử mua hàng.</p></div>
        {authAction?<div className="auth-card auth-action-card">
          <div className="auth-intro"><ShieldCheck size={31}/>
            <h2>{authAction.kind==="verify-email"?"Xác minh email":"Đặt lại mật khẩu"}</h2>
            <p>{authAction.kind==="verify-email"
              ?"Xác nhận địa chỉ email để kích hoạt tài khoản Shop."
              :"Tạo mật khẩu mới cho tài khoản của bạn."}</p>
          </div>
          <form className="shop-form" onSubmit={completeCustomerAuthAction}>
            {authAction.kind==="reset-password"&&<>
              <Field label="Mật khẩu mới" type="password" required minLength={8}
                value={authActionForm.new_password}
                onChange={value=>setAuthActionForm(old=>({...old,new_password:value}))}/>
              <Field label="Xác nhận mật khẩu mới" type="password" required minLength={8}
                value={authActionForm.confirm_password}
                onChange={value=>setAuthActionForm(old=>({...old,confirm_password:value}))}/>
              <small>Mật khẩu phải có tối thiểu 8 ký tự.</small>
            </>}
            <button className="shop-button shop-button-primary shop-button-block" disabled={busy}>
              {busy?"Đang xử lý...":authAction.kind==="verify-email"?"Xác minh email":"Đặt lại mật khẩu"}
            </button>
          </form>
          {authFeedback&&<div className={"auth-feedback "+authFeedback.type} role={authFeedback.type==="success"?"status":"alert"}>{authFeedback.message}</div>}
          <button type="button" className="shop-text-button auth-back-button"
            onClick={()=>{setAuthAction(null);setAuthFeedback(null);}}>Quay lại đăng nhập</button>
        </div>:!customer?<div className="auth-card">
          <div className="auth-intro"><UserRound size={31}/>
            <h2>{authMode==="login"?"Chào mừng trở lại":authMode==="register"?"Tạo tài khoản Lạc Việt":"Khôi phục mật khẩu"}</h2>
            <p>{authMode==="login"?"Đăng nhập để xem giỏ hàng và theo dõi đơn hàng."
              :authMode==="register"?"Đã mua tại quầy? Hãy đăng ký bằng email đã cung cấp và xác minh email để dùng chung điểm hội viên."
              :"Nhập email đã đăng ký để nhận liên kết đặt lại mật khẩu."}</p>
          </div>
          {authMode!=="forgot"?<div className="auth-tabs">
            <button type="button" className={authMode==="login"?"active":""}
              onClick={()=>{setAuthMode("login");setError("");setAuthFeedback(null);}}>Đăng nhập</button>
            <button type="button" className={authMode==="register"?"active":""}
              onClick={()=>{setAuthMode("register");setError("");setAuthFeedback(null);}}>Tạo tài khoản</button>
          </div>:null}
          <form className="shop-form" onSubmit={submitAuth}>
            {authMode==="register"&&<>
              <Field label="Họ và tên" required value={auth.full_name}
                onChange={value=>setAuth(old=>({...old,full_name:value}))}/>
              <Field label="Số điện thoại" required value={auth.phone}
                onChange={value=>setAuth(old=>({...old,phone:value}))}/>
            </>}
            <Field label="Email" type="email" required value={auth.email}
              onChange={value=>setAuth(old=>({...old,email:value}))}/>
            {authMode!=="forgot"&&<>
              <Field key={authMode} label="Mật khẩu" type="password" required
                autoComplete={authMode==="login"?"current-password":"new-password"}
                minLength={authMode==="register"?8:undefined}
                value={auth.password} onChange={value=>setAuth(old=>({...old,password:value}))}/>
              {authMode==="register"&&<small>Mật khẩu cần tối thiểu 8 ký tự.</small>}
            </>}
            {authMode==="login"&&<div className="auth-link-row">
              <button type="button" onClick={()=>{setAuthMode("forgot");setError("");setNotice("");setAuthFeedback(null);}}>
                Quên mật khẩu?
              </button>
              <button type="button" disabled={busy} onClick={resendCustomerVerification}>
                Gửi lại email xác minh
              </button>
            </div>}
            <button className="shop-button shop-button-primary shop-button-block" disabled={busy}>
              {busy?"Đang xử lý...":authMode==="login"?"Đăng nhập":authMode==="register"?"Tạo tài khoản":"Gửi hướng dẫn đặt lại"}
            </button>
          </form>
          {authFeedback&&<div className={"auth-feedback "+authFeedback.type} role={authFeedback.type==="success"?"status":"alert"}>{authFeedback.message}</div>}
          {authMode==="forgot"
            ?<p className="auth-guest"><button type="button" onClick={()=>setAuthMode("login")}>Quay lại đăng nhập</button></p>
            :<p className="auth-guest">Bạn vẫn có thể <a href="/">mua hàng không cần đăng ký</a>.</p>}
        </div>:<div className="account-layout">
          <aside className="account-sidebar"><div className="account-profile"><span><UserRound size={24}/></span><b>{customer.full_name}</b><small>{customer.email}</small></div>
            <a className="active" href="/account"><UserRound size={17}/> Hồ sơ tài khoản</a>
            <a href="/account/addresses"><MapPin size={17}/> Sổ địa chỉ</a><a href="/orders"><ClipboardList size={17}/> Đơn hàng của tôi</a>
            <button onClick={logout} disabled={busy}><LogOut size={17}/> Đăng xuất</button>
          </aside>
          <div className="account-content account-main-content">
            {customer.membership
              ? <MemberCard member={customer.membership} name={customer.full_name} code={customer.customer_code} api={api}/>
              : <header className="account-welcome-card">
              <span className="account-welcome-avatar"><UserRound size={28}/></span>
              <div className="account-welcome-copy">
                <small>KHÔNG GIAN CỦA BẠN</small><h2>Xin chào, {customer.full_name}</h2>
                <p>Quản lý hồ sơ, bảo mật và thông tin giao hàng của bạn.</p>
              </div>
              <div className="account-welcome-meta"><span>Email tài khoản</span><strong>{customer.email}</strong></div>
            </header>}
            <section className="account-section-card">
              <div className="account-panel-heading">
                <div><h2>Thông tin tài khoản</h2><p>Cập nhật thông tin dùng cho những lần mua hàng tiếp theo.</p></div>
                <span className="account-section-symbol"><UserRound size={20}/></span>
              </div>
              <dl className="account-profile-data"><div><dt>Email đăng nhập</dt><dd>{customer.email}</dd></div></dl>
              <form className="shop-form account-profile-form" onSubmit={saveCustomerProfile}>
                <Field label="Họ và tên" required value={profileForm.full_name}
                  onChange={value=>{setProfileFeedback(null);setProfileForm(old=>({...old,full_name:value}));}}/>
                <Field label="Số điện thoại" required value={profileForm.phone}
                  onChange={value=>{setProfileFeedback(null);setProfileForm(old=>({...old,phone:value}));}}/>
                <small className="account-form-hint">Email hiện được dùng làm tên đăng nhập và chưa thể thay đổi.</small>
                {profileFeedback&&<div className={"account-form-feedback account-profile-feedback "+profileFeedback.type} role={profileFeedback.type==="error"?"alert":"status"}>{profileFeedback.message}</div>}
                <div className="account-form-actions"><button className="shop-button shop-button-primary" disabled={busy}>{busy?"Đang lưu...":"Lưu thông tin"}</button></div>
              </form>
            </section>
            <section className="account-section-card account-password-section">
              <div className="account-panel-heading">
                <div><h2>Đổi mật khẩu</h2><p>Mật khẩu mới phải có ít nhất 8 ký tự. Bạn sẽ được giữ phiên đăng nhập hiện tại.</p></div>
                <span className="account-section-symbol"><ShieldCheck size={20}/></span>
              </div>
              <form className="shop-form account-password-form" onSubmit={changeCustomerPassword}>
                <Field label="Mật khẩu hiện tại" type="password" autoComplete="current-password" required value={passwordForm.current_password}
                  onChange={value=>{setPasswordFeedback(null);setPasswordForm(old=>({...old,current_password:value}));}}/>
                <Field label="Mật khẩu mới" type="password" required minLength={8} value={passwordForm.new_password}
                  onChange={value=>{setPasswordFeedback(null);setPasswordForm(old=>({...old,new_password:value}));}}/>
                <Field label="Xác nhận mật khẩu mới" type="password" required minLength={8} value={passwordForm.confirm_password}
                  onChange={value=>{setPasswordFeedback(null);setPasswordForm(old=>({...old,confirm_password:value}));}}/>
                {passwordFeedback&&<div className={"account-form-feedback account-password-feedback "+passwordFeedback.type} role={passwordFeedback.type==="error"?"alert":"status"}>{passwordFeedback.message}</div>}
                <div className="account-form-actions">
                  <button className="shop-button shop-button-primary" disabled={busy}>
                    {busy?"Đang cập nhật...":<><ShieldCheck size={16}/> Đổi mật khẩu</>}
                  </button>
                </div>
              </form>
            </section>
            <div className="account-shortcuts"><a href="/account/addresses"><MapPin size={19}/><b>Quản lý địa chỉ</b><span>Lưu và chọn địa chỉ giao hàng</span></a>
              <a href="/orders"><Package size={19}/><b>Đơn hàng của tôi</b><span>Xem trạng thái và lịch sử mua hàng</span></a></div>
            <div className="account-footer-action"><button className="shop-button shop-button-outline" onClick={logout} disabled={busy}><LogOut size={16}/> Đăng xuất</button></div>
          </div>
        </div>}
      </section>}

      {page==="addresses"&&<section className="shop-page">
        <div className="shop-page-heading"><span className="shop-kicker">TÀI KHOẢN KHÁCH HÀNG</span><h1>Sổ địa chỉ</h1><p>Địa chỉ được lưu riêng cho tài khoản của bạn.</p></div>
        {!customer?<div className="shop-empty shop-empty-card"><UserRound size={35}/><b>Đăng nhập để quản lý địa chỉ</b><a className="shop-button shop-button-primary" href="/account">Đăng nhập</a></div>:
          <div className="account-layout">
            <aside className="account-sidebar"><div className="account-profile"><span><UserRound size={24}/></span><b>{customer.full_name}</b><small>{customer.email}</small></div>
              <a href="/account"><UserRound size={17}/> Hồ sơ tài khoản</a><a className="active" href="/account/addresses"><MapPin size={17}/> Sổ địa chỉ</a>
              <a href="/orders"><ClipboardList size={17}/> Đơn hàng của tôi</a><button onClick={logout}><LogOut size={17}/> Đăng xuất</button></aside>
            <div className="account-content">
              <div className="account-panel-heading"><div><h2>Địa chỉ giao hàng</h2><p>Chọn tỉnh/thành phố, phường/xã theo mã hành chính mới; nhập số nhà và tên đường ở phần địa chỉ chi tiết.</p></div>
                <button className="shop-button shop-button-primary" onClick={()=>openAddressEditor()}><Plus size={16}/> Thêm địa chỉ</button></div>
              {loading?<div className="shop-loading">Đang tải địa chỉ...</div>:addresses.length===0&&!showAddressForm?<div className="shop-empty"><MapPin size={32}/><b>Bạn chưa lưu địa chỉ nào</b><span>Thêm địa chỉ để thanh toán nhanh hơn.</span></div>:null}
              <div className="saved-address-list">{addresses.map(address=><article className="saved-address" key={address.address_id}>
                <div className="saved-address-main"><div><b>{address.full_name}</b><span>{address.phone}</span>{address.is_default&&<em>Địa chỉ mặc định</em>}</div>
                  <p>{address.address_detail}, {address.commune}, {address.province}</p>
                   {address.requires_update&&<small className="address-legacy-warning">Địa chỉ cần được xác nhận lại theo danh mục GHN hiện tại.</small>}
                </div>
                <div className="saved-address-actions">{!address.is_default&&<button onClick={()=>setDefault(address)}>Đặt mặc định</button>}
                  <button onClick={()=>openAddressEditor(address)}><Pencil size={14}/> Sửa</button>
                  <button className="danger" disabled={busy} onClick={()=>deleteAddress(address)}><Trash2 size={14}/> Xóa</button></div>
              </article>)}</div>
              {addressEditor}
            </div>
          </div>}
      </section>}

      {page==="orders"&&<section className="shop-page">
        <h1>Đơn hàng của tôi</h1>
        {!customer?<div className="shop-empty shop-empty-card"><UserRound size={34}/><b>Đăng nhập để xem đơn hàng</b><a className="shop-button shop-button-primary" href="/account">Đăng nhập</a></div>:<>
          <div className="orders-toolbar">
            <label className="orders-search">
              <Search size={16}/>
              <input aria-label="Tìm mã đơn hàng" maxLength={24} value={ordersKeyword}
                onChange={event=>{setOrdersKeyword(event.target.value);setOrdersPage(0);}}
                placeholder="Mã đơn, hóa đơn"/>
            </label>
            <select aria-label="Lọc trạng thái đơn hàng" value={ordersStatus}
              onChange={event=>{setOrdersStatus(event.target.value);setOrdersPage(0);}}>
              <option value="">Tất cả trạng thái</option>
              {historyStatuses[ordersChannel].map(([value,label])=><option key={value} value={value}>{label}</option>)}
            </select>
          </div>
          <div className="orders-channels" role="group" aria-label="Lọc theo kênh mua">
            {(["all","online","pos"] as const).map(channel=><button key={channel} type="button"
              aria-pressed={channel===ordersChannel} onClick={()=>{
                if(channel===ordersChannel)return;
                setOrdersChannel(channel);setOrdersPage(0);
                if(!historyStatuses[channel].some(([value])=>value===ordersStatus))setOrdersStatus("");
              }}>{channel==="all"?"Tất cả":channel==="online"?<><ShoppingBag size={16}/> Online</>:<><Store size={16}/> Tại quầy</>}</button>)}
          </div>
          {loading?<div className="shop-loading">Đang tải đơn hàng...</div>:ordersError?
            <div className="shop-empty shop-empty-card" role="alert"><b>{ordersError}</b>{retryPage}</div>:orders.length?
            <div className="purchase-list">
              {orders.map(item=><OrderCard key={item.channel+"-"+item.order_code} order={item} onContact={()=>setChatOpen(true)}/>)}
              <div className="orders-pagination">
                <span>
                  Trang {ordersPage+1} / {Math.max(1,Math.ceil(ordersTotal/ORDER_PAGE_SIZE))}
                  {" · "}{ordersTotal.toLocaleString("vi-VN")} đơn hàng
                </span>
                <div>
                  <button className="shop-button shop-button-outline" disabled={ordersPage===0||loading}
                    onClick={()=>setOrdersPage(value=>Math.max(0,value-1))}>Trước</button>
                  <button className="shop-button shop-button-outline"
                    disabled={(ordersPage+1)*ORDER_PAGE_SIZE>=ordersTotal||loading}
                    onClick={()=>setOrdersPage(value=>value+1)}>Tiếp</button>
                </div>
              </div>
            </div>:
            <div className="shop-empty shop-empty-card"><Package size={34}/>
              <b>{ordersKeyword||ordersStatus?"Không tìm thấy đơn hàng phù hợp":ordersChannel==="pos"?"Bạn chưa có hóa đơn tại quầy":ordersChannel==="online"?"Bạn chưa có đơn online":"Bạn chưa có đơn hàng nào"}</b>
              <span>{ordersKeyword||ordersStatus?"Hãy thử đổi mã, kênh mua hoặc trạng thái.":ordersChannel==="pos"?"Cung cấp email hội viên khi thanh toán để lưu hóa đơn tại đây.":"Lịch sử mua hàng của bạn sẽ xuất hiện tại đây."}</span>
              {!(ordersKeyword||ordersStatus)&&ordersChannel!=="pos"&&<a className="shop-button shop-button-primary" href="/">Khám phá sản phẩm</a>}
            </div>}
        </>}
      </section>}

      {page==="lookup"&&<section className="shop-page lookup-page">
        <div className="shop-page-heading"><span className="shop-kicker">HỖ TRỢ ĐƠN HÀNG</span><h1>Tra cứu đơn hàng</h1><p>Nhập mã đơn hàng và số điện thoại người nhận để xem tiến trình xử lý.</p></div>
        <form className="lookup-card shop-form" onSubmit={submitLookup}><div className="lookup-icon"><ClipboardList size={29}/></div>
          <Field label="Mã đơn hàng" required value={lookupForm.order_code} onChange={v=>setLookupForm(old=>({...old,order_code:v.toUpperCase()}))} placeholder="Ví dụ: DH..."/>
          <Field label="Số điện thoại nhận hàng" required value={lookupForm.receiver_phone} onChange={v=>setLookupForm(old=>({...old,receiver_phone:v}))} placeholder="Số điện thoại khi đặt hàng"/>
          <small>Cần nhập đúng cả mã đơn và số điện thoại đã cung cấp khi đặt hàng.</small>
          <button className="shop-button shop-button-primary shop-button-block" disabled={busy}>{busy?"Đang tra cứu...":"Tra cứu đơn hàng"} <Search size={17}/></button>
        </form>
        {lookupResult&&<div className="lookup-result"><OrderView order={lookupResult}/></div>}
      </section>}

      {page==="payment"&&<section className="shop-page">
        <div className="shop-empty shop-empty-card">
          <CreditCard size={35}/>
          <b>{paymentResult?.payment_status==="CHO_HOAN_TIEN"?"Đang chờ hoàn tiền":
            paymentResult?.status==="success"?"Thanh toán thành công":
            paymentResult?.status==="failed"?"Thanh toán không thành công":
            paymentResult?.status==="refunded"?"Giao dịch đã được hoàn tiền":
            paymentResult?.status==="expired"?"Đơn hàng hết hạn thanh toán":
            paymentReturnStatus==="invalid"?"Không xác minh được kết quả trả về":
            paymentReturnStatus==="failed"?"VNPay trả về giao dịch không thành công":
            paymentReturnStatus==="success"?"VNPay đã báo thành công – đang đối chiếu":
            "Đang xác nhận thanh toán"}</b>
          <span>
            {paymentResult?.payment_status==="CHO_HOAN_TIEN"
              ? "Nhà sách đang đối soát khoản đã thanh toán qua VNPay để hoàn tiền cho bạn. Bạn không cần thanh toán lại."
              : paymentResult?.status==="success"
              ? "VNPay đã được máy chủ xác nhận. Đơn hàng "+paymentResult.order_code+" đã ghi nhận thanh toán."
              : paymentResult?.status==="failed"
              ? "Giao dịch được máy chủ ghi nhận thất bại. Bạn có thể xem chi tiết đơn hàng."
              : paymentResult?.status==="refunded"
              ? "Giao dịch đã được hoàn tiền. Xem chi tiết đơn hàng để biết thêm thông tin."
              : paymentResult?.status==="expired"
              ? "Thời hạn thanh toán đã kết thúc và giữ hàng đã được giải phóng. Nếu VNPay đã thu tiền muộn, giao dịch sẽ được chuyển sang chờ hoàn tiền."
              : paymentError
              ? paymentError
              : paymentReturnStatus==="failed"
              ? "VNPay báo giao dịch không thành công. Trạng thái đơn hàng sẽ được đồng bộ từ máy chủ."
              : paymentReturnStatus==="success"
              ? "Lạc Việt đã nhận Return báo thành công từ VNPay. Hệ thống đang đối chiếu IPN và trạng thái trong database. Chưa thanh toán lại trong lúc này."
              : paymentChecking
              ? "Đã quay lại từ VNPay. Lạc Việt đang chờ IPN hợp lệ và kiểm tra trạng thái tự động. Vui lòng không thanh toán lại trong lúc này."
              : "Chưa nhận được xác nhận cuối cùng từ VNPay. Giao dịch vẫn đang chờ IPN cập nhật từ máy chủ."}
          </span>
          {paymentResult?.order_code&&<a className="shop-button shop-button-primary" href={"/orders/"+encodeURIComponent(paymentResult.order_code)}>Xem chi tiết đơn hàng</a>}
          {(paymentResult?.status==="processing"||paymentError)&&<button type="button" className="shop-button shop-button-outline"
            disabled={paymentChecking} onClick={()=>setPaymentRetry(value=>value+1)}>
            {paymentChecking?"Đang kiểm tra...":"Kiểm tra trạng thái lại"}
          </button>}
          {!paymentResult?.order_code&&<a className="shop-button shop-button-outline" href="/orders/lookup">Tra cứu đơn hàng</a>}
        </div>
      </section>}

      {page==="order"&&<section className="shop-page">
        {loading&&!order?<div className="shop-loading">Đang tải chi tiết đơn hàng...</div>:order?<><OrderView
          order={order}
          onRefresh={()=>void refreshOrderDetails()}
          refreshing={refreshingOrder}
        />
          <div className="order-bottom-actions">
            <a className="shop-button shop-button-outline" href={customer?"/orders":"/orders/lookup"}><ArrowLeft size={16}/> Quay lại</a>
            <div className="order-bottom-action-group">
              {customer&&["CHO_XAC_NHAN","DA_XAC_NHAN"].includes(order.status)&&order.payment_status==="COD_CHO_THU"&&
                <button type="button" className="shop-button shop-button-danger" disabled={busy} onClick={()=>void cancelCustomerOrder()}>
                  {busy?"Đang hủy...":"Hủy đơn hàng"}
                </button>}
              {customer&&order.status==="DA_GIAO"&&
                <button type="button" className="shop-button shop-button-primary" disabled={busy} onClick={()=>void completeCustomerOrder()}>
                  {busy?"Đang xử lý...":"Hoàn tất đơn"}
                </button>}
              {customer&&["CHO_XAC_NHAN","DA_XAC_NHAN"].includes(order.status)&&order.payment_status!=="COD_CHO_THU"&&
                <small className="order-cancel-note">Đơn này chưa đủ điều kiện tự hủy. Đơn thanh toán trực tuyến cần được kiểm tra hoàn tiền trước khi hủy.</small>}
              <a className="shop-button shop-button-primary" href="/#store-products">Tiếp tục mua sắm <ArrowRight size={16}/></a>
            </div>
          </div>
        </>:<div className="shop-empty shop-empty-card"><Package size={35}/><b>Không thể tải đơn hàng</b><span>Đơn khách vãng lai có thể tra cứu bằng mã đơn và số điện thoại.</span><a className="shop-button shop-button-primary" href="/orders/lookup">Tra cứu đơn hàng</a></div>}
      </section>}

      {page==="not-found"&&<section className="shop-page"><div className="shop-empty shop-empty-card"><BookOpen size={35}/><b>Trang bạn tìm không tồn tại</b><a className="shop-button shop-button-primary" href="/">Về trang chủ</a></div></section>}
    </>}
    </main>
    <footer className="shop-footer">
      <div className="shop-footer-main"><div className="shop-footer-brand"><span className="shop-brand-mark"><b>LV</b></span><div><b>Nhà sách Lạc Việt</b><small>Tri thức · Sáng tạo · Tiện ích</small></div></div>
        <p>Không gian mua sắm sách và nhiều sản phẩm hữu ích cho học tập, công việc và cuộc sống.</p></div>
      <div className="shop-footer-col"><b>Hỗ trợ khách hàng</b><a href="/orders/lookup">Tra cứu đơn hàng</a><a href="/cart">Giỏ hàng</a><a href="/account">Tài khoản</a></div>
      <div className="shop-footer-col"><b>Dịch vụ</b><span>Thanh toán COD và VNPay</span><span>Giao hàng theo cấu hình cửa hàng</span><span>Bảo mật thông tin khách hàng</span></div>
    </footer>
    <div className="shop-footer-bottom">© {vietnamIso().slice(0,4)} Nhà sách Lạc Việt · Tri thức, sáng tạo và tiện ích</div>
  </div>;
}
export default StorefrontApp;
