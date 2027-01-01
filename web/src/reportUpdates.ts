import { apiRequest } from "./api";

export const refreshHeaders = {"X-Report-Refresh": "1"};

// Start each query's 30-second interval after the user opens it or changes filters.
export function pollReport(refresh: () => void, phase = 0) {
  let pending: number | undefined;
  const visible = () => !document.hidden && navigator.onLine;
  const timer = window.setInterval(() => {
    if (!visible()) return;
    if (!phase) refresh();
    else pending = window.setTimeout(() => { if (visible()) refresh(); }, phase);
  }, 30_000);
  return () => { window.clearInterval(timer); window.clearTimeout(pending); };
}

// Give each read its own deadline. Cancelling a screen must also stop the body
// read, but a timeout should leave the screen's controller usable next tick.
export async function reportRead<T>(path: string, parent: AbortSignal, background = false) {
  const read = new AbortController();
  const cancel = () => read.abort();
  if (parent.aborted) cancel();
  parent.addEventListener("abort", cancel, {once: true});
  const timeout = window.setTimeout(cancel, 90_000);
  try {
    const data = await apiRequest<T>(path, {
      signal: read.signal, headers: background ? refreshHeaders : undefined,
    });
    // apiRequest may return an empty object when reading an aborted JSON body.
    if (read.signal.aborted) throw new Error();
    return data;
  } catch (reason) {
    if (read.signal.aborted && !parent.aborted) {
      throw new Error("Không nhận đủ dữ liệu sau 90 giây. Vui lòng thử làm mới.");
    }
    throw reason;
  } finally {
    window.clearTimeout(timeout);
    parent.removeEventListener("abort", cancel);
  }
}
