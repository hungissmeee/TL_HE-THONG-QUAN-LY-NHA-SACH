import { useEffect, useState } from "react";
import { apiRequest } from "./api";

export function useOverview<T>(path: string | null, refresh: string) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    const { signal } = controller;
    setError("");
    setLoading(true);
    apiRequest<T>("/api/v1/overview/" + path, { signal })
      .then(result => { if (!signal.aborted) setData(result); })
      .catch(reason => {
        if (!signal.aborted) {
          setData(undefined);
          setError(reason instanceof Error ? reason.message : "Không tải được dữ liệu. Hãy thử làm mới.");
        }
      }).finally(() => { if (!signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [path, refresh]);
  return { data: path ? data : undefined, error: path ? error : "", loading: !!path && loading };
}
