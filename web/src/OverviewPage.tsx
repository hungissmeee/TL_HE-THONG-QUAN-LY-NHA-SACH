import { useEffect, useState } from "react";
import {
  ChevronLeft, ChevronRight, ClipboardList, Clock3, Hourglass, PackageCheck,
  PackageMinus, PackageX, RefreshCw, Truck, TriangleAlert, type LucideIcon,
} from "lucide-react";
import { useOverview } from "./useOverview";
import { StockAlerts, useStock } from "./StockAlerts";
import { useVietnamToday, vietnamTimeOptions } from "./vietnamDates";
import { RevenueSummary, SalesCharts, type Sales } from "./SalesOverview";
import type { OrderFilter } from "./OnlineOrdersPage";
import { returnStatuses } from "./returnStatus";
import "./overview.css";

const orderLabels = {
  ...returnStatuses,
  CHO_XAC_NHAN: "Chờ xác nhận",
  DA_XAC_NHAN: "Cần chuẩn bị",
  DANG_CHUAN_BI: "Đang chuẩn bị",
  DANG_GIAO: "Đang giao",
  DA_GIAO: "Đã giao, chờ khách xác nhận",
};
type WorkGroup = "confirm" | "ongoing";
type OrderWork = {
  group: WorkGroup; confirm: number; ongoing: number;
  items: { order_code: string; created_at: string; status: keyof typeof orderLabels }[];
};
type Orders = { counts: Record<string, number>; unpaid: number; work?: OrderWork };
type Props = {
  canSeeStock: boolean;
  canSeeSales: boolean;
  canSeeOrders: boolean;
  openOrders: (filter: OrderFilter) => void;
  openProduct: (code: string) => void;
};
const stages = [
  { status: "CHO_XAC_NHAN", name: "chờ xác nhận", icon: Clock3 },
  { status: "DA_XAC_NHAN", name: "cần chuẩn bị", icon: PackageCheck },
  { status: "DANG_GIAO", name: "đang giao", icon: Truck },
];
const stockIcons = { risk: TriangleAlert, aging: Hourglass, low: PackageMinus, out: PackageX };
const pageSize = 5;
const formatCount = (value: number) => value.toLocaleString("vi-VN");

function AlertButton({label, unit, icon: Icon, kind, count, note, onClick}: {
  label: string; unit: string; icon: LucideIcon; kind: string; count?: number; note?: string; onClick: () => void;
}) {
  return <button type="button" data-kind={kind} data-empty={count === 0}
    title={note} aria-description={note} onClick={onClick}>
    <Icon size={15} aria-hidden="true"/>
    <span><strong>{count == null ? "…" : formatCount(count)}</strong> {unit} <span>{label}</span></span>
  </button>;
}

function AlertBar({orders, showOrders, stock, openOrders}: Pick<Props, "openOrders"> & {
  orders?: Orders; showOrders: boolean; stock: ReturnType<typeof useStock>;
}) {
  const alerts = stock.alerts.filter(alert => !alert.error);
  if (!showOrders && !alerts.length) return null;
  return <section className="overview-alerts" aria-label="Cảnh báo quan trọng">
    {showOrders && <div role="group" aria-label="Tiến độ đơn hàng online">
      {stages.map(({status, name, icon}) =>
        <AlertButton key={status} kind={status} label={name} unit="đơn hàng" icon={icon}
          count={orders ? orders.counts[status] ?? 0 : undefined}
          note={status === "CHO_XAC_NHAN" && orders?.unpaid ? formatCount(orders.unpaid) + " đơn còn chờ thanh toán" : undefined}
          onClick={() => openOrders({ status })}/>
      )}
    </div>}
    {alerts.length > 0 && <div role="group" aria-label="Cảnh báo tồn kho">
      {alerts.map(({key, count, label}) => <AlertButton key={key} kind={key} label={label}
        unit="sản phẩm" icon={stockIcons[key]} count={count} onClick={() => stock.jumpTo(key)}/>)}
    </div>}
  </section>;
}

const orderDate = new Intl.DateTimeFormat("vi-VN", {
  ...vietnamTimeOptions, hour: "2-digit", minute: "2-digit",
  day: "2-digit", month: "2-digit", year: "numeric",
});

