import { useEffect, useState } from "react";
import { apiRequest } from "./api";
import { refreshHeaders, pollReport } from "./reportUpdates";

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
    // Skip ticks during a slow request instead of queuing a second read.
    const load = async (background = false) => {
      if (busy) return;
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
        if (!signal.aborted) setLoading(false);
      }
    };
    setError("");
    setLoading(true);
    void load();
    const stop = pollReport(() => void load(true));
    return () => { stop(); controller.abort(); };
  }, [path, refresh]);
  return { data: path ? data : undefined, error: path ? error : "", loading: !!path && loading };
}
