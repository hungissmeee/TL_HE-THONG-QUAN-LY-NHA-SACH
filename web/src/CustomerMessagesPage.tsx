import { useEffect, useRef, useState } from "react";
import { ArrowLeft, ChevronLeft, ChevronRight, Inbox, MessagesSquare, RefreshCw, Reply, Search, X } from "lucide-react";
import { apiRequest } from "./api";
import { Conversation, staffBase, staffLabel, type StaffSender, useChatEvents } from "./SupportChat";
import "./customer-messages.css";

type Contact = StaffSender & { customer_code: string; name: string; preview: string; pending: boolean; sent_at: string };
type InboxPage = { items: Contact[]; pending: number; total: number };
const pageSize = 30;
const narrow = "(max-width: 760px)";
const date = new Intl.DateTimeFormat("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric", timeZone: "Asia/Ho_Chi_Minh" });
const clock = new Intl.DateTimeFormat("vi-VN", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Ho_Chi_Minh" });

// Keep a single subscription alive while staff use other modules.
export function useStaffChat(enabled: boolean, active: boolean) {
  const events = useChatEvents(enabled ? "/api/v1/chat/events" : "");
  const [pending, setPending] = useState(0);
  useEffect(() => {
    if (!enabled) { setPending(0); return; }
    if (active || !events.revision) return;
    const controller = new AbortController();
    apiRequest<InboxPage>(staffBase + "?limit=1", { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setPending(data.pending); })
      .catch(() => { /* Preserve the last count until the next sync. */ });
    return () => controller.abort();
  }, [enabled, active, events.revision]);
  return { ...events, pending, setPending };
}

function Avatar({ name }: { name: string }) {
  const parts = name.trim().split(/\s+/);
  const initials = (parts.length > 1 ? parts[0][0] : "") + (parts[parts.length - 1][0] || "");
  return <span className="inbox-avatar" aria-hidden="true">{initials.toUpperCase()}</span>;
}

export function CustomerMessagesPage({ chat }: { chat: ReturnType<typeof useStaffChat> }) {
  const { revision, connected, pending, setPending, sync } = chat;
  const [search, setSearch] = useState("");
  const [pendingOnly, setPendingOnly] = useState(false);
  const [offset, setOffset] = useState(0);
  const [result, setResult] = useState<InboxPage>();
  const [selected, setSelected] = useState<Contact | null>(null);
  const [error, setError] = useState("");
  const drafts = useRef(new Map<string, string>());
  const query = new URLSearchParams({
    pending: String(pendingOnly), keyword: search.trim(), limit: String(pageSize), offset: String(offset),
  }).toString();

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      try {
        const data = await apiRequest<InboxPage>(staffBase + "?" + query, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setError("");
        setPending(data.pending);
        if (offset && data.items.length === 0) { setOffset(0); return; }
        setResult(data);
        // Reordering the list on a live update must never switch the reply recipient.
        if (!window.matchMedia(narrow).matches) setSelected(previous => previous ?? data.items[0] ?? null);
      } catch (reason) {
        if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Không tải được hộp thư.");
      }
    }, search.trim() ? 200 : 0);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [query, revision, offset, search, setPending]);

  function changeList(nextOffset: number) {
    setOffset(nextOffset);
    setSelected(null);
    setResult(undefined);
    setError("");
  }

  const current = result?.items.find(c => c.customer_code === selected?.customer_code) ?? selected;
  const today = date.format(new Date());
  return <section className="customer-messages" aria-labelledby="inbox-title">
    <div className="inbox-heading">
      <h1 className="topbar-page-title" id="inbox-title">Tin nhắn khách hàng</h1>
      <div className={connected ? "inbox-state connected" : "inbox-state"}>
        {connected ? "Đã kết nối" : "Đang kết nối…"}
      </div>
      <button type="button" className="secondary-button" title="Làm mới hộp thư" aria-label="Làm mới hộp thư" onClick={sync}>
        <RefreshCw size={16}/><span>Làm mới</span>
      </button>
    </div>
    <div className={"inbox-layout" + (current ? " has-selection" : "")}>
      <div className="inbox-list">
        <div className="inbox-tools">
          <label className="inbox-search">
            <Search size={17}/>
            <input type="search" aria-label="Tìm tên hoặc mã khách hàng" placeholder="Tìm tên hoặc mã khách hàng"
              maxLength={150} value={search} onChange={e => { setSearch(e.target.value); changeList(0); }}/>
            {search && <button type="button" aria-label="Xóa tìm kiếm khách hàng" onClick={() => { setSearch(""); changeList(0); }}>
              <X size={16}/>
            </button>}
          </label>
          <div className="inbox-filters">
            <button type="button" aria-pressed={!pendingOnly} onClick={() => {
              if (pendingOnly) { setPendingOnly(false); changeList(0); }
            }}>Tất cả</button>
            <button type="button" aria-pressed={pendingOnly} onClick={() => {
              if (!pendingOnly) { setPendingOnly(true); changeList(0); }
            }}>Chờ trả lời <b>{pending}</b></button>
          </div>
        </div>
        <div className="inbox-contacts" role="region" aria-label="Danh sách hội thoại" key={query}>
          {error ? <div className="inbox-empty" role="alert">{error}<button type="button" onClick={sync}>Thử lại</button></div>
            : !result ? <div className="inbox-empty">Đang tải hộp thư…</div>
            : !result.items.length ? <div className="inbox-empty"><Inbox size={32}/>
              {search.trim() ? "Không tìm thấy khách hàng." : pendingOnly ? "Đã trả lời tất cả khách hàng." : "Chưa có cuộc trò chuyện nào."}
            </div>
            : result.items.map(contact => {
              const sent = new Date(contact.sent_at);
              const day = date.format(sent);
              return <button type="button" key={contact.customer_code} className="inbox-contact"
                aria-current={current?.customer_code === contact.customer_code} onClick={() => setSelected(contact)}>
                <Avatar name={contact.name}/>
                <span className="inbox-summary">
                  <span className="inbox-row"><strong>{contact.name}</strong>
                    <time dateTime={contact.sent_at}>{day === today ? clock.format(sent) : day}</time>
                  </span>
                  <span className="inbox-preview">{contact.preview}</span>
                  <span className="inbox-row"><small>{contact.customer_code}</small>
                    {contact.pending ? <b>Chờ trả lời</b> :
                      <span className="inbox-author" title={staffLabel(contact)}>
                        <Reply size={13} aria-label="Đã trả lời"/>
                        <small>{contact.employee_name?.trim() || contact.employee_code || "Nhân viên"}</small>
                      </span>}
                  </span>
                </span>
              </button>;
            })}
        </div>
        {result && result.total > 0 && <div className="inbox-pages">
          <span>{offset + 1}–{offset + result.items.length} / {result.total} hội thoại</span>
          <button type="button" aria-label="Trang hội thoại trước" disabled={!offset} onClick={() => changeList(offset - pageSize)}><ChevronLeft size={18}/></button>
          <button type="button" aria-label="Trang hội thoại sau" disabled={offset + pageSize >= result.total} onClick={() => changeList(offset + pageSize)}><ChevronRight size={18}/></button>
        </div>}
      </div>
      <section className="inbox-thread chat-panel" aria-label="Nội dung hội thoại">
        {!current ? <div className="inbox-empty"><MessagesSquare size={38}/>Chọn một khách hàng để xem tin nhắn.</div> : <>
          <div className="inbox-recipient">
            <button type="button" aria-label="Quay lại hộp thư" onClick={() => setSelected(null)}><ArrowLeft size={20}/></button>
            <Avatar name={current.name}/>
            <div><h2>{current.name}</h2><small>{current.customer_code}</small></div>
          </div>
          <Conversation key={current.customer_code} api={apiRequest} code={current.customer_code} staff open
            drafts={drafts.current} revision={revision} onSent={connected ? undefined : sync}/>
        </>}
      </section>
    </div>
  </section>;
}
