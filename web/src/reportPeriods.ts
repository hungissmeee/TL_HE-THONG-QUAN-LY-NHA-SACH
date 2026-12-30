import type { ReportData } from "./ReportsPage";

export type Period = "day" | "month" | "quarter" | "year";
type Interval = Period | "hour";
export const periodNames = {hour:"Giờ", day:"Ngày", month:"Tháng", quarter:"Quý", year:"Năm"};

// Calendar dates come from the server in Vietnam time. UTC arithmetic here
// keeps month and day boundaries independent of the browser's time zone.
export function suggestedPeriod(start:string, end:string, preset?:string): Period {
  if (preset === "all" || start === "1753-01-01") return "year";
  if (/^q[1-4]$/.test(preset ?? "") || preset === "this_quarter" || preset === "last_quarter") return "month";
  if (preset === "this_year") return "month";
  const days = (Date.parse(end) - Date.parse(start)) / 86400000 + 1;
  if (days > 3 * 366) return "year";
  return days > 90 ? "month" : "day";
}

export function chartInterval(report:ReportData, group:number): Interval | undefined {
  const {start_date:start, end_date:end} = report;
  if (report.period && group === 0) {
    // Preserve the requested resolution in the table and Excel even for
    // exceptionally long ranges that would need thousands of plot targets.
    if (start && end) {
      const days = (Date.parse(end) - Date.parse(start)) / 86400000 + 1;
      if (days > 30 * 366) return "year";
      if (days > 366 && report.period_value === "day") return "month";
    }
    return report.period_value;
  }
  if (!report.date_cols.includes(group)) return undefined;
  if (report.key === "daily_sales" || (report.key === "sales_detail" && start && start === end)) return "hour";
  return start && end ? suggestedPeriod(start,end,report.datePreset) : "day";
}

export function periodKey(value:string, interval:Interval) {
  if (interval === "quarter") {
    const firstMonth = Math.floor((Number(value.slice(5,7)) - 1) / 3) * 3 + 1;
    return value.slice(0,4) + "-" + String(firstMonth).padStart(2,"0");
  }
  if (interval === "hour") return value.match(/[T ](\d\d):/)?.[1] ?? value;
  return value.slice(0, interval === "year" ? 4 : interval === "month" ? 7 : 10);
}

export function periodLabel(key:string, interval:Interval) {
  if (interval === "quarter") return "Quý " + Math.ceil(Number(key.slice(5,7))/3) + "/" + key.slice(0,4);
  return interval === "hour" ? key + ":00" : key.split("-").reverse().join("/");
}

// Fill missing buckets on the axis only. Keep reported points for insights,
// and never invent centuries of empty data for the "Toàn bộ" date sentinel.
export function axisKeys(report:ReportData, interval:Interval, observed:string[]) {
  if (!observed.length) return observed;
  if (interval === "hour") return Array.from({length:24}, (_,i)=>String(i).padStart(2,"0"));
  if (!report.start_date || !report.end_date || report.key === "shift") return observed;
  const start = report.start_date === "1753-01-01" ? observed[0] : periodKey(report.start_date,interval);
  const end = periodKey(report.end_date,interval);
  // Closed overnight shifts and old API responses can include dates outside the query.
  if (observed[0] < start || observed[observed.length-1] > end) return observed;
  const cursor = new Date(start);
  const keys:string[] = [];
  while (Number.isFinite(cursor.getTime()) && cursor.getUTCFullYear() <= 9999) {
    const key = periodKey(cursor.toISOString(), interval);
    if (key > end) break;
    keys.push(key);
    if (interval === "day") cursor.setUTCDate(cursor.getUTCDate()+1);
    else if (interval === "quarter") cursor.setUTCMonth(cursor.getUTCMonth()+3);
    else if (interval === "month") cursor.setUTCMonth(cursor.getUTCMonth()+1);
    else cursor.setUTCFullYear(cursor.getUTCFullYear()+1);
  }
  return keys;
}
