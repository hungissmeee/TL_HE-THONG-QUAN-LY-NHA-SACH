import { ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, ChevronLeft, ChevronRight, Download, LoaderCircle, RefreshCw, Search } from "lucide-react";
import { ReportChart } from "./ReportChart";
import { apiErrorMessage, apiRequest } from "./api";
import { usePersistentState } from "./usePersistentState";

type ReportItem = { key: string; title: string; search?: boolean; period?: boolean; no_date?: boolean; today_only?: boolean; stock_filter?: boolean };
type ReportGroup = { title: string; items: ReportItem[] };
type ReportGroupsResponse = { groups: ReportGroup[] };
export type ReportData = {
  key: string;
  title: string;
  headers: string[];
  rows: unknown[][];
  start_date?: string;
  end_date?: string;
  caption?: string;
  note?: string;
  totals: Record<number, number | null>;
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
  return new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Ho_Chi_Minh" }).format(new Date());
}

function dateRange(preset: string, today: string): readonly [string, string] {
  // Use calendar arithmetic on the Vietnamese date even on a device in another zone.
  const start = new Date(today + "T00:00:00Z");
  const end = new Date(start);
  if (preset === "yesterday") {
    start.setUTCDate(start.getUTCDate() - 1);
    end.setTime(start.getTime());
  } else if (preset === "last_7_days") start.setUTCDate(start.getUTCDate() - 6);
  else if (preset === "last_30_days") start.setUTCDate(start.getUTCDate() - 29);
  else if (preset === "this_week") start.setUTCDate(start.getUTCDate() - ((start.getUTCDay() + 6) % 7));
  else if (preset === "this_month") start.setUTCDate(1);
  else if (preset === "last_month") {
    end.setUTCDate(0);
    start.setTime(end.getTime());
    start.setUTCDate(1);
  } else if (preset === "this_year") start.setUTCMonth(0, 1);
  else if (preset === "all") start.setUTCFullYear(1753, 0, 1);
  return [start.toISOString().slice(0, 10), end.toISOString().slice(0, 10)];
}

// SQL already returns local calendar dates and Vietnam wall-clock times.
function formatReportDate(value: unknown, period = "day"): string {
  const text = String(value ?? "");
  const parts = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}:\d{2}))?/.exec(text);
  if (!parts) return text;
  const [, year, month, day, time] = parts;
  if (period === "year") return year;
  if (period === "month") return month + "/" + year;
  return day + "/" + month + "/" + year + (time ? " " + time : "");
}

const pageSize = 100;
const integer = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 0 });
const collator = new Intl.Collator("vi", { numeric: true, sensitivity: "base" });
function formatReportMoney(value: number): string {
  return integer.format(value) + " đ";
}

function displayValue(value: unknown, column: number, report: ReportData): string {
  if (value === null || value === undefined || value === "") return ["actual_profit","voucher"].includes(report.key) ? "—" : "";
  if (report.period && column === 0) return formatReportDate(value, report.period_value);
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
    return Number.isFinite(number) ? integer.format(number) : String(value);
  }
  if (report.date_cols.includes(column)) return formatReportDate(value);
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function buildQuery(item: ReportItem | undefined, filters: {
  startDate: string; endDate: string; period: string; keyword: string; threshold: number; status: string; years: number; tier: number; history: number; coverage: number; reserve: number;
}): string {
  const params = new URLSearchParams();
  if (!item?.no_date && !item?.today_only) {
    params.set("start_date", filters.startDate);
    params.set("end_date", filters.endDate);
  }
  if (item?.period) params.set("period", filters.period);
  if (item?.search && filters.keyword.trim()) params.set("keyword", filters.keyword.trim());
  if (item?.key === "restock") {
    params.set("history", String(filters.history));
    params.set("coverage", String(filters.coverage));
    params.set("reserve", String(filters.reserve));
  }
  if (item?.key === "aging") params.set("years", String(filters.years));
  if (item?.key === "members") params.set("tier", String(filters.tier));
  if (item?.stock_filter) {
    params.set("threshold", String(filters.threshold));
    params.set("status", filters.status);
  }
  return params.toString();
}

