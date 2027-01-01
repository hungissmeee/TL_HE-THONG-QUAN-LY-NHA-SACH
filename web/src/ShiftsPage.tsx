import { pollReport, refreshHeaders } from "./reportUpdates";
import { MoneyInput } from "./MoneyInput";
import { Pagination, usePagedRows } from "./Pagination";
import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, CalendarClock, CheckCircle2, Clock3, LoaderCircle, Plus, RefreshCw, Search, Trash2, Users, X } from "lucide-react";
import { ModalBackdrop } from "./ModalDialog";
import { apiRequest, type User } from "./api";
import { usePersistentState } from "./usePersistentState";
import { TimeInput } from "./TimeInput";
import { formatVietnamDateTime, datePresets, quarters, type DatePreset, dateRange, useVietnamToday } from "./vietnamDates";

type Direction = "asc" | "desc";
type ManagerSortKey = "maca" | "ngaylam" | "soca" | "tgmo" | "tgdong" | "so_nhan_vien" | "tien_dau_ca" | "tien_cuoi_ca" | "trang_thai";

type CurrentShift = {
  maca: number; soca: number; ngaylam: string; tgmo: string; tgdong: string;
  so_nhan_vien: number; is_registered: boolean; tien_cuoi_ca: number | string | null;
};
type EmployeeShift = CurrentShift & { is_ended: boolean };
type EmployeeShiftsResponse = {
  server_time: string; items: EmployeeShift[];
  permissions: { can_register: boolean; can_record_closing_cash: boolean };
  accountant_view: boolean;
};
type ManagerSummary = {
  server_time: string; active_shifts: number; active_employees: number; today_shifts: number;
};
type ManagerShift = {
  maca: number; ngaylam: string; soca: number; tgmo: string; tgdong: string;
  so_nhan_vien: number; tien_dau_ca: number | string | null; tien_cuoi_ca: number | string | null; trang_thai: string;
};
type ShiftDetail = ManagerShift & { is_registered: boolean };
type RosterEmployee = { manv: string; tennv: string; vaitro: string; sdt: string | null };

// Preserve the period codes used by the shift API and saved browser filters.
type ShiftPeriod = Exclude<DatePreset, "last_7_days" | "last_30_days"> | "7days" | "30days";
const periods = datePresets.map(({value,label}) => ({
  value: value === "last_7_days" ? "7days" : value === "last_30_days" ? "30days" : value,
  label,
}));

