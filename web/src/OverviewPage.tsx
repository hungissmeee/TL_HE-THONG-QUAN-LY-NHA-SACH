import { useEffect, useRef, useState } from "react";
import {
  ArrowUpRight, Boxes, ChevronLeft, ChevronRight, ClipboardList, Clock3,
  PackageCheck, RefreshCw, Truck, TriangleAlert,
} from "lucide-react";
import { useOverview } from "./useOverview";
import { usePersistentState } from "./usePersistentState";
import { useVietnamToday, vietnamTimeOptions } from "./vietnamDates";
import { SalesOverview, type Sales } from "./SalesOverview";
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
type StockGroup = "low" | "out";
type Stock = {
  low: number; out: number; threshold: number;
  items: { code: string; name: string; unit: string; available: number; on_hand: number }[];
};
type Props = {
  canSeeStock: boolean;
  canSeeSales: boolean;
  canSeeOrders: boolean;
  openOrders: (filter: OrderFilter) => void;
  openProduct: (code: string) => void;
};
const stages = [
  { status: "CHO_XAC_NHAN", name: "Đơn chờ xác nhận", icon: Clock3 },
  { status: "DA_XAC_NHAN", name: "Đơn cần chuẩn bị", icon: PackageCheck },
  { status: "DANG_GIAO", name: "Đơn đang giao", icon: Truck },
];
const pageSize = 5;
const formatCount = (value: number) => value.toLocaleString("vi-VN");

function useStock(enabled: boolean, refresh: string) {
  const panel = useRef<HTMLElement>(null);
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
  function select(key: StockGroup) {
    setGroup(key);
    setPage(0);
  }
  function jumpTo(key: StockGroup) {
    select(key);
    panel.current?.focus({ preventScroll: true });
    panel.current?.scrollIntoView({ block: "start" });
  }
  return { panel, group, select, threshold, setThreshold, page, setPage, data, error, loading, total, last, jumpTo };
}

function StockPanel({ stock, openProduct }: Pick<Props, "openProduct"> & { stock: ReturnType<typeof useStock> }) {
  const { panel, group, select, threshold, setThreshold, page, setPage, data, error, loading, total, last } = stock;
  return <section ref={panel} tabIndex={-1} className="overview-panel stock-panel" aria-label="Tồn kho cần bổ sung" aria-busy={loading}>
    <div className="overview-panel-head">
      <h2><Boxes size={19}/> Tồn kho cần bổ sung</h2>
      <label>Ngưỡng
        <select value={threshold} onChange={e => { setThreshold(Number(e.target.value)); setPage(0); }}>
          {[1, 3, 5, 10, 15, 20, 30, 50, 100].map(n => <option key={n}>{n}</option>)}
        </select>
      </label>
    </div>
    {error ? <p role="alert">{error}</p> : <>
      <div className="overview-toggle">
        {(["low", "out"] as const).map(key => (
          <button key={key} aria-pressed={group === key} onClick={() => select(key)}>
            <b>{data ? formatCount(data[key]) : "…"}</b> sản phẩm {key === "low" ? "sắp hết hàng" : "hết hàng"}
          </button>
        ))}
      </div>
      {data && <p>{group === "low" ? "Còn tối đa " + threshold + " đơn vị" : "Không còn hàng để bán"} sau khi trừ hàng đang giữ.</p>}
      {loading ? <p role="status">Đang tải tồn kho…</p> :
        data && <>{data.items.length ? <div className="overview-stock">
          <div><span>Sản phẩm</span><span>Trong kho</span><span>Có thể bán</span></div>
          {data.items.map(item => <button key={item.code} onClick={() => openProduct(item.code)}>
            <span><strong>{item.name}</strong><small>{item.code} · {item.unit}</small></span>
            <span>{formatCount(item.on_hand)}</span>
            <b className={group}>{formatCount(item.available)}</b>
          </button>)}
        </div> : <p role="status">Không có sản phẩm {group === "low" ? "sắp hết" : "hết hàng"}.</p>}
        {total > pageSize && <div className="overview-pages">
          <span>{page * pageSize + 1}–{Math.min((page + 1) * pageSize, total)} / {formatCount(total)} sản phẩm</span>
          <button aria-label="Trang tồn kho trước" disabled={!page} onClick={() => setPage(page - 1)}><ChevronLeft size={17}/></button>
          <button aria-label="Trang tồn kho sau" disabled={page >= last} onClick={() => setPage(page + 1)}><ChevronRight size={17}/></button>
        </div>}</>}
    </>}
  </section>;
}

const orderDate = new Intl.DateTimeFormat("vi-VN", {
  ...vietnamTimeOptions, hour: "2-digit", minute: "2-digit",
  day: "2-digit", month: "2-digit", year: "numeric",
});

function WorkPanel({ work, loading, page, select, openOrders }: Pick<Props, "openOrders"> & {
  work: OrderWork; loading: boolean; page: number;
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
    <p>{group === "confirm" ? "Đơn COD và đơn đã thanh toán, xếp từ mới đến cũ."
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
  const stock = useStock(canSeeStock, refresh);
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
        {sales.data && <small>Cập nhật lúc <time dateTime={sales.data.updated_at}>
          {orderDate.format(new Date(sales.data.updated_at))}
        </time></small>}
      </div>
      {stock.data && stock.data.low + stock.data.out > 0 &&
        <div className="stock-alerts" role="group" aria-label="Cảnh báo tồn kho">
          <TriangleAlert size={22}/>
          {stock.data.low > 0 && <button onClick={() => stock.jumpTo("low")}>
            <b>{formatCount(stock.data.low)}</b> sản phẩm sắp hết hàng
          </button>}
          {stock.data.out > 0 && <button className="out" onClick={() => stock.jumpTo("out")}>
            <b>{formatCount(stock.data.out)}</b> sản phẩm hết hàng
          </button>}
        </div>}
      <button className="secondary-button action-button" onClick={() => setRevision(n => n + 1)} disabled={loading || sales.loading}>
        <RefreshCw size={15} className={loading || sales.loading ? "spin" : ""}/> Làm mới
      </button>
    </div>
    {canSeeSales && <SalesOverview openProduct={openProduct} refresh={refresh} threshold={stock.threshold} {...sales}/>}
    {error ? <div className="business-error" role="alert">{error}</div> : canSeeOrders &&
      <section className="overview-stages" aria-label="Tiến độ đơn hàng online" aria-busy={loading}>
        {stages.map(({ status, name, icon: Icon }) => (
          <button key={status} onClick={() => openOrders({ status })}>
            <span className="overview-symbol"><Icon size={22}/></span>
            <span>{name}<strong>{data ? formatCount(data.counts[status] ?? 0) : "…"}</strong>
              {status === "CHO_XAC_NHAN" && !!data?.unpaid && <small>{formatCount(data.unpaid)} đơn còn chờ thanh toán</small>}
            </span>
            <ArrowUpRight size={17}/>
          </button>
        ))}
      </section>}
    {(canSeeStock || work) && <div className="overview-columns">
      {canSeeStock && <StockPanel stock={stock} openProduct={openProduct}/>}
      {work && <WorkPanel work={work} loading={loading} page={page} openOrders={openOrders}
        select={(group, page) => setSelection({ group, page })}/>}
    </div>}
  </div>;
}
