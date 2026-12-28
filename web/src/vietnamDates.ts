import { useEffect, useState } from "react";

function todayIso(): string {
  return new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Ho_Chi_Minh" }).format(new Date());
}

export function dateRange(preset: string, today: string): readonly [string, string] {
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

// Recompute relative filters on the Vietnamese day boundary, including after sleep.
export function useVietnamToday() {
  const [today, setToday] = useState(todayIso);
  useEffect(() => {
    const refresh = () => setToday(todayIso());
    const midnight = Date.parse(today + "T00:00:00+07:00") + 86400000;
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
