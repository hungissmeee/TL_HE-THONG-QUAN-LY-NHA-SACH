import { useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, PackageSearch } from "lucide-react";
import { useOverview } from "./useOverview";
import { usePersistentState } from "./usePersistentState";
import { periodLabel } from "./reportPeriods";

type Item = {
  code: string; name: string; unit: string; on_hand: number; held: number; available: number;
  sold: number; forecast_sold: number; forecast_days: number; days_left: number | null; reorder: number; oldest: string | null;
  days_old: number | null; unknown: number;
};
type Alerts = { start: string; end: string; items: Item[] };
const categories = { risk: "Nguy cơ hết hàng", aging: "Tồn lâu", unknown: "Chưa rõ tuổi" };
type Category = keyof typeof categories;
const options = [
  ["history", "Sức bán", [7,14,30,60,90]],
  ["coverage", "Dự trữ", [7,14,21,30,60]],
  ["reserve", "Dự phòng", [0,1,2,5,10]],
  ["lead", "Chờ hàng về", [1,2,3,5,7]],
  ["age", "Tồn từ", [30,60,90,180,365,730]],
] as const;
const number = new Intl.NumberFormat("vi-VN", {maximumFractionDigits: 1});
const pageSize = 5;

function advice(item: Item, category: Category) {
  if (category === "unknown") return "Đối chiếu phiếu nhập và kiểm kê trước khi kết luận tuổi tồn.";
  if (category === "risk") return "Nhập thêm " + number.format(item.reorder) + " " + item.unit.toLocaleLowerCase("vi");
  if (item.reorder > 0) return "Ưu tiên xuất lô cũ và bổ sung theo sức bán.";
  if (!item.available) return "Kiểm tra đơn đang giữ hàng trước khi xử lý lô cũ.";
  if (item.sold <= 0) return "Tạm ngừng nhập, kiểm tra trưng bày và cân nhắc bán theo bộ.";
  if ((item.days_old ?? 0) >= 365) return "Kiểm tra chất lượng lô cũ và cân nhắc giảm giá sau khi đối chiếu giá vốn.";
  return "Đưa lô cũ ra trước và ưu tiên bán trước khi nhập tiếp.";
}

function remaining(item: Item) {
  if (!item.available) return "Hết hàng";
  if (item.days_left == null) return "Chưa ước tính";
  return item.days_left < 1 ? "Dưới 1 ngày" : "Khoảng " + number.format(item.days_left) + " ngày";
}

