import { useMemo, useState, type PointerEvent } from "react";
import { ChartNoAxesCombined, ChevronLeft, ChevronRight } from "lucide-react";
import { ChartAxes, chartScale, colors } from "./ReportChart";
import { periodLabel, periodNames } from "./reportPeriods";
import { usePersistentState } from "./usePersistentState";

export type StockSales = {
  code: string; name: string; unit: string; sold: number; risk: boolean;
  hours: [number, number][]; // [hours since local midnight on the first day, net units]
};
const intervals = { hour: periodNames.hour, day: periodNames.day, week: "Tuần",
  month: periodNames.month, quarter: periodNames.quarter };
type Interval = keyof typeof intervals;
const hourMs = 3600000;
const count = new Intl.NumberFormat("vi-VN");
const compact = new Intl.NumberFormat("vi-VN", { notation: "compact", maximumFractionDigits: 1 });

// Treat the server's Vietnamese dates as calendar values, independent of device time zone.
function salesBuckets(start: string, end: string, interval: Interval) {
  const first = Date.parse(start);
  const until = Date.parse(end) + 24 * hourMs;
  const cursor = new Date(first);
  const buckets = [];
  while (cursor.getTime() < until) {
    const hour = (cursor.getTime() - first) / hourMs;
    const date = cursor.toISOString().slice(0, 10);
    const day = periodLabel(date, "day");
    let label = day;
    let tick = day.slice(0, 5);
    if (interval === "hour") {
      const time = periodLabel(String(cursor.getUTCHours()).padStart(2, "0"), "hour");
      label = time + " · " + day;
      tick = time + "\n" + tick;
      cursor.setUTCHours(cursor.getUTCHours() + 1);
    } else if (interval === "day") {
      cursor.setUTCDate(cursor.getUTCDate() + 1);
    } else if (interval === "week") {
      // Stop at the next Monday, clipping both edge weeks to the filter.
      cursor.setUTCDate(cursor.getUTCDate() + 8 - (cursor.getUTCDay() || 7));
      const last = new Date(Math.min(cursor.getTime(), until) - 1).toISOString().slice(0, 10);
      if (last !== date) label = tick + " – " + periodLabel(last, "day");
    } else {
      const months = interval === "quarter" ? 3 : 1;
      label = periodLabel(date.slice(0, 7), interval);
      tick = label.replace(/^Quý /, "Q");
      cursor.setUTCMonth((Math.floor(cursor.getUTCMonth() / months) + 1) * months, 1);
    }
    buckets.push({ hour, label, tick });
  }
  return buckets;
}

function salesPlot(products: StockSales[], start: string, end: string, interval: Interval) {
  const buckets = salesBuckets(start, end, interval);
  const size = buckets.length;
  const bars = size <= 3;
  const x = (i: number) => bars ? 100 * (i + .5) / size : 100 * i / (size - 1);
  const series = products.map(product => {
    const values = Array<number>(size).fill(0);
    let index = 0;
    // The API returns only nonzero hours in chronological order.
    for (const [hour, sold] of product.hours) {
      while (index + 1 < size && buckets[index + 1].hour <= hour) index++;
      values[index] += sold;
    }
    return values;
  });
  const low = Math.min(0, ...series.map(values => Math.min(...values)));
  const high = Math.max(0, ...series.map(values => Math.max(...values)));
  const { ticks, y } = chartScale(low, high, true);
  const lines = series.map(values => values.map((value, i) => x(i) + "," + y(value)).join(" "));
  const divisions = size <= 7 ? size - 1 : 4;
  const labels = Array.from({ length: divisions + 1 }, (_, i) => Math.round(i * (size - 1) / (divisions || 1)));
  return { buckets, bars, x, y, ticks, lines, labels, series, size };
}