function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const parsed = String(value).slice(0, 10).split("-");
  if (parsed.length !== 3) return String(value);
  return parsed[2] + "/" + parsed[1] + "/" + parsed[0];
}
function formatTime(value: string | null | undefined): string {
  return value ? String(value).slice(0, 5) : "—";
}
function money(value: number | string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "Chưa ghi";
  return Number(value).toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
function compare(a: unknown, b: unknown): number {
  if (a == null || a === "") return b == null || b === "" ? 0 : 1;
  if (b == null || b === "") return -1;
  const left = String(a); const right = String(b);
  if (/^-?\d+(?:\.\d+)?$/.test(left) && /^-?\d+(?:\.\d+)?$/.test(right)) return Number(left) - Number(right);
  return new Intl.Collator("vi", { numeric: true, sensitivity: "base" }).compare(left, right);
}
function Modal({ title, children, onClose, wide = false }: {
  title: string; children: React.ReactNode; onClose: () => void; wide?: boolean;
}) {
  return <ModalBackdrop onDismiss={onClose}>
    <section className={"business-modal " + (wide ? "business-modal-wide" : "")} role="dialog" aria-modal="true" aria-label={title}>
      <header className="modal-header"><h2>{title}</h2><button className="icon-button" onClick={onClose} aria-label="Đóng"><X size={18}/></button></header>
      {children}
    </section>
  </ModalBackdrop>;
}
function ErrorText({ message }: { message: string }) {
  return message ? <div className="business-error" role="alert"><AlertCircle size={15}/>{message}</div> : null;
}
function SortHead({ label, active, direction, onClick }: {
  label: string; active: boolean; direction: Direction; onClick: () => void;
}) {
  return <button type="button" className="table-sort-button" onClick={onClick}>
    {label}<span aria-hidden="true">{active ? (direction === "asc" ? "↑" : "↓") : "↕"}</span>
  </button>;
}
function ShiftStatus({ value }: { value: string }) {
  const style = value === "Đang diễn ra" ? "shift-status-live" : value === "Sắp bắt đầu" ? "shift-status-upcoming" : "shift-status-ended";
  return <span className={"shift-status " + style}>{value}</span>;
}

function CreateShift({ onClose, onSaved }: { onClose: () => void; onSaved: (message: string) => void }) {
  const [next, setNext] = useState<number | null>(null);
  const today = useVietnamToday();
  const [workDate, setWorkDate] = useState(today);
  const [startTime, setStartTime] = useState("07:00");
  const [endTime, setEndTime] = useState("12:00");
  const [openingCash, setOpeningCash] = useState("0");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    setNext(null);
    if (!workDate) return;
    const controller = new AbortController();
    void apiRequest<{soca: number}>("/api/v1/shifts/manager/next?work_date=" + workDate, { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) setNext(result.soca); })
      .catch(() => { /* The server still assigns the number when saving. */ });
    return () => controller.abort();
  }, [workDate]);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cash = Number(openingCash);
    if (!Number.isFinite(cash) || cash < 0 || !/^\d+(?:\.\d{1,2})?$/.test(openingCash.trim())) {
      setError("Tiền đầu ca phải là số không âm, tối đa 2 chữ số thập phân."); return;
    }
    if (!workDate) { setError("Vui lòng chọn ngày làm."); return; }
    if (!startTime || !endTime || startTime === endTime) {
      setError("Giờ bắt đầu và giờ kết thúc phải hợp lệ và không được trùng nhau."); return;
    }
    setSaving(true); setError("");
    try {
      const result = await apiRequest<{ maca: number; soca: number }>("/api/v1/shifts/manager", {
        method: "POST",
        body: JSON.stringify({
          work_date: workDate,
          opening_cash: cash.toFixed(2), start_time: startTime, end_time: endTime,
        }),
      });
      onSaved("Đã tạo ca " + result.soca + " ngày " + formatDate(workDate) + " (mã ca " + result.maca + ").");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể tạo ca làm việc.");
    } finally { setSaving(false); }
  }
  return <Modal title="Tạo ca làm việc" onClose={onClose}>
    <form className="business-form" onSubmit={submit}>
      <label>Ngày làm *
        <input type="date" min={today} value={workDate} onChange={event => setWorkDate(event.target.value)}/>
      </label>
      <div className="inline-notice" aria-live="polite">
        {next ? "Dự kiến ca " + next : "Tự động đánh số khi lưu"} · Mỗi ngày bắt đầu từ ca 1.
      </div>
      <TimeInput label="Giờ bắt đầu" showLabel value={startTime} onChange={setStartTime}/>
      <TimeInput label="Giờ kết thúc" showLabel value={endTime} onChange={setEndTime}/>
      <label>Tiền đầu ca (VNĐ) *
        <MoneyInput value={openingCash} onChange={setOpeningCash} required/>
      </label>
      <p className="muted">Giờ kết thúc sớm hơn giờ bắt đầu được tính sang hôm sau. Ca mới có thể bắt đầu đúng lúc ca trước kết thúc.</p>
      <ErrorText message={error}/>
      <div className="modal-actions">
        <button type="button" className="secondary-button" onClick={onClose}>Hủy</button>
        <button type="submit" className="primary-button" disabled={saving}>{saving ? "Đang tạo..." : "Tạo ca"}</button>
      </div>
    </form>
  </Modal>;
}

function ClosingCash({ shift, onClose, onSaved }: {
  shift: ShiftDetail; onClose: () => void; onSaved: (message: string) => void;
}) {
  const [amount, setAmount] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving) return;
    const cash = Number(amount);
    if (!amount.trim() || !Number.isFinite(cash) || cash < 0 || !/^\d+(?:\.\d{1,2})?$/.test(amount.trim())) {
      setError("Tiền cuối ca phải là số không âm, tối đa 2 chữ số thập phân."); return;
    }
    if (!window.confirm("Xác nhận ghi tiền cuối ca " + shift.maca + " là " + money(cash) + " VNĐ? Mỗi ca chỉ được ghi một lần.")) return;
    setSaving(true); setError("");
    try {
      await apiRequest("/api/v1/shifts/" + shift.maca + "/closing-cash", {
        method: "POST", body: JSON.stringify({ closing_cash: cash.toFixed(2) }),
      });
      onSaved("Đã ghi tiền cuối ca " + shift.maca + ": " + money(cash) + " VNĐ.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể ghi tiền cuối ca.");
    } finally { setSaving(false); }
  }
  return <Modal title={"Ghi tiền cuối ca " + shift.maca} onClose={onClose}>
    <form className="business-form" onSubmit={submit}>
      <div className="inline-notice">Ca {shift.soca} · {formatDate(shift.ngaylam)} · {formatTime(shift.tgmo)} – {formatTime(shift.tgdong)}</div>
      <label>Tổng tiền mặt cuối ca (VNĐ) *
        <MoneyInput autoFocus value={amount} onChange={setAmount} placeholder="Nhập tổng tiền mặt" required/>
      </label>
      <p className="muted">Số tiền được ghi cho toàn bộ ca, không phải riêng một nhân viên. Sau khi lưu sẽ không thể ghi lại ca này.</p>
      <ErrorText message={error}/>
      <div className="modal-actions">
        <button type="button" className="secondary-button" onClick={onClose}>Hủy</button>
        <button type="submit" className="primary-button" disabled={saving}>{saving ? "Đang ghi..." : "Xác nhận chốt ca"}</button>
      </div>
    </form>
  </Modal>;
}

