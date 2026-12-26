// The marker is written only to a successfully published production entry.
export function watchPublicRelease(app: "shop" | "admin") {
  const name = "bookhub-" + app;
  const current = document.querySelector<HTMLMetaElement>('meta[name="' + name + '"]')?.content;
  if (!current) return;
  const entry = app === "admin" ? "/admin/index.html" : "/storefront.html";
  const marker = new RegExp('<meta name="' + name + '" content="([a-f0-9]{64})">');
  const edits = new WeakSet<Element>();
  const fields = 'input,textarea,select,[contenteditable]:not([contenteditable="false"])';

  function remember(event: Event) {
    if (!(event.target instanceof Element)) return;
    const field = event.target.closest(fields);
    if (field) edits.add(field);
  }
  // React controlled inputs also update defaultValue. Remember edits across blur,
  // validation errors and failed submissions, until the related UI goes away.
  for (const type of ["beforeinput", "input", "change", "compositionstart"]) {
    document.addEventListener(type, remember, true);
  }

  function protectedPage() {
    if (document.hidden || document.activeElement?.matches(fields)) return true;
    if (document.querySelector(
      '[role="dialog"]:not([hidden]),dialog[open],[aria-busy="true"],[data-prevent-reload],' +
      '.checkout-page,.catalog-filter-panel,.pos-page-shell,.business-form,.return-form,' +
      '.address-editor,.bv-builder,.customer-messages'
    )) return true;
    for (const field of document.querySelectorAll(fields)) {
      if (field instanceof HTMLInputElement && field.type === "search" && !field.value) continue;
      if (field instanceof HTMLTextAreaElement && field.closest(".chat-compose") && !field.value) continue;
      if (edits.has(field)) return true;
    }
    return false;
  }

  let checking = false;
  async function check() {
    if (checking || !navigator.onLine || protectedPage()) return;
    checking = true;
    const abort = new AbortController();
    const timeout = window.setTimeout(() => abort.abort(), 10000);
    try {
      const response = await fetch(entry, { cache: "no-store", redirect: "error", signal: abort.signal });
      if (!response.ok) return;
      const next = marker.exec(await response.text())?.[1];
      // A user may have started typing while the request was in flight.
      if (next && next !== current && !protectedPage()) window.location.reload();
    } catch {
      // Offline, deployment in progress or timeout. Retry at the next check.
    } finally {
      clearTimeout(timeout);
      checking = false;
    }
  }
  window.setInterval(check, 30000);
  document.addEventListener("visibilitychange", check);
  window.addEventListener("online", check);
}
