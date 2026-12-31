import { Pagination, usePagedRows } from "./Pagination";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { AlertCircle, LoaderCircle, Lock, LockOpen, Plus, RefreshCw, Search, ShieldCheck, Users, X } from "lucide-react";
import { ModalBackdrop } from "./ModalDialog";
import { apiRequest } from "./api";
import { PasswordField } from "./PasswordField";
import { usePersistentState } from "./usePersistentState";

export type Employee = { manv: string; tennv: string; vaitro: string; sdt: string | null };
type EmployeeAccount = {
  manv: string; tennv: string; vaitro: string; sdt: string | null;
  account_exists: boolean; account_enabled: boolean;
};
type EmployeeListResponse = { items: Employee[]; permissions: { can_manage_accounts: boolean; can_create: boolean } };
type EmployeeDetailResponse = {
  item: Employee; account: EmployeeAccount | null;
  permissions: { can_manage_accounts: boolean; can_edit_profile: boolean };
};
type Direction = "asc" | "desc";
type SortKey = "manv" | "tennv" | "vaitro" | "sdt";

const roles = ["Quản lý", "Thu ngân", "Nhân viên kho", "Kế toán"] as const;
type EmployeeRole = typeof roles[number];

function validPhone(value: string) {
  const phone = value.trim();
  return !phone || (/^[0-9+(). -]+$/.test(phone) && /[0-9]/.test(phone));
}

function compare(a: unknown, b: unknown): number {
  if (a == null || a === "") return b == null || b === "" ? 0 : 1;
  if (b == null || b === "") return -1;
  return new Intl.Collator("vi", { numeric: true, sensitivity: "base" }).compare(String(a), String(b));
}

