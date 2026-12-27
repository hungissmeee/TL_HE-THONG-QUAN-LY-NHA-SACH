import { useEffect, useState } from "react";
import { Award, BookOpen, Check, ChevronDown, Copy, Gem, TicketPercent } from "lucide-react";
import "./member-card.css";

export type Membership = {
  tier:number; year:number; spend:number; orders:number;
  next_orders:number|null; next_spend:number|null;
};
type Offer = {
  name:string; code:string; end_at:string; minimum_subtotal:number; scope:string;
  products:string[]; minimum_quantity:number; require_bundle:boolean;
};
const tiers = ["", "Đồng", "Bạc", "Vàng", "Kim cương"];
const format = (n:number)=>Number(n).toLocaleString("vi-VN");
const amount = (n:number)=>format(n)+" đ";

function MemberOffer({offer}:{offer:Offer}) {
  const [copied,setCopied] = useState("");
  async function copy() {
    try {
      await navigator.clipboard.writeText(offer.code);
      setCopied("Đã chép");
    } catch {
      setCopied("Chọn mã để sao chép");
    }
  }
  const terms = [
    offer.scope==="shipping" ? "Giảm phí vận chuyển" : offer.scope==="items" ? "Theo sản phẩm" : "Giảm trên đơn",
    offer.minimum_subtotal ? "Từ "+amount(offer.minimum_subtotal) : "",
    offer.minimum_quantity ? "Từ "+offer.minimum_quantity+" sản phẩm" : "",
    offer.require_bundle ? "Mua đủ bộ" : "",
    "Hạn "+offer.end_at.slice(0,10).split("-").reverse().join("/"),
  ].filter(Boolean);
  return <article className="member-offer">
    <TicketPercent size={24} aria-hidden="true"/>
    <div><strong>{offer.name}</strong><small>{terms.join(" · ")}</small>
      {!!offer.products?.length && <small>{offer.products.join(", ")}</small>}
    </div>
    <button type="button" onClick={copy} aria-label={"Sao chép mã "+offer.code}>
      <b>{offer.code}</b>{copied==="Đã chép"?<Check size={14}/>:<Copy size={14}/>}
      {copied&&<small role="status">{copied}</small>}
    </button>
  </article>;
}

export function MemberCard({member:m, name, code, api}:{
  member:Membership; name:string; code:string;
  api:<T>(path:string,init?:RequestInit)=>Promise<T>;
}){
  const [offers,setOffers] = useState<Offer[]>();
  const [failed,setFailed] = useState(false);
  const [retry,setRetry] = useState(0);
  useEffect(()=>{
    const controller = new AbortController();
    setFailed(false);
    setOffers(undefined);
    api<{items:Offer[]}>("/membership/offers",{signal:controller.signal,cache:"no-store"}).then(data=>{
      if(!controller.signal.aborted) setOffers(data?.items??[]);
    }).catch(()=>{if(!controller.signal.aborted)setFailed(true);});
    return ()=>controller.abort();
  },[api,code,m.tier,m.year,retry]);

  const max = m.tier===4;
  const orders = m.next_orders ?? 75;
  const spend = m.next_spend ?? 15000000;
  const missing = [
    m.orders<orders ? format(orders-m.orders)+" đơn" : "",
    m.spend<spend ? amount(spend-m.spend) : "",
  ].filter(Boolean).join(" và ");

  return <section className="member-area" aria-label="Khách hàng thân thiết">
    <section className="shop-member" data-tier={m.tier} aria-label="Thẻ hội viên">
      <BookOpen className="member-illustration" aria-hidden="true" strokeWidth={1.1}/>
      <header>
        <div>
          <span className="member-kicker">Hội viên · {code}</span>
          <h2>{m.tier===4?<Gem size={26}/>:<Award size={26}/>}<span className="member-sr">Hội viên </span>{tiers[m.tier]}</h2>
          <p>{name}</p>
        </div>
        <a href="#uu-dai-hoi-vien"><TicketPercent size={17}/>Ưu đãi của tôi</a>
      </header>
      <div className="member-summary">
        <h3>{max ? "Bạn đang ở hạng cao nhất" : "Tiến độ lên hạng "+tiers[m.tier+1]}</h3>
        <div className="member-metrics">
          <div>
            <label htmlFor="member-orders">Đơn hàng</label>
            <p><b>{format(m.orders)}</b>{!max&&<span> / {orders}</span>}</p>
            <progress id="member-orders" max={orders} value={Math.min(orders,m.orders)}/>
          </div>
          <div>
            <label htmlFor="member-spend">Chi tiêu</label>
            <p><b>{amount(m.spend)}</b>{!max&&<span> / {spend/1000000} triệu</span>}</p>
            <progress id="member-spend" max={spend} value={Math.min(spend,m.spend)}/>
          </div>
        </div>
        {!max&&missing&&<p className="member-missing">Còn {missing} để lên hạng {tiers[m.tier+1]}.</p>}
        <details>
          <summary><span>01/01 – 31/12/{m.year}</span><b>Cách tính hạng <ChevronDown size={15}/></b></summary>
          <p>Hạng được tính lại từ ngày 01/01 mỗi năm theo giờ Việt Nam. Để lên hạng, bạn cần đạt cả hai mốc trong cùng năm.</p>
          <ul><li>Đồng · Khi tham gia</li><li>Bạc · 5 đơn và 1 triệu đồng</li><li>Vàng · 15 đơn và 3 triệu đồng</li>
            <li>Kim cương · 75 đơn và 15 triệu đồng</li></ul>
          <p>Tính chung đơn Shop đã giao và thu tiền với hóa đơn tại quầy có mã hội viên. Chi tiêu tính sau giảm giá, trừ tiền hoàn và phí giao hàng. Đơn hủy hoặc hoàn toàn bộ không được tính.</p>
        </details>
      </div>
    </section>
    <section className="member-benefits" id="uu-dai-hoi-vien">
      <h3>Ưu đãi hạng {tiers[m.tier]}</h3>
      {failed ? <button className="shop-text-button" onClick={()=>setRetry(n=>n+1)}>Tải lại ưu đãi</button>
        : !offers ? <p role="status">Đang tải ưu đãi…</p>
        : offers.length ? offers.map(offer=><MemberOffer key={offer.code} offer={offer}/>)
        : <p>Hiện chưa có voucher riêng cho hạng của bạn.</p>}
    </section>
  </section>;
}