function SalesPlot({ start, end, products, interval }: {
  start: string; end: string; products: StockSales[]; interval: Interval;
}) {
  const { buckets, bars, x, y, ticks, lines, labels, series, size } = useMemo(
    () => salesPlot(products, start, end, interval), [products, start, end, interval]);
  const [active, setActive] = useState(size - 1);
  const selected = buckets[active];
  const barWidth = 65 / (size * Math.max(products.length, 3));
  const move = (next: number) => setActive(Math.max(0, Math.min(size - 1, next)));
  function pick(event: PointerEvent<HTMLDivElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    const ratio = (event.clientX - rect.left) / rect.width;
    move(bars ? Math.floor(ratio * size) : Math.round(ratio * (size - 1)));
  }
  const valueText = products.map((p, i) => p.name + " " + count.format(series[i][active]) + " " + p.unit).join(", ");
  return <div className="stock-sales-body">
    <ChartAxes x={intervals[interval]} y="Số lượng bán ròng">
      <div className="chart-plot" data-interval={interval} role="slider" tabIndex={0} aria-label="Mốc thời gian bán hàng"
        aria-valuemin={1} aria-valuemax={size} aria-valuenow={active + 1}
        aria-valuetext={selected.label + " · " + valueText}
        onKeyDown={event => {
          const jump = interval === "hour" ? 24 : 7;
          const keys: Record<string, number> = { ArrowRight: active + 1, ArrowLeft: active - 1,
            ArrowUp: active + 1, ArrowDown: active - 1, Home: 0, End: size - 1,
            PageUp: active + jump, PageDown: active - jump };
          if (event.key in keys) { event.preventDefault(); move(keys[event.key]); }
        }}
        onPointerMove={pick} onPointerDown={pick}>
        {ticks.map(tick => <div key={tick} className={tick ? "grid-line" : "grid-line zero"} style={{top:y(tick)+"%"}}>
          <span>{compact.format(tick)}</span>
        </div>)}
        {!bars && <div className="stock-sales-cursor" style={{left:x(active)+"%"}}/>}
        <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">
          {series.map((values, i) => bars ? <g key={i} fill={colors[i]}>
            {values.map((v, j) => <rect key={j} x={x(j) + (i - products.length / 2) * barWidth}
              width={barWidth * .88} y={Math.min(y(0), y(v))} height={Math.abs(y(v) - y(0))}
              opacity={active === j ? 1 : .65}/>)}
          </g> : <polyline key={i} points={lines[i]} stroke={colors[i]} strokeWidth="2.3"
            strokeLinejoin="round" fill="none" vectorEffect="non-scaling-stroke"/>)}
        </svg>
        {!bars && series.map((values, i) => <i key={i} className="time-dot"
          style={{left:x(active)+"%",top:y(values[active])+"%",background:colors[i]}}/>)}
        {labels.map((index, i) => <span key={index} style={{left:x(index)+"%"}}
          className={"chart-x" + (i && i !== labels.length - 1 && i !== Math.floor(labels.length / 2) ? " extra-tick" : "")}
          title={buckets[index].label}>{buckets[index].tick}</span>)}
      </div>
    </ChartAxes>
    <div className="stock-sales-legend">
      <div className="stock-sales-time">
        <button type="button" aria-label="Mốc trước" onClick={() => move(active - 1)} disabled={!active}><ChevronLeft size={16}/></button>
        <b>{selected.label}</b>
        <button type="button" aria-label="Mốc sau" onClick={() => move(active + 1)} disabled={active === size - 1}><ChevronRight size={16}/></button>
      </div>
      <div className="stock-sales-row"><span>Sản phẩm</span><span>Mốc chọn</span><span>Cả kỳ</span></div>
      {products.map((item,i) => <div key={item.code} className="stock-sales-row">
        <span><i style={{background:colors[i]}}/>{item.name}<small>{item.code} · {item.unit}</small></span>
        <b>{count.format(series[i][active])}</b><strong>{count.format(item.sold)}</strong>
      </div>)}
    </div>
  </div>;
}

export function StockSalesChart({ start, end, series, scope, onScope }: {
  start: string; end: string; series: StockSales[] | null;
  scope: "risk" | "store"; onScope: (scope: "risk" | "store") => void;
}) {
  const [interval, setGrouping] = usePersistentState<Interval>("bookhub.pageState.overview.stockInterval", "day");
  const products = useMemo(() => series?.filter(item => scope === "store" || item.risk).slice(0, 5), [series, scope]);
  return <section className="stock-sales" aria-label="Biểu đồ sản phẩm bán chạy nhất">
    <h3><ChartNoAxesCombined size={17}/>{products?.length ? products.length + " sản phẩm bán chạy nhất" : "Sản phẩm bán chạy nhất"}</h3>
    <small>Bán ròng từ {periodLabel(start,"day")} đến {periodLabel(end,"day")}.</small>
    <div className="overview-panel-head stock-sales-controls">
      <label>Phạm vi
        <select value={scope} onChange={e => onScope(e.target.value as "risk" | "store")}>
          <option value="risk">Nhóm nguy cơ hết hàng</option>
          <option value="store">Toàn nhà sách</option>
        </select>
      </label>
      <label>Chia theo
        <select value={interval} onChange={e => setGrouping(e.target.value as Interval)}>
          {Object.entries(intervals).map(([key,label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
    </div>
    {!products ? <p role="alert">Không tải được biểu đồ bán hàng. Hãy thử làm mới.</p> :
      !products.length ? <p role="status">Không có sản phẩm bán ròng dương trong phạm vi và kỳ đã chọn.</p> :
      <SalesPlot key={start + end + interval} products={products} start={start} end={end} interval={interval}/>}
  </section>;
}
