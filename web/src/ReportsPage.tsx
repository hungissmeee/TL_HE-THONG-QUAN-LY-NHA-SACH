import { Pagination, usePagedRows, type PageSize } from "./Pagination";
import { datePresets, dateRange, useVietnamToday } from "./vietnamDates";
import { ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, ChartNoAxesCombined, SlidersHorizontal, Table2, Download, LoaderCircle, RefreshCw, Search } from "lucide-react";
import { includedRows } from "./reportSeries";
import { ReportChart, type ChartSelection } from "./ReportChart";
import { periodLabel, periodNames, suggestedPeriod, type Period } from "./reportPeriods";
import { apiErrorMessage } from "./api";
import { reportRead, pollReport } from "./reportUpdates";
import { stockPlanDefaults } from "./stockPlan";
import { usePersistentState } from "./usePersistentState";

type ReportItem = { key: string; title: string; search?: boolean; period?: boolean; no_date?: boolean; today_only?: boolean; stock_filter?: boolean };
type ReportGroup = { title: string; items: ReportItem[] };
type ReportGroupsResponse = { groups: ReportGroup[] };
export type ReportData = {
  key: string;
  title: string;
  headers: string[];
  rows: unknown[][];
  page?: number;
  page_size?: number;
  row_count?: number;
  included_count?: number;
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
  period_value: Period;
  datePreset?: string;
  no_date: boolean;
  search?: boolean;
  stock_filter?: boolean;
  group_headers?: Array<{ start: number; end: number; label: string }>;
};

type SortState = { column: number; direction: "asc" | "desc" };

// SQL already returns local calendar dates and Vietnam wall-clock times.
function formatReportDate(value: unknown, period = "day"): string {
  const text = String(value ?? "");
  const parts = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}:\d{2}))?/.exec(text);
  if (!parts) return text;
  const [, year, month, day, time] = parts;
  if (period === "quarter") return periodLabel(text, "quarter");
  if (period === "year") return year;
  if (period === "month") return month + "/" + year;
  return day + "/" + month + "/" + year + (time ? " " + time : "");
}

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