function Modal({ title, children, onClose }: { title: string; children: React.ReactNode; onClose: () => void }) {
  return <ModalBackdrop onDismiss={onClose}>
    <section className="business-modal" role="dialog" aria-modal="true" aria-label={title}>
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

function CreateEmployee({ code, onClose, onSaved }: {
  code: string; onClose: () => void; onSaved: (message: string) => void;
}) {
  const [name, setName] = useState("");
  const [role, setRole] = useState<EmployeeRole | "">("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!name.trim()) { setError("Vui lòng nhập họ tên nhân viên."); return; }
    if (!role) { setError("Vui lòng chọn vai trò nhân viên."); return; }
    if (!validPhone(phone)) { setError("Số điện thoại không hợp lệ."); return; }
    if (!password) { setError("Vui lòng nhập mật khẩu."); return; }
    if (password !== confirmPassword) { setError("Mật khẩu xác nhận không khớp."); return; }
    setSaving(true); setError("");
    try {
      const result = await apiRequest<{ manv: string }>("/api/v1/employees", {
        method: "POST",
        body: JSON.stringify({
          name: name.trim(), role, phone: phone.trim() || null,
          password, confirm_password: confirmPassword,
        }),
      });
      setPassword(""); setConfirmPassword("");
      onSaved("Đã tạo nhân viên " + result.manv + " và SQL Login tương ứng.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể tạo nhân viên.");
    } finally { setSaving(false); }
  }

  return <Modal title="Thêm nhân viên và tài khoản SQL" onClose={onClose}>
    <form className="business-form" onSubmit={submit}>
      <label>Mã nhân viên<input value={code || "Tự động khi lưu"} readOnly/></label>
      <label>Họ tên nhân viên *<input value={name} onChange={event => setName(event.target.value)} maxLength={100} required autoFocus/></label>
      <label>Vai trò *
        <select value={role} onChange={event => setRole(event.target.value as EmployeeRole | "")}>
          <option value="">-- Chọn vai trò --</option>
          {roles.map(item => <option key={item} value={item}>{item}</option>)}
        </select>
      </label>
      <label>Số điện thoại<input value={phone} onChange={event => setPhone(event.target.value)} maxLength={15} inputMode="tel"/></label>
      <PasswordField label="Mật khẩu SQL Login *" autoComplete="new-password" value={password} onChange={setPassword}/>
      <PasswordField label="Xác nhận mật khẩu *" autoComplete="new-password" value={confirmPassword} onChange={setConfirmPassword}/>
      <p className="muted">SQL Server sẽ tạo Login, Database User và cấp đúng một vai trò ứng dụng. Thông tin mật khẩu không được lưu vào hồ sơ nhân viên.</p>
      <ErrorText message={error}/>
      <div className="modal-actions">
        <button type="button" className="secondary-button" onClick={onClose}>Hủy</button>
        <button type="submit" className="primary-button" disabled={saving}>{saving ? "Đang tạo..." : "Tạo nhân viên"}</button>
      </div>
    </form>
  </Modal>;
}

function EmployeeDetail({ employee, onClose, onChanged, onProfileSaved }: {
  employee: EmployeeDetailResponse; onClose: () => void; onChanged: (message: string) => void;
  onProfileSaved: (item: Employee) => void;
}) {
  const { item, permissions } = employee;
  const account = permissions.can_manage_accounts ? employee.account : null;
  const isAdmin = item.manv.toLowerCase() === "admin";
  const canEdit = permissions.can_edit_profile && !isAdmin;
  const originalRole = account?.vaitro ?? item.vaitro;
  const [role, setRole] = useState(originalRole);
  const [name, setName] = useState(item.tennv);
  const [phone, setPhone] = useState(item.sdt ?? "");
  const [saving, setSaving] = useState<"profile" | "role" | "status" | null>(null);
  const [error, setError] = useState("");
  const path = "/api/v1/employees/" + encodeURIComponent(item.manv);
  const nameChanged = name.trim() !== item.tennv.trim();
  const phoneChanged = phone.trim() !== (item.sdt ?? "").trim();
  const profileChanged = nameChanged || phoneChanged;
  const roleChanged = role !== originalRole;

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canEdit || saving || !profileChanged) return;
    if (!name.trim()) { setError("Vui lòng nhập họ tên nhân viên."); return; }
    if (phoneChanged && !validPhone(phone)) { setError("Số điện thoại không hợp lệ."); return; }
    setSaving("profile"); setError("");
    try {
      const result = await apiRequest<{item: Employee}>(path + "/profile", {
        method: "PATCH",
        body: JSON.stringify({
          name: nameChanged ? name.trim() : undefined,
          phone: phoneChanged ? phone.trim() || null : undefined,
        }),
      });
      onProfileSaved(result.item);
      onChanged("Đã cập nhật thông tin nhân viên " + item.manv + ".");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể cập nhật hồ sơ nhân viên.");
    } finally { setSaving(null); }
  }

  async function changeRole(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!account || saving || !roleChanged || profileChanged) return;
    if (!window.confirm("Đổi vai trò của " + item.manv + " thành " + role + "? Quyền SQL Server sẽ được cập nhật.")) return;
    setSaving("role"); setError("");
    try {
      await apiRequest(path + "/role", { method: "PATCH", body: JSON.stringify({ role }) });
      onChanged("Đã cập nhật vai trò " + item.manv + " thành " + role + ".");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể thay đổi vai trò.");
    } finally { setSaving(null); }
  }

  async function toggleStatus() {
    if (!account || saving || roleChanged || profileChanged) return;
    const enabled = !account.account_enabled;
    const action = enabled ? "kích hoạt lại" : "ngưng hoạt động";
    if (!window.confirm("Bạn có chắc muốn " + action + " SQL Login " + item.manv + "? Người dùng sẽ không thể tiếp tục đăng nhập khi tài khoản bị ngưng.")) return;
    setSaving("status"); setError("");
    try {
      await apiRequest(path + "/status", { method: "PATCH", body: JSON.stringify({ enabled }) });
      onChanged("Đã " + action + " tài khoản " + item.manv + ".");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể thay đổi trạng thái tài khoản.");
    } finally { setSaving(null); }
  }

  function close() {
    if (saving) return;
    if ((profileChanged || roleChanged) && !window.confirm("Bỏ các thay đổi chưa lưu?")) return;
    onClose();
  }

  return <Modal title={"Chi tiết nhân viên " + item.manv} onClose={close}>
    <div className="detail-content employee-detail">
      <div className="detail-grid">
        <div className="detail-field"><span>Mã nhân viên</span><strong>{item.manv}</strong></div>
        <div className="detail-field"><span>Vai trò trong hồ sơ</span><strong>{item.vaitro}</strong></div>
        {!canEdit && <>
          <div className="detail-field"><span>Họ tên</span><strong>{item.tennv}</strong></div>
          <div className="detail-field"><span>Số điện thoại</span><strong>{item.sdt || "—"}</strong></div>
        </>}
        {account && <>
          <div className="detail-field"><span>SQL Login</span><strong>{account.account_exists ? item.manv : "Chưa được tạo"}</strong></div>
          <div className="detail-field"><span>Trạng thái đăng nhập</span><strong>{isAdmin ? "Tài khoản quản trị hệ thống" : !account.account_exists ? "Chưa có tài khoản" : account.account_enabled ? "Đang hoạt động" : "Đã ngưng hoạt động"}</strong></div>
        </>}
      </div>

      {canEdit && <form className="employee-profile-form" onSubmit={saveProfile}>
        <label>Họ tên nhân viên *
          <input value={name} required maxLength={100} autoComplete="off" disabled={!!saving || roleChanged}
            onChange={event => { setName(event.target.value); setError(""); }}/>
        </label>
        <label>Số điện thoại
          <input type="tel" value={phone} maxLength={15} autoComplete="off" placeholder="Chưa có số điện thoại"
            disabled={!!saving || roleChanged} onChange={event => { setPhone(event.target.value); setError(""); }}/>
        </label>
        <div className="employee-profile-actions">
          {profileChanged && <button className="text-button" type="button" disabled={!!saving}
            onClick={() => { setName(item.tennv); setPhone(item.sdt ?? ""); setError(""); }}>Hoàn tác</button>}
          <button className="primary-button" disabled={!!saving || !profileChanged || !name.trim()} type="submit">
            {saving === "profile" ? "Đang lưu…" : "Lưu thông tin"}
          </button>
        </div>
      </form>}
      <ErrorText message={error}/>

      {!isAdmin && account?.account_exists && <>
        <form className="employee-role-form" onSubmit={changeRole}>
          <label>Vai trò SQL Server
            <select value={role} onChange={event => setRole(event.target.value)} disabled={!!saving || profileChanged}>
              {roles.map(item => <option key={item} value={item}>{item}</option>)}
            </select>
          </label>
          <button className="secondary-button" type="submit" disabled={!!saving || !roleChanged || profileChanged}>
            {saving === "role" ? "Đang lưu..." : "Cập nhật vai trò"}
          </button>
        </form>
        <div className="employee-account-actions">
          <button className={account.account_enabled ? "danger-button" : "secondary-button"} onClick={() => void toggleStatus()} disabled={!!saving || profileChanged || roleChanged}>
            {saving === "status" ? <LoaderCircle size={15}/> : account.account_enabled ? <Lock size={15}/> : <LockOpen size={15}/>}
            {saving === "status" ? "Đang cập nhật..." : account.account_enabled ? "Ngưng hoạt động tài khoản" : "Kích hoạt lại tài khoản"}
          </button>
        </div>
      </>}
      {!isAdmin && account && !account.account_exists && <div className="inline-notice" role="status">
        Nhân viên này chưa có SQL Login. Tạo mới tài khoản tương ứng cần được xử lý qua quy trình cấp tài khoản riêng.
      </div>}
      <div className="modal-actions"><button className="secondary-button" onClick={close} disabled={!!saving}>Đóng</button></div>
    </div>
  </Modal>;
}

