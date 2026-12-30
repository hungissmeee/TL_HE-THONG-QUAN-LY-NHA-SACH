import { useState } from "react";
import { CalendarDays, CalendarRange, CalendarCheck2, ChartNoAxesCombined, ChartBar } from "lucide-react";
import { AxisChart, ChartAxes } from "./ReportChart";
import { quarters } from "./vietnamDates";
import { periodLabel } from "./reportPeriods";
import { useOverview } from "./useOverview";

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

function RevenueTrend({ sales }: { sales: Sales }) {
  const [period, setPeriod] = useState("week");
  const index = quarters.findIndex(q => q.value === period);
  const monthly = period === "quarter" || index >= 0;
  const values = index >= 0 ? (sales.year_months ?? []).slice(index * 3, index * 3 + 3)
    : monthly ? sales.monthly : period === "week" ? sales.daily.slice(-7)
    : sales.daily.filter(item => item.date >= sales.totals.month.start);
  const points = values.map(item => ({
    label: periodLabel(item.date, monthly ? "month" : "day"), value: item.amount,
  }));
  const heading=<h2><ChartNoAxesCombined size={19}/> Doanh thu {monthly ? "theo tháng" : "theo ngày"}</h2>;
  return <section className="overview-panel revenue-trend" aria-label="Biểu đồ doanh thu">
    <div className="overview-panel-head">
      <p>Đã trừ giảm giá và hoàn tiền, không gồm phí giao hàng.</p>
      <select aria-label="Kỳ biểu đồ doanh thu" value={period} onChange={e => setPeriod(e.target.value)}>
        <option value="week">7 ngày qua</option>
        <option value="month">Tháng này</option>
        <option value="quarter">Quý này</option>
        {quarters.map(q => <option key={q.value} value={q.value}>{q.label}</option>)}
      </select>
    </div>
    {!points.length ? <>{heading}<p>Quý này chưa bắt đầu.</p></> : <AxisChart heading={heading} key={sales.today + period} points={points} pretty={money}
      dimension={monthly ? "Tháng" : "Ngày"} measure="Doanh thu (đồng)" line={!monthly && points.length > 1} byTime/>}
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

function BestSellers({ refresh, threshold }: { refresh: string; threshold: number }) {
  const [period, setPeriod] = useState<Period | typeof quarters[number]["value"]>("month");
  const [view, setView] = useState<"groups" | "products">("groups");
  const { data, error, loading } = useOverview<Leaders>("best-sellers?period=" + period, refresh);
  const groups = data?.groups ?? [];
  const grouped = view === "groups" && groups.length > 0;
  const rows = grouped ? groups : data?.products ?? [];
  const highest = rows[0]?.total || 1;
  return <section className="overview-panel overview-best" aria-label="Xếp hạng bán chạy" aria-busy={loading}>
    <div className="overview-panel-head">
      <div className="seller-key"><span>Tại quầy</span><span>Shop</span></div>
      <select aria-label="Kỳ bán chạy" value={period} onChange={e => setPeriod(e.target.value as Period)}>
        {periods.map(({key, label}) => <option key={key} value={key}>{label}</option>)}
        {quarters.map(q => <option key={q.value} value={q.value}>{q.label}</option>)}
      </select>
    </div>
    <div className="seller-controls">
      {!loading && rows.length>0 && <div className="chart-readout">
        <span>Tổng hiển thị</span><b>{number.format(rows.reduce((sum,item)=>sum+item.total,0))} sản phẩm</b>
      </div>}
      {!!data?.groups?.length && <div className="overview-toggle" role="group" aria-label="Xếp hạng theo">
        <button aria-label="Xếp hạng theo nhóm hàng" aria-pressed={grouped} onClick={() => setView("groups")}>Nhóm hàng</button>
        <button aria-label="Xếp hạng theo sản phẩm" aria-pressed={!grouped} onClick={() => setView("products")}>Sản phẩm</button>
      </div>}
    </div>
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
          Số lượng bán trước đổi trả · {periodLabel(data.start, "day")}
          {data.start !== data.end && " – " + periodLabel(data.end, "day")}
        </small>
      </>}
  </section>;
}

export function SalesOverview({ data, error, loading, refresh, threshold }: {
  data?: Sales; error: string; loading: boolean; refresh: string; threshold: number;
}) {
  return <>
    {error ? <div className="business-error" role="alert">{error}</div>
      : data ? <RevenueCards sales={data}/> : <p role="status">Đang tải doanh thu…</p>}
    {data && <details className="overview-formula">
      <summary>Cách tính số đơn giao thành công</summary>
      <p>Đếm mỗi mã đơn Shop một lần theo ngày giao tại Việt Nam. Đơn phải ở trạng thái Đã giao hoặc Đã hoàn tất,
        có vận đơn mới nhất giao thành công và có thời điểm giao. Tổng số đơn cộng thêm hóa đơn hợp lệ tại quầy.</p>
    </details>}
    <div className="overview-columns overview-charts" aria-busy={loading}>
      {data && <RevenueTrend sales={data}/>}
      <BestSellers refresh={refresh} threshold={threshold}/>
    </div>
  </>;
}
