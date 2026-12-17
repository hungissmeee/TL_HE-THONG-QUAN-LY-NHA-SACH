import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { ChevronDown, MessageCircle, Send } from "lucide-react";
import { newKey } from "./checkoutRetry";
import "./order-support.css";

type Message = { id: number; text: string; sender: "customer" | "staff"; sent_at: string };
type Page = { items: Message[]; more: boolean };
type ChatProps = {
  api: <T>(path: string, init?: RequestInit) => Promise<T>;
  path: string;
  staff?: boolean;
  initiallyOpen?: boolean;
  onSent?: () => void;
};
const stamp = (value: string) => new Date(value).toLocaleString("vi-VN", {
  hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", year: "numeric",
  timeZone: "Asia/Ho_Chi_Minh",
});

export function OrderChat({ api, path, staff, initiallyOpen, onSent }: ChatProps) {
  const [open, setOpen] = useState(Boolean(initiallyOpen));
  const [items, setItems] = useState<Message[]>([]);
  const [more, setMore] = useState(false);
  const [older, setOlder] = useState(false);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [refresh, setRefresh] = useState(0);
  const log = useRef<HTMLDivElement>(null);
  const latest = useRef(0);
  const attempt = useRef("");
  const stickToEnd = useRef(true);
  const oldHeight = useRef(0);

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    let timer: number;
    async function poll() {
      let delay = 5000;
      try {
        if (document.hidden) return;
        const id = latest.current;
        const page = await api<Page>(path + (id ? "?after=" + id : ""), { signal: controller.signal });
        if (controller.signal.aborted) return;
        if (!id) setMore(page.more);
        if (page.items.length) {
          latest.current = page.items[page.items.length - 1].id;
          setItems(old => [...old, ...page.items]);
          if (id && page.more) delay = 100;
        }
        setLoadError("");
      } catch {
        if (!controller.signal.aborted) setLoadError("Chưa tải được tin nhắn. Đang thử lại…");
      } finally {
        if (!controller.signal.aborted) timer = window.setTimeout(poll, delay);
      }
    }
    void poll();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [open, refresh, api, path]);

  useLayoutEffect(() => {
    if (!log.current) return;
    if (oldHeight.current) {
      log.current.scrollTop += log.current.scrollHeight - oldHeight.current;
      oldHeight.current = 0;
    } else if (stickToEnd.current) log.current.scrollTop = log.current.scrollHeight;
  }, [items, open]);

  async function loadOlder() {
    setOlder(true);
    try {
      const page = await api<Page>(path + "?before=" + items[0].id);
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
      await api(path, { method: "POST", body: JSON.stringify({ text: draft.trim(), client_id: attempt.current }) });
      setDraft("");
      attempt.current = "";
      stickToEnd.current = true;
      setRefresh(n => n + 1);
      onSent?.();
    } catch (error) {
      setSendError(error instanceof Error ? error.message : "Không gửi được tin nhắn.");
    } finally { setSending(false); }
  }

  return <section className="order-chat">
    <button type="button" className="chat-toggle" aria-expanded={open}
      onClick={() => { stickToEnd.current = true; setOpen(!open); }}>
      <MessageCircle size={18} />{staff ? "Trò chuyện với khách" : "Liên hệ nhân viên"}
      <ChevronDown size={16} />
    </button>
    {open && <>
      <div className="chat-log" ref={log} role="log" aria-label="Tin nhắn theo đơn hàng"
        onScroll={e => { const el = e.currentTarget; stickToEnd.current = el.scrollHeight - el.scrollTop - el.clientHeight < 36; }}>
        {more && <button className="chat-older" type="button" disabled={older} onClick={() => void loadOlder()}>Xem tin cũ hơn</button>}
        {!items.length && !loadError && <p>{staff ? "Trao đổi với khách về đơn này." :
          "Bạn cần hỗ trợ gì về đơn này? Nếu muốn trả hàng, hãy ghi tên sản phẩm, số lượng và lý do để nhân viên kiểm tra."}</p>}
        {items.map(m => <div key={m.id} className={"chat-bubble" + ((m.sender === "staff") === !!staff ? " own" : "")}>
          <small>{m.sender === "staff" ? "Nhân viên" : "Khách hàng"} · {stamp(m.sent_at)}</small>
          <p>{m.text}</p>
        </div>)}
      </div>
      {loadError && <p role="status">{loadError}</p>}
      <form className="chat-compose" onSubmit={e => { e.preventDefault(); void send(); }}>
        <textarea aria-label="Tin nhắn" rows={2} maxLength={1000} required disabled={sending} placeholder="Nhập tin nhắn…"
          value={draft} onChange={e => { setDraft(e.target.value); attempt.current = ""; }}
          onKeyDown={e => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void send(); }
          }} />
        <button type="submit" className="support-primary" disabled={sending || !draft.trim()}><Send size={15} /> Gửi</button>
      </form>
      {sendError && <p role="alert">{sendError}</p>}
      <small>Không gửi mật khẩu, mã OTP hoặc thông tin thẻ qua chat.</small>
    </>}
  </section>;
}

