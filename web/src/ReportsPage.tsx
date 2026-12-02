import { ReactNode, useCallback, useEffect, useMemo, useState } from "react";
import { AlertCircle, Download, LoaderCircle, RefreshCw, Search } from "lucide-react";
import { apiRequest } from "./api";
import { usePersistentState } from "./usePersistentState";

type ReportItem = { key: string; title: string; search?: boolean; period?: boolean; no_date?: boolean; stock_filter?: boolean };
type ReportGroup = { title: string; items: ReportItem[] };
type ReportGroupsResponse = { groups: ReportGroup[] };
type ReportData = {
  key: string;
  title: string;
  headers: string[];
  rows: unknown[][];
  money_cols: number[];
  number_cols: number[];
  date_cols: number[];
  percent_cols: number[];
  sum_cols: number[];
  period: boolean;
  period_value: string;
  no_date: boolean;
  search?: boolean;
  stock_filter?: boolean;
  group_headers?: Array<{ start: number; end: number; label: string }>;
};

type SortState = { column: number; direction: "asc" | "desc" };

function todayIso(): string {
  const now = new Date();
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 10);
}

function firstOfMonthIso(): string {
  return todayIso().slice(0, 8) + "01";
}
function dateRange(preset: string): readonly [string, string] {
  const today = new Date();
  const end = new Date(today);
  let start = new Date(today);
  if (preset === "yesterday") { start.setDate(today.getDate() - 1); end.setDate(today.getDate() - 1); }
  else if (preset === "last_7_days") start.setDate(today.getDate() - 6);
  else if (preset === "last_30_days") start.setDate(today.getDate() - 29);
  else if (preset === "this_week") start.setDate(today.getDate() - ((today.getDay() + 6) % 7));
  else if (preset === "this_month") start = new Date(today.getFullYear(), today.getMonth(), 1);
  else if (preset === "last_month") {
    const last = new Date(today.getFullYear(), today.getMonth(), 0);
    start = new Date(last.getFullYear(), last.getMonth(), 1);
    end.setTime(last.getTime());
  }
  else if (preset === "this_year") start = new Date(today.getFullYear(), 0, 1);
  else if (preset === "all") start = new Date(1753, 0, 1);
  const iso = (value: Date) => {
    const local = new Date(value.getTime() - value.getTimezoneOffset() * 60_000);
    return local.toISOString().slice(0, 10);
  };
  return [iso(start), iso(end)];
}

