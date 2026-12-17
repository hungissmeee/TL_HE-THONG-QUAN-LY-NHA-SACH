import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ArrowLeft, BookOpen, Check, ChevronLeft, ChevronRight, MessageCircle, Send, X } from "lucide-react";
import { newKey } from "./checkoutRetry";
import "./support-chat.css";

type Api = <T>(path: string, init?: RequestInit) => Promise<T>;
type Message = { id: number; text: string; sender: "customer" | "staff"; sent_at: string; legacy_order?: string };
type History = { customer_code: string; items: Message[]; more: boolean };
type Contact = { customer_code: string; name: string; preview: string; pending: boolean; sent_at: string };
type Inbox = { items: Contact[]; pending: number; total: number };
const staffBase = "/api/v1/chat/conversations";
const pageSize = 30;
const stamp = (value: string) => new Date(value).toLocaleString("vi-VN", {
  hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", timeZone: "Asia/Ho_Chi_Minh",
});

// The first event on every connection also recovers commits missed while offline.
function useChatEvents(url: string) {
  const [connected, setConnected] = useState(false);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (!url) return;
    let source: EventSource | undefined;
    let timer: number;
    function disconnect() {
      window.clearTimeout(timer);
      source?.close();
      setConnected(false);
    }
    function connect() {
      disconnect();
      if (!navigator.onLine) return;
      source = new EventSource(url);
      source.onmessage = () => {
        setConnected(true);
        setRevision(n => n + 1);
      };
      source.onerror = () => {
        setConnected(false);
        // EventSource retries a dropped stream itself, but stops on an HTTP error.
        if (source?.readyState === EventSource.CLOSED) timer = window.setTimeout(connect, 10000);
      };
    }
    connect();
    window.addEventListener("online", connect);
    window.addEventListener("offline", disconnect);
    return () => {
      window.removeEventListener("online", connect);
      window.removeEventListener("offline", disconnect);
      disconnect();
    };
  }, [url]);
  return { connected, revision, sync: () => setRevision(n => n + 1) };
}