function WorkPanel({ work, unpaid, loading, page, select, openOrders }: Pick<Props, "openOrders"> & {
  work: OrderWork; unpaid: number; loading: boolean; page: number;
  select: (group: WorkGroup, page: number) => void;
}) {
  const { group, items } = work;
  const total = work[group];
  const start = page * pageSize;
  return <section className="overview-panel" aria-label="Đơn cần xử lý" aria-busy={loading}>
    <h2><ClipboardList size={19}/> Đơn cần xử lý</h2>
    <div className="overview-toggle">
      {(["confirm", "ongoing"] as const).map(key =>
        <button key={key} aria-pressed={group === key} onClick={() => select(key, 0)}>
          {key === "confirm" ? "Chờ xác nhận" : "Chưa hoàn tất"} <b>{formatCount(work[key])}</b>
        </button>
      )}
    </div>
    <p>{group === "confirm" ? <>Đơn COD và đơn đã thanh toán, xếp từ mới đến cũ.
      {unpaid > 0 && <> Còn {formatCount(unpaid)} đơn chờ thanh toán VNPAY.</>}</>
      : "Đơn đang giao, chờ xác nhận đã nhận hàng hoặc đang xử lý trả hàng."}</p>
    {loading ? <p role="status">Đang tải đơn hàng…</p> : !items.length ?
      <p role="status">{group === "confirm" ? "Không có đơn cần xác nhận." : "Không còn đơn đang xử lý."}</p> :
      <div className="overview-tasks">
        {items.map(item => <button key={item.order_code} onClick={() => openOrders({ code: item.order_code })}>
          <span><strong>{item.order_code}</strong>
            <small><time dateTime={item.created_at}>{orderDate.format(new Date(item.created_at))}</time></small>
          </span>
          <b className={item.status}>{orderLabels[item.status]}</b>
          <ChevronRight size={16}/>
        </button>)}
      </div>}
    {!loading && total > pageSize && start < total && <div className="overview-pages">
      <span>{start + 1}–{Math.min(start + pageSize, total)} / {formatCount(total)} đơn</span>
      <button aria-label="Trang đơn trước" disabled={loading || !page} onClick={() => select(group, page - 1)}>
        <ChevronLeft size={17}/>
      </button>
      <button aria-label="Trang đơn sau" disabled={loading || start + pageSize >= total} onClick={() => select(group, page + 1)}>
        <ChevronRight size={17}/>
      </button>
    </div>}
  </section>;
}

export function OverviewPage({ canSeeStock, canSeeSales, canSeeOrders, openOrders, openProduct }: Props) {
  const [revision, setRevision] = useState(0);
  const refresh = useVietnamToday() + "/" + revision;
  const sales = useOverview<Sales>(canSeeSales ? "sales" : null, refresh);
  const stock = useStock(canSeeStock, canSeeSales, refresh);
  const [selection, setSelection] = useState<{ group?: WorkGroup; page: number }>({ page: 0 });
  const { group, page } = selection;
  const path = group ? `orders?group=${group}&offset=${page * pageSize}&limit=${pageSize}` : "orders";
  const { data, error, loading } = useOverview<Orders>(canSeeOrders ? path : null, refresh);
  const work = data?.work;
  useEffect(() => {
    if (!work || loading || work.group !== group || !page) return;
    const last = Math.max(0, Math.ceil(work[group] / pageSize) - 1);
    if (page > last) setSelection({ group, page: last });
  }, [work, loading, group, page]);
  return <div className="overview">
    <div className="overview-heading">
      <div>
        <h1 className="topbar-page-title">Tổng quan</h1>
        {sales.data && <small><span>Cập nhật lúc </span><time dateTime={sales.data.updated_at}>
          {orderDate.format(new Date(sales.data.updated_at))}
        </time></small>}
      </div>
      <AlertBar orders={data} showOrders={canSeeOrders && !error} stock={stock} openOrders={openOrders}/>
      <button className="secondary-button action-button" aria-label="Làm mới" title="Làm mới"
        onClick={() => setRevision(n => n + 1)} disabled={loading || sales.loading}>
        <RefreshCw size={15} className={loading || sales.loading ? "spin" : ""}/> <span>Làm mới</span>
      </button>
    </div>
    {canSeeSales && <RevenueSummary data={sales.data} error={sales.error}/>}
    {(canSeeStock || canSeeSales) && <StockAlerts stock={stock} openProduct={openProduct}/>}
    {error && <div className="business-error" role="alert">{error}</div>}
    {work && <WorkPanel work={work} unpaid={data.unpaid} loading={loading} page={page} openOrders={openOrders}
      select={(group, page) => setSelection({ group, page })}/>}
    {canSeeSales && <SalesCharts refresh={refresh} threshold={stock.threshold} {...sales}/>}
  </div>;
}