function RegisterShiftButton({ shift, busy, onRegister }: {
  shift: ShiftDetail; busy: boolean; onRegister: () => void;
}) {
  if (shift.trang_thai !== "Đang diễn ra" || shift.is_registered || shift.tien_cuoi_ca != null) return null;
  return <button type="button" className="primary-button shift-register" onClick={onRegister} disabled={busy}>
    <CheckCircle2 size={15}/>{busy ? "Đang đăng ký..." : "Đăng ký ca"}
  </button>;
}

function EmployeeShiftDetail({ shift, canClose, busy, error, onClose, onRegister, onClosingCash }: {
  shift: ShiftDetail; canClose: boolean; busy: boolean; error: string; onClose: () => void;
  onRegister: () => void; onClosingCash: () => void;
}) {
  return <Modal title={"Chi tiết ca làm việc " + shift.maca} onClose={onClose}>
    <div className="detail-content">
      <ErrorText message={error}/>
      <div className="detail-grid">
        <div className="detail-field"><span>Mã ca</span><strong>{shift.maca}</strong></div>
        <div className="detail-field"><span>Ca</span><strong>Ca {shift.soca}</strong></div>
        <div className="detail-field"><span>Ngày làm</span><strong>{formatDate(shift.ngaylam)}</strong></div>
        <div className="detail-field"><span>Giờ làm</span><strong>{formatTime(shift.tgmo)} – {formatTime(shift.tgdong)}</strong></div>
        <div className="detail-field"><span>Số nhân viên</span><strong>{shift.so_nhan_vien}</strong></div>
        <div className="detail-field"><span>Trạng thái ca</span><strong><ShiftStatus value={shift.trang_thai}/></strong></div>
        {shift.is_registered !== undefined && <div className="detail-field"><span>Đăng ký</span><strong>{shift.is_registered ? "Đã đăng ký" : "Chưa đăng ký"}</strong></div>}
        <div className="detail-field"><span>Tiền cuối ca</span><strong>{money(shift.tien_cuoi_ca)}</strong></div>
      </div>
      <div className="modal-actions">
        <RegisterShiftButton shift={shift} busy={busy} onRegister={onRegister}/>
        {canClose && <button className="primary-button" onClick={onClosingCash}>Ghi tiền cuối ca</button>}
        <button className="secondary-button" onClick={onClose}>Đóng</button>
      </div>
    </div>
  </Modal>;
}

