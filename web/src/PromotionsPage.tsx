import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { AlertCircle, LoaderCircle, Pencil, Plus, RefreshCw, Search, Ban, X } from "lucide-react";
import { apiRequest } from "./api";
import { useLatestRequest } from "./useLatestRequest";
import { usePersistentState } from "./usePersistentState";

type Promotion = {
  makm: string;
  tenkm: string;
  tylegiam: number | string;
  ngaybd: string;
  ngaykt: string;
  is_deleted: boolean;
  trangthai: string;
};
type PromotionPermissions = { can_manage: boolean };
type PromotionResponse = { items: Promotion[]; permissions: PromotionPermissions };
type Direction = "asc" | "desc";
type SortKey = "makm" | "tenkm" | "tylegiam" | "ngaybd" | "ngaykt" | "trangthai";

function compare(a: unknown, b: unknown): number {
  if (a == null || a === "") return b == null || b === "" ? 0 : 1;
  if (b == null || b === "") return -1;
  const left = String(a);
  const right = String(b);
  if (/^-?\d+(?:\.\d+)?$/.test(left) && /^-?\d+(?:\.\d+)?$/.test(right)) return Number(left) - Number(right);
  return new Intl.Collator("vi", { numeric: true, sensitivity: "base" }).compare(left, right);
}

function formatRate(value: number | string): string {
  return Number(value).toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + "%";
}

function formatDateTime(value: string): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

function SortHead({ label, active, direction, onClick }: {
  label: string; active: boolean; direction: Direction; onClick: () => void;
}) {
  return <button type="button" className="table-sort-button" onClick={onClick}>
    {label}<span aria-hidden="true">{active ? (direction === "asc" ? "↑" : "↓") : "↕"}</span>
  </button>;
}

function Modal({ title, children, onClose }: { title: string; children: React.ReactNode; onClose: () => void }) {
  return <div className="modal-backdrop" onMouseDown={event => { if (event.target === event.currentTarget) onClose(); }}>
    <section className="business-modal" role="dialog" aria-modal="true" aria-label={title}>
      <header className="modal-header"><h2>{title}</h2><button className="icon-button" onClick={onClose} aria-label="Đóng"><X size={18}/></button></header>
      {children}
    </section>
  </div>;
}

function PromotionForm({ code, onClose, onSaved }: { code: string; onClose: () => void; onSaved: () => void }) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [name, setName] = useState("");
  const [rate, setRate] = useState("0");
  const now = new Date();
  const defaultStart = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  const defaultEndDate = new Date(now.getTime() + 30 * 86400000);
  const defaultEnd = new Date(defaultEndDate.getTime() - defaultEndDate.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  const [startAt, setStartAt] = useState(defaultStart);
  const [endAt, setEndAt] = useState(defaultEnd);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cleanName = name.trim();
    const numericRate = Number(rate);
    if (!cleanName) { setError("Vui lòng nhập tên chương trình."); return; }
    if (!Number.isFinite(numericRate) || numericRate < 0 || numericRate > 100 || !/^\d+(?:\.\d{1,2})?$/.test(rate)) {
      setError("Tỷ lệ giảm phải từ 0 đến 100%, tối đa 2 chữ số thập phân."); return;
    }
    if (!startAt || !endAt || new Date(endAt) <= new Date(startAt)) {
      setError("Thời gian kết thúc phải sau thời gian bắt đầu."); return;
    }
    setSaving(true); setError("");
    try {
      await apiRequest("/api/v1/promotions", {
        method: "POST",
        body: JSON.stringify({ name: cleanName, discount_rate: numericRate.toFixed(2), start_at: startAt, end_at: endAt }),
      });
      onSaved();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể tạo chương trình khuyến mãi.");
    } finally { setSaving(false); }
  }

  return <Modal title="Thêm chương trình khuyến mãi" onClose={onClose}>
    <form className="business-form" onSubmit={submit}>
      <label>Mã khuyến mãi<input value={code || "Tự động khi lưu"} readOnly/></label>
      <label>Tên chương trình *<input value={name} onChange={event => setName(event.target.value)} maxLength={100} required autoFocus/></label>
      <label>Tỷ lệ giảm (%) *<input type="number" min="0" max="100" step="0.01" value={rate} onChange={event => setRate(event.target.value)} required/></label>
      <label>Thời gian bắt đầu *<input type="datetime-local" value={startAt} onChange={event => setStartAt(event.target.value)} required/></label>
      <label>Thời gian kết thúc *<input type="datetime-local" value={endAt} onChange={event => setEndAt(event.target.value)} required/></label>
      <p className="supplier-filter">Tỷ lệ giảm và thời hạn được cố định sau khi tạo. Sau này chỉ có thể đổi tên hoặc ngừng áp dụng chương trình.</p>
      {error && <div className="business-error" role="alert"><AlertCircle size={15}/>{error}</div>}
      <div className="modal-actions">
        <button type="button" className="secondary-button" onClick={onClose}>Hủy</button>
        <button className="primary-button" disabled={saving}>{saving ? "Đang lưu..." : "Tạo khuyến mãi"}</button>
      </div>
    </form>
  </Modal>;
}