function formatReportDate(value: unknown, includeTime = true): string {
  const text = String(value ?? "");
  const date = new Date(text);
  if (Number.isNaN(date.getTime())) return text;
  const pad = (part: number) => String(part).padStart(2, "0");
  const day = `${pad(date.getDate())}/${pad(date.getMonth() + 1)}/${date.getFullYear()}`;
  if (!includeTime || /^\d{4}-\d{2}-\d{2}$/.test(text)) return day;
  return `${day} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function formatReportMoney(value: number): string {
  return new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 0 }).format(value) + " đ";
}

function displayValue(value: unknown, column: number, report: ReportData): string {
  if (value === null || value === undefined || value === "") return "";
  if (report.period && column === 0) {
    const date = new Date(String(value));
    if (!Number.isNaN(date.getTime())) {
      if (report.period_value === "year") return String(date.getFullYear());
      if (report.period_value === "month") {
        return `${String(date.getMonth() + 1).padStart(2, "0")}/${date.getFullYear()}`;
      }
      return formatReportDate(value, false);
    }
  }
  if (report.money_cols.includes(column)) {
    const number = Number(value);
    return Number.isFinite(number) ? formatReportMoney(number) : String(value);
  }
  if (report.percent_cols.includes(column)) {
    const number = Number(value);
    return Number.isFinite(number) ? number.toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + "%" : String(value);
  }
  if (report.number_cols.includes(column)) {
    const number = Number(value);
    return Number.isFinite(number) ? new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 0 }).format(number) : String(value);
  }
  if (report.date_cols.includes(column)) return formatReportDate(value);
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function formatReportPeriod(startDate: string, endDate: string): string {
  const format = (value: string) => {
    const [year, month, day] = value.split("-");
    return year && month && day ? `${day}/${month}/${year}` : value;
  };
  return `KỲ BÁO CÁO: ${format(startDate)} – ${format(endDate)}`;
}
function totalRows(report: ReportData): unknown[][] {
  if (report.key !== "daily_sales") return report.rows;
  return report.rows.filter(row => String(row[10] ?? "").trim().toLocaleLowerCase("vi") === "hợp lệ");
}

function buildQuery(filters: {
  startDate: string; endDate: string; period: string; keyword: string; threshold: number; status: string;
}, noDate: boolean): string {
  const params = new URLSearchParams();
  if (!noDate) {
    params.set("start_date", filters.startDate);
    params.set("end_date", filters.endDate);
  }
  params.set("period", filters.period);
  params.set("keyword", filters.keyword.trim());
  params.set("threshold", String(filters.threshold));
  params.set("status", filters.status);
  return params.toString();
}

export function ReportsPage() {
  const [groups, setGroups] = useState<ReportGroup[]>([]);
  const [reportKey, setReportKey] = usePersistentState("bookhub.pageState.reports.reportKey", "");
  const [report, setReport] = useState<ReportData | null>(null);
  const [startDate, setStartDate] = usePersistentState("bookhub.pageState.reports.startDate", firstOfMonthIso);
  const [endDate, setEndDate] = usePersistentState("bookhub.pageState.reports.endDate", todayIso);
  const [datePreset, setDatePreset] = usePersistentState("bookhub.pageState.reports.datePreset", "this_month");
  const [period, setPeriod] = usePersistentState("bookhub.pageState.reports.period", "day");
  const [keyword, setKeyword] = usePersistentState("bookhub.pageState.reports.keyword", "");
  const [threshold, setThreshold] = usePersistentState("bookhub.pageState.reports.threshold", 5);
  const [stockStatus, setStockStatus] = usePersistentState("bookhub.pageState.reports.stockStatus", "all");
  const [loadingGroups, setLoadingGroups] = useState(true);
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [sort, setSort] = usePersistentState<SortState | null>("bookhub.pageState.reports.sort", null);

  useEffect(() => {
    let alive = true;
    apiRequest<ReportGroupsResponse>("/api/v1/reports")
      .then(result => {
        if (!alive) return;
        setGroups(result.groups || []);
        const first = result.groups?.[0]?.items?.[0]?.key;
        if (first && !reportKey) setReportKey(first);
      })
      .catch(reason => {
        if (alive) setError(reason instanceof Error ? reason.message : "Không thể tải danh mục báo cáo.");
      })
      .finally(() => { if (alive) setLoadingGroups(false); });
    return () => { alive = false; };
  }, []);

  const queryFor = useCallback((noDate: boolean, keywordOverride = keyword) => buildQuery({
    startDate, endDate, period, keyword: keywordOverride, threshold, status: stockStatus,
  }, noDate), [reportKey, startDate, endDate, period, keyword, threshold, stockStatus]);

  const loadReport = useCallback(async (clearKeyword = false) => {
    if (!reportKey) return;
    if (startDate > endDate && reportKey !== "current_inventory") {
      setError("Ngày bắt đầu không được lớn hơn ngày kết thúc.");
      return;
    }
    setLoading(true);
    setError("");
    setNotice("");
    try {
      const noDate = reportKey === "current_inventory";
      const result = await apiRequest<ReportData>("/api/v1/reports/" + encodeURIComponent(reportKey) + "?" + queryFor(noDate, clearKeyword ? "" : keyword));
      setReport(result);
      setSort(null);
    } catch (reason) {
      setReport(null);
      setError(reason instanceof Error ? reason.message : "Không thể tải dữ liệu báo cáo.");
    } finally {
      setLoading(false);
    }
  }, [reportKey, startDate, endDate, keyword, queryFor]);

  useEffect(() => {
    if (reportKey && !loadingGroups) { void loadReport(); }
    // Chỉ tự tải khi đổi loại báo cáo; thay đổi bộ lọc chờ người dùng bấm Xem báo cáo.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reportKey, loadingGroups]);

  const sortedRows = useMemo(() => {
    if (!report) return [];
    if (!sort || report.key === "stock_card") return report.rows;
    return [...report.rows].sort((left, right) => {
      const a = left[sort.column];
      const b = right[sort.column];
      if (a == null || a === "") return b == null || b === "" ? 0 : 1;
      if (b == null || b === "") return -1;
      const an = Number(a), bn = Number(b);
      const comparison = Number.isFinite(an) && Number.isFinite(bn)
        ? an - bn
        : new Intl.Collator("vi", { numeric: true, sensitivity: "base" }).compare(String(a), String(b));
      return sort.direction === "asc" ? comparison : -comparison;
    });
  }, [report, sort]);

  function toggleSort(column: number) {
    if (reportKey === "stock_card") return;
    setSort(current => current?.column === column
      ? { column, direction: current.direction === "asc" ? "desc" : "asc" }
      : { column, direction: "asc" });
  }

  async function exportExcel() {
    if (!reportKey) return;
    if (reportKey !== "current_inventory" && startDate > endDate) {
      setError("Ngày bắt đầu không được lớn hơn ngày kết thúc.");
      return;
    }
    setExporting(true);
    setError("");
    try {
      const noDate = reportKey === "current_inventory";
      const response = await fetch("/api/v1/reports/" + encodeURIComponent(reportKey) + "/export.xlsx?" + queryFor(noDate), {
        method: "GET", credentials: "include",
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({})) as { detail?: string };
        throw new Error(payload.detail || "Không thể xuất Excel (" + response.status + ").");
      }
      const blob = await response.blob();
      const objectUrl = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      const disposition = response.headers.get("Content-Disposition") || "";
      const fileName = disposition.match(/filename="?([^";]+)"?/i)?.[1] || "bao_cao.xlsx";
      anchor.href = objectUrl;
      anchor.download = fileName;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(objectUrl);
      setNotice("Đã tạo tệp Excel.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể xuất Excel.");
    } finally {
      setExporting(false);
    }
  }

  const activeGroup = groups.find(group => group.items.some(item => item.key === reportKey));
  const activeItem = activeGroup?.items.find(item => item.key === reportKey);
  const noDate = activeItem?.no_date ?? reportKey === "current_inventory";
  const groupHeaders = report?.group_headers || [];
  const detailColumns = new Set<number>();
  groupHeaders.forEach((group, index) => {
    if (reportKey === "stock_movement" && index === 0) return;
    for (let column = group.start; column <= group.end; column += 1) detailColumns.add(column);
  });
  const groupHeaderCells: ReactNode[] = [];
  let nextGroupColumn = 0;
  groupHeaders.forEach((group, index) => {
    for (let column = nextGroupColumn; column < group.start; column += 1) {
      groupHeaderCells.push(<th key={"ungrouped-" + column} rowSpan={2}>{reportKey === "stock_card" ? report?.headers[column] : <button type="button" className="report-sort" onClick={() => toggleSort(column)}>{report?.headers[column]}<span>{sort?.column === column ? (sort.direction === "asc" ? "↑" : "↓") : "↕"}</span></button>}</th>);
    }
    const isStockMovementProductGroup = reportKey === "stock_movement" && index === 0;
    groupHeaderCells.push(<th key={"group-" + index} colSpan={group.end - group.start + 1} rowSpan={isStockMovementProductGroup ? 2 : undefined}>{group.label}</th>);
    nextGroupColumn = group.end + 1;
  });
  if (report) {
    for (let column = nextGroupColumn; column < report.headers.length; column += 1) {
      groupHeaderCells.push(<th key={"ungrouped-" + column} rowSpan={2}><button type="button" className="report-sort" onClick={() => toggleSort(column)}>{report.headers[column]}<span>{sort?.column === column ? (sort.direction === "asc" ? "↑" : "↓") : "↕"}</span></button></th>);
    }
  }
  const totals = useMemo(() => {
    if (!report) return new Map<number, number>();
    const rows = totalRows(report);
    return new Map(report.sum_cols.map(column => [
      column,
      rows.reduce((sum, row) => {
        const number = Number(row[column] ?? 0);
        return sum + (Number.isFinite(number) ? number : 0);
      }, 0),
    ]));
  }, [report]);

  if (loadingGroups) return <div className="business-loading"><LoaderCircle className="spin" size={19}/>Đang tải danh mục báo cáo...</div>;

  return <section className="business-page report-page">
    <div className="business-toolbar report-toolbar">
      <p className="business-description">Tra cứu báo cáo nghiệp vụ. Dữ liệu được tổng hợp từ SQL Server theo quyền của tài khoản hiện tại.</p>
      <div className="toolbar-actions">
        <button className="secondary-button action-button" onClick={() => void loadReport()} disabled={loading || !reportKey}>
          {loading ? <LoaderCircle className="spin" size={15}/> : <RefreshCw size={15}/>}Làm mới
        </button>
        <button className="primary-button action-button" onClick={() => void exportExcel()} disabled={exporting || !reportKey}>
          {exporting ? <LoaderCircle className="spin" size={15}/> : <Download size={15}/>}Xuất Excel
        </button>
      </div>
    </div>

    <div className="report-filters">
      <label>Nhóm báo cáo
        <select value={activeGroup?.title || ""} onChange={event => {
          const next = groups.find(group => group.title === event.target.value);
          if (next?.items[0]) setReportKey(next.items[0].key);
        }}>
          {groups.map(group => <option key={group.title} value={group.title}>{group.title}</option>)}
        </select>
      </label>
      <label>Loại báo cáo
        <select value={reportKey} onChange={event => setReportKey(event.target.value)}>
          {(activeGroup?.items || []).map(item => <option key={item.key} value={item.key}>{item.title}</option>)}
        </select>
      </label>
      {!noDate && <>
        <label>Lọc nhanh
          <select value={datePreset} onChange={event => {
            const preset = event.target.value;
            setDatePreset(preset);
            if (preset !== "custom") {
              const [from, to] = dateRange(preset);
              setStartDate(from); setEndDate(to);
            }
          }}>
            <option value="this_month">Tháng này</option><option value="today">Hôm nay</option>
            <option value="yesterday">Hôm qua</option><option value="last_7_days">7 ngày qua</option>
            <option value="last_30_days">30 ngày qua</option><option value="this_week">Tuần này</option>
            <option value="last_month">Tháng trước</option><option value="this_year">Năm nay</option>
            <option value="all">Toàn bộ</option><option value="custom">Tùy chọn</option>
          </select>
        </label>
        <label>Từ ngày<input type="date" value={startDate} max={endDate || undefined} onChange={event => {setStartDate(event.target.value);setDatePreset("custom");}}/></label>
        <label>Đến ngày<input type="date" value={endDate} min={startDate || undefined} onChange={event => {setEndDate(event.target.value);setDatePreset("custom");}}/></label>
      </>}
      {activeItem?.period && <label>Tổng hợp
        <select value={period} onChange={event => setPeriod(event.target.value)}>
          <option value="day">Theo ngày</option><option value="month">Theo tháng</option><option value="year">Theo năm</option>
        </select>
      </label>}
      {activeItem?.stock_filter && <>
        <label>Tình trạng kho
          <select value={stockStatus} onChange={event => setStockStatus(event.target.value)}>
            <option value="all">Tất cả hàng hóa</option><option value="low">Sắp hết hàng</option><option value="out">Hết hàng</option>
          </select>
        </label>
        <label>Ngưỡng sắp hết
          <input type="number" min={1} max={100000} value={threshold} onChange={event => setThreshold(Math.max(1, Math.min(100000, Number(event.target.value) || 1)))}/>
        </label>
      </>}
      {activeItem?.search && <label className="report-keyword"><span>Từ khóa</span>
        <span className="search-input-wrap"><Search size={15}/><input value={keyword} maxLength={100} onChange={event => setKeyword(event.target.value)} placeholder="Tìm mã / tên / chứng từ..."/></span>
      </label>}
      <button className="primary-button report-apply" onClick={() => void loadReport()} disabled={loading || !reportKey}>Xem báo cáo</button>
    </div>

    {error && <div className="business-error"><AlertCircle size={16}/><span>{error}</span></div>}
    {notice && <div className="employee-admin-note">{notice}</div>}

    <div className="report-heading">
      <div><h2>{report?.title || activeGroup?.items.find(item => item.key === reportKey)?.title || "Trung tâm báo cáo"}</h2>
        <p>{noDate ? "TỒN KHO TẠI THỜI ĐIỂM HIỆN TẠI" : formatReportPeriod(startDate, endDate)}</p>
      </div>
      <span>{report ? report.rows.length.toLocaleString("vi-VN") + " dòng" : ""}</span>
    </div>

    <div className="table-card report-table-card">
      <div className="table-scroll report-table-scroll">
        <table className={`data-table report-table${report?.key === "stock_movement" ? " report-table-stock-movement" : report?.key === "stock_card" ? " report-table-stock-card" : ""}`}>
          <thead>
            {reportKey === "stock_movement" ? <>
              <tr className="report-group-row report-stock-movement-groups">
                <th colSpan={3} rowSpan={2}>Thông tin hàng hóa</th>
                <th colSpan={2}>Tồn đầu kỳ</th>
                <th colSpan={2}>Nhập trong kỳ</th>
                <th colSpan={2}>Xuất trong kỳ</th>
                <th colSpan={2}>Tồn cuối kỳ</th>
              </tr>
              <tr className="report-subgroup-row">
                {(report?.headers || []).slice(3, 11).map((header, index) => {
                  const column = index + 3;
                  return <th key={column}>
                    <button type="button" className="report-sort" onClick={() => toggleSort(column)}>{header}<span>{sort?.column === column ? (sort.direction === "asc" ? "↑" : "↓") : "↕"}</span></button>
                  </th>;
                })}
              </tr>
            </> : <>
              {groupHeaders.length > 0 && <tr className="report-group-row">{groupHeaderCells}</tr>}
              <tr>{(report?.headers || []).map((header, index) => groupHeaders.length > 0 && !detailColumns.has(index) ? null : <th key={index}>
                {reportKey === "stock_card" ? header : <button type="button" className="report-sort" onClick={() => toggleSort(index)}>{header}<span>{sort?.column === index ? (sort.direction === "asc" ? "↑" : "↓") : "↕"}</span></button>}
              </th>)}</tr>
            </>}
          </thead>
          <tbody>
            {loading ? <tr><td className="empty-cell" colSpan={report?.headers.length || 1}>Đang tải dữ liệu...</td></tr>
              : sortedRows.length ? sortedRows.map((row, rowIndex) => {
                const openingBalance = report?.key === "stock_card"
                  && row.length >= 14
                  && String(row[5] ?? "").trim() === "Số dư đầu kỳ";
                if (openingBalance) {
                  const productLabel = `${String(row[0] ?? "").trim()} - ${String(row[1] ?? "").trim()}`;
                  return <tr key={rowIndex} className="stock-card-opening-row">
                    <td colSpan={report?.headers.length || 14} title={productLabel}>{productLabel}</td>
                  </tr>;
                }
                return <tr key={rowIndex}>
                  {report?.headers.map((_header, column) => <td key={column} className={(report.money_cols.includes(column) || report.number_cols.includes(column)) ? "number-cell" : ""} title={row[column] == null ? "" : String(row[column])}>{displayValue(row[column], column, report)}</td>)}
                </tr>;
              })
              : <tr><td className="empty-cell" colSpan={report?.headers.length || 1}>{report ? "Không có dữ liệu phù hợp." : "Chọn báo cáo để xem dữ liệu."}</td></tr>}
          </tbody>
          {report && <tfoot><tr>{report.headers.map((_header, column) => <td key={column} className={(report.money_cols.includes(column) || report.number_cols.includes(column)) ? "number-cell" : ""}>
            {column === 0 ? "TỔNG CỘNG" : totals.has(column) ? displayValue(totals.get(column), column, report) : ""}
          </td>)}</tr></tfoot>}
        </table>
      </div>
    </div>
    {report?.key === "daily_sales" && <p className="report-footnote">Hóa đơn đã hủy vẫn hiển thị để tra cứu nhưng không được cộng vào dòng tổng cộng.</p>}
  </section>;
}
