import { useEffect, useState, type FormEvent } from "react";
import { apiRequest } from "./api";
import { usePersistentState } from "./usePersistentState";
import { quarters, dateRange, useVietnamToday } from "./vietnamDates";

type Page = "invoices" | "imports" | "stock-issues" | "returns";
type Dates = {
  quick: string;
  from: string;
  to: string;
  select: (preset: string) => void;
  edit: (from: string, to: string) => void;
};

export function DocumentDateFields({ dates, className }: { dates: Dates; className?: string }) {
  return <>
    <label className={className}>Lọc nhanh
      <select value={dates.quick} onChange={e => dates.select(e.target.value)}>
        <option value="custom">Tùy chỉnh</option>
        <option value="today">Hôm nay</option>
        <option value="yesterday">Hôm qua</option>
        <option value="last_7_days">7 ngày qua</option>
        <option value="last_30_days">30 ngày qua</option>
        <option value="this_week">Tuần này</option>
        <option value="this_month">Tháng này</option>
        <option value="last_month">Tháng trước</option>
        <option value="this_quarter">Quý này</option><option value="last_quarter">Quý trước</option>
        {quarters.map(q => <option key={q.value} value={q.value}>{q.label}</option>)}
        <option value="this_year">Năm nay</option>
        <option value="all">Toàn bộ</option>
      </select>
    </label>
    <label>Từ ngày<input type="date" value={dates.from} onChange={e => dates.edit(e.target.value, dates.to)}/></label>
    <label>Đến ngày<input type="date" value={dates.to} onChange={e => dates.edit(dates.from, e.target.value)}/></label>
  </>;
}

export function useDocumentList<T>(page: Page, setError: (message: string) => void) {
  const prefix = "bookhub.pageState." + page + ".";
  const today = useVietnamToday();
  const [quick, setQuick] = usePersistentState(prefix + "quick", "this_month");
  // Read the old storage keys for custom dates only. Relative presets always use today's date.
  const [customFrom, setCustomFrom] = usePersistentState(prefix + (page === "invoices" ? "from" : "startDate"), today.slice(0, 8) + "01");
  const [customTo, setCustomTo] = usePersistentState(prefix + (page === "invoices" ? "to" : "endDate"), today);
  const [keyword, setKeyword] = usePersistentState(prefix + "keyword", "");
  const [query, setQuery] = usePersistentState(prefix + "query", keyword.trim());
  const term = page === "returns" ? keyword.trim() : query;
  const [from, to] = quick === "custom" ? [customFrom, customTo] : dateRange(quick, today);
  const [data, setData] = useState<T>();
  const [loading, setLoading] = useState(true);

  // Editing a custom range is a draft until Search. Store the applied preset so an open
  // tab follows midnight without resubmitting a partially typed date or keyword.
  const [applied, setApplied] = useState({ quick, from, to, term });
  const [start, end] = applied.quick === "custom"
    ? [applied.from, applied.to] : dateRange(applied.quick, today);

  useEffect(() => {
    if (!start || !end || start > end) {
      setError("Chọn đủ hai ngày và đảm bảo ngày bắt đầu không lớn hơn ngày kết thúc.");
      setLoading(false);
      setData(undefined);
      return;
    }
    const controller = new AbortController();
    const { signal } = controller;
    const params = new URLSearchParams({ start_date: start, end_date: end, keyword: applied.term });
    setLoading(true);
    setError("");
    apiRequest<T>("/api/v1/" + page + "?" + params, { signal })
      .then(result => { if (!signal.aborted) setData(result); })
      .catch(reason => {
        if (signal.aborted) return;
        setData(undefined);
        setError(reason instanceof Error ? reason.message : "Không thể tải danh sách chứng từ.");
      })
      .finally(() => { if (!signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [page, applied, start, end, setError]);

  function edit(startDate: string, endDate: string) {
    setCustomFrom(startDate);
    setCustomTo(endDate);
    setQuick("custom");
  }

  function select(preset: string) {
    if (preset === "custom") return edit(from, to);
    setQuick(preset);
    setApplied({ quick: preset, from, to, term });
  }

  function reset(preset: string) {
    setKeyword("");
    setQuery("");
    setQuick(preset);
    setApplied({ quick: preset, from, to, term: "" });
  }

  function search(event: FormEvent) {
    event.preventDefault();
    setQuery(keyword.trim());
    setApplied({ quick, from, to, term: keyword.trim() });
  }

  function refresh() {
    setApplied({ quick, from, to, term });
  }

  return { data, loading, appliedFilters: [start, end, applied.term], keyword, setKeyword, dates: { quick, from, to, select, edit }, search, clear: () => reset("all"), reset, refresh };
}

const collator = new Intl.Collator("vi", {numeric:true, sensitivity:"base"});
const numeric = /^-?\d+(?:\.\d+)?$/;

export function compare(a:unknown,b:unknown) {
  if(a==null||a==="")return b==null||b==="" ? 0 : 1;
  if(b==null||b==="")return -1;
  const x=String(a), y=String(b);
  return numeric.test(x)&&numeric.test(y) ? Number(x)-Number(y) : collator.compare(x,y);
}

export function SortHead({label,active,direction,onClick}:{
  label:string; active:boolean; direction:"asc"|"desc"; onClick:()=>void;
}) {
  return <button type="button" className="table-sort-button" onClick={onClick}>
    {label}<span>{active?(direction==="asc"?"↑":"↓"):"↕"}</span>
  </button>;
}
