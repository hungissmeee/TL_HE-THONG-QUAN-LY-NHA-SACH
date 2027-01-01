import { useState } from "react";
import { CalendarDays, CalendarRange, CalendarCheck2, ChartNoAxesCombined, ChartBar } from "lucide-react";
import { AxisChart, ChartAxes } from "./ReportChart";
import { datePresets, dateRange, type DatePreset } from "./vietnamDates";
import { periodLabel, periodNames, suggestedPeriod } from "./reportPeriods";
import type { ReportData } from "./ReportsPage";
import { makeSeries } from "./reportSeries";
import { useApiData, useOverview } from "./useOverview";

const periods = [
  { key: "day", label: "Hôm nay", icon: CalendarCheck2 },
  { key: "month", label: "Tháng này", icon: CalendarDays },
  { key: "quarter", label: "Quý này", icon: CalendarRange },
] as const;
type Period = typeof periods[number]["key"];
type Amount = { date: string; amount: number };
type Summary = { start: string; amount: number; counter: number; shop: number; orders: number; delivered: number };
export type Sales = {
  updated_at: string; today: string; totals: Record<Period, Summary>;
  daily: Amount[]; monthly: Amount[]; year_months?: Amount[];
};
type Seller = { code: string; name: string; total: number; counter: number; shop: number; available?: number; min_available?: number };
type Leaders = { start: string; end: string; products: Seller[]; groups: Seller[] | null };
const number = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 2 });
const money = (amount: number) => number.format(amount) + " đ";

function RevenueCards({ sales }: { sales: Sales }) {
  return <section className="overview-revenue" aria-label="Doanh thu sau giảm giá và hoàn tiền">
    {periods.map(({ key, label, icon: Icon }) => {
      const total = sales.totals[key];
      return <article key={key} className={"revenue-card " + key}>
        <div>
          <Icon size={17}/>
          <h2>Doanh thu {label.toLowerCase()}</h2>
          <span>{number.format(total.orders)} đơn</span>
        </div>
        <strong className={total.amount < 0 ? "loss" : ""}>{money(total.amount)}</strong>
        <dl>
          <div><dt>Tại quầy</dt><dd>{money(total.counter)}</dd>
            <small>{number.format(total.orders-total.delivered)} hóa đơn</small></div>
          <div><dt>Shop</dt><dd>{money(total.shop)}</dd>
            <small>{number.format(total.delivered)} đơn giao thành công</small></div>
        </dl>
      </article>;
    })}
  </section>;
}

const chartPresets = datePresets.filter(item => item.value !== "custom");
type ChartPreset = Exclude<DatePreset, "custom">;

function ChartFilter({label, preset, onChange}: {
  label: string; preset: ChartPreset; onChange: (preset: ChartPreset) => void;
}) {
  return <select aria-label={label} value={preset} onChange={e => onChange(e.target.value as ChartPreset)}>
    {chartPresets.map(({value,label}) => <option key={value} value={value}>{label}</option>)}
  </select>;
}

type HourlySales = { date: string; amounts: (number | null)[] };

function RevenueTrend({sales, refresh}: {sales: Sales; refresh: string}) {
  const [preset, setPreset] = useState<ChartPreset>("last_7_days");
  const [start, through] = dateRange(preset, sales.today);
  const end = through > sales.today ? sales.today : through;
  const hourly = preset === "today" || preset === "yesterday";
  const interval = hourly ? "hour" : suggestedPeriod(start, end, preset);
  // Reuse full days and calendar months already returned with the dashboard.
  const source = interval === "day" ? sales.daily : preset === "this_quarter" ? sales.monthly
    : interval === "month" ? sales.year_months : undefined;
  const cached = source?.length && source[0].date <= start
    ? source.filter(item => item.date >= start.slice(0,item.date.length) && item.date <= end) : undefined;
  const query = new URLSearchParams({start_date:start, end_date:end, period:interval});
  const path = !hourly && start <= end && !cached ? "/api/v1/reports/channel_sales?" + query : null;
  const report = useApiData<ReportData>(path, refresh);
  const hours = useOverview<HourlySales>(hourly ? "hourly-sales?period=" + preset : null, refresh);
  const {loading, error} = hourly ? hours : report;
  // The ledger and the cards refresh independently. Do not combine dates
  // across midnight or present a newer sale/refund as part of an older total.
  const expected = preset === "today" ? sales.totals.day.amount
    : sales.daily.find(day => day.date === start)?.amount;
  const mismatched = hourly && !loading && hours.data && (
    hours.data.date !== start || hours.data.amounts.length !== 24 ||
    expected == null || hours.data.amounts.reduce<number>(
      (sum, amount) => sum + Math.round((amount ?? 0) * 100), 0
    ) !== Math.round(expected * 100)
  );
  const {data} = report;
  // Column 7 is the same net amount for both channels as in the revenue cards.
  const points = hourly ? (hours.data?.amounts ?? []).map((amount, hour) => ({
    label: periodLabel(String(hour).padStart(2, "0"), "hour"), value: amount ?? 0, missing: amount == null,
  })) : cached ? cached.map(item => ({label:periodLabel(item.date,interval), value:item.amount}))
    : data ? makeSeries(data, data.rows, 0, 7, String).map(({label,value}) => ({label,value})) : [];
  const dimension = periodNames[interval];
  const heading = <h2><ChartNoAxesCombined size={19}/> Doanh thu theo {dimension.toLowerCase()}</h2>;
  return <section className="overview-panel revenue-trend" aria-label="Biểu đồ doanh thu" aria-busy={loading}>
    <div className="overview-panel-head">
      <p>Đã trừ giảm giá và hoàn tiền, không gồm phí giao hàng.</p>
      <ChartFilter label="Kỳ biểu đồ doanh thu" preset={preset} onChange={setPreset}/>
    </div>
    {error ? <p role="alert">{error}</p> : loading ? <p role="status">Đang tải doanh thu…</p> :
      mismatched ? <p role="status">Doanh thu theo giờ chưa khớp với tổng ngày. Vui lòng làm mới hoặc chờ lần cập nhật tiếp theo.</p> :
      !points.length ? <>{heading}<p>{start > end ? "Kỳ này chưa bắt đầu." : "Chưa có doanh thu trong kỳ này."}</p></> :
      <AxisChart heading={heading} key={query.toString()} points={points} pretty={money}
        dimension={dimension} measure="Doanh thu (đồng)" line={interval === "day" && points.length > 1} byTime/>}
  </section>;
}

