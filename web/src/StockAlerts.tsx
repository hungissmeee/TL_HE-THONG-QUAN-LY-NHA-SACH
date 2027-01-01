import { useEffect, useMemo, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, PackageSearch, TriangleAlert } from "lucide-react";
import { useOverview } from "./useOverview";
import { stockPlanDefaults } from "./stockPlan";
import { usePersistentState } from "./usePersistentState";
import { periodLabel } from "./reportPeriods";
import { StockSalesChart, stockSalesIntervals, type StockSales } from "./StockSalesChart";

type Item = {
  code: string; name: string; unit: string; on_hand: number; held: number; available: number;
  sold: number; forecast_sold: number; forecast_days: number; days_left: number | null; reorder: number; oldest: string | null;
  days_old: number | null;
};
type Alerts = {
  start: string; end: string; end_hour?: number; sales_series: StockSales[] | null;
  forecast_start?: string; forecast_end?: string; items: Item[];
};
const categories = { risk: "có nguy cơ hết hàng", aging: "tồn lâu", low: "sắp hết hàng", out: "hết hàng" };
type AlertKey = keyof typeof categories;
type StockGroup = "low" | "out";
type Category = Exclude<AlertKey, StockGroup>;
const options = [
  ["history", "Sức bán", [7,14,30,60,90,180,365]],
  ["coverage", "Dự trữ", [7,14,21,30,60]],
  ["reserve", "Dự phòng", [0,1,2,5,10]],
  ["age", "Tồn từ", [30,60,90,180,365,730]],
] as const;
const number = new Intl.NumberFormat("vi-VN", {maximumFractionDigits: 1});
const pageSize = 5;

function advice(item: Item, category: Category) {
  if (category === "risk") return "Nhập thêm " + number.format(item.reorder) + " " + item.unit.toLocaleLowerCase("vi");
  if (item.reorder > 0) return "Ưu tiên xuất lô cũ và bổ sung theo sức bán.";
  if (!item.available) return "Kiểm tra đơn đang giữ hàng trước khi xử lý lô cũ.";
  if (item.sold <= 0) return "Tạm ngừng nhập, kiểm tra trưng bày và cân nhắc bán theo bộ.";
  if ((item.days_old ?? 0) >= 365) return "Kiểm tra chất lượng lô cũ và cân nhắc giảm giá sau khi đối chiếu giá vốn.";
  return "Đưa lô cũ ra trước và ưu tiên bán trước khi nhập tiếp.";
}

function daysLevel(days: number | null) {
  if (days == null || days > 3) return;
  return days < 1 ? "out" : "low";
}

function remaining(item: Item) {
  if (!item.available) return "0 ngày";
  if (item.days_left == null) return "Chưa ước tính";
  return item.days_left < 1 ? "Dưới 1 ngày" : "Khoảng " + number.format(item.days_left) + " ngày";
}

function useStockPlan(canSeeSales: boolean, refresh: string) {
  const [settings, setSettings] = usePersistentState("bookhub.pageState.overview.stockPlan.v2",
    {...stockPlanDefaults, age:90});
  const {history, coverage, reserve, age} = settings;
  const [page, setPage] = useState(0);
  const {data, loading, error} = useOverview<Alerts>(
    canSeeSales ? `stock-alerts?history=${history}&coverage=${coverage}&reserve=${reserve}&age=${age}` : null, refresh);
  const lists = useMemo(() => {
    const items = data?.items ?? [];
    return {
      risk: items.filter(i=>i.reorder > 0)
        .sort((a,b)=>(a.days_left ?? 0)-(b.days_left ?? 0) || b.sold-a.sold || a.code.localeCompare(b.code)),
      aging: items.filter(i=>i.days_old != null && i.days_old >= age)
        .sort((a,b)=>(b.days_old ?? 0)-(a.days_old ?? 0) || a.sold-b.sold || a.code.localeCompare(b.code)),
    };
  }, [data, age]);
  return { enabled: canSeeSales, settings, setSettings, data, loading, error, lists, page, setPage };
}