const states = { CHO_DUYET: "Chờ duyệt", CHO_NHAN_HANG: "Chờ nhận hàng trả", TU_CHOI: "Đã từ chối" };
export const channels = { CHAT: "Chat", DIEN_THOAI: "Điện thoại", TRUC_TIEP: "Trực tiếp" };
export type ReturnItem = { product_code: string; quantity: number };
type ReturnRecord = {
  id: number; reason: string; status: keyof typeof states; items: ReturnItem[];
  created_at: string; reviewed_at: string | null; response: string | null;
  created_by?: string; reviewed_by?: string; channel?: keyof typeof channels;
};
export type Returns = {
  window_days: number; deadline: string | null; blocked: string | null;
  requests: ReturnRecord[]; remaining: Record<string, number>;
};

export function ReturnHistory({ info, products, staff, review }: {
  info: Returns;
  products: { product_code: string; product_name?: string; name?: string }[];
  staff?: boolean;
  review?: (id: number) => ReactNode;
}) {
  const names = new Map(products.map(p => [p.product_code, p.product_name || p.name]));
  return <section className="return-history">
    <h3>Trả hàng sau giao</h3>
    {info.deadline && <p>Hạn tiếp nhận <b>{stamp(info.deadline)}</b> · {info.window_days} ngày kể từ khi giao thành công.</p>}
    {info.blocked ? <p>{info.blocked}</p> : !staff &&
      <p>Vui lòng liên hệ nhân viên để được lập phiếu. Tin nhắn không tự tạo yêu cầu trả hàng.</p>}
    {info.requests.map(r => <article key={r.id} className="return-record">
      <header><b>Phiếu #{r.id}</b><span className={"return-state " + r.status}>{states[r.status]}</span></header>
      <small>Tiếp nhận {stamp(r.created_at)}{staff && r.channel && " · " + channels[r.channel] + " · " + r.created_by}</small>
      <ul>{r.items.map(i => <li key={i.product_code}>{names.get(i.product_code) || i.product_code} × {i.quantity}</li>)}</ul>
      <p><b>Lý do</b> · {r.reason}</p>
      {r.reviewed_at && <small>Xét duyệt {stamp(r.reviewed_at)}{staff && " · " + r.reviewed_by}</small>}
      {r.response && <p><b>{r.status === "TU_CHOI" ? "Lý do từ chối" : "Phản hồi"}</b> · {r.response}</p>}
      {r.status === "CHO_NHAN_HANG" && <p>Phiếu đã được duyệt. Nhà sách đang chờ nhận hàng để kiểm tra.</p>}
      {r.status === "CHO_DUYET" && review?.(r.id)}
    </article>)}
  </section>;
}