function SellerStock({ item, grouped, threshold }: { item: Seller; grouped: boolean; threshold: number }) {
  const available = grouped ? item.min_available : item.available;
  if (available == null || available > threshold) return null;
  return <b className="stock-warning" data-level={available <= 0 ? "out" : "low"}>
    {grouped && "Có mã "}{available <= 0 ? (grouped ? "hết hàng" : "Hết hàng") :
      (grouped ? "chỉ còn " : "Sắp hết · còn ") + number.format(available)}
  </b>;
}

function BestSellers({refresh, threshold}: {refresh: string; threshold: number}) {
  const [preset, setPreset] = useState<ChartPreset>("this_month");
  const period = preset === "today" ? "day" : preset === "this_month" ? "month" : preset === "this_quarter" ? "quarter" : preset;
  const [view, setView] = useState<"groups" | "products">("groups");
  const { data, error, loading } = useOverview<Leaders>("best-sellers?period=" + period, refresh);
  const groups = data?.groups ?? [];
  const grouped = view === "groups" && groups.length > 0;
  const rows = grouped ? groups : data?.products ?? [];
  const highest = rows[0]?.total || 1;
  return <section className="overview-panel overview-best" aria-label="Xếp hạng bán chạy" aria-busy={loading}>
    <div className="overview-panel-head">
      <div className="seller-key"><span>Tại quầy</span><span>Shop</span></div>
      <ChartFilter label="Kỳ bán chạy" preset={preset} onChange={setPreset}/>
    </div>
    {!!data?.groups?.length && <div className="seller-controls">
      <div className="overview-toggle" role="group" aria-label="Xếp hạng theo">
        <button aria-label="Xếp hạng theo nhóm hàng" aria-pressed={grouped} onClick={() => setView("groups")}>Nhóm hàng</button>
        <button aria-label="Xếp hạng theo sản phẩm" aria-pressed={!grouped} onClick={() => setView("products")}>Sản phẩm</button>
      </div>
    </div>}
    <h2><ChartBar size={19}/>{grouped ? "Nhóm hàng bán chạy" : "Sản phẩm bán chạy"}</h2>
    {error ? <p role="alert">{error}</p> : loading || !data ? <p role="status">Đang tải xếp hạng…</p> :
      !rows.length ? <p role="status">Chưa có hàng bán trong kỳ này.</p> : <>
        <ChartAxes x="Số lượng bán (sản phẩm)" y={grouped ? "Nhóm hàng" : "Sản phẩm"}>
        <ol>
          {rows.map(item => <li key={item.code}>
            <div>
              <span>{item.name}{!grouped && <small> · {item.code}</small>}</span>
              <SellerStock item={item} grouped={grouped} threshold={threshold}/>
              <strong>{number.format(item.total)}</strong>
            </div>
            <div className="seller-track" role="img"
              aria-label={"Tại quầy " + item.counter + ", Shop " + item.shop}
              title={"Tại quầy " + number.format(item.counter) + " · Shop " + number.format(item.shop)}>
              <i style={{width: item.counter / highest * 100 + "%"}}/>
              <i style={{width: item.shop / highest * 100 + "%"}}/>
            </div>
          </li>)}
        </ol>
        </ChartAxes>
        <small>{data.groups?.length === 0 && "Chưa có nhóm bán được hàng. "}
          Số lượng bán trước đổi trả · {preset === "all" ? "Toàn bộ" : periodLabel(data.start, "day")}
          {preset !== "all" && data.start !== data.end && " – " + periodLabel(data.end, "day")}
        </small>
      </>}
  </section>;
}

export function RevenueSummary({data, error}: {data?: Sales; error: string}) {
  return <>
    {error ? <div className="business-error" role="alert">{error}</div>
      : data ? <RevenueCards sales={data}/> : <p role="status">Đang tải doanh thu…</p>}
    {data && <details className="overview-formula">
      <summary>Cách tính số đơn giao thành công</summary>
      <p>Đếm mỗi mã đơn Shop một lần theo ngày giao tại Việt Nam. Đơn phải ở trạng thái Đã giao hoặc Đã hoàn tất,
        có vận đơn mới nhất giao thành công và có thời điểm giao. Tổng số đơn cộng thêm hóa đơn hợp lệ tại quầy.</p>
    </details>}
  </>;
}

export function SalesCharts({data, loading, refresh, threshold}: {
  data?: Sales; loading: boolean; refresh: string; threshold: number;
}) {
  return <div className="overview-columns overview-charts" aria-busy={loading}>
    {data && <RevenueTrend sales={data} refresh={refresh}/>}
    <BestSellers refresh={refresh} threshold={threshold}/>
  </div>;
}