type Stock = {
  low: number; out: number; threshold: number;
  items: { code: string; name: string; unit: string; available: number; on_hand: number }[];
};
export function useStock(enabled: boolean, canSeeSales: boolean, refresh: string) {
  const plan = useStockPlan(canSeeSales, refresh);
  const panel = useRef<HTMLElement>(null);
  const [selection, setSelection] = useState<AlertKey>();
  const [group, setGroup] = useState<StockGroup>("low");
  const [threshold, setThreshold] = usePersistentState("bookhub.pageState.overview.threshold", 5);
  const [page, setPage] = useState(0);
  const { data, error, loading } = useOverview<Stock>(
    enabled ? "stock?group=" + group + "&threshold=" + threshold + "&limit=" + pageSize + "&offset=" + page * pageSize : null,
    refresh,
  );
  const total = data?.[group] ?? 0;
  const last = Math.max(0, Math.ceil(total / pageSize) - 1);
  useEffect(() => {
    if (data && !loading && page > last) setPage(last);
  }, [data, loading, page, last]);
  const alerts = (Object.keys(categories) as AlertKey[]).flatMap(key => {
    const inventory = key === "low" || key === "out";
    if (inventory ? !enabled : !canSeeSales) return [];
    const count = inventory ? data?.[key] : plan.data ? plan.lists[key].length : undefined;
    return [{ key, count, label: categories[key], error: inventory ? error : plan.error }];
  });
  function select(key: AlertKey) {
    setSelection(key);
    if (key === "low" || key === "out") {
      setGroup(key);
      setPage(0);
    } else {
      plan.setPage(0);
    }
  }
  function jumpTo(key: AlertKey) {
    select(key);
    panel.current?.focus({ preventScroll: true });
    panel.current?.scrollIntoView({ block: "start" });
  }
  return { alerts, plan, panel, selection, group, select, threshold, setThreshold, page, setPage, data, error, loading, total, last, jumpTo };
}

type StockProps = { stock: ReturnType<typeof useStock>; openProduct: (code: string) => void };

function StockList({stock, openProduct}: StockProps) {
  const { group, threshold, page, setPage, data, loading, total, last } = stock;
  return <>
    {data && <p>{group === "low" ? "Còn tối đa " + threshold + " đơn vị" : "Không còn hàng để bán"} sau khi trừ hàng đang giữ.</p>}
    {loading ? <p role="status">Đang tải tồn kho…</p> :
      data && <>{data.items.length ? <div className="overview-stock">
        <div><span>Sản phẩm</span><span>Trong kho</span><span>Có thể bán</span></div>
        {data.items.map(item => <button key={item.code} onClick={() => openProduct(item.code)}>
          <span><strong>{item.name}</strong><small>{item.code} · {item.unit}</small></span>
          <span>{number.format(item.on_hand)}</span>
          <b className={group}>{number.format(item.available)}</b>
        </button>)}
      </div> : <p role="status">Không có sản phẩm {group === "low" ? "sắp hết" : "hết hàng"}.</p>}
      {total > pageSize && <div className="overview-pages">
        <span>{page * pageSize + 1}–{Math.min((page + 1) * pageSize, total)} / {number.format(total)} sản phẩm</span>
        <button aria-label="Trang tồn kho trước" disabled={!page} onClick={() => setPage(page - 1)}><ChevronLeft size={17}/></button>
        <button aria-label="Trang tồn kho sau" disabled={page >= last} onClick={() => setPage(page + 1)}><ChevronRight size={17}/></button>
      </div>}</>}
  </>;
}