function RenamePromotion({ promotion, onClose, onSaved }: { promotion: Promotion; onClose: () => void; onSaved: () => void }) {
  const [name, setName] = useState(promotion.tenkm);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!name.trim()) { setError("Tên chương trình không được để trống."); return; }
    setSaving(true); setError("");
    try {
      await apiRequest("/api/v1/promotions/" + encodeURIComponent(promotion.makm) + "/name", {
        method: "PATCH", body: JSON.stringify({ name: name.trim() }),
      });
      onSaved();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể đổi tên khuyến mãi.");
    } finally { setSaving(false); }
  }
  return <Modal title={"Đổi tên " + promotion.makm} onClose={onClose}>
    <form className="business-form" onSubmit={submit}>
      <label>Tên chương trình *<input value={name} onChange={event => setName(event.target.value)} maxLength={100} required autoFocus/></label>
      <label>Tỷ lệ giảm<input value={formatRate(promotion.tylegiam)} readOnly/></label>
      <label>Thời gian áp dụng<input value={formatDateTime(promotion.ngaybd) + " – " + formatDateTime(promotion.ngaykt)} readOnly/></label>
      <p className="muted">Chỉ đổi tên. Tỷ lệ giảm và thời hạn áp dụng không thay đổi.</p>
      {error && <div className="business-error"><AlertCircle size={15}/>{error}</div>}
      <div className="modal-actions">
        <button type="button" className="secondary-button" onClick={onClose}>Hủy</button>
        <button className="primary-button" disabled={saving}>{saving ? "Đang lưu..." : "Lưu tên mới"}</button>
      </div>
    </form>
  </Modal>;
}

function PromotionDetail({ promotion, canManage, error, onClose, onRename, onDeactivate }: {
  promotion: Promotion; canManage: boolean; error: string; onClose: () => void; onRename: () => void; onDeactivate: () => void;
}) {
  const fields: Array<[string, string]> = [
    ["Mã khuyến mãi", promotion.makm],
    ["Tên chương trình", promotion.tenkm],
    ["Tỷ lệ giảm", formatRate(promotion.tylegiam)],
    ["Bắt đầu", formatDateTime(promotion.ngaybd)],
    ["Kết thúc", formatDateTime(promotion.ngaykt)],
    ["Trạng thái", promotion.trangthai],
  ];
  return <Modal title="Chi tiết chương trình khuyến mãi" onClose={onClose}>
    <div className="detail-content">
      {error&&<div className="business-error" role="alert"><AlertCircle size={15}/>{error}</div>}
      <div className="detail-grid">
        {fields.map(([label, value]) => <div className="detail-field" key={label}><span>{label}</span><strong>{value}</strong></div>)}
      </div>
      <div className="modal-actions">
        {canManage && !promotion.is_deleted && <>
          <button className="secondary-button" onClick={onRename}><Pencil size={15}/>Đổi tên</button>
          <button className="danger-button" onClick={onDeactivate}><Ban size={15}/>Ngừng áp dụng</button>
        </>}
        <button className="secondary-button" onClick={onClose}>Đóng</button>
      </div>
    </div>
  </Modal>;
}

