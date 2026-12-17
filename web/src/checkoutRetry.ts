type Attempt = {fingerprint: string; key: string};

export function newKey() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return hex(bytes);
}

function hex(bytes: Uint8Array) {
  return Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
}

// Store only a digest and a random key, never an address or return reason.
export function retryKeys(storageKey: string) {
  let pending: Attempt | undefined;
  async function key(body: string) {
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

  function clear() {
    pending = undefined;
    try { sessionStorage.removeItem(storageKey); } catch { /* Storage disabled. */ }
  }
  return { key, clear };
}

export const { key: checkoutKey, clear: clearCheckoutKey } = retryKeys("lacviet.checkout.idempotency");
