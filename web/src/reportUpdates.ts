export const refreshHeaders = {"X-Report-Refresh": "1"};

// Start each query's 30-second interval after the user opens it or changes filters.
export function pollReport(refresh: () => void) {
  const timer = window.setInterval(() => {
    if (!document.hidden && navigator.onLine) refresh();
  }, 30_000);
  return () => window.clearInterval(timer);
}
