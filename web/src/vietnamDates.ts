import { useEffect, useState } from "react";

export const vietnamTimeOptions = { timeZone: "Asia/Ho_Chi_Minh", hourCycle: "h23" } as const;
export const vietnamDate = new Intl.DateTimeFormat("vi-VN", {
  ...vietnamTimeOptions, day: "2-digit", month: "2-digit", year: "numeric",
});
export const vietnamTime = new Intl.DateTimeFormat("vi-VN", {
  ...vietnamTimeOptions, hour: "2-digit", minute: "2-digit", second: "2-digit",
});
export const vietnamHourMinute = new Intl.DateTimeFormat("vi-VN", {
  ...vietnamTimeOptions, hour: "2-digit", minute: "2-digit",
});

const vietnamOffset = "+07:00";

// Form and SQL wall times omit their offset. Respect explicit offsets from APIs.
export function parseVietnamDate(value: string | number): Date {
  if (typeof value === "number" || /(Z|[+-]\d\d:\d\d)$/i.test(value)) return new Date(value);
  const local = /^\d{4}-\d{2}-\d{2}$/.test(value) ? value + "T00:00:00" : value;
  return new Date(local + vietnamOffset);
}

export function vietnamIso(timestamp = Date.now()): string {
  const local = new Date(timestamp + 7 * 3600000);
  return local.toISOString().slice(0, -1) + vietnamOffset;
}

export function formatVietnamDateTime(value: string | number, seconds = true) {
  const date = parseVietnamDate(value);
  if (Number.isNaN(date.getTime())) return String(value || "—");
  return vietnamDate.format(date) + " " + (seconds ? vietnamTime : vietnamHourMinute).format(date);
}

function todayIso(): string {
  return vietnamIso().slice(0, 10);
}

export const quarters = [
  {value:"q1", label:"Quý 1"}, {value:"q2", label:"Quý 2"},
  {value:"q3", label:"Quý 3"}, {value:"q4", label:"Quý 4"},
] as const;

export const datePresets = [
  {value:"this_month", label:"Tháng này"},
  {value:"today", label:"Hôm nay"},
  {value:"yesterday", label:"Hôm qua"},
  {value:"last_7_days", label:"7 ngày qua"},
  {value:"last_30_days", label:"30 ngày qua"},
  {value:"this_week", label:"Tuần này"},
  {value:"last_month", label:"Tháng trước"},
  {value:"this_quarter", label:"Quý này"},
  {value:"last_quarter", label:"Quý trước"},
  ...quarters,
  {value:"this_year", label:"Năm nay"},
  {value:"all", label:"Toàn bộ"},
  {value:"custom", label:"Tùy chọn"},
] as const;
export type DatePreset = typeof datePresets[number]["value"];

export function dateRange(preset: string, today: string): readonly [string, string] {
  // Use calendar arithmetic on the Vietnamese date even on a device in another zone.
  const start = new Date(today + "T00:00:00Z");
  const end = new Date(start);
  const quarter = quarters.findIndex(q => q.value === preset);
  if (quarter >= 0) {
    start.setUTCMonth(quarter * 3, 1);
    if (Math.floor(end.getUTCMonth() / 3) !== quarter) end.setUTCMonth(quarter * 3 + 3, 0);
  } else if (preset === "yesterday") {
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
  } else if (preset === "this_quarter" || preset === "last_quarter") {
    start.setUTCMonth(Math.floor(start.getUTCMonth() / 3) * 3, 1);
    if (preset === "last_quarter") {
      end.setTime(start.getTime());
      end.setUTCDate(0);
      start.setUTCMonth(start.getUTCMonth() - 3);
    }
  } else if (preset === "this_year") start.setUTCMonth(0, 1);
  else if (preset === "all") start.setUTCFullYear(1753, 0, 1);
  return [start.toISOString().slice(0, 10), end.toISOString().slice(0, 10)];
}

// Recompute relative filters on the Vietnamese day boundary, including after sleep.
export function useVietnamToday() {
  const [today, setToday] = useState(todayIso);
  useEffect(() => {
    const refresh = () => setToday(todayIso());
    const midnight = parseVietnamDate(today).getTime() + 86400000;
    const timer = window.setTimeout(refresh, Math.max(0, midnight - Date.now()));
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [today]);
  return today;
}
