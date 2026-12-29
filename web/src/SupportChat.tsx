import { vietnamTimeOptions } from "./vietnamDates";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { BookOpen, Check, MessageCircle, Send, X } from "lucide-react";
import { newKey } from "./checkoutRetry";
import "./support-chat.css";

type Api = <T>(path: string, init?: RequestInit) => Promise<T>;
export type StaffSender = { employee_code?: string; employee_name?: string | null };
type Message = StaffSender & { id: number; text: string; sender: "customer" | "staff"; sent_at: string };
type History = { customer_code: string; items: Message[]; more: boolean };
export const staffBase = "/api/v1/chat/conversations";
export function staffLabel(sender: StaffSender, compact = false) {
  const name = sender.employee_name?.trim();
  const code = sender.employee_code?.trim();
  if (!name || name.toUpperCase() === code?.toUpperCase()) return code || "Nhân viên";
  return code && !compact ? name + " · " + code : name;
}
const stamp = (value: string) => new Date(value).toLocaleString("vi-VN", {
  hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", ...vietnamTimeOptions,
});

// The first event on every connection also recovers commits missed while offline.
export function useChatEvents(url: string) {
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

export function SupportChat({ api, customer, open, setOpen }: {
  api: Api; customer?: string; open: boolean; setOpen: (value: boolean) => void;
}) {
  const [unread, setUnread] = useState(false);
  useEffect(() => setUnread(false), [customer]);
  const launcher = useRef<HTMLButtonElement>(null);
  const { connected, revision, sync } = useChatEvents(customer ? "/api/v1/storefront/chat/events" : "");
  const label = "Liên hệ nhân viên";

  function close() {
    setOpen(false);
    requestAnimationFrame(() => launcher.current?.focus());
  }

  return <div className="support-chat">
    <button type="button" className="chat-launch" title={label} ref={launcher} aria-expanded={open} aria-label={label}
      hidden={open} onClick={() => setOpen(true)}>
      <MessageCircle size={26}/>
      {customer && unread && <b aria-label="Có tin nhắn mới">Mới</b>}
    </button>
    <section className="chat-panel" role="dialog" aria-label={label} hidden={!open}
      onKeyDown={e => { if (e.key === "Escape") close(); }}>
      <div className="chat-header">
        <span className="chat-emblem"><BookOpen size={21}/></span>
        <div>
          <strong>Nhà sách Lạc Việt</strong>
          <small>{!customer ? "Hỗ trợ khách hàng" : connected ? "Đã kết nối" : "Đang kết nối…"}</small>
        </div>
        <button type="button" onClick={close} aria-label="Thu gọn trò chuyện"><X size={20}/></button>
      </div>
      {!customer && <div className="chat-welcome">
        <strong>Bạn cần hỗ trợ gì?</strong>
        <p>Đăng nhập để nhắn riêng với nhân viên và xem lại lịch sử trò chuyện.</p>
        <a href="/account" onClick={close}>Đăng nhập để trò chuyện</a>
      </div>}
      {customer && <Conversation key={customer} api={api} code={customer} open={open}
        revision={revision} onSent={connected ? undefined : sync} onUnread={setUnread}/>}
    </section>
  </div>;
}

export function Conversation({ api, code, staff = false, open, revision, onSent, onUnread, drafts }: {
  api: Api; code: string; staff?: boolean; open: boolean; revision: number;
  onSent?: () => void; onUnread?: (value: boolean) => void;
  drafts?: Map<string, string>;
}) {
  const path = staff ? staffBase + "/" + encodeURIComponent(code) + "/messages" : "/chat/messages";
  const [items, setItems] = useState<Message[]>([]);
  const [more, setMore] = useState(false);
  const [older, setOlder] = useState(false);
  const [draft, setDraft] = useState(() => drafts?.get(code) || "");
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
      drafts?.delete(code);
      attempt.current = "";
      onUnread?.(false);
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
  }, [revision, retry, api, code, path, shouldLoad, onUnread, drafts]);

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
      onUnread?.(last.sender === "staff" && (!open || document.hidden) && last.id > seen);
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
    if (open && !sending && !staff) input.current?.focus({ preventScroll: true });
  }, [open, sending, staff]);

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
    input.current?.focus({ preventScroll: true });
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
      if (drafts?.get(code) === draft) drafts.delete(code);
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
          {staff && m.sender === "staff" && <strong className="chat-author">{staffLabel(m)}</strong>}
          <p>{m.text}</p>
          <small>{stamp(m.sent_at)}{own && <Check size={13} aria-label="Đã gửi"/>}</small>
        </div>;
      })}
    </div>
    {loadError && <div role="status">{loadError} <button type="button" onClick={() => setRetry(n => n + 1)}>Thử lại</button></div>}
    {sendError && <div role="alert">{sendError}</div>}
    <form className="chat-compose" onSubmit={e => { e.preventDefault(); void send(); }}>
      <textarea ref={input} aria-label="Tin nhắn" rows={2} maxLength={1000} required readOnly={sending}
        placeholder="Nhập tin nhắn…" value={draft} onChange={e => {
          setDraft(e.target.value);
          if (e.target.value) drafts?.set(code, e.target.value);
          else drafts?.delete(code);
          attempt.current = "";
        }}
        onKeyDown={e => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void send(); }
        }}/>
      <button type="submit" aria-label="Gửi" disabled={sending || !draft.trim()}><Send size={18}/>{staff && <span>Gửi</span>}</button>
    </form>
    <small className="chat-safety">{staff ? "Enter để gửi · Shift + Enter để xuống dòng" :
      "Không gửi mật khẩu, mã OTP hoặc thông tin thẻ."}</small>
  </>;
}