function ManagerShiftDetail({ shift, roster, isAdmin, busy, error, onClose, onRegister, onDelete, onClosingCash }: {
  shift: ShiftDetail; roster: RosterEmployee[]; isAdmin: boolean; error: string; onClose: () => void;
  busy: boolean; onRegister: () => void; onDelete: () => void; onClosingCash: () => void;
}) {
  const canDelete = shift.trang_thai === "Sắp bắt đầu";
  const canClose = shift.trang_thai === "Đã kết thúc" && shift.tien_cuoi_ca == null;
  return <Modal title={"Chi tiết ca " + shift.maca} onClose={onClose} wide>
    <div className="detail-content">
      <ErrorText message={error}/>
      <div className="detail-grid">
        <div className="detail-field"><span>Mã ca</span><strong>{shift.maca}</strong></div>
        <div className="detail-field"><span>Ca</span><strong>Ca {shift.soca}</strong></div>
        <div className="detail-field"><span>Ngày làm</span><strong>{formatDate(shift.ngaylam)}</strong></div>
        <div className="detail-field"><span>Giờ làm</span><strong>{formatTime(shift.tgmo)} – {formatTime(shift.tgdong)}</strong></div>
        <div className="detail-field"><span>Số nhân viên</span><strong>{shift.so_nhan_vien}</strong></div>
        <div className="detail-field"><span>Trạng thái</span><strong><ShiftStatus value={shift.trang_thai}/></strong></div>
        <div className="detail-field"><span>Tiền đầu ca</span><strong>{money(shift.tien_dau_ca)} đ</strong></div>
        <div className="detail-field"><span>Tiền cuối ca</span><strong>{money(shift.tien_cuoi_ca)}{shift.tien_cuoi_ca == null ? "" : " đ"}</strong></div>
        {!isAdmin && <div className="detail-field"><span>Đăng ký</span><strong>{shift.is_registered ? "Đã đăng ký" : "Chưa đăng ký"}</strong></div>}
      </div>
      <h3 className="shift-roster-heading">Nhân viên đăng ký ca ({roster.length})</h3>
      <div className="table-scroll">
        <table className="data-table shift-roster-table">
          <thead><tr><th>Mã nhân viên</th><th>Họ tên</th><th>Vai trò</th><th>Số điện thoại</th></tr></thead>
          <tbody>
            {roster.length === 0 ? <tr><td colSpan={4} className="empty-cell">Chưa có nhân viên đăng ký ca này.</td></tr>
              : roster.map(item => <tr key={item.manv}><td>{item.manv}</td><td>{item.tennv}</td><td>{item.vaitro}</td><td>{item.sdt || "—"}</td></tr>)}
          </tbody>
        </table>
      </div>
      <div className="modal-actions">
        {!isAdmin && <RegisterShiftButton shift={shift} busy={busy} onRegister={onRegister}/>}
        {canClose && <button className="primary-button" onClick={onClosingCash}>Ghi tiền cuối ca</button>}
        {canDelete && <button className="danger-button" onClick={onDelete}><Trash2 size={15}/>Xóa ca</button>}
        <button className="secondary-button" onClick={onClose}>Đóng</button>
      </div>
    </div>
  </Modal>;
}

