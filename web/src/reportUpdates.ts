// All dashboard widgets share a single connection. The server sends no sales
// data. Each subscriber reloads its own query under the current permissions.
const subscribers = new Set<() => void>();
let stop: (() => void) | undefined;

function connect() {
  let source: EventSource | undefined;
  let pending: number | undefined;
  function schedule() {
    if (pending !== undefined || document.hidden || !navigator.onLine) return;
    pending = window.setTimeout(() => {
      pending = undefined;
      if (!document.hidden && navigator.onLine) subscribers.forEach(refresh => refresh());
    }, 250);
  }
  function resume() {
    source?.close();
    source = undefined;
    if (document.hidden || !navigator.onLine) return;
    if (typeof EventSource !== "undefined") {
      source = new EventSource("/api/v1/overview/events");
      // The first sync also recovers any writes missed while disconnected.
      source.onmessage = schedule;
    }
  }
  function reconnect() {
    resume();
    schedule();
  }
  resume();
  window.addEventListener("online", reconnect);
  window.addEventListener("offline", resume);
  document.addEventListener("visibilitychange", reconnect);
  // Reconcile changes from SQL jobs or other workers, and recover from proxies
  // that do not support streaming. Never keep a hidden dashboard polling.
  const timer = window.setInterval(() => {
    if (source && source.readyState === EventSource.CLOSED) resume();
    schedule();
  }, 30000);
  return () => {
    source?.close();
    window.clearInterval(timer);
    window.clearTimeout(pending);
    window.removeEventListener("online", reconnect);
    window.removeEventListener("offline", resume);
    document.removeEventListener("visibilitychange", reconnect);
  };
}

export function watchReportChanges(refresh: () => void) {
  subscribers.add(refresh);
  stop ??= connect();
  return () => {
    subscribers.delete(refresh);
    if (!subscribers.size) {
      stop?.();
      stop = undefined;
    }
  };
}

export const refreshHeaders = {"X-Report-Refresh": "1"};
