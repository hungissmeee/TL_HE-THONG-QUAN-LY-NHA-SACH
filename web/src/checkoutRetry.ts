// Keep the same key after a network error. A successful request or a definitive
// checkout conflict ends that attempt. Never persist the recipient's address.
const storageKey = "lacviet.checkout.idempotency";
type Attempt = {fingerprint: string; key: string};
let pending: Attempt | undefined;

function newKey() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return hex(bytes);
}

function hex(bytes: Uint8Array) {
  return Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
}

export async function checkoutKey(body: string) {
  // Web Crypto's digest is unavailable over plain HTTP outside localhost.
  // Fall back to memory for retries during the current page visit.
  const subtle = globalThis.crypto?.subtle;
  const fingerprint = subtle
    ? hex(new Uint8Array(await subtle.digest("SHA-256", new TextEncoder().encode(body))))
    : body;
  if (pending?.fingerprint === fingerprint) return pending.key;
  if (subtle) {
    try {
      const saved = JSON.parse(sessionStorage.getItem(storageKey) || "null") as Attempt | null;
      if (saved?.fingerprint === fingerprint && /^[0-9a-f]{32}$/.test(saved.key)) {
        pending = saved;
        return saved.key;
      }
    } catch { /* Storage may be disabled or contain an old entry. */ }
  }
  pending = {fingerprint, key: newKey()};
  if (subtle) {
    try { sessionStorage.setItem(storageKey, JSON.stringify(pending)); } catch { /* Memory fallback. */ }
  }
  return pending.key;
}

export function clearCheckoutKey() {
  pending = undefined;
  try { sessionStorage.removeItem(storageKey); } catch { /* Storage disabled. */ }
}
