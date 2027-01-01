import { useEffect, useState } from "react";
import { apiRequest } from "./api";
import { refreshHeaders, watchReportChanges } from "./reportUpdates";

export function useOverview<T>(path: string | null, refresh: string) {
  return useApiData<T>(path ? "/api/v1/overview/" + path : null, refresh);
}

export function useApiData<T>(path: string | null, refresh: string) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    const { signal } = controller;
    let busy = false;
    let pending = false;
    // Keep the plot mounted during background reads. A commit that arrives
    // during a slow query needs one more read when that query finishes.
    const load = async (background = false) => {
      if (busy) { pending = true; return; }
      busy = true;
      try {
        const result = await apiRequest<T>(path, {signal, headers: background ? refreshHeaders : undefined});
        if (!signal.aborted) {
          setData(result);
          setError("");
        }
      } catch (reason) {
        if (!signal.aborted) {
          setData(undefined);
          setError(reason instanceof Error ? reason.message : "Không tải được dữ liệu. Hãy thử làm mới.");
        }
      } finally {
        busy = false;
        if (!signal.aborted) {
          setLoading(false);
          if (pending) { pending = false; void load(true); }
        }
      }
    };
    setError("");
    setLoading(true);
    void load();
    const stop = watchReportChanges(() => void load(true));
    return () => { stop(); controller.abort(); };
  }, [path, refresh]);
  return { data: path ? data : undefined, error: path ? error : "", loading: !!path && loading };
}