function EmployeeShiftsPage({ user }: { user: User }) {
  const [canClose, setCanClose] = useState(false);
  const [items, setItems] = useState<EmployeeShift[]>([]);
  const [serverTime, setServerTime] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [selected, setSelected] = useState<EmployeeShift | null>(null);
  const [closing, setClosing] = useState<ShiftDetail | null>(null);
  const [busy, setBusy] = useState(false);

  const pages = usePagedRows(items, []);
  const pending = useRef<AbortController | null>(null);
  const load = useCallback(async (background = false) => {
    if (background && pending.current) return;
    pending.current?.abort();
    pending.current = null;
    const controller = new AbortController();
    pending.current = controller;
    const options = {signal:controller.signal, headers:background ? refreshHeaders : undefined};
    if (!background) { setLoading(true); setError(""); }
    try {
      const result = await apiRequest<EmployeeShiftsResponse>("/api/v1/shifts/my", options);
      if (controller.signal.aborted) return;
      setItems(result.items);
      setServerTime(result.server_time);
      setCanClose(result.permissions.can_record_closing_cash);
    } catch (reason) {
      if (controller.signal.aborted || background) return;
      setError(reason instanceof Error ? reason.message : "Không thể tải ca làm việc.");
    } finally {
      if (pending.current === controller) {
        pending.current = null;
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void load();
    const stop = pollReport(() => void load(true));
    return () => { stop(); pending.current?.abort(); };
  }, [load]);

  function detailFor(item: EmployeeShift): ShiftDetail {
    return {
      maca: item.maca, soca: item.soca, ngaylam: item.ngaylam, tgmo: item.tgmo, tgdong: item.tgdong,
      so_nhan_vien: item.so_nhan_vien, trang_thai: item.is_ended ? "Đã kết thúc" : "Đang diễn ra",
      tien_dau_ca: null, tien_cuoi_ca: item.tien_cuoi_ca, is_registered: item.is_registered,
    };
  }

  async function register(item: EmployeeShift) {
    if (!window.confirm("Đăng ký ca " + item.soca + " ngày " + formatDate(item.ngaylam) + "?")) return;
    setBusy(true); setError("");
    try {
      await apiRequest("/api/v1/shifts/" + item.maca + "/register", { method: "POST" });
      setSelected(null);
      setNotice("Đã đăng ký ca " + item.maca + ".");
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể đăng ký ca.");
    } finally { setBusy(false); }
  }

  function openClosing(item: EmployeeShift) {
    setSelected(null);
    setClosing(detailFor(item));
  }

  return <section className="business-page">
    <div className="shift-page-intro">
      <div><strong>Tài khoản: {user.employee_name || user.username} · {user.role}</strong><span>Cập nhật lúc {serverTime ? formatVietnamDateTime(serverTime) : "…"}</span></div>
      <button className="secondary-button" onClick={() => void load()} disabled={loading}><RefreshCw size={15}/>Làm mới</button>
    </div>
    <div className="inline-notice">
      {canClose
        ? "Bạn chỉ đăng ký ca đang diễn ra. Kế toán còn có thể xem ca đã kết thúc chưa ghi tiền cuối ca và ghi một lần."
        : "Chỉ hiển thị ca đang diễn ra tại thời điểm hiện tại. Bạn chỉ có thể đăng ký ca đang diễn ra."}
    </div>
    {notice && <div className="inline-notice" role="status">{notice}<button type="button" onClick={() => setNotice("")} aria-label="Đóng thông báo"><X size={14}/></button></div>}
    <ErrorText message={error}/>
    <div className="table-card">
      <div className="table-footer"><CalendarClock size={15}/> {loading ? "Đang tải ca..." : canClose ? "Ca đang diễn ra và ca chờ chốt tiền" : "Ca đang diễn ra"} · {items.length} ca</div>
      <Pagination {...pages.pagination}>
      <div className="table-scroll"><table className="data-table shift-overview-table">
        <thead><tr><th>Mã ca</th><th>Ca</th><th>Ngày làm</th><th>Giờ mở</th><th>Giờ đóng</th><th>Số nhân viên</th><th>Trạng thái ca</th><th>Đăng ký</th><th>Tiền cuối ca</th></tr></thead>
        <tbody>
          {loading ? <tr><td colSpan={9} className="empty-cell"><LoaderCircle size={16}/> Đang tải dữ liệu...</td></tr>
            : items.length === 0 ? <tr><td colSpan={9} className="empty-cell">Hiện không có ca phù hợp để hiển thị.</td></tr>
            : pages.visible.map(item => <tr key={item.maca} onClick={() => setSelected(item)} className="interactive-row">
              <td><button className="table-link" onClick={event => { event.stopPropagation(); setSelected(item); }}>{item.maca}</button></td><td>Ca {item.soca}</td><td>{formatDate(item.ngaylam)}</td>
              <td>{formatTime(item.tgmo)}</td><td>{formatTime(item.tgdong)}</td><td>{item.so_nhan_vien}</td>
              <td><ShiftStatus value={item.is_ended ? "Đã kết thúc" : "Đang diễn ra"}/></td>
              <td>{item.is_registered ? "Đã đăng ký" : "Chưa đăng ký"}</td><td>{money(item.tien_cuoi_ca)}</td>
            </tr>)}
        </tbody>
      </table></div>
      </Pagination>
    </div>
    {selected && <EmployeeShiftDetail shift={detailFor(selected)} busy={busy} error={error}
      canClose={canClose && selected.is_ended && selected.tien_cuoi_ca == null}
      onClose={() => setSelected(null)} onRegister={() => void register(selected)} onClosingCash={() => openClosing(selected)}/>}
    {closing && <ClosingCash shift={closing} onClose={() => setClosing(null)} onSaved={message => {
      setClosing(null); setNotice(message); void load();
    }}/>}
  </section>;
}

function ManagerShiftsPage({ isAdmin }: { isAdmin: boolean }) {
  const [summary, setSummary] = useState<ManagerSummary | null>(null);
  const [current, setCurrent] = useState<CurrentShift[]>([]);
  const [registering, setRegistering] = useState(false);
  const [history, setHistory] = useState<ManagerShift[]>([]);
  const businessDate = useVietnamToday();
  const [period, setPeriod] = usePersistentState<ShiftPeriod>("bookhub.pageState.managerShifts.period", "this_month");
  const [startDate, setStartDate] = usePersistentState("bookhub.pageState.managerShifts.startDate", businessDate.slice(0, 8) + "01");
  const [endDate, setEndDate] = usePersistentState("bookhub.pageState.managerShifts.endDate", businessDate);
  const [keyword, setKeyword] = usePersistentState("bookhub.pageState.managerShifts.keyword", "");
  const [query, setQuery] = usePersistentState("bookhub.pageState.managerShifts.query", "");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [creating, setCreating] = useState(false);
  const [detail, setDetail] = useState<ShiftDetail | null>(null);
  const [roster, setRoster] = useState<RosterEmployee[]>([]);
  const [closing, setClosing] = useState<ShiftDetail | null>(null);
  const [sortKey, setSortKey] = usePersistentState<ManagerSortKey>("bookhub.pageState.managerShifts.sortKey", "ngaylam");
  const [direction, setDirection] = usePersistentState<Direction>("bookhub.pageState.managerShifts.direction", "desc");

  const sortedHistory = useMemo(
    () => [...history].sort((a, b) => compare(a[sortKey], b[sortKey]) * (direction === "asc" ? 1 : -1)),
    [history, sortKey, direction],
  );

  const currentPages = usePagedRows(current, []);
  const historyPages = usePagedRows(sortedHistory, [query,period,startDate,endDate,sortKey,direction]);
  const pending = useRef<AbortController | null>(null);
  const load = useCallback(async (term: string, selectedPeriod: ShiftPeriod, from: string, to: string, background = false) => {
    if (background && pending.current) return;
    pending.current?.abort();
    pending.current = null;
    if (selectedPeriod.endsWith("_quarter") || quarters.some(q => q.value === selectedPeriod)) {
      [from, to] = dateRange(selectedPeriod, businessDate);
      selectedPeriod = "custom";
    }
    if (selectedPeriod === "custom" && (!from || !to || from > to)) {
      setLoading(false); setError("Ngày bắt đầu không được lớn hơn ngày kết thúc."); return;
    }
    const controller = new AbortController();
    pending.current = controller;
    const options = {signal:controller.signal, headers:background ? refreshHeaders : undefined};
    if (!background) { setLoading(true); setError(""); }
    try {
      const historyParams = new URLSearchParams({ period: selectedPeriod, keyword: term });
      if (selectedPeriod === "custom") {
        historyParams.set("start_date", from);
        historyParams.set("end_date", to);
      }
      const [nextSummary, nextCurrent, nextHistory] = await Promise.all([
        apiRequest<ManagerSummary>("/api/v1/shifts/manager/summary", options),
        apiRequest<{ items: CurrentShift[] }>("/api/v1/shifts/manager/current", options),
        apiRequest<{ items: ManagerShift[] }>("/api/v1/shifts/manager/history?" + historyParams.toString(), options),
      ]);
      if (controller.signal.aborted) return;
      setSummary(nextSummary); setCurrent(nextCurrent.items); setHistory(nextHistory.items);
    } catch (reason) {
      if (controller.signal.aborted || background) return;
      setError(reason instanceof Error ? reason.message : "Không thể tải dữ liệu ca làm việc.");
    } finally {
      if (pending.current === controller) {
        pending.current = null;
        setLoading(false);
      }
    }
  }, [businessDate]);

  useEffect(() => {
    void load(query, period, startDate, endDate);
    const stop = pollReport(() => void load(query, period, startDate, endDate, true));
    return () => { stop(); pending.current?.abort(); };
  }, [load, query, period, startDate, endDate]);

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const term = keyword.trim();
    setQuery(term);
  }

  async function openDetail(maca: number) {
    setError("");
    try {
      const [detailResult, rosterResult] = await Promise.all([
        apiRequest<{ item: ShiftDetail }>("/api/v1/shifts/manager/" + maca),
        apiRequest<{ items: RosterEmployee[] }>("/api/v1/shifts/manager/" + maca + "/roster"),
      ]);
      setDetail(detailResult.item); setRoster(rosterResult.items);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể tải chi tiết ca làm việc.");
    }
  }

  async function register(item: ShiftDetail) {
    if (registering || !window.confirm("Đăng ký ca " + item.soca + " ngày " + formatDate(item.ngaylam) + "?")) return;
    setRegistering(true); setError(""); setNotice("");
    try {
      await apiRequest("/api/v1/shifts/" + item.maca + "/register", { method: "POST" });
      setCurrent(rows => rows.map(row => row.maca === item.maca ? { ...row, is_registered: true } : row));
      setDetail(null);
      setNotice("Đã đăng ký ca " + item.soca + " ngày " + formatDate(item.ngaylam) + ".");
      await load(query, period, startDate, endDate);
    } catch (reason) {
      if ((reason as { status?: number })?.status === 409) {
        setDetail(null);
        await load(query, period, startDate, endDate);
      }
      setError(reason instanceof Error ? reason.message : "Không thể đăng ký ca.");
    } finally { setRegistering(false); }
  }

  async function deleteSelected() {
    if (!detail) return;
    if (!window.confirm("Xóa ca " + detail.maca + "? Chỉ có thể xóa ca chưa bắt đầu và chưa có hóa đơn liên kết. Các lượt đăng ký ca cũng sẽ bị xóa.")) return;
    setError("");
    try {
      await apiRequest("/api/v1/shifts/manager/" + detail.maca, { method: "DELETE" });
      const code = detail.maca;
      setDetail(null); setRoster([]);
      setNotice("Đã xóa ca " + code + ".");
      await load(query, period, startDate, endDate);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể xóa ca.");
    }
  }

  function changeSort(key: ManagerSortKey) {
    if (sortKey === key) setDirection(old => old === "asc" ? "desc" : "asc");
    else { setSortKey(key); setDirection("asc"); }
  }

  function refresh(message: string) {
    setCreating(false); setClosing(null); setDetail(null); setNotice(message);
    void load(query, period, startDate, endDate);
  }

  return <section className="business-page">
    <div className="business-toolbar">
      <div className="shift-page-intro">
        <div><strong>Quản lý lịch ca</strong><span>Cập nhật lúc {summary ? formatVietnamDateTime(summary.server_time) : "…"}</span></div>
      </div>
      <div className="toolbar-actions">
        <button className="secondary-button" onClick={() => void load(query, period, startDate, endDate)} disabled={loading}><RefreshCw size={15}/>Làm mới</button>
        <button className="primary-button" onClick={() => setCreating(true)}><Plus size={16}/>Thêm ca</button>
      </div>
    </div>
    {summary && <div className="shift-stat-grid">
      <div className="shift-stat-card"><Clock3 size={18}/><span>Ca đang diễn ra</span><strong>{summary.active_shifts}</strong></div>
      <div className="shift-stat-card"><Users size={18}/><span>Nhân viên đang làm</span><strong>{summary.active_employees}</strong></div>
      <div className="shift-stat-card"><CalendarClock size={18}/><span>Ca trong ngày</span><strong>{summary.today_shifts}</strong></div>
    </div>}
    {notice && <div className="inline-notice" role="status">{notice}<button onClick={() => setNotice("")} aria-label="Đóng thông báo"><X size={14}/></button></div>}
    <ErrorText message={error}/>

    <div className="table-card">
      <div className="table-footer"><Clock3 size={15}/> Các ca đang diễn ra ngay lúc này · {current.length} ca</div>
      <Pagination {...currentPages.pagination}>
      <div className="table-scroll"><table className="data-table shift-current-table">
        <thead><tr><th>Mã ca</th><th>Ngày làm</th><th>Ca</th><th>Giờ mở</th><th>Giờ đóng</th><th>Số nhân viên</th>{!isAdmin && <th>Đăng ký</th>}<th>Tiền cuối ca</th></tr></thead>
        <tbody>
          {loading && !summary ? <tr><td colSpan={isAdmin ? 7 : 8} className="empty-cell"><LoaderCircle size={16}/> Đang tải...</td></tr>
            : current.length === 0 ? <tr><td colSpan={isAdmin ? 7 : 8} className="empty-cell">Hiện không có ca nào đang diễn ra.</td></tr>
            : currentPages.visible.map(item => <tr key={item.maca} onClick={() => void openDetail(item.maca)} className="interactive-row">
              <td><button className="table-link" onClick={event => { event.stopPropagation(); void openDetail(item.maca); }}>{item.maca}</button></td>
              <td>{formatDate(item.ngaylam)}</td><td>Ca {item.soca}</td>
              <td>{formatTime(item.tgmo)}</td><td>{formatTime(item.tgdong)}</td>
              <td>{item.so_nhan_vien}</td>
              {!isAdmin && <td>{item.is_registered ? "Đã đăng ký" : "Chưa đăng ký"}</td>}
              <td>{money(item.tien_cuoi_ca)}</td>
            </tr>)}
        </tbody>
      </table></div>
      </Pagination>
    </div>

    <div className="table-card">
      <div className="table-footer"><CalendarClock size={15}/> Lịch làm việc và lịch sử ca · {history.length} ca</div>
      <form className="search-bar import-filter shift-history-filter" onSubmit={search}>
        <div className="search-input-wrap"><Search size={16}/><input value={keyword} onChange={event => setKeyword(event.target.value)} placeholder="Tìm mã ca, số ca, mã nhân viên hoặc tên nhân viên..."/></div>
        <label>Lọc nhanh
          <select value={period} onChange={event => setPeriod(event.target.value as ShiftPeriod)}>
            {periods.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
          </select>
        </label>
        {period === "custom" && <>
          <label>Từ ngày<input type="date" value={startDate} onChange={event => setStartDate(event.target.value)}/></label>
          <label>Đến ngày<input type="date" value={endDate} onChange={event => setEndDate(event.target.value)}/></label>
        </>}
        <button className="secondary-button" type="submit">Tìm kiếm</button>
        <button className="text-button" type="button" onClick={() => { setKeyword(""); setQuery(""); setPeriod("all"); void load("", "all", startDate, endDate); }}>Xóa lọc</button>
      </form>
      <Pagination {...historyPages.pagination}>
      <div className="table-scroll"><table className="data-table shift-history-table">
        <thead><tr>
          <th><SortHead label="Mã ca" active={sortKey === "maca"} direction={direction} onClick={() => changeSort("maca")}/></th>
          <th><SortHead label="Ngày làm" active={sortKey === "ngaylam"} direction={direction} onClick={() => changeSort("ngaylam")}/></th>
          <th><SortHead label="Ca" active={sortKey === "soca"} direction={direction} onClick={() => changeSort("soca")}/></th>
          <th><SortHead label="Giờ mở" active={sortKey === "tgmo"} direction={direction} onClick={() => changeSort("tgmo")}/></th>
          <th><SortHead label="Giờ đóng" active={sortKey === "tgdong"} direction={direction} onClick={() => changeSort("tgdong")}/></th>
          <th><SortHead label="Số nhân viên" active={sortKey === "so_nhan_vien"} direction={direction} onClick={() => changeSort("so_nhan_vien")}/></th>
          <th><SortHead label="Tiền đầu ca" active={sortKey === "tien_dau_ca"} direction={direction} onClick={() => changeSort("tien_dau_ca")}/></th>
          <th><SortHead label="Tiền cuối ca" active={sortKey === "tien_cuoi_ca"} direction={direction} onClick={() => changeSort("tien_cuoi_ca")}/></th>
          <th><SortHead label="Trạng thái" active={sortKey === "trang_thai"} direction={direction} onClick={() => changeSort("trang_thai")}/></th>
        </tr></thead>
        <tbody>
          {loading && history.length === 0 ? <tr><td colSpan={9} className="empty-cell"><LoaderCircle size={16}/> Đang tải...</td></tr>
            : sortedHistory.length === 0 ? <tr><td colSpan={9} className="empty-cell">Không có ca trong khoảng thời gian đã chọn.</td></tr>
            : historyPages.visible.map(item => <tr key={item.maca} onClick={() => void openDetail(item.maca)} className="interactive-row">
              <td><button type="button" className="table-link" onClick={event => { event.stopPropagation(); void openDetail(item.maca); }}>{item.maca}</button></td><td>{formatDate(item.ngaylam)}</td><td>Ca {item.soca}</td>
              <td>{formatTime(item.tgmo)}</td><td>{formatTime(item.tgdong)}</td><td>{item.so_nhan_vien}</td>
              <td>{money(item.tien_dau_ca)} đ</td>
              <td>{item.tien_cuoi_ca == null ? "Chưa ghi" : money(item.tien_cuoi_ca) + " đ"}</td>
              <td><ShiftStatus value={item.trang_thai}/></td>
            </tr>)}
        </tbody>
      </table></div>
      </Pagination>
    </div>

    {creating && <CreateShift onClose={() => setCreating(false)} onSaved={refresh}/>}
    {closing && <ClosingCash shift={closing} onClose={() => setClosing(null)} onSaved={refresh}/>}
    {detail && <ManagerShiftDetail shift={detail} roster={roster} isAdmin={isAdmin} busy={registering} onRegister={() => void register(detail)}
      error={error} onClose={() => { setDetail(null); setRoster([]); }} onDelete={() => void deleteSelected()}
      onClosingCash={() => { setClosing(detail); setDetail(null); }}/>}
  </section>;
}

export function ShiftsPage({ user }: { user: User }) {
  const manager = user.username.toLowerCase() === "admin" || user.role === "Quản lý";
  return manager ? <ManagerShiftsPage isAdmin={user.username.toLowerCase() === "admin"}/> : <EmployeeShiftsPage user={user}/>;
}
