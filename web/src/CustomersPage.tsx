import { useEffect, useState } from "react";
import {
  Award, ChevronDown, ChevronLeft, ChevronRight, Gem, LoaderCircle, Mail,
  Phone, ReceiptText, RefreshCw, Search, ShoppingBag, Store, X,
} from "lucide-react";
import { apiRequest } from "./api";
import { ModalDialog } from "./ModalDialog";
import { paymentNames, statusNames } from "./onlineOrderLabels";
import "./customers.css";

type Money = number | string;
type Customer = {
  code:string; name:string; phone:string|null; email:string|null; status:string; from_counter:boolean;
  tier:number|null; orders:number|null; spend:Money|null; last_purchase:string|null; year:number;
  next_orders:number|null; next_spend:number|null;
};
type Purchase = {
  code:string; channel:"online"|"pos"; created_at:string; delivered_at:string|null; status:string;
  payment:string; total:Money; shipping:Money; discount:Money; refunded:Money; annual_credit:Money|null;
  lines:{code:string; name:string; quantity:number; price:Money; discount?:Money}[];
};
type Results<T> = {items:T[];total:number};
const PAGE_SIZE = 20;
const HISTORY_SIZE = 10;
const tiers = ["Tất cả hạng","Đồng","Bạc","Vàng","Kim cương"];
const channels = {all:"Tất cả",online:"Online",pos:"Tại quầy"};
const posStates:Record<string,string> = {
  DA_THANH_TOAN:"Đã thanh toán", DA_DOI:"Đã đổi hàng", HOAN_MOT_PHAN:"Hoàn một phần",
  DA_HOAN_TIEN:"Đã hoàn tiền", DA_HUY:"Đã hủy",
};
const methods:Record<string,string> = {TIEN_MAT:"Tiền mặt",CHUYEN_KHOAN:"Chuyển khoản",VNPAY:"VNPAY"};
const money = (value:Money) => Number(value).toLocaleString("vi-VN",{maximumFractionDigits:2})+" đ";
// API trả ngày giờ của cả hai kênh theo giờ Việt Nam.
function dateTime(value:string) {
  const [day,time] = value.split("T");
  return day.split("-").reverse().join("/")+" · "+time.slice(0,5);
}

function useCustomersApi<T>(path:string, body?:string) {
  const [data,setData] = useState<T>();
  const [error,setError] = useState("");
  const [refresh,setRefresh] = useState(0);
  useEffect(()=>{
    const request = new AbortController();
    const {signal} = request;
    setData(undefined);
    setError("");
    apiRequest<T>("/api/v1/customers"+path,{signal,method:body?"POST":"GET",body})
      .then(result=>{if(!signal.aborted)setData(result)})
      .catch(reason=>{if(!signal.aborted)setError(reason.message)});
    return ()=>request.abort();
  },[path,body,refresh]);
  return {data,error,reload:()=>setRefresh(n=>n+1)};
}

function Tier({customer:c}:{customer:Customer}) {
  if(!c.tier)return <span className="customer-muted">{c.status==="TAM_KHOA"?"Tạm khóa":
    c.status==="NGUNG_HOAT_DONG"?"Ngừng hoạt động":"Chưa có hạng"}</span>;
  const Icon = c.tier===4 ? Gem : Award;
  return <span className="customer-tier" data-tier={c.tier}><Icon size={14}/>{tiers[c.tier]}</span>;
}

function Avatar({name}:{name:string}) {
  const words = name.trim().split(/\s+/);
  return <span aria-hidden="true" className="customer-avatar">
    {((words.length>1?words[0][0]:"") + words[words.length-1].slice(0,1)).toLocaleUpperCase("vi-VN")}
  </span>;
}

function Pager({offset,size,total,change,noun}:{
  offset:number;size:number;total:number;change:(offset:number)=>void;noun:string;
}) {
  return <div className="customer-pager">
    <span>{total? (offset+1)+"–"+Math.min(offset+size,total)+" / "+total+" "+noun:"Chưa có kết quả"}</span>
    {(offset>0||total>size)&&<div>
      <button type="button" aria-label="Trang trước" disabled={!offset} onClick={()=>change(Math.max(0,offset-size))}><ChevronLeft size={17}/></button>
      <button type="button" aria-label="Trang sau" disabled={offset+size>=total} onClick={()=>change(offset+size)}><ChevronRight size={17}/></button>
    </div>}
  </div>;
}

function LoadState({error,retry}:{error:string;retry:()=>void}) {
  return error?<div role="alert" className="business-error"><span>{error}</span><button onClick={retry}>Thử lại</button></div>:
    <div role="status" className="business-loading"><LoaderCircle className="spin" size={18}/>Đang tải…</div>;
}

