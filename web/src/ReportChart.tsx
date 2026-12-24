import { useMemo, useState } from "react";
import { ChartBar } from "lucide-react";
import type { ReportData } from "./ReportsPage";

// Mỗi mẫu chỉ cho nhóm theo các cột có nghĩa nghiệp vụ. Số liệu cộng được
// lấy từ chính danh sách cột tổng cộng mà API dùng cho bảng và Excel.
const dimensions: Record<string, number[]> = {
  aging: [1, 10, 9], members: [2, 0], flash: [0, 1, 8], current_inventory: [11, 2, 3],
  restock: [1, 2], actual_profit: [0, 1], channel_sales: [1, 0], voucher: [0, 2],
  daily_sales: [12, 8, 9, 11, 0], sales_detail: [12, 8, 9, 11, 0], sales_time: [0],
  sales_employee: [1, 0], sales_product: [1, 0, 2], best_sellers: [1, 0, 2],
  promotion: [1, 0], counter_vnpay: [3, 4, 5], cash_flow: [0], online_sales: [9, 0],
  online_cancellations: [0], online_returns: [6, 3], revenue: [0], revenue_by_shift: [1, 0],
  stock_movement: [1, 0, 2], stock_card: [1, 4, 0], import_detail: [3, 5, 2, 11],
  import_product: [1, 0, 2], import_supplier: [1, 0], return_detail: [3, 4],
  shift: [2, 0, 13], shift_history: [2, 0, 13],
};

export function ReportChart({report, format}: {
  report: ReportData; format: (value: unknown, column: number, report: ReportData) => string;
}) {
  const groups = (dimensions[report.key] || []).filter(i => i < report.headers.length);
  const measures = report.sum_cols.filter(i => report.totals?.[i] != null);
  const [open, setOpen] = useState(["members", "aging", "flash", "revenue", "channel_sales"].includes(report.key));
  const [group, setGroup] = useState(groups[0]);
  const [metric, setMetric] = useState(measures.find(i => report.money_cols.includes(i)) ?? measures[0]);
  const [limit, setLimit] = useState(5);
  const chronological = report.date_cols.includes(group) || (report.period && group === 0);
  const data = useMemo(() => {
    const totals = new Map<string, number>();
    for (const row of report.rows) {
      if (["daily_sales", "sales_detail"].includes(report.key) && String(row[10]).trim().toLowerCase() !== "hợp lệ") continue;
      if (report.key === "stock_card" && row[5] === "Số dư đầu kỳ") continue;
      if (row[metric] == null || !Number.isFinite(Number(row[metric]))) continue;
      const key = String(row[group] ?? "").trim();
      totals.set(key, (totals.get(key) || 0) + Number(row[metric]));
    }
    return [...totals].sort(([a, x], [b, y]) => chronological ? a.localeCompare(b) : y - x || a.localeCompare(b, "vi"));
  }, [report, group, metric, chronological]);
  if (!data.length || !groups.length || !measures.length) return null;
  const bars = chronological ? data.slice(-limit) : data.slice(0, limit);
  const min = Math.min(0, ...bars.map(([,v]) => v));
  const span = Math.max(0, ...bars.map(([,v]) => v)) - min || 1;
  function title(i: number) {
    const parent = report.group_headers?.find(h => h.start <= i && h.end >= i);
    return (parent ? parent.label + " · " : "") + report.headers[i];
  }
  return <details className="report-chart" open={open} onToggle={e=>setOpen(e.currentTarget.open)}>
    <summary><ChartBar size={17}/> Biểu đồ{open && " · " + title(metric) + " theo " + report.headers[group].toLowerCase()}</summary>
    {open && <>
    <div className="stock-controls">
      <label>Nhóm theo<select value={group} onChange={e=>setGroup(Number(e.target.value))}>
        {groups.map(i=><option key={i} value={i}>{title(i)}</option>)}
      </select></label>
      <label>Chỉ tiêu<select value={metric} onChange={e=>setMetric(Number(e.target.value))}>
        {measures.map(i=><option key={i} value={i}>{title(i)}</option>)}
      </select></label>
      <label>Hiển thị<select value={limit} onChange={e=>setLimit(Number(e.target.value))}>
        {[5,10,20].map(n=><option key={n} value={n}>{n} {chronological ? "kỳ gần nhất" : "nhóm cao nhất"}</option>)}
      </select></label>
    </div>
    <ul aria-label={title(metric)}>
      {bars.map(([key,value]) => {
        const label = format(key, group, report) || "Chưa phân loại";
        return <li key={key}>
          <span title={label}>{label}</span>
          <div aria-hidden="true">
            <i style={{left: (Math.min(0,value)-min)/span*100+"%", width: Math.abs(value)/span*100+"%"}}
              className={value<0?"negative":undefined}/>
          </div>
          <b>{format(value, metric, report)}</b>
        </li>;
      })}
    </ul>
    <small>Hiển thị {bars.length}/{data.length} nhóm từ toàn bộ kết quả đã lọc.</small>
    </>}
  </details>;
}