export function SupportChat({ api, customer, staff = false }: { api: Api; customer?: string; staff?: boolean }) {
  const [open, setOpen] = useState(false);
  const [contact, setContact] = useState<Contact | null>(null);
  const [inbox, setInbox] = useState<Inbox>();
  const [pendingOnly, setPendingOnly] = useState(false);
  const [offset, setOffset] = useState(0);
  const [inboxError, setInboxError] = useState(false);
  const [unread, setUnread] = useState(false);
  useEffect(() => setUnread(false), [customer]);
  const launcher = useRef<HTMLButtonElement>(null);
  const { connected, revision, sync } = useChatEvents(staff ? "/api/v1/chat/events" :
    customer ? "/api/v1/storefront/chat/events" : "");
  const shouldLoad = open || revision > 0;
  const code = staff ? contact?.customer_code : customer;
  const label = staff ? "Tin nhắn khách hàng" : "Liên hệ nhân viên";

  useEffect(() => {
    if (!staff || !shouldLoad) return;
    const controller = new AbortController();
    const query = new URLSearchParams({ pending: String(pendingOnly), offset: String(offset), limit: String(pageSize) });
    api<Inbox>(staffBase + "?" + query, { signal: controller.signal }).then(result => {
      if (controller.signal.aborted) return;
      if (offset && !result.items.length) setOffset(0);
      setInbox(result);
      setInboxError(false);
    }).catch(() => { if (!controller.signal.aborted) setInboxError(true); });
    return () => controller.abort();
  }, [api, staff, pendingOnly, offset, revision, shouldLoad]);

  function close() {
    setOpen(false);
    requestAnimationFrame(() => launcher.current?.focus());
  }

  return <div className={"support-chat" + (staff ? " staff" : "")}>
    <button type="button" className="chat-launch" ref={launcher} aria-expanded={open} aria-label={label}
      hidden={open && !staff} onClick={() => setOpen(!open)}>
      <MessageCircle size={22}/><span>{staff ? "Tin nhắn" : label}</span>
      {staff && !!inbox?.pending && <b aria-label={inbox.pending + " cuộc trò chuyện chờ trả lời"}>{inbox.pending}</b>}
      {customer && unread && <b aria-label="Có tin nhắn mới">Mới</b>}
    </button>
    <section className="chat-panel" role="dialog" aria-label={label} hidden={!open}
      onKeyDown={e => { if (e.key === "Escape") close(); }}>
      <div className="chat-header">
        {contact ? <button type="button" aria-label="Quay lại hộp thư" onClick={() => setContact(null)}><ArrowLeft size={20}/></button>
          : <span className="chat-emblem"><BookOpen size={21}/></span>}
        <div>
          <strong>{contact?.name || (staff ? label : "Nhà sách Lạc Việt")}</strong>
          <small>{contact && contact.customer_code + " · "}
            {!staff && !customer ? "Hỗ trợ khách hàng" : connected ? "Đã kết nối" : "Đang kết nối…"}</small>
        </div>
        <button type="button" onClick={close} aria-label="Thu gọn trò chuyện"><X size={20}/></button>
      </div>
      {!staff && !customer && <div className="chat-welcome">
        <strong>Bạn cần hỗ trợ gì?</strong>
        <p>Đăng nhập để nhắn riêng với nhân viên và xem lại lịch sử trò chuyện.</p>
        <a href="/account" onClick={close}>Đăng nhập để trò chuyện</a>
      </div>}
      {staff && !contact && <>
        <div className="chat-filters">
          <button type="button" aria-pressed={!pendingOnly} onClick={() => { setPendingOnly(false); setOffset(0); }}>Tất cả</button>
          <button type="button" aria-pressed={pendingOnly} onClick={() => { setPendingOnly(true); setOffset(0); }}>
            Chờ trả lời {inbox?.pending || 0}
          </button>
        </div>
        <div className="chat-contacts">
          {inboxError ? <button type="button" className="chat-retry" onClick={sync}>Tải lại hộp thư</button>
            : !inbox ? <p>Đang tải hộp thư…</p>
            : !inbox.items.length ? <p>{pendingOnly ? "Đã trả lời tất cả khách hàng." : "Chưa có cuộc trò chuyện nào."}</p>
            : inbox.items.map(c => <button key={c.customer_code} type="button" onClick={() => setContact(c)}>
              <span className="chat-avatar">{c.name.trim().slice(0, 1).toUpperCase()}</span>
              <span><strong>{c.name}</strong><small>{c.customer_code}</small>
                <span>{c.pending ? "" : "Nhân viên · "}{c.preview}</span></span>
              <small>{stamp(c.sent_at)}{c.pending && <b>Chờ trả lời</b>}</small>
            </button>)}
        </div>
        {inbox && inbox.total > pageSize && <div className="chat-pages">
          <button type="button" aria-label="Trang trước" disabled={!offset} onClick={() => setOffset(offset - pageSize)}><ChevronLeft size={18}/></button>
          {offset + 1}–{offset + inbox.items.length} / {inbox.total}
          <button type="button" aria-label="Trang sau" disabled={offset + pageSize >= inbox.total} onClick={() => setOffset(offset + pageSize)}><ChevronRight size={18}/></button>
        </div>}
      </>}
      {code && <Conversation key={code} api={api} code={code} staff={staff} open={open}
        revision={revision} onSent={connected ? undefined : sync} onUnread={setUnread}/>}
    </section>
  </div>;
}