function PurchaseRow({item:p,year,member}:{item:Purchase;year:number;member:boolean}) {
  const online = p.channel==="online";
  const Icon = online?ShoppingBag:Store;
  const state = (online?statusNames:posStates)[p.status]??p.status;
  const payment = (online?paymentNames:methods)[p.payment]??p.payment;
  const updated = ["DA_HUY","DA_HOAN_TIEN","HOAN_MOT_PHAN","CHO_HOAN_TIEN","DA_DOI"].includes(p.status);
  const style = updated?"adjusted":p.annual_credit!==null?"counted":"other";
  return <details className="customer-purchase">
    <summary>
      <span className="purchase-icon" data-channel={p.channel}><Icon size={18}/></span>
      <span className="purchase-id"><b>{p.code}</b><small>{channels[p.channel]} · {dateTime(p.created_at)}</small></span>
      <span className="purchase-state" data-state={style}>{state}</span>
      <span className="purchase-total">{money(p.total)}</span>
      <ChevronDown size={16} aria-hidden="true"/>
    </summary>
    <div className="purchase-info">
      <div className="purchase-meta"><span>{payment}</span>{p.delivered_at&&<span>Giao thành công · {dateTime(p.delivered_at)}</span>}</div>
      {p.lines.map(line=><div className="purchase-line" key={line.code}>
        <div><b>{line.name}</b><small>{line.code} · {line.quantity} × {money(line.price)}</small></div>
        <span>{money(line.quantity*Number(line.price))}</span>
      </div>)}
      <dl>
        {Number(p.discount)>0&&<><dt>Giảm giá</dt><dd>−{money(p.discount)}</dd></>}
        {online&&<><dt>Phí giao hàng</dt><dd>{money(p.shipping)}</dd></>}
        <dt>Tổng đơn</dt><dd>{money(p.total)}</dd>
        {Number(p.refunded)>0&&<><dt>Đã hoàn</dt><dd>{money(p.refunded)}</dd></>}
        {member&&<><dt>Tính hạng {year}</dt><dd>{p.annual_credit===null?"Không tính":money(p.annual_credit)}</dd></>}
      </dl>
    </div>
  </details>;
}

function MemberSummary({customer:c}:{customer:Customer}) {
  if(!c.tier)return <small>Hồ sơ này hiện chưa được xét hạng hội viên.</small>;
  const orders = c.orders??0;
  const spend = Number(c.spend??0);
  return <section className="customer-year" aria-label={"Tích lũy năm "+c.year}>
    <div><span>Đơn hàng {c.year}</span>
      <p><b>{orders}</b>{c.next_orders&&<span> / {c.next_orders}</span>}</p>
      {c.next_orders&&<progress aria-label="Tiến độ số đơn" value={Math.min(orders,c.next_orders)} max={c.next_orders}/>}
    </div>
    <div><span>Chi tiêu {c.year}</span>
      <p><b>{money(spend)}</b>{c.next_spend&&<span> / {money(c.next_spend)}</span>}</p>
      {c.next_spend&&<progress aria-label="Tiến độ chi tiêu" value={Math.min(spend,c.next_spend)} max={c.next_spend}/>}
    </div>
    <small>{c.next_orders&&c.next_spend?
      "Để lên hạng "+tiers[c.tier+1]+", cần thêm "+[
        orders<c.next_orders?(c.next_orders-orders)+" đơn":"",
        spend<c.next_spend?money(c.next_spend-spend):"",
      ].filter(Boolean).join(" và ")+".":"Đã đạt hạng cao nhất."}</small>
  </section>;
}

function CustomerHistory({selected,close}:{selected:Customer;close:()=>void}) {
  const [channel,setChannel] = useState("all");
  const [credited,setCredited] = useState(false);
  const [offset,setOffset] = useState(0);
  const path="/"+encodeURIComponent(selected.code)+"/purchases?"+new URLSearchParams({
    channel,credited:String(credited),offset:String(offset),limit:String(HISTORY_SIZE),
  });
  const {data,error,reload} = useCustomersApi<Results<Purchase>&{customer:Customer}>(path);
  const c = data?.customer??selected;
  return <ModalDialog label={"Khách hàng "+c.name} className="customer-dialog" onDismiss={close}>
    <header className="customer-heading">
      <Avatar name={c.name}/>
      <div><div className="customer-title"><h2>{c.name}</h2><Tier customer={c}/></div>
        <small>{c.code} · {c.from_counter?"Tạo tại quầy":"Tạo trên Shop"}</small>
      </div>
      <button type="button" className="icon-button" aria-label="Đóng" onClick={close}><X size={19}/></button>
    </header>
    <div className="customer-body">
      <div className="customer-contact">
        {c.phone&&<span><Phone size={15}/>{c.phone}</span>}
        {c.email&&<span><Mail size={15}/>{c.email}</span>}
      </div>
      <MemberSummary customer={c}/>
      <div className="customer-subtitle"><ReceiptText size={18}/><h3>Lịch sử mua hàng</h3></div>
      <div className="purchase-options">
        <div role="group" aria-label="Kênh mua hàng">
          {Object.entries(channels).map(([key,label])=><button key={key} aria-pressed={key===channel}
            onClick={()=>{setChannel(key);setOffset(0)}}>{label}</button>)}
        </div>
        {!!c.tier&&<label><input type="checkbox" checked={credited}
          onChange={e=>{setCredited(e.target.checked);setOffset(0)}}/>Chỉ đơn tính hạng {c.year}</label>}
      </div>
      {!data?<LoadState error={error} retry={reload}/>:<>
        {data.items.length?data.items.map(p=><PurchaseRow key={p.channel+p.code} item={p} year={c.year} member={!!c.tier}/>):
          <div className="customer-empty">{credited?"Chưa có đơn tính hạng trong năm ở kênh đã chọn.":"Chưa có giao dịch phù hợp."}</div>}
        {(data.total>0||offset>0)&&<Pager total={data.total} noun="giao dịch" size={HISTORY_SIZE} offset={offset} change={setOffset}/>}
      </>}
    </div>
  </ModalDialog>;
}

