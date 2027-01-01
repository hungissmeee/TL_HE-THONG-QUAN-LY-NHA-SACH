import { useEffect, useRef, useState } from "react";

// Uploaded images have unique URLs. Only the files copied by hand reuse a URL.
export function imageSource(url: string, version: string) {
  return version && url.startsWith("/assets/products/") && !url.endsWith("placeholder.svg")
    ? url + (url.includes("?") ? "&" : "?") + "v=" + encodeURIComponent(version)
    : url;
}

type Covers = {items:{product_code:string; image_url:string|null}[]};

export async function refreshCovers(codes:string[], read:(params:URLSearchParams)=>Promise<Covers>) {
  const covers = new Map<string,string|null>();
  for (let offset=0; offset<codes.length; offset+=100) {
    const params = new URLSearchParams();
    for (const code of codes.slice(offset,offset+100)) params.append("code",code);
    const {items} = await read(params);
    for (const item of items) covers.set(item.product_code,item.image_url);
  }
  return covers;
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
      if (document.hidden || !navigator.onLine || pending) return;
      const controller = new AbortController();
      pending = controller;
      const { signal } = controller;
      let timeout = window.setTimeout(() => controller.abort(), 10000);
      try {
        const response = await fetch("/api/v1/products/images/revision", { cache: "no-store", signal });
        if (!response.ok) return;
        const next: Revision = await response.json();
        if (signal.aborted || !next.files || !next.catalog) return;
        if (previous && previous.files !== next.files) setVersion(next.files);
        // A change of primary image can leave the actual files untouched.
        if (previous && previous.catalog !== next.catalog) {
          window.clearTimeout(timeout);
          timeout = window.setTimeout(() => controller.abort(), 120000);
          await onRefresh.current(signal);
        }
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
    window.addEventListener("online", check);
    return () => {
      pending?.abort();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", check);
      window.removeEventListener("focus", check);
      window.removeEventListener("online", check);
    };
  }, [enabled]);
  return version;
}