export function PromotionsPage() {
  const [items, setItems] = useState<Promotion[]>([]);
  const [canManage, setCanManage] = useState(false);
  const [keyword, setKeyword] = usePersistentState("bookhub.pageState.promotions.keyword", "");
  const [showInactive, setShowInactive] = usePersistentState("bookhub.pageState.promotions.showInactive", false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [codePreview, setCodePreview] = useState("");
  const [creating, setCreating] = useState(false);
  const [viewing, setViewing] = useState<Promotion | null>(null);
  const [renaming, setRenaming] = useState<Promotion | null>(null);
  const [sortKey, setSortKey] = usePersistentState<SortKey>("bookhub.pageState.promotions.sortKey", "ngaybd");
  const [direction, setDirection] = usePersistentState<Direction>("bookhub.pageState.promotions.direction", "desc");

  const sorted = useMemo(
    () => [...items].sort((a, b) => compare(a[sortKey], b[sortKey]) * (direction === "asc" ? 1 : -1)),
    [items, sortKey, direction],
  );

  const beginRequest = useLatestRequest();
  const load = useCallback(async (term: string, includeInactive: boolean) => {
    const signal = beginRequest();
    setLoading(true); setError("");
    try {
      const result = await apiRequest<PromotionResponse>(
        "/api/v1/promotions?keyword=" + encodeURIComponent(term) + "&show_inactive=" + String(includeInactive),
        { signal },
      );
      if (signal.aborted) return;
      setItems(result.items);
      setCanManage(result.permissions.can_manage);
    } catch (reason) {
      if (!signal.aborted) setError(reason instanceof Error ? reason.message : "Không thể tải danh sách khuyến mãi.");
    } finally { if (!signal.aborted) setLoading(false); }
  }, [beginRequest]);

  useEffect(() => { void load(keyword.trim(), showInactive); }, [load]);

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void load(keyword.trim(), showInactive);
  }

  async function addPromotion() {
    setError(""); setNotice("");
    try {
      const result = await apiRequest<{ code: string }>("/api/v1/promotions/next-code");
      setCodePreview(result.code);
    } catch (reason) {
      setCodePreview("");
      setError(reason instanceof Error ? reason.message : "Mã sẽ được tạo tự động khi lưu.");
      return;
    }
    setCreating(true);
  }

  async function openDetail(code: string) {
    setError("");
    try {
      const result = await apiRequest<{ item: Promotion }>("/api/v1/promotions/" + encodeURIComponent(code));
      setViewing(result.item);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể tải chi tiết khuyến mãi.");
    }
  }

  async function deactivate(promotion: Promotion) {
    if (!window.confirm("Ngừng áp dụng chương trình " + promotion.tenkm + " (" + promotion.makm + ")? Các hóa đơn cũ vẫn được giữ nguyên.")) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await apiRequest("/api/v1/promotions/" + encodeURIComponent(promotion.makm) + "/status", {
        method: "PATCH", body: JSON.stringify({ inactive: true }),
      });
      setViewing(null);
      setNotice("Đã ngừng áp dụng chương trình " + promotion.makm + ".");
      await load(keyword.trim(), showInactive);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể ngừng áp dụng khuyến mãi.");
    } finally { setBusy(false); }
  }

  function changeSort(key: SortKey) {
    if (sortKey === key) setDirection(old => old === "asc" ? "desc" : "asc");
    else { setSortKey(key); setDirection("asc"); }
  }

  return <section className="business-page">
    <div className="business-toolbar">
      <label className="muted promotion-inactive"><input type="checkbox" checked={showInactive} onChange={event => { setShowInactive(event.target.checked); void load(keyword.trim(), event.target.checked); }}/>Hiện cả khuyến mãi đã ngừng áp dụng</label>
      <div className="toolbar-actions">
        <button className="secondary-button" onClick={() => void load(keyword.trim(), showInactive)} disabled={loading}><RefreshCw size={15}/>Làm mới</button>
        {canManage && <button className="primary-button" onClick={() => void addPromotion()}><Plus size={16}/>Thêm khuyến mãi</button>}
      </div>
    </div>

    <form className="search-bar" onSubmit={search}>
      <div className="search-input-wrap"><Search size={16}/><input aria-label="Tìm khuyến mãi" maxLength={200} value={keyword} onChange={event => setKeyword(event.target.value)} placeholder="Tìm theo mã hoặc tên khuyến mãi..."/></div>
      <button className="secondary-button" type="submit">Tìm kiếm</button>
      <button type="button" className="text-button" onClick={() => {setKeyword("");void load("",showInactive);}}>Xóa tìm kiếm</button>
    </form>

    {notice && <div className="inline-notice" role="status">{notice}<button type="button" onClick={() => setNotice("")} aria-label="Đóng thông báo"><X size={14}/></button></div>}
    {error && <div className="business-error"><AlertCircle size={15}/>{error}</div>}

    <div className="table-card">
      <div className="table-footer promotion-count"><strong>Danh sách khuyến mãi</strong><span>{items.length} chương trình</span></div>
      <div className="table-scroll">
        <table className="data-table promotion-list-table">
          <thead><tr>
            <th><SortHead label="Mã khuyến mãi" active={sortKey === "makm"} direction={direction} onClick={() => changeSort("makm")}/></th>
            <th><SortHead label="Tên chương trình" active={sortKey === "tenkm"} direction={direction} onClick={() => changeSort("tenkm")}/></th>
            <th><SortHead label="Tỷ lệ giảm" active={sortKey === "tylegiam"} direction={direction} onClick={() => changeSort("tylegiam")}/></th>
            <th><SortHead label="Bắt đầu" active={sortKey === "ngaybd"} direction={direction} onClick={() => changeSort("ngaybd")}/></th>
            <th><SortHead label="Kết thúc" active={sortKey === "ngaykt"} direction={direction} onClick={() => changeSort("ngaykt")}/></th>
            <th><SortHead label="Trạng thái" active={sortKey === "trangthai"} direction={direction} onClick={() => changeSort("trangthai")}/></th>
          </tr></thead>
          <tbody>
            {loading ? <tr><td colSpan={6} className="empty-cell"><LoaderCircle size={16}/> Đang tải dữ liệu...</td></tr>
              : sorted.length === 0 ? <tr><td colSpan={6} className="empty-cell">Không có chương trình khuyến mãi phù hợp.</td></tr>
              : sorted.map(item => <tr key={item.makm} onClick={() => void openDetail(item.makm)} className="interactive-row">
                <td><button className="table-link" onClick={event => { event.stopPropagation(); void openDetail(item.makm); }}>{item.makm}</button></td><td>{item.tenkm}</td><td>{formatRate(item.tylegiam)}</td>
                <td>{formatDateTime(item.ngaybd)}</td><td>{formatDateTime(item.ngaykt)}</td>
                <td><span className={"supplier-status " + (item.is_deleted ? "supplier-status-inactive" : "supplier-status-active")}>{item.trangthai}</span></td>
              </tr>)}
          </tbody>
        </table>
      </div>
      <p className="muted promotion-policy-note">Tỷ lệ giảm và thời hạn được cố định sau khi tạo. Có thể đổi tên hoặc ngừng áp dụng; dữ liệu hóa đơn cũ không bị thay đổi.</p>
    </div>

    {creating && <PromotionForm code={codePreview} onClose={() => setCreating(false)} onSaved={() => { setCreating(false); setNotice("Đã tạo chương trình khuyến mãi."); void load(keyword.trim(), showInactive); }}/>}
    {renaming && <RenamePromotion promotion={renaming} onClose={() => setRenaming(null)} onSaved={() => { setRenaming(null); setViewing(null); setNotice("Đã đổi tên chương trình khuyến mãi."); void load(keyword.trim(), showInactive); }}/>}
    {viewing && <PromotionDetail promotion={viewing} canManage={canManage && !busy} error={error} onClose={() => setViewing(null)} onRename={() => { setRenaming(viewing); setViewing(null); }} onDeactivate={() => void deactivate(viewing)}/>}
  </section>;
}