const highlights: Record<string, number[]> = {
  aging: [2, 6, 7, 8], members: [3, 4, 5], flash: [3, 5, 6, 7],
  restock: [3, 4, 7, 8], actual_profit: [5, 6, 7, 8], voucher: [4, 8, 9, 14],
  daily_sales: [14, 15, 6, 7], sales_detail: [14, 15, 6, 7],
  shift: [14, 15, 10, 8], shift_history: [14, 15, 10, 8],
  sales_employee: [7, 8, 6, 5], revenue_by_shift: [8, 9, 3, 7],
  channel_sales: [2, 7, 8, 9], online_sales: [2, 5, 6, 7],
  current_inventory: [4, 9, 10, 5], sales_time: [7, 8, 5, 6],
  counter_vnpay: [9, 10, 11, 12], cash_flow: [6, 7, 4, 5], revenue: [7, 8, 2, 6],
};

function ReportSummary({ report }: { report: ReportData }) {
  const columns = highlights[report.key];
  if (!columns || !report.rows.length) return null;
  return <dl className="report-summary" aria-label="Tổng theo bộ lọc">
    {columns.map(column => <div key={column}>
      <dt>{report.headers[column]}</dt>
      <dd>{displayValue(report.totals[column], column, report)}</dd>
    </div>)}
  </dl>;
}