export default function CustomersPage() {
  const [term,setTerm] = useState("");
  const [filters,setFilters] = useState({keyword:"",tier:0,sort:"recent",offset:0});
  const [selected,setSelected] = useState<Customer|null>(null);
  const {data,error,reload} = useCustomersApi<Results<Customer>>("/search",JSON.stringify({...filters,limit:PAGE_SIZE}));
  function filter(next:Partial<typeof filters>) {
    setFilters(old=>({...old,offset:0,...next}));
    if(next.offset!==undefined)window.scrollTo(0,0);
  }
  const year=data?.items[0]?.year;
  return <section className="customer-page" aria-label="Quản lý khách hàng">
    <form className="customer-controls" onSubmit={e=>{e.preventDefault();filter({keyword:term.trim()})}}>
      <div className="customer-query">
        <Search size={17}/>
        <input type="search" autoComplete="off" aria-label="Tìm khách hàng" placeholder="Tên, mã khách, SĐT hoặc email"
          title="Tìm theo tên, mã khách, số điện thoại hoặc email" value={term} maxLength={254} onChange={e=>{setTerm(e.target.value);if(!e.target.value)filter({keyword:""})}}/>
        <button type="submit" className="primary-button">Tìm</button>
      </div>
      <select aria-label="Hạng hội viên" value={filters.tier} onChange={e=>filter({tier:Number(e.target.value),keyword:term.trim()})}>
        {tiers.map((tier,index)=><option key={tier} value={index}>{tier}</option>)}
      </select>
      <select aria-label="Sắp xếp khách hàng" value={filters.sort} onChange={e=>filter({sort:e.target.value,keyword:term.trim()})}>
        <option value="recent">Tích lũy gần nhất</option><option value="spend">Chi tiêu cao nhất</option>
        <option value="orders">Nhiều đơn nhất</option><option value="name">Tên A – Z</option>
      </select>
      <button type="button" className="secondary-button" aria-label="Làm mới" title="Làm mới" onClick={reload}><RefreshCw size={17}/></button>
    </form>
    {!data?<LoadState error={error} retry={reload}/>:<div className="customer-list">
      <div className="customer-columns"><span>Khách hàng</span><span>Liên hệ</span><span>Hạng</span>
        <span>Đơn {year}</span><span>Chi tiêu {year}</span><span/></div>
      {data.items.map(c=><button className="customer-row" key={c.code} type="button" onClick={()=>setSelected(c)}>
        <span className="customer-identity"><Avatar name={c.name}/><span><b>{c.name}</b><small>{c.code}</small></span></span>
        <span className="customer-address"><span>{c.phone||"—"}</span><small>{c.email||"—"}</small></span>
        <Tier customer={c}/>
        <span className="customer-orders">{c.orders??"—"}<span> đơn{year&&" · "+year}</span></span>
        <strong className="customer-spend">{c.spend===null?"—":money(c.spend)}</strong>
        <ChevronRight size={17} aria-hidden="true"/>
      </button>)}
      {!data.items.length&&<div className="customer-empty">Không tìm thấy khách hàng phù hợp.
        <button className="text-button" onClick={()=>{setTerm("");filter({keyword:"",tier:0})}}>Xóa bộ lọc</button></div>}
      {(data.total>0||filters.offset>0)&&<Pager total={data.total} noun="khách hàng" size={PAGE_SIZE} offset={filters.offset}
        change={offset=>filter({offset})}/>}
    </div>}
    {selected&&<CustomerHistory selected={selected} close={()=>setSelected(null)}/>}
  </section>;
}