export function EmployeesPage({ onProfileSaved }: { onProfileSaved: (item: Employee) => void }) {
  const [canCreate, setCanCreate] = useState(false);
  const [items, setItems] = useState<Employee[]>([]);
  const [keyword, setKeyword] = usePersistentState("bookhub.pageState.employees.keyword", "");
  const [query, setQuery] = usePersistentState("bookhub.pageState.employees.query", "");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [codePreview, setCodePreview] = useState("");
  const [creating, setCreating] = useState(false);
  const [detail, setDetail] = useState<EmployeeDetailResponse | null>(null);
  const [sortKey, setSortKey] = usePersistentState<SortKey>("bookhub.pageState.employees.sortKey", "manv");
  const [direction, setDirection] = usePersistentState<Direction>("bookhub.pageState.employees.direction", "asc");

  const sorted = useMemo(
    () => [...items].sort((a, b) => compare(a[sortKey], b[sortKey]) * (direction === "asc" ? 1 : -1)),
    [items, sortKey, direction],
  );

  const pages = usePagedRows(sorted, [query,sortKey,direction]);
  const load = useCallback(async (term: string) => {
    setLoading(true); setError("");
    try {
      const result = await apiRequest<EmployeeListResponse>("/api/v1/employees?keyword=" + encodeURIComponent(term));
      setItems(result.items);
      setCanCreate(result.permissions.can_create);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể tải danh sách nhân viên.");
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { void load(query); }, [load]);

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const term = keyword.trim();
    setQuery(term);
    void load(term);
  }

  async function addEmployee() {
    setError(""); setNotice("");
    try {
      const result = await apiRequest<{ code: string }>("/api/v1/employees/next-code");
      setCodePreview(result.code);
      setCreating(true);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể tạo mã nhân viên dự kiến.");
    }
  }

  async function openDetail(code: string) {
    setError("");
    try {
      const result = await apiRequest<EmployeeDetailResponse>("/api/v1/employees/" + encodeURIComponent(code));
      setDetail(result);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể tải thông tin nhân viên.");
    }
  }

  function changeSort(key: SortKey) {
    if (sortKey === key) setDirection(old => old === "asc" ? "desc" : "asc");
    else { setSortKey(key); setDirection("asc"); }
  }

  function refreshAfterChange(message: string) {
    setDetail(null);
    setNotice(message);
    void load(query);
  }

  return <section className="business-page">
    <div className="business-toolbar">
      <form className="search-bar" onSubmit={search}>
        <div className="search-input-wrap"><Search size={16}/><input value={keyword} onChange={event => setKeyword(event.target.value)} placeholder="Tìm theo mã nhân viên hoặc họ tên..."/></div>
        <button className="secondary-button" type="submit">Tìm kiếm</button>
      </form>
      <div className="toolbar-actions">
        <button className="secondary-button" onClick={() => void load(query)} disabled={loading}><RefreshCw size={15}/>Làm mới</button>
        {canCreate && <button className="primary-button" onClick={() => void addEmployee()}><Plus size={16}/>Thêm nhân viên</button>}
      </div>
    </div>

    <div className="employee-admin-note"><ShieldCheck size={16}/>{canCreate
      ? "Chức năng quản trị SQL Login chỉ dành cho tài khoản Admin."
      : "Chọn nhân viên để cập nhật họ tên và số điện thoại."}</div>
    {notice && <div className="inline-notice" role="status">{notice}<button type="button" onClick={() => setNotice("")} aria-label="Đóng thông báo"><X size={14}/></button></div>}
    <ErrorText message={error}/>

    <div className="table-card">
      <div className="table-footer"><Users size={15}/> Tổng số nhân viên: {items.length}</div>
      <Pagination {...pages.pagination}>
      <div className="table-scroll"><table className="data-table employee-list-table">
        <thead><tr>
          <th><SortHead label="Mã nhân viên" active={sortKey === "manv"} direction={direction} onClick={() => changeSort("manv")}/></th>
          <th><SortHead label="Họ tên" active={sortKey === "tennv"} direction={direction} onClick={() => changeSort("tennv")}/></th>
          <th><SortHead label="Vai trò" active={sortKey === "vaitro"} direction={direction} onClick={() => changeSort("vaitro")}/></th>
          <th><SortHead label="Số điện thoại" active={sortKey === "sdt"} direction={direction} onClick={() => changeSort("sdt")}/></th>
          </tr></thead>
        <tbody>
          {loading ? <tr><td colSpan={4} className="empty-cell"><LoaderCircle size={16}/> Đang tải dữ liệu...</td></tr>
            : sorted.length === 0 ? <tr><td colSpan={4} className="empty-cell">Không tìm thấy nhân viên phù hợp.</td></tr>
            : pages.visible.map(item => <tr key={item.manv} onClick={() => void openDetail(item.manv)} className="interactive-row">
              <td><button className="table-link" onClick={event => { event.stopPropagation(); void openDetail(item.manv); }}>{item.manv}</button></td><td>{item.tennv}</td><td>{item.vaitro}</td><td>{item.sdt || "—"}</td>
            </tr>)}
        </tbody>
      </table></div>
      </Pagination>
    </div>

    {creating && <CreateEmployee code={codePreview} onClose={() => setCreating(false)} onSaved={message => {
      setCreating(false); setNotice(message); setKeyword(""); setQuery(""); void load("");
    }}/>}
    {detail && <EmployeeDetail employee={detail} onClose={() => setDetail(null)} onChanged={refreshAfterChange} onProfileSaved={onProfileSaved}/>}
  </section>;
}
