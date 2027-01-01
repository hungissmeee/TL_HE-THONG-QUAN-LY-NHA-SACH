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