export function StockAlerts({refresh, openProduct}: {refresh: string; openProduct: (code: string)=>void}) {
  const [settings, setSettings] = usePersistentState("bookhub.pageState.overview.stockPlan",
    {history:30, coverage:14, reserve:2, age:90, lead:3});
  const {history, coverage, reserve, age, lead = 3} = settings;
  const [selection, setSelection] = useState<Category>();
  const [page, setPage] = useState(0);
  const {data, loading, error} = useOverview<Alerts>(
    `stock-alerts?history=${history}&coverage=${coverage}&reserve=${reserve}&age=${age}`, refresh);
  const lists = useMemo(() => {
    const items = data?.items ?? [];
    return {
      risk: items.filter(i=>i.reorder > 0)
        .sort((a,b)=>(a.days_left ?? 0)-(b.days_left ?? 0) || b.sold-a.sold || a.code.localeCompare(b.code)),
      aging: items.filter(i=>i.days_old != null && i.days_old >= age)
        .sort((a,b)=>(b.days_old ?? 0)-(a.days_old ?? 0) || a.sold-b.sold || a.code.localeCompare(b.code)),
      unknown: items.filter(i=>i.unknown > 0).sort((a,b)=>b.unknown-a.unknown || a.code.localeCompare(b.code)),
    };
  }, [data, age]);
  const category = selection ?? (lists.risk.length ? "risk" : lists.aging.length ? "aging" : lists.unknown.length ? "unknown" : "risk");
  const items = lists[category];
  const last = Math.max(0, Math.ceil(items.length/pageSize)-1);
  const start = Math.min(page,last)*pageSize;
  return <section className="overview-panel stock-plan" aria-label="Cảnh báo và gợi ý nhập hàng" aria-busy={loading}>
    <div className="overview-panel-head">
      <h2><PackageSearch size={19}/>Cảnh báo và gợi ý nhập hàng</h2>
    </div>
    <div className="overview-panel-head plan-toolbar">
      <div className="overview-toggle" role="group" aria-label="Loại cảnh báo">
        {(Object.keys(categories) as Category[]).map(key=><button type="button" key={key}
          aria-pressed={category===key} onClick={()=>{setSelection(key);setPage(0)}}>
          {categories[key]} <b>{number.format(lists[key].length)}</b>
        </button>)}
      </div>
      {category !== "unknown" &&
      <div className="plan-controls">
        {options.filter(([key]) => category === "aging" ? key === "age" : key !== "age").map(([key, label, values])=><label key={key}>{label}
          <select value={key==="lead" ? lead : settings[key]} onChange={e=>{
            setSelection(category);
            setSettings({...settings,[key]:Number(e.target.value)});
            setPage(0);
          }}>
            {values.map(n=><option key={n} value={n}>{n}{key==="reserve"?"":" ngày"}</option>)}
          </select>
        </label>)}
      </div>}
    </div>
    {error ? <p role="alert">{error}</p> : loading || !data ? <p role="status">Đang tính sức bán và tuổi tồn…</p> : <>
      <p aria-live="polite">{category==="risk" ?
        <>Bán ròng từ {periodLabel(data.start,"day")} đến {periodLabel(data.end,"day")}. Cần đặt ngay nếu hàng chỉ đủ bán trong {lead} ngày chờ hàng về hoặc ít hơn.</> :
        category==="aging" ? <>Lô cũ nhất còn trong kho từ {age} ngày trở lên. Ưu tiên xuất lô cũ trước.</> :
        "Số lượng chưa có phiếu nhập tương ứng. Kiểm kê trước khi đánh giá tuổi tồn."}</p>
      {items.length ? <div className="plan-list">
        <div className="plan-columns">
          <span>Sản phẩm</span><span>{category==="risk" ? "Sức bán" : "Tồn thực tế"}</span>
          <span>{category==="unknown" ? "Đã rõ tuổi" : "Khả dụng"}</span>
          <span>{category==="risk" ? "Còn đủ bán" : category==="aging" ? "Tuổi lô cũ nhất" : "Chưa rõ tuổi"}</span>
          <span>Gợi ý</span>
        </div>
        {items.slice(start,start+pageSize).map(item=><button type="button" key={item.code} onClick={()=>openProduct(item.code)}>
          <span><strong>{item.name}</strong><small>{item.code} · {item.unit}</small></span>
          {category==="risk" ? <span data-label="Sức bán">
            <strong>{number.format((item.forecast_sold ?? item.sold)/(item.forecast_days ?? history))} {item.unit.toLocaleLowerCase("vi")}/ngày</strong>
            <small>{number.format(item.forecast_sold ?? item.sold)} bán ròng / {item.forecast_days ?? history} ngày</small>
            {item.forecast_days < history && <small>Cả kỳ {number.format(item.sold)} / {history} ngày</small>}
          </span> : <span data-label="Tồn thực tế">{number.format(item.on_hand)}</span>}
          {category==="unknown" ? <span data-label="Đã rõ tuổi">{number.format(item.on_hand-item.unknown)}</span> :
          <span data-label="Khả dụng">{number.format(item.available)}
            {item.held>0&&<small>Giữ {number.format(item.held)} / {number.format(item.on_hand)}</small>}</span>}
          <span data-label={category==="aging" ? "Tuổi lô" : category==="unknown" ? "Chưa rõ tuổi" : "Còn đủ bán"}>
            {category==="risk" ? <b className="stock-warning" data-level={(item.days_left??Infinity)<=lead?"out":"low"}>
              {!item.available ? "Hết hàng" : (item.days_left??Infinity)<=lead ? "Đặt ngay" : "Sắp thiếu"}
              {!!item.available && <small>{remaining(item)}</small>}</b>
            : category==="aging" ? <><b>{number.format(item.days_old!)} ngày</b><small>Từ {periodLabel(item.oldest!,"day")}</small></>
            : <b>{number.format(item.unknown)} {item.unit.toLocaleLowerCase("vi")}</b>}</span>
          <span className={"plan-advice "+category}>{advice(item,category)}</span>
        </button>)}
      </div> : <p role="status">Không có sản phẩm thuộc nhóm này.</p>}
      {last>0&&<div className="overview-pages">
        <span>{start+1}–{Math.min(start+pageSize,items.length)} / {number.format(items.length)} sản phẩm</span>
        <button aria-label="Trang cảnh báo trước" disabled={!start} onClick={()=>setPage(start/pageSize-1)}><ChevronLeft size={17}/></button>
        <button aria-label="Trang cảnh báo sau" disabled={page>=last} onClick={()=>setPage(page+1)}><ChevronRight size={17}/></button>
      </div>}
      {category==="risk" ? <details className="overview-formula">
        <summary>Cách tính lượng cần nhập</summary>
        <p>Bán ròng gồm lượng bán tại quầy và lượng Shop giao thành công, trừ hàng hoàn tiền tại quầy và hàng Shop đã kiểm nhận trả.
          So sánh bình quân ngày trong 3, 7{history > 7 && " và " + history} ngày trọn vẹn gần nhất. Với hàng mới có đủ phiếu nhập, tính thêm bình quân từ lần nhập đầu. Dùng mức cao nhất để nhận ra hàng mới hoặc bán tăng đột biến. Lượng khả dụng đã trừ hàng đang giữ.</p>
        <p>Cảnh báo khi lượng khả dụng chia cho sức bán bình quân còn dưới {coverage} ngày.
          Mức cần nhập bằng lượng dự kiến bán trong {coverage} ngày làm tròn lên, cộng {reserve} đơn vị dự phòng rồi trừ lượng khả dụng.
          Chỉ dự báo khi bán ròng dương. Thời gian chờ chỉ dùng để đánh dấu mức khẩn cấp. Kiểm tra hàng đang về trước khi đặt.</p>
      </details> : category==="aging" && <details className="overview-formula">
        <summary>Cách tính tuổi tồn</summary>
        <p>Tuổi tồn là số ngày từ lần nhập cũ nhất ước tính còn hàng theo nguyên tắc nhập trước, xuất trước.
          Một mã có thể thuộc nhiều nhóm. Bấm từng dòng để mở sản phẩm.</p>
      </details>}
    </>}
  </section>;
}