function Conversation({ api, code, staff, open, revision, onSent, onUnread }: {
  api: Api; code: string; staff: boolean; open: boolean; revision: number;
  onSent?: () => void; onUnread: (value: boolean) => void;
}) {
  const path = staff ? staffBase + "/" + encodeURIComponent(code) + "/messages" : "/chat/messages";
  const [items, setItems] = useState<Message[]>([]);
  const [more, setMore] = useState(false);
  const [older, setOlder] = useState(false);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [retry, setRetry] = useState(0);
  const shouldLoad = open || revision > 0;
  const log = useRef<HTMLDivElement>(null);
  const latest = useRef(0);
  const attempt = useRef("");
  const stickToEnd = useRef(true);
  const oldHeight = useRef(0);
  const input = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (!shouldLoad) return;
    const controller = new AbortController();
    function resetHistory() {
      latest.current = 0;
      setMore(false);
      setItems([]);
      setDraft("");
      attempt.current = "";
      onUnread(false);
    }
    async function syncHistory() {
      for (;;) {
        const id = latest.current;
        const page = await api<History>(path + (id ? "?after=" + id : ""), { signal: controller.signal });
        if (controller.signal.aborted) return;
        if (page.customer_code !== code) {
          resetHistory();
          setLoadError("Tài khoản đã thay đổi. Vui lòng tải lại trang.");
          return;
        }
        setLoadError("");
        if (!id) setMore(page.more);
        if (!page.items.length) return;
        latest.current = page.items[page.items.length - 1].id;
        setItems(old => [...old, ...page.items]);
        if (!id || !page.more) return;
      }
    }
    syncHistory().catch(error => {
      if (controller.signal.aborted) return;
      if (error?.status === 401 || error?.status === 403) resetHistory();
      setLoadError(error instanceof Error ? error.message : "Chưa tải được tin nhắn.");
    });
    return () => controller.abort();
  }, [revision, retry, api, code, path, shouldLoad, onUnread]);

  useEffect(() => {
    if (staff) return;
    const last = items[items.length - 1];
    if (!last) return;
    const key = "lacviet.chat.seen." + code;
    function update() {
      let seen = 0;
      try {
        seen = Number(localStorage.getItem(key));
        if (open && !document.hidden && last.id > seen) localStorage.setItem(key, String(last.id));
      } catch { /* Private browsing may disable storage. */ }
      onUnread(last.sender === "staff" && (!open || document.hidden) && last.id > seen);
    }
    update();
    window.addEventListener("storage", update);
    document.addEventListener("visibilitychange", update);
    return () => {
      window.removeEventListener("storage", update);
      document.removeEventListener("visibilitychange", update);
    };
  }, [code, staff, open, items, onUnread]);

  useLayoutEffect(() => {
    if (!open || !log.current) return;
    if (oldHeight.current) {
      log.current.scrollTop += log.current.scrollHeight - oldHeight.current;
      oldHeight.current = 0;
    } else if (stickToEnd.current) log.current.scrollTop = log.current.scrollHeight;
  }, [items, open]);

  useEffect(() => {
    if (open && !sending) input.current?.focus({ preventScroll: true });
  }, [open, sending]);

  async function loadOlder() {
    setOlder(true);
    try {
      const page = await api<History>(path + "?before=" + items[0].id);
      if (page.customer_code !== code) throw new Error();
      oldHeight.current = log.current?.scrollHeight || 0;
      setItems(old => [...page.items, ...old]);
      setMore(page.more);
      setLoadError("");
    } catch {
      setLoadError("Không tải được tin cũ. Hãy thử lại.");
    } finally { setOlder(false); }
  }

  async function send() {
    if (!draft.trim() || sending) return;
    setSending(true);
    setSendError("");
    attempt.current ||= newKey();
    try {
      stickToEnd.current = true;
      await api(path, {
        method: "POST", headers: staff ? {} : { "X-Chat-Customer": code },
        body: JSON.stringify({ text: draft.trim(), client_id: attempt.current }),
      });
      setDraft("");
      attempt.current = "";
      // While connected the commit will also notify this tab.
      onSent?.();
    } catch (error) {
      setSendError(error instanceof Error ? error.message : "Không gửi được tin nhắn.");
    } finally { setSending(false); }
  }

  return <>
    <div className="chat-log" ref={log} role="log" aria-label="Lịch sử trò chuyện"
      onScroll={e => { const el = e.currentTarget; stickToEnd.current = el.scrollHeight - el.scrollTop - el.clientHeight < 36; }}>
      {more && <button type="button" disabled={older} onClick={() => void loadOlder()}>Xem tin cũ hơn</button>}
      {!items.length && !loadError && !staff && <div className="chat-welcome">
        <strong>Chào bạn!</strong>
        <p>Bạn muốn tìm sách, hỏi về giao hàng hay cần hỗ trợ khác? Hãy nhắn cho nhà sách nhé.</p>
      </div>}
      {items.map(m => {
        const own = (m.sender === "staff") === staff;
        return <div key={m.id} className={"chat-bubble" + (own ? " own" : "")}>
          {m.legacy_order && <small>Đơn {m.legacy_order}</small>}
          <p>{m.text}</p>
          <small>{stamp(m.sent_at)}{own && <Check size={13} aria-label="Đã gửi"/>}</small>
        </div>;
      })}
    </div>
    {loadError && <div role="status">{loadError} <button type="button" onClick={() => setRetry(n => n + 1)}>Thử lại</button></div>}
    {sendError && <div role="alert">{sendError}</div>}
    <form className="chat-compose" onSubmit={e => { e.preventDefault(); void send(); }}>
      <textarea ref={input} aria-label="Tin nhắn" rows={2} maxLength={1000} required disabled={sending}
        placeholder="Nhập tin nhắn…" value={draft} onChange={e => { setDraft(e.target.value); attempt.current = ""; }}
        onKeyDown={e => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void send(); }
        }}/>
      <button type="submit" aria-label="Gửi" disabled={sending || !draft.trim()}><Send size={18}/></button>
    </form>
    <small className="chat-safety">Không gửi mật khẩu, mã OTP hoặc thông tin thẻ.</small>
  </>;
}
