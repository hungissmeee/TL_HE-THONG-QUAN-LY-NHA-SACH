import { useEffect, useRef, useState } from "react";

// Uploaded images have unique URLs. Only the files copied by hand reuse a URL.
export function imageSource(url: string, version: string) {
  return version && url.startsWith("/assets/products/") && !url.endsWith("placeholder.svg")
    ? url + (url.includes("?") ? "&" : "?") + "v=" + encodeURIComponent(version)
    : url;
}

type Revision = { files: string; catalog: string };

export function useProductImageRevision(enabled: boolean, refresh: (signal: AbortSignal) => Promise<void>) {
  const [version, setVersion] = useState("");
  const onRefresh = useRef(refresh);
  useEffect(() => { onRefresh.current = refresh; }, [refresh]);

  useEffect(() => {
    if (!enabled) return;
    let previous: Revision | undefined;
    let pending: AbortController | undefined;
    async function check() {
      if (document.hidden || pending) return;
      const controller = new AbortController();
      pending = controller;
      const { signal } = controller;
      const timeout = window.setTimeout(() => controller.abort(), 10000);
      try {
        const response = await fetch("/api/v1/products/images/revision", { cache: "no-store", signal });
        if (!response.ok) return;
        const next: Revision = await response.json();
        if (signal.aborted || !next.files || !next.catalog) return;
        if (previous && previous.files !== next.files) setVersion(next.files);
        // A change of primary image can leave the actual files untouched.
        if (previous && previous.catalog !== next.catalog) await onRefresh.current(signal);
        if (!signal.aborted) previous = next;
      } catch {
        // Leave the current page intact and retry on the next visible poll.
      } finally {
        window.clearTimeout(timeout);
        pending = undefined;
      }
    }
    void check();
    const timer = window.setInterval(check, 10000);
    document.addEventListener("visibilitychange", check);
    window.addEventListener("focus", check);
    return () => {
      pending?.abort();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", check);
      window.removeEventListener("focus", check);
    };
  }, [enabled]);
  return version;
}
