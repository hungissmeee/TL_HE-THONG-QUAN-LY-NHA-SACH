import { useEffect, useState } from "react";
import {
  ArrowUpRight, Boxes, ChevronLeft, ChevronRight, ClipboardList, Clock3,
  PackageCheck, RefreshCw, Truck,
} from "lucide-react";
import { apiRequest } from "./api";
import { queueLabels, type OrderFilter } from "./OnlineOrdersPage";
import "./overview.css";

type Task = { kind: keyof typeof queueLabels; count: number; order_code: string };
type Orders = { counts: Record<string, number>; unpaid: number; alerts?: Task[] | null };
type StockGroup = "low" | "out";
type Stock = {
  low: number; out: number; threshold: number;
  items: { code: string; name: string; unit: string; available: number; on_hand: number }[];
};
type Props = {
  canSeeStock: boolean;
  openOrders: (filter: OrderFilter) => void;
  openProduct: (code: string) => void;
};
const stages = [
  { status: "CHO_XAC_NHAN", name: "Đơn chờ xác nhận", icon: Clock3, tone: "amber" },
  { status: "DA_XAC_NHAN", name: "Đơn cần chuẩn bị", icon: PackageCheck, tone: "blue" },
  { status: "DANG_GIAO", name: "Đơn đang giao", icon: Truck, tone: "teal" },
];
const pageSize = 5;
const formatCount = (value: number) => value.toLocaleString("vi-VN");

function useOverview<T>(path: string, refresh: number) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    setError("");
    setLoading(true);
    apiRequest<T>("/api/v1/overview/" + path, { signal })
      .then(result => { if (!signal.aborted) setData(result); })
      .catch(reason => {
        if (!signal.aborted) {
          setData(undefined);
          setError(reason instanceof Error ? reason.message : "Không tải được dữ liệu. Hãy thử làm mới.");
        }
      }).finally(() => { if (!signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [path, refresh]);
  return { data, error, loading };
}

function StockPanel({ refresh, openProduct }: Pick<Props, "openProduct"> & { refresh: number }) {
  const [group, setGroup] = useState<StockGroup>("low");
  const [page, setPage] = useState(0);
  const { data, error, loading } = useOverview<Stock>(
    "stock?group=" + group + "&limit=" + pageSize + "&offset=" + page * pageSize, refresh,
  );
  const total = data?.[group] ?? 0;
  const last = Math.max(0, Math.ceil(total / pageSize) - 1);
  useEffect(() => {
    if (data && !loading && page > last) setPage(last);
  }, [data, loading, page, last]);
  return <section className="overview-panel" aria-label="Tồn kho cần bổ sung" aria-busy={loading}>
    <h3><Boxes size={19}/> Tồn kho cần bổ sung</h3>
    {error ? <p role="alert">{error}</p> : <>
      <div className="overview-toggle">
        {(["low", "out"] as const).map(key => (
          <button key={key} aria-pressed={group === key} onClick={() => { setGroup(key); setPage(0); }}>
            {key === "low" ? "Sắp hết" : "Hết hàng"} <b>{data ? formatCount(data[key]) : "…"}</b>
          </button>
        ))}
      </div>
      {data && <p>{group === "low" ? "Còn từ 1 đến " + data.threshold + " đơn vị" : "Không còn hàng để bán"} sau khi trừ hàng đang giữ.</p>}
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

function WorkPanel({ alerts, openOrders }: Pick<Props, "openOrders"> & { alerts: Task[] | null }) {
  return <section className="overview-panel" aria-label="Đơn cần xử lý">
    <h3><ClipboardList size={19}/> Đơn cần xử lý</h3>
    {alerts === null ? <p>Chưa thể tổng hợp công việc. Kiểm tra cập nhật CSDL P1.1.</p> : <>
      <p>Mã đơn dưới mỗi nhóm là đơn chờ lâu nhất.</p>
      <div className="overview-tasks">
        {(Object.keys(queueLabels) as Task["kind"][]).map(kind => {
          const task = alerts.find(entry => entry.kind === kind);
          return <button key={kind} onClick={() => openOrders({ queue: kind })}>
            <span>{queueLabels[kind]}{kind === "cancel" && " từ 15 phút"}
              {task && <small>{task.order_code}</small>}
            </span>
            <b className={task ? "active" : ""}>{formatCount(task?.count ?? 0)}</b>
            <ChevronRight size={16}/>
          </button>;
        })}
      </div>
    </>}
  </section>;
}

export function OverviewPage({ canSeeStock, openOrders, openProduct }: Props) {
  const [refresh, setRefresh] = useState(0);
  const { data, error, loading } = useOverview<Orders>("orders", refresh);
  return <div className="overview">
    <div className="overview-heading">
      <h2>Hoạt động nhà sách</h2>
      <button className="secondary-button action-button" onClick={() => setRefresh(n => n + 1)} disabled={loading}>
        <RefreshCw size={15} className={loading ? "spin" : ""}/> Làm mới
      </button>
    </div>
    {error ? <div className="business-error" role="alert">{error}</div> :
      <section className="overview-stages" aria-label="Tiến độ đơn hàng online" aria-busy={loading}>
        {stages.map(({ status, name, icon: Icon, tone }) => (
          <button key={status} onClick={() => openOrders({ status })}>
            <span className={"overview-symbol " + tone}><Icon size={22}/></span>
            <span>{name}<strong>{data ? formatCount(data.counts[status] ?? 0) : "…"}</strong>
              {status === "CHO_XAC_NHAN" && !!data?.unpaid && <small>{formatCount(data.unpaid)} đơn còn chờ thanh toán</small>}
            </span>
            <ArrowUpRight size={17}/>
          </button>
        ))}
      </section>}
    <div className="overview-columns">
      {canSeeStock && <StockPanel refresh={refresh} openProduct={openProduct}/>}
      {data?.alerts !== undefined && <WorkPanel alerts={data.alerts} openOrders={openOrders}/>}
    </div>
  </div>;
}