export function ReportsPage() {
  const [groups, setGroups] = useState<ReportGroup[]>([]);
  const [reportKey, setReportKey] = usePersistentState("bookhub.pageState.reports.reportKey", "");
  const [result, setResult] = useState<{ data: ReportData; query: string } | null>(null);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [table, setTable] = useState(false);
  const [preferredSize,setPreferredSize] = useState<PageSize>(30);
  const [chartSelection, setChartSelection] = useState<ChartSelection>({});
  const tableScroll = useRef<HTMLDivElement>(null);
  const today = useVietnamToday();
  const request = useRef<AbortController | null>(null);
  const [catalogAttempt, setCatalogAttempt] = useState(0);
  const [customStart, setCustomStart] = usePersistentState("bookhub.pageState.reports.startDate", () => today.slice(0, 8) + "01");
  const [customEnd, setCustomEnd] = usePersistentState("bookhub.pageState.reports.endDate", today);
  const [datePreset, setDatePreset] = usePersistentState("bookhub.pageState.reports.datePreset", "this_month");
  const [resolution, setResolution] = usePersistentState("bookhub.pageState.reports.period", "auto");
  const [quickChange, setQuickChange] = useState(0);
  const [keyword, setKeyword] = useState("");
  const [years, setYears] = useState(1);
  const [tier, setTier] = useState(0);
  const [history, setHistory] = useState(stockPlanDefaults.history);
  const [coverage, setCoverage] = useState(stockPlanDefaults.coverage);
  const [reserve, setReserve] = useState(stockPlanDefaults.reserve);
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
  const automatic = suggestedPeriod(startDate,endDate,datePreset);
  const period = resolution === "auto" ? automatic : resolution;
  const query = buildQuery(activeItem, { startDate, endDate, period, keyword, threshold, status: stockStatus, years, tier, history, coverage, reserve });
  const report = result?.data.key === reportKey ? result.data : null;
  const missingCosts = report?.key === "actual_profit" ? Number(report.totals[10]) :
    report?.key === "voucher" ? Number(report.totals[16]) : 0;
  const dirty = !!report && result?.query !== query;

  useEffect(() => {
    setLoadingGroups(true);
    setError("");
    let alive = true;
    const controller = new AbortController();
    reportRead<ReportGroupsResponse>("/api/v1/reports", controller.signal)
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
    return () => { alive = false; controller.abort(); };
  }, [catalogAttempt]);

  // Charts and explicit Vietnamese client sorting need the full series.
  async function loadReport(background = false, page = 0, size:PageSize = preferredSize, keepSort = false) {
    if (!activeItem || (background && request.current)) return;
    request.current?.abort();
    request.current = null;
    if (hasRange && (!startDate || !endDate || startDate > endDate)) {
      setLoading(false);
      setError("Chọn đủ hai ngày và đảm bảo ngày bắt đầu không lớn hơn ngày kết thúc.");
      return;
    }
    const controller = new AbortController();
    request.current = controller;
    if (!background) {
      setLoading(true);
      setError("");
      setNotice("");
      setResult(null);
    }
    try {
      const path = "/api/v1/reports/" + encodeURIComponent(reportKey);
      const params = new URLSearchParams(query);
      if (table && size !== "all" && !keepSort) {
        params.set("page", String(page+1));
        params.set("page_size", String(size));
      }
      const data = await reportRead<ReportData>(params.size ? path + "?" + params : path,
        controller.signal, background);
      if (controller.signal.aborted) return;
      setError("");
      setResult({ data: {...data,datePreset}, query });
      if (!background && !keepSort) setSort(null);
    } catch (reason) {
      if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Không thể tải dữ liệu báo cáo.");
    } finally {
      if (request.current === controller) {
        request.current = null;
        if (!controller.signal.aborted) setLoading(false);
      }
    }
  }

  // Presets and granularity apply immediately. A custom range needs both dates.
  useEffect(() => {
    if (activeItem && !loadingGroups) void loadReport();
    return () => { request.current?.abort(); };
  }, [activeItem, loadingGroups, today, quickChange]);

  // Revalidate the applied filters only. Leave historical reports and
  // unfinished searches alone, and keep the selected metric, sort and page.
  const current = !!report && !dirty && (!hasRange || (startDate <= today && today <= endDate));
  useEffect(() => {
    if (!current) return;
    const paged = report?.page_size;
    return pollReport(() => void loadReport(true, (report?.page ?? 1)-1, paged ?? "all"));
  }, [current, reportKey, query, today, table, report?.page_size, report?.page]);

  function showChart() {
    if (report?.page_size) void loadReport(false, 0, "all");
    setTable(false);
  }

  function selectReport(key: string) {
    setKeyword("");
    setChartSelection({});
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

  const local = usePagedRows(sortedRows, [reportKey,result?.query,sort]);
  const pages = report?.page_size ? {
    last: Math.max(0,Math.ceil((report.row_count??0)/report.page_size)-1),
    visible: report.rows,
    pagination: {
      total: report.row_count ?? 0, page: (report.page ?? 1)-1, size: report.page_size,
      onPage: (page:number) => void loadReport(false,page,report.page_size),
      onSize: (size:PageSize) => {
        setPreferredSize(size);
        local.pagination.onSize(size);
        void loadReport(false,0,size);
      },
    },
  } : {...local, pagination:{...local.pagination,onSize:(size:PageSize)=>{
    setPreferredSize(size);
    local.pagination.onSize(size);
  }}};
  useEffect(()=>{
    if (tableScroll.current) tableScroll.current.scrollTop = 0;
  }, [pages.pagination.page,pages.pagination.size,sort]);

  function toggleSort(column: number) {
    if (reportKey === "stock_card") return;
    if (report?.page_size) void loadReport(false,0,"all",true);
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
      <div className="toolbar-actions">
        {(!fixedDate || activeItem.search) && <button type="button" aria-expanded={filtersOpen || dirty}
          aria-controls="report-criteria" className="secondary-button action-button" disabled={dirty}
          onClick={()=>setFiltersOpen(!filtersOpen)}><SlidersHorizontal size={15}/>Bộ lọc</button>}
        <button className="secondary-button action-button" onClick={() => void loadReport()} disabled={loading || !reportKey}>
          {loading ? <LoaderCircle className="spin" size={15}/> : <RefreshCw size={15}/>}Làm mới
        </button>
        <button className="primary-button action-button" onClick={() => void exportExcel()} disabled={exporting || !report || dirty || loading}>
          {exporting ? <LoaderCircle className="spin" size={15}/> : <Download size={15}/>}Xuất Excel
        </button>
      </div>
    </div>

    <form id="report-criteria" hidden={!(filtersOpen || dirty) || !!(fixedDate && !activeItem.search)} className={`report-filters${fixedDate ? " report-filters-today" : ""}`}
      onSubmit={event => { event.preventDefault(); void loadReport(); }}>
      {hasRange && <>
        <label className="report-preset">Lọc nhanh
          <select value={datePreset} onChange={event => {
            const preset = event.target.value;
            setDatePreset(preset);
            setResolution("auto");
            if (preset === "custom") {
              setCustomStart(startDate); setCustomEnd(endDate);
            } else setQuickChange(n=>n+1);
          }}>
            {datePresets.map(({value,label}) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <label className="report-date">Từ ngày<input type="date" required value={startDate} max={endDate || undefined} onChange={event => {setCustomStart(event.target.value);setCustomEnd(endDate);setDatePreset("custom");setResolution("auto");}}/></label>
        <label className="report-date">Đến ngày<input type="date" required value={endDate} min={startDate || undefined} onChange={event => {setCustomStart(startDate);setCustomEnd(event.target.value);setDatePreset("custom");setResolution("auto");}}/></label>
      </>}
      {activeItem?.period && <label>Tổng hợp
        <select value={resolution} onChange={event => {setResolution(event.target.value);setQuickChange(n=>n+1);}}>
          <option value="auto">Tự động · {periodNames[automatic]}</option>
          <option value="day">Theo ngày</option><option value="month">Theo tháng</option>
          <option value="quarter">Theo quý</option><option value="year">Theo năm</option>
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
          {["Tất cả hạng","Đồng","Bạc","Vàng","Kim cương"].map((name,n)=><option key={n} value={n}>{name}</option>)}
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
    {dirty && <div className="report-pending" role="status">Bộ lọc đã thay đổi. Bấm “Xem báo cáo” để cập nhật biểu đồ, bảng và bản Excel.</div>}
    {!dirty && notice && <div className="employee-admin-note">{notice}</div>}

    <div className="report-heading">
      <div><h2>{report?.title || activeGroup?.items.find(item => item.key === reportKey)?.title || "Trung tâm báo cáo"}</h2>
        {report && <p>{fixedDate && <strong>Hôm nay · </strong>}{report.caption}</p>}
      </div>
      {report && !dirty && report.rows.length>0 && <div className="report-views" role="group" aria-label="Chế độ xem">
        <button type="button" aria-pressed={!table} onClick={showChart}><ChartNoAxesCombined size={16}/>Biểu đồ</button>
        <button type="button" aria-pressed={table} onClick={()=>{
          if (!table && preferredSize!=="all" && report.rows.length>preferredSize && !sort) {
            setTable(true);
            // The chart already contains all rows. Start paging on the next refresh.
            setResult({query,data:{...report,page:1,page_size:preferredSize,row_count:report.rows.length,
              included_count:includedRows(report).length,rows:report.rows.slice(0,preferredSize)}});
          } else setTable(true);
        }}><Table2 size={16}/>Bảng chi tiết</button>
      </div>}
    </div>

    {!dirty && report && missingCosts > 0 &&
      <div className="report-pending" role="status">Có {missingCosts} dòng thiếu giá vốn xuất kho. Tổng lợi nhuận chưa xác định.</div>}
    {report && !dirty && report.rows.length>0 && <ReportChart key={report.key} report={report} format={displayValue}
      table={table} onChart={showChart} selection={chartSelection} onSelect={setChartSelection}/>}
    {loading && <div className="business-loading" role="status"><LoaderCircle className="spin" size={18}/>Đang tải dữ liệu...</div>}
    {!dirty && report && !report.rows.length ? <div className="table-card report-empty" role="status">
      {report.key === "shift" ? "Chưa có ca kết thúc hôm nay được chốt." : report.key === "restock" ?
        "Không có mặt hàng cần nhập theo mức dự trữ này." : report.key === "voucher" ?
        "Không có voucher phù hợp. Tạo mã Shop trong mục Khuyến mãi hoặc thay đổi bộ lọc." : "Không có dữ liệu phù hợp."}
    </div> : !dirty && table && report && <div className="table-card report-table-card">
      <Pagination {...pages.pagination}>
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
            {pages.visible.map((row, rowIndex) => {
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
                  {report && columns.map(({index: column}) => <td key={column} className={(report.money_cols.includes(column) || report.number_cols.includes(column)) ? "number-cell" : ""} title={row[column] == null ? "" : String(row[column])}>
                    {report.stock_filter && column===report.headers.length-1 ?
                      <span className="stock-warning" data-level={row[column]==="Hết hàng"?"out":row[column]==="Sắp hết"?"low":"ok"}>
                        {displayValue(row[column], column, report)}
                      </span> : displayValue(row[column], column, report)}
                  </td>)}
                </tr>;
              })}
          </tbody>
          {report && <tfoot><tr>{columns.map(({index: column}) => <td key={column} className={(report.money_cols.includes(column) || report.number_cols.includes(column)) ? "number-cell" : ""}>
            {column === 0 ? "TỔNG CỘNG" : report.sum_cols.includes(column) ? displayValue(report.totals[column], column, report) : ""}
          </td>)}</tr></tfoot>}
        </table>
      </div>
      </Pagination>
    </div>}
    {table && !dirty && pages.last > 0 && <p className="report-footnote">Tổng cộng và bản Excel bao gồm toàn bộ {integer.format(pages.pagination.total)} dòng.</p>}
    {report?.note && <details className="report-method">
      <summary>Cách tính và phạm vi báo cáo</summary>
      {fixedDate && <p>{reportKey==="shift"?"Xem các ngày khác trong Lịch sử ca làm việc.":"Để xem ngày khác, chọn Chi tiết theo chứng từ."}</p>}
      <p>{report.note}</p>
    </details>}
  </section>;
}