export function StockAlerts({stock, openProduct}: StockProps) {
  const { selection, select, plan } = stock;
  const { settings, setSettings, data, loading, error, lists, page, setPage } = plan;
  const { history, coverage, reserve, age } = settings;
  const [scope, setScope] = useState<"risk" | "store">("risk");
  const [interval, setGrouping] = usePersistentState<keyof typeof stockSalesIntervals>(
    "bookhub.pageState.overview.stockInterval", "day");
  const defaultPlan = lists.risk.length ? "risk" : lists.aging.length ? "aging" : null;
  const category = selection ?? defaultPlan ?? (!plan.enabled || stock.data?.low ? "low" : "risk");
  const showStock = category === "low" || category === "out";
  const items = showStock ? [] : lists[category];
  const last = Math.max(0, Math.ceil(items.length/pageSize)-1);
  const start = Math.min(page,last)*pageSize;
  return <section ref={stock.panel} tabIndex={-1} className="overview-panel stock-plan stock-panel"
    aria-label="Cảnh báo và gợi ý nhập hàng" aria-busy={showStock ? stock.loading : loading}>
    <div className="overview-panel-head">
      <h2><PackageSearch size={19}/>Cảnh báo và gợi ý nhập hàng</h2>
    </div>
    <div className="overview-panel-head plan-toolbar">
      <div className="overview-toggle" role="group" aria-label="Loại cảnh báo">
        {stock.alerts.map(({key, label, count, error}) => (
          <button type="button" key={key} aria-pressed={category === key} onClick={() => select(key)}>
            <b>{count != null ? number.format(count) : error ? "—" : "…"}</b> sản phẩm {label}
          </button>
        ))}
      </div>
      {showStock ? <label>Ngưỡng
        <select value={stock.threshold} onChange={e => { stock.setThreshold(Number(e.target.value)); select(category); }}>
          {[1, 3, 5, 10, 15, 20, 30, 50, 100].map(n => <option key={n}>{n}</option>)}
        </select>
      </label> :
      <div className={category === "risk" ? "plan-controls risk-controls" : "plan-controls"}
        role="group" aria-label="Bộ lọc cảnh báo">
        {options.filter(([key]) => category === "aging" ? key === "age" : key !== "age").map(([key, label, values])=><label key={key}>{label}
          <select value={settings[key]} onChange={e=>{
            select(category);
            setSettings({...settings,[key]:Number(e.target.value)});
          }}>
            {values.map(n=><option key={n} value={n}>{n}{key==="reserve"?"":" ngày"}</option>)}
          </select>
        </label>)}
        {category === "risk" && <>
          <label>Chia theo
            <select value={interval} onChange={e => setGrouping(e.target.value as typeof interval)}>
              {Object.entries(stockSalesIntervals).map(([key,label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </label>
          <label>Phạm vi biểu đồ
            <select value={scope} onChange={e => setScope(e.target.value as "risk" | "store")}>
              <option value="risk">Nhóm nguy cơ hết hàng</option>
              <option value="store">Toàn nhà sách</option>
            </select>
          </label>
        </>}
      </div>}
    </div>
    {stock.error && <p role="alert">{stock.error}</p>}
    {error && <p role="alert">{error}</p>}
    {showStock ? <StockList stock={stock} openProduct={openProduct}/> : error ? null : loading || !data ? <p role="status">Đang tính sức bán và tuổi tồn…</p> : <>
      <div className={category==="risk" ? "risk-overview" : undefined}>
        {category==="risk" ? <StockSalesChart start={data.start} end={data.end} endHour={data.end_hour} series={data.sales_series}
          scope={scope} interval={interval}/> :
          <p aria-live="polite">Lô cũ nhất còn trong kho từ {age} ngày trở lên. Ưu tiên xuất lô cũ trước.</p>}
        <div className="plan-results">
          {category==="risk" && <>
            <h3><TriangleAlert size={17}/>Gợi ý nhập hàng</h3>
            <small>{data.forecast_start && data.forecast_end &&
              <>Dự báo theo sức bán từ {periodLabel(data.forecast_start,"day")} đến {periodLabel(data.forecast_end,"day")}. </>}
              Ưu tiên sản phẩm dự kiến hết hàng sớm nhất.</small>
          </>}
          {items.length ? <div className="plan-list">
            <div className="plan-columns">
              <span>Sản phẩm</span><span>{category==="risk" ? "Sức bán" : "Tồn thực tế"}</span>
              <span>Khả dụng</span>
              <span>{category==="risk" ? "Còn đủ bán" : "Tuổi lô cũ nhất"}</span>
              <span>Gợi ý</span>
            </div>
            {items.slice(start,start+pageSize).map(item=><button type="button" key={item.code} onClick={()=>openProduct(item.code)}>
              <span><strong>{item.name}</strong><small>{item.code} · {item.unit}</small></span>
              {category==="risk" ? <span data-label="Sức bán">
                <strong>{number.format((item.forecast_sold ?? item.sold)/(item.forecast_days ?? history))} {item.unit.toLocaleLowerCase("vi")}/ngày</strong>
                <small>Bán ròng {number.format(item.forecast_sold ?? item.sold)} {item.unit.toLocaleLowerCase("vi")} / {item.forecast_days ?? history} ngày</small>
                {item.forecast_days < history && <small>Cả kỳ {number.format(item.sold)} {item.unit.toLocaleLowerCase("vi")} / {history} ngày</small>}
              </span> : <span data-label="Tồn thực tế">{number.format(item.on_hand)}</span>}
              <span data-label="Khả dụng">{number.format(item.available)}
                {item.held>0&&<small>Giữ {number.format(item.held)} / {number.format(item.on_hand)}</small>}</span>
              <span data-label={category==="aging" ? "Tuổi lô" : "Còn đủ bán"}>
                {category==="risk" ? <b className="days-left" data-level={daysLevel(item.days_left)}>
                  {remaining(item)}
                </b>
                : <><b>{number.format(item.days_old!)} ngày</b><small>Từ {periodLabel(item.oldest!,"day")}</small></>}</span>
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
              Chỉ dự báo khi bán ròng dương.</p>
          </details> : <details className="overview-formula">
            <summary>Cách tính tuổi tồn</summary>
            <p>Tuổi tồn là số ngày từ lần nhập cũ nhất ước tính còn hàng theo nguyên tắc nhập trước, xuất trước.
              Một mã có thể thuộc nhiều nhóm. Bấm từng dòng để mở sản phẩm.</p>
          </details>}
        </div>
      </div>
    </>}
  </section>;
}