export function ReportsPage() {
  const [groups, setGroups] = useState<ReportGroup[]>([]);
  const [reportKey, setReportKey] = usePersistentState("bookhub.pageState.reports.reportKey", "");
  const [result, setResult] = useState<{ data: ReportData; query: string } | null>(null);
  const [page, setPage] = useState(0);
  const tableScroll = useRef<HTMLDivElement>(null);
  const [today, setToday] = useState(todayIso);
  const request = useRef<AbortController | null>(null);
  const [catalogAttempt, setCatalogAttempt] = useState(0);
  const [customStart, setCustomStart] = usePersistentState("bookhub.pageState.reports.startDate", () => todayIso().slice(0, 8) + "01");
  const [customEnd, setCustomEnd] = usePersistentState("bookhub.pageState.reports.endDate", todayIso);
  const [datePreset, setDatePreset] = usePersistentState("bookhub.pageState.reports.datePreset", "this_month");
  const [period, setPeriod] = usePersistentState("bookhub.pageState.reports.period", "day");
  const [keyword, setKeyword] = useState("");
  const [years, setYears] = useState(1);
  const [tier, setTier] = useState(0);
  const [history, setHistory] = useState(30);
  const [coverage, setCoverage] = useState(14);
  const [reserve, setReserve] = useState(2);
  const [threshold, setThreshold] = usePersistentState("bookhub.pageState.reports.threshold", 5);
  const [stockStatus, setStockStatus] = usePersistentState("bookhub.pageState.reports.stockStatus", "all");
  const [loadingGroups, setLoadingGroups] = useState(true);
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [sort, setSort] = usePersistentState<SortState | null>("bookhub.pageState.reports.sort", null);

  const activeGroup = groups.find(group => group.items.some(item => item.key === reportKey));
  const activeItem = activeGroup?.items.find(item => item.key === reportKey);
  const fixedDate = activeItem?.today_only;
  const hasRange = !!activeItem && !fixedDate && !activeItem.no_date;
  const [startDate, endDate] = datePreset === "custom" ? [customStart, customEnd] : dateRange(datePreset, today);
  const query = buildQuery(activeItem, { startDate, endDate, period, keyword, threshold, status: stockStatus, years, tier, history, coverage, reserve });
  const report = result?.data.key === reportKey ? result.data : null;
  const missingCosts = report?.key === "actual_profit" ? Number(report.totals[10]) :
    report?.key === "voucher" ? Number(report.totals[16]) : 0;
  const dirty = !!report && result?.query !== query;

  useEffect(() => {
    const refreshDate = () => setToday(todayIso());
    const timer = window.setInterval(refreshDate, 30000);
    window.addEventListener("focus", refreshDate);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", refreshDate);
    };
  }, []);

  useEffect(() => {
    setLoadingGroups(true);
    setError("");
    let alive = true;
    apiRequest<ReportGroupsResponse>("/api/v1/reports")
      .then(result => {
        if (!alive) return;
        setGroups(result.groups || []);
        const first = result.groups?.[0]?.items?.[0]?.key;
        if (first && !result.groups.some(group => group.items.some(item => item.key === reportKey))) setReportKey(first);
      })
      .catch(reason => {
        if (alive) setError(reason instanceof Error ? reason.message : "Không thể tải danh mục báo cáo.");
      })
      .finally(() => { if (alive) setLoadingGroups(false); });
    return () => { alive = false; };
  }, [catalogAttempt]);

  async function loadReport() {
    if (!activeItem) return;
    request.current?.abort();
    if (hasRange && (!startDate || !endDate || startDate > endDate)) {
      setLoading(false);
      setError("Chọn đủ hai ngày và đảm bảo ngày bắt đầu không lớn hơn ngày kết thúc.");
      return;
    }
    const controller = new AbortController();
    request.current = controller;
    setLoading(true);
    setError("");
    setNotice("");
    setResult(null);
    try {
      const path = "/api/v1/reports/" + encodeURIComponent(reportKey);
      const data = await apiRequest<ReportData>(query ? path + "?" + query : path, { signal: controller.signal });
      if (controller.signal.aborted) return;
      setPage(0);
      setResult({ data, query });
      setSort(null);
    } catch (reason) {
      if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Không thể tải dữ liệu báo cáo.");
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  // New reports and a new business day load automatically. Other filter edits wait for submission.
  useEffect(() => {
    if (activeItem && !loadingGroups) void loadReport();
    return () => { request.current?.abort(); };
  }, [activeItem, loadingGroups, today]);

  function selectReport(key: string) {
    setKeyword("");
    setReportKey(key);
  }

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
        : collator.compare(String(a), String(b));
      return sort.direction === "asc" ? comparison : -comparison;
    });
  }, [report, sort]);

  const pageCount = Math.ceil(sortedRows.length / pageSize);
  const visibleRows = sortedRows.slice(page * pageSize, (page + 1) * pageSize);

  function changePage(next: number) {
    setPage(next);
    if (tableScroll.current) tableScroll.current.scrollTop = 0;
  }

  function toggleSort(column: number) {
    if (reportKey === "stock_card") return;
    changePage(0);
    setSort(current => current?.column === column
      ? { column, direction: current.direction === "asc" ? "desc" : "asc" }
      : { column, direction: "asc" });
  }

  async function exportExcel() {
    if (!report || !result || dirty || loading) return;
    setExporting(true);
    setNotice("");
    setError("");
    const params = new URLSearchParams(result.query);
    // A download after midnight must not silently switch to another day.
    if (fixedDate && report.start_date && report.end_date) {
      params.set("start_date", report.start_date);
      params.set("end_date", report.end_date);
    }
    try {
      const response = await fetch("/api/v1/reports/" + encodeURIComponent(reportKey) + "/export.xlsx?" + params, {
        method: "GET", credentials: "include",
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => null) as unknown;
        throw new Error(apiErrorMessage(payload, response.status));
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

  // Keep existing API and spreadsheet columns stable. At the counter put the
  // payment method and gateway number beside the document on narrow screens.
  const columns = (report?.headers || []).map((header, index) => ({header, index}));
  if (report && ["daily_sales", "sales_detail"].includes(report.key)) {
    columns.splice(2, 0, ...columns.splice(12, 2));
  }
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
  if (loadingGroups) return <div className="business-loading"><LoaderCircle className="spin" size={19}/>Đang tải danh mục báo cáo...</div>;

  if (!activeItem) return <div className="business-error" role="alert">
    {error || "Không có báo cáo khả dụng."}
    <button className="secondary-button" onClick={() => setCatalogAttempt(value => value + 1)}>Thử lại</button>
  </div>;

  return <section className="business-page report-page">
    <div className="business-toolbar report-toolbar">
      <p className="business-description">{fixedDate
        ? (reportKey === "shift" ? "Chỉ hiển thị ca kết thúc hôm nay và đã chốt. Xem các ngày khác trong Lịch sử ca làm việc."
          : "Báo cáo hôm nay tại quầy. Để xem ngày khác, chọn Chi tiết theo chứng từ.")
        : report?.note || "Chọn mẫu và bộ lọc để xem báo cáo."}</p>
      <div className="toolbar-actions">
        <button className="secondary-button action-button" onClick={() => void loadReport()} disabled={loading || !reportKey}>
          {loading ? <LoaderCircle className="spin" size={15}/> : <RefreshCw size={15}/>}Làm mới
        </button>
        <button className="primary-button action-button" onClick={() => void exportExcel()} disabled={exporting || !report || dirty || loading}>
          {exporting ? <LoaderCircle className="spin" size={15}/> : <Download size={15}/>}Xuất Excel
        </button>
      </div>
    </div>

    <form className={`report-filters${fixedDate ? " report-filters-today" : ""}`}
      onSubmit={event => { event.preventDefault(); void loadReport(); }}>
      <label>Nhóm báo cáo
        <select value={activeGroup?.title || ""} onChange={event => {
          const next = groups.find(group => group.title === event.target.value);
          if (next?.items[0]) selectReport(next.items[0].key);
        }}>
          {groups.map(group => <option key={group.title} value={group.title}>{group.title}</option>)}
        </select>
      </label>
      <label>Loại báo cáo
        <select value={reportKey} onChange={event => selectReport(event.target.value)}>
          {(activeGroup?.items || []).map(item => <option key={item.key} value={item.key}>{item.title}</option>)}
        </select>
      </label>
      {hasRange && <>
        <label className="report-preset">Lọc nhanh
          <select value={datePreset} onChange={event => {
            const preset = event.target.value;
            setDatePreset(preset);
            if (preset === "custom") {
              setCustomStart(startDate); setCustomEnd(endDate);
            }
          }}>
            <option value="this_month">Tháng này</option><option value="today">Hôm nay</option>
            <option value="yesterday">Hôm qua</option><option value="last_7_days">7 ngày qua</option>
            <option value="last_30_days">30 ngày qua</option><option value="this_week">Tuần này</option>
            <option value="last_month">Tháng trước</option><option value="this_year">Năm nay</option>
            <option value="all">Toàn bộ</option><option value="custom">Tùy chọn</option>
          </select>
        </label>
        <label className="report-date">Từ ngày<input type="date" required value={startDate} max={endDate || undefined} onChange={event => {setCustomStart(event.target.value);setCustomEnd(endDate);setDatePreset("custom");}}/></label>
        <label className="report-date">Đến ngày<input type="date" required value={endDate} min={startDate || undefined} onChange={event => {setCustomStart(startDate);setCustomEnd(event.target.value);setDatePreset("custom");}}/></label>
      </>}
      {activeItem?.period && <label>Tổng hợp
        <select value={period} onChange={event => setPeriod(event.target.value)}>
          <option value="day">Theo ngày</option><option value="month">Theo tháng</option><option value="year">Theo năm</option>
        </select>
      </label>}
      {reportKey === "restock" && <>
        <label>Số ngày tính sức bán
          <select value={history} onChange={e => setHistory(Number(e.target.value))}>
            {[7,14,30,60,90,180,365].map(n => <option value={n} key={n}>{n} ngày</option>)}
          </select>
        </label>
        <label>Số ngày cần dự trữ<input type="number" min={1} max={365} required value={coverage || ""}
          onChange={e => setCoverage(Number(e.target.value))}/></label>
        <label>Dự phòng mỗi mặt hàng<input type="number" min={0} max={100000} required value={reserve}
          onChange={e => setReserve(Number(e.target.value))}/></label>
      </>}
      {reportKey === "aging" && <label>Tuổi tồn cần xử lý
        <select value={years} onChange={e=>setYears(Number(e.target.value))}>
          <option value={1}>Từ 1 năm</option><option value={2}>Từ 2 năm</option>
          <option value={0}>Tất cả, kể cả chưa rõ tuổi</option>
        </select>
      </label>}
      {reportKey === "members" && <label>Hạng hội viên
        <select value={tier} onChange={e=>setTier(Number(e.target.value))}>
          {["Tất cả hạng","Đồng","Bạc","Vàng"].map((name,n)=><option key={n} value={n}>{name}</option>)}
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
        <span className="search-input-wrap"><Search size={15}/><input value={keyword} maxLength={100} onChange={event => setKeyword(event.target.value)} placeholder={reportKey === "counter_vnpay" ? "Mã VNPAY, hóa đơn, trạng thái…" :
          ["daily_sales", "sales_detail"].includes(reportKey) ? "Chứng từ, tiền mặt, VNPAY…" : "Tìm mã / tên / chứng từ..."}/></span>
      </label>}
      {(!fixedDate || activeItem.search) && <button type="submit" className="primary-button report-apply" disabled={loading}>Xem báo cáo</button>}
    </form>

    {error && <div className="business-error" role="alert"><AlertCircle size={16}/><span>{error}</span></div>}
    {dirty && <div className="report-pending" role="status">Bộ lọc đã thay đổi. Bấm “Xem báo cáo” để cập nhật bảng và xuất Excel.</div>}
    {!dirty && notice && <div className="employee-admin-note">{notice}</div>}

    <div className="report-heading">
      <div><h2>{report?.title || activeGroup?.items.find(item => item.key === reportKey)?.title || "Trung tâm báo cáo"}</h2>
        {report && <p>{fixedDate && <strong>Hôm nay · </strong>}{report.caption}</p>}
      </div>
      {report && <div className="report-pagination">
        <span>{integer.format(report.rows.length)} dòng</span>
        {pageCount > 1 && <>
          <button className="secondary-button" type="button" onClick={() => changePage(page - 1)}
            disabled={!page} aria-label="Trang trước"><ChevronLeft size={16}/></button>
          <span aria-live="polite">Trang {page + 1}/{pageCount}</span>
          <button className="secondary-button" type="button" onClick={() => changePage(page + 1)}
            disabled={page + 1 >= pageCount} aria-label="Trang sau"><ChevronRight size={16}/></button>
        </>}
      </div>}
    </div>

    {report && <ReportSummary report={report}/>}
    {report && !dirty && report.rows.length>0 && <ReportChart key={report.key} report={report} format={displayValue}/>}
    {report && missingCosts > 0 &&
      <div className="report-pending" role="status">Có {missingCosts} dòng thiếu giá vốn xuất kho. Tổng lợi nhuận chưa xác định.</div>}
    {report && !report.rows.length ? <div className="table-card report-empty" role="status">
      {report.key === "shift" ? "Chưa có ca kết thúc hôm nay được chốt." : report.key === "restock" ?
        "Không có mặt hàng cần nhập theo mức dự trữ này." : report.key === "voucher" ?
        "Không có voucher phù hợp. Tạo mã Shop trong mục Khuyến mãi hoặc thay đổi bộ lọc." : "Không có dữ liệu phù hợp."}
    </div> : <div className="table-card report-table-card">
      <div ref={tableScroll} key={reportKey} className="table-scroll report-table-scroll">
        <table data-report={report?.key} className={`data-table report-table${report?.key === "stock_movement" ? " report-table-stock-movement" : report?.key === "stock_card" ? " report-table-stock-card" : ""}`}>
          <thead>
            {groupHeaders.length > 0 && <tr className="report-group-row">{groupHeaderCells}</tr>}
            <tr className={groupHeaders.length ? "report-subgroup-row" : undefined}>
              {columns.map(({header, index}) => groupHeaders.length > 0 && !detailColumns.has(index) ? null : <th key={index}>
                {reportKey === "stock_card" ? header : <button type="button" className="report-sort" onClick={() => toggleSort(index)}>{header}<span>{sort?.column === index ? (sort.direction === "asc" ? "↑" : "↓") : "↕"}</span></button>}
              </th>)}
            </tr>
          </thead>
          <tbody>
            {loading ? <tr><td className="empty-cell" colSpan={report?.headers.length || 1}>Đang tải dữ liệu...</td></tr>
              : visibleRows.length ? visibleRows.map((row, rowIndex) => {
                const openingBalance = report?.key === "stock_card"
                  && row.length >= 14
                  && String(row[5] ?? "").trim() === "Số dư đầu kỳ";
                if (openingBalance) {
                  return <tr key={rowIndex} className="stock-card-opening-row">
                    <td colSpan={12}>{String(row[0])} · {String(row[1])} — Số dư đầu kỳ</td>
                    <td className="number-cell">{displayValue(row[12], 12, report)}</td>
                    <td className="number-cell">{displayValue(row[13], 13, report)}</td>
                  </tr>;
                }
                return <tr key={rowIndex}>
                  {report && columns.map(({index: column}) => <td key={column} className={(report.money_cols.includes(column) || report.number_cols.includes(column)) ? "number-cell" : ""} title={row[column] == null ? "" : String(row[column])}>{displayValue(row[column], column, report)}</td>)}
                </tr>;
              })
              : <tr><td className="empty-cell" colSpan={report?.headers.length || 1}>{report ? "Không có dữ liệu phù hợp." : "Chọn báo cáo để xem dữ liệu."}</td></tr>}
          </tbody>
          {report && <tfoot><tr>{columns.map(({index: column}) => <td key={column} className={(report.money_cols.includes(column) || report.number_cols.includes(column)) ? "number-cell" : ""}>
            {column === 0 ? "TỔNG CỘNG" : report.sum_cols.includes(column) ? displayValue(report.totals[column], column, report) : ""}
          </td>)}</tr></tfoot>}
        </table>
      </div>
    </div>}
    {pageCount > 1 && <p className="report-footnote">Tổng cộng và bản Excel bao gồm toàn bộ {integer.format(sortedRows.length)} dòng.</p>}
    {fixedDate && report?.note && <p className="report-footnote">{report.note}</p>}
  </section>;
}
