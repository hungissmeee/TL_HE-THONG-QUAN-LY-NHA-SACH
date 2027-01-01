import { useEffect, useState } from "react";
import { Clock3 } from "lucide-react";
import { apiRequest } from "./api";
import { formatVietnamDateTime } from "./vietnamDates";

export function SystemClock() {
  const [display, setDisplay] = useState("Đang đồng bộ…");

  useEffect(() => {
    let request: AbortController | undefined;
    let tickTimer: number;
    let syncTimer: number;

    function tick(offset: number) {
      // Use elapsed time, so changing the workstation clock cannot move SQL time.
      const now = offset + performance.now();
      setDisplay(formatVietnamDateTime(now));
      tickTimer = window.setTimeout(() => tick(offset), Math.ceil(1000 - now % 1000));
    }

    async function sync() {
      window.clearTimeout(syncTimer);
      request?.abort();
      if (document.hidden || !navigator.onLine) {
        request = undefined;
        window.clearTimeout(tickTimer);
        setDisplay("Đang đồng bộ…");
        return;
      }
      const controller = new AbortController();
      request = controller;
      const started = performance.now();
      const timeout = window.setTimeout(() => controller.abort(), 10000);
      try {
        const data = await apiRequest<{ server_time: string }>("/api/v1/system/time", {
          signal: controller.signal, cache: "no-store",
        });
        if (controller !== request) return;
        const timestamp = Date.parse(data.server_time);
        if (!Number.isFinite(timestamp)) throw new Error("Giờ hệ thống không hợp lệ");
        window.clearTimeout(tickTimer);
        tick(timestamp - (started + performance.now()) / 2);
        syncTimer = window.setTimeout(sync, 60000);
      } catch {
        if (controller !== request) return;
        window.clearTimeout(tickTimer);
        setDisplay("Chưa đồng bộ");
        syncTimer = window.setTimeout(sync, 10000);
      } finally {
        window.clearTimeout(timeout);
      }
    }

    syncTimer = window.setTimeout(sync, 0);
    document.addEventListener("visibilitychange", sync);
    window.addEventListener("online", sync);
    window.addEventListener("offline", sync);
    return () => {
      request?.abort();
      request = undefined;
      window.clearTimeout(tickTimer);
      window.clearTimeout(syncTimer);
      document.removeEventListener("visibilitychange", sync);
      window.removeEventListener("online", sync);
      window.removeEventListener("offline", sync);
    };
  }, []);

  return <div className="system-clock" title="Giờ Việt Nam (UTC+7)">
    <Clock3 size={15} aria-hidden="true"/> Giờ hệ thống
    <span role="timer">{display}</span>
  </div>;
}
