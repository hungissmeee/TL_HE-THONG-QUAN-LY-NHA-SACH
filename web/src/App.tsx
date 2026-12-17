import { useEffect, useMemo, useState } from "react";
import {
  AlertCircle, BookOpen, Boxes, Building2, ChevronDown, ClipboardList,
  FileBarChart, FileInput, FileText, Home, LogOut, Menu, Package, ShoppingBag,
  Percent, RotateCcw, Tags, UserRound, Users, Warehouse, X, LockKeyhole,
} from "lucide-react";
import { api, type AuthResponse, type User } from "./api";
import { CatalogPage, ProductsPage } from "./BusinessPages";
import { SuppliersPage } from "./SupplierPage";
import { ImportsPage } from "./ImportsPage";
import { InvoicesPage } from "./InvoicesPage";
import { PromotionsPage } from "./PromotionsPage";
import { ReturnsPage } from "./ReturnsPage";
import { EmployeesPage } from "./EmployeesPage";
import { ShiftsPage } from "./ShiftsPage";
import { ReportsPage } from "./ReportsPage";
import { OnlineOrdersPage, type OrderFilter } from "./OnlineOrdersPage";
import { OverviewPage } from "./OverviewPage";

type PageKey = "home" | "invoices" | "returns" | "promotions" | "products" | "suppliers" | "imports" | "authors" | "genres" | "publishers" | "brands" | "book_categories" | "report_center" | "employees" | "shifts" | "online_orders";
type NavItem = { key: PageKey; label: string; icon: typeof Home };
type NavGroup = { key: string; title: string; items: NavItem[]; expanded: boolean };

const navGroups: NavGroup[] = [
  { key: "overview", title: "TỔNG QUAN", expanded: true, items: [{ key: "home", label: "Tổng quan", icon: Home }] },
  { key: "sales", title: "BÁN HÀNG", expanded: true, items: [
    { key: "online_orders", label: "Đơn hàng online", icon: ShoppingBag },
    { key: "invoices", label: "Hóa đơn", icon: FileText },
    { key: "returns", label: "Đổi trả", icon: RotateCcw },
    { key: "promotions", label: "Khuyến mãi", icon: Percent },
  ] },
  { key: "inventory", title: "QUẢN LÝ KHO", expanded: true, items: [
    { key: "products", label: "Sản phẩm", icon: Package },
    { key: "suppliers", label: "Nhà cung cấp", icon: Building2 },
    { key: "imports", label: "Phiếu nhập", icon: FileInput },
  ] },
  { key: "catalogs", title: "QUẢN LÝ DANH MỤC", expanded: false, items: [
    { key: "authors", label: "Tác giả", icon: UserRound },
    { key: "genres", label: "Thể loại", icon: Tags },
    { key: "publishers", label: "Nhà xuất bản", icon: BookOpen },
    { key: "brands", label: "Thương hiệu", icon: Boxes },
    { key: "book_categories", label: "Danh mục sách", icon: BookOpen },
  ] },
  { key: "reports", title: "BÁO CÁO", expanded: false, items: [{ key: "report_center", label: "Trung tâm báo cáo", icon: FileBarChart }] },
  { key: "people", title: "QUẢN LÝ NHÂN SỰ", expanded: true, items: [
    { key: "employees", label: "Nhân viên", icon: Users },
    { key: "shifts", label: "Ca làm việc", icon: ClipboardList },
  ] },
];
const pageTitles: Record<PageKey, string> = {
  home:"Tổng quan", invoices:"Hóa đơn", returns:"Đổi trả", promotions:"Khuyến mãi",
  products:"Sản phẩm", suppliers:"Nhà cung cấp", imports:"Phiếu nhập",
  authors:"Tác giả", genres:"Thể loại", publishers:"Nhà xuất bản",
  brands:"Thương hiệu", book_categories:"Danh mục sách", report_center:"Trung tâm báo cáo", employees:"Nhân viên", shifts:"Ca làm việc", online_orders:"Đơn hàng online",
};

const ACTIVE_PAGE_STORAGE_KEY = "bookhub.activePage";

function restoreActivePage(permissions: string[]): PageKey {
  try {
    const saved = window.localStorage.getItem(ACTIVE_PAGE_STORAGE_KEY);
    if (saved && Object.prototype.hasOwnProperty.call(pageTitles, saved) && permissions.includes(saved)) {
      return saved as PageKey;
    }
  } catch {
    // Storage may be disabled by the browser; use the default page.
  }
  return "home";
}

function saveActivePage(page: PageKey): void {
  try {
    window.localStorage.setItem(ACTIVE_PAGE_STORAGE_KEY, page);
  } catch {
    // Navigation still works when browser storage is unavailable.
  }
}

function clearSavedActivePage(): void {
  try {
    window.localStorage.removeItem(ACTIVE_PAGE_STORAGE_KEY);
    const pageStatePrefix = "bookhub.pageState.";
    for (let index = window.localStorage.length - 1; index >= 0; index -= 1) {
      const key = window.localStorage.key(index);
      if (key?.startsWith(pageStatePrefix)) window.localStorage.removeItem(key);
    }
  } catch {
    // Ignore storage restrictions during logout/session expiry.
  }
}

function LoginScreen({ onLogin }: { onLogin: (result: AuthResponse) => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(""); setSubmitting(true);
    try { onLogin(await api.login(username.trim(), password)); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "Đăng nhập không thành công."); }
    finally { setSubmitting(false); }
  }
  return <main className="login-screen">
    <form className="login-card" onSubmit={submit}>
      <div className="brand-mark"><BookOpen size={27} strokeWidth={2.2} /></div>
      <div className="login-heading">NHÀ SÁCH</div>
      <div className="login-subtitle">LẠC VIỆT</div>
      <div className="login-divider" />
      <h1>Đăng nhập</h1>
      <p className="muted">Sử dụng tài khoản SQL Server được cấp cho bạn.</p>
      <label htmlFor="username">Tài khoản</label>
      <input id="username" autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} placeholder="Nhập tài khoản" required autoFocus />
      <label htmlFor="password">Mật khẩu</label>
      <input id="password" type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Nhập mật khẩu" required />
      {error && <div className="form-error" role="alert"><AlertCircle size={16} />{error}</div>}
      <button className="primary-button login-button" type="submit" disabled={submitting || !username.trim() || !password}>{submitting ? "Đang xác thực..." : "Đăng nhập"}</button>
      <p className="login-footnote">Phiên đăng nhập được bảo vệ bởi hệ thống.</p>
    </form>
  </main>;
}

function Sidebar({ user, permissions, active, onNavigate, onLogout, onChangePassword, open, onClose }: {
  user: User; permissions: string[]; active: PageKey; onNavigate: (key: PageKey) => void;
  onLogout: () => void; onChangePassword: () => void; open: boolean; onClose: () => void;
}) {
  const permissionSet = useMemo(() => new Set(permissions), [permissions]);
  const [expanded, setExpanded] = useState<Record<string, boolean>>(
    () => Object.fromEntries(navGroups.map(group => [group.key, group.expanded])),
  );
  return <>
    {open && <button className="sidebar-backdrop" aria-label="Đóng menu" onClick={onClose} />}
    <aside className={"sidebar " + (open ? "sidebar-open" : "")}>
      <div className="sidebar-brand">
        <div className="sidebar-brand-title">NHÀ SÁCH</div>
        <div className="sidebar-brand-subtitle">LẠC VIỆT</div>
        <button className="icon-button sidebar-close" aria-label="Đóng menu" onClick={onClose}><X size={19} /></button>
      </div>
      <nav className="sidebar-nav" aria-label="Điều hướng chính">
        {navGroups.map((group) => {
          const visibleItems = group.items.filter((item) => permissionSet.has(item.key));
          if (!visibleItems.length) return null;
          return <section className="nav-group" key={group.key}>
            <button
              type="button"
              className="nav-group-toggle"
              aria-expanded={Boolean(expanded[group.key])}
              onClick={() => setExpanded(old => ({ ...old, [group.key]: !old[group.key] }))}
            >
              <span>{group.title}</span>
              <ChevronDown size={14} className={expanded[group.key] ? "nav-group-chevron expanded" : "nav-group-chevron"} />
            </button>
            {expanded[group.key] && visibleItems.map(({ key, label, icon: Icon }) => <button key={key} className={"nav-item " + (active === key ? "nav-item-active" : "")} onClick={() => { onNavigate(key); onClose(); }}>
              <Icon size={17} strokeWidth={1.8} /><span>{label}</span>
            </button>)}
          </section>;
        })}
      </nav>
      <div className="sidebar-bottom">
        <div className="profile-card">
          <div className="avatar">{(user.employee_name || user.username).slice(0, 1).toUpperCase()}</div>
          <div className="profile-copy"><div className="profile-name">{user.employee_name || user.username}</div><div className="profile-meta">{user.employee_code}</div><div className="profile-meta">{user.role}</div>{user.phone && <div className="profile-meta">{user.phone}</div>}</div>
        </div>
        <button className="account-button" onClick={onChangePassword}><LockKeyhole size={15} />Đổi mật khẩu</button>
        <button className="logout-button" onClick={onLogout}><LogOut size={16} />Đăng xuất</button>
      </div>
    </aside>
  </>;
}

function HomePage({ user }: { user: User }) {
  return <section className="welcome-panel">
    <div className="welcome-icon"><Warehouse size={25} /></div>
    <h2>Chào mừng đến với Nhà sách Lạc Việt!</h2>
    <p>Xin chào {user.employee_name || user.username}. Chọn chức năng ở thanh bên để bắt đầu làm việc.</p>
  </section>;
}
function ChangePasswordModal({ onClose, onSuccess }: { onClose: () => void; onSuccess: (message: string) => void }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError("");
    if (next !== confirm) { setError("Mật khẩu mới xác nhận không khớp."); return; }
    if (next === current) { setError("Mật khẩu mới phải khác mật khẩu hiện tại."); return; }
    setSaving(true);
    try {
      const result = await api.changePassword(current, next, confirm);
      setCurrent(""); setNext(""); setConfirm(""); onSuccess(result.message);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Không thể đổi mật khẩu."); }
    finally { setSaving(false); }
  }
  return <div className="modal-backdrop" onMouseDown={event => { if (event.target === event.currentTarget && !saving) onClose(); }}>
    <section className="business-modal" role="dialog" aria-modal="true" aria-label="Đổi mật khẩu">
      <header className="modal-header"><h2>Đổi mật khẩu SQL Server</h2><button className="icon-button" onClick={onClose} aria-label="Đóng" disabled={saving}><X size={18}/></button></header>
      <form className="business-form" onSubmit={submit}>
        <label>Mật khẩu hiện tại<input type="password" value={current} onChange={event => setCurrent(event.target.value)} autoComplete="current-password" maxLength={128} required autoFocus/></label>
        <label>Mật khẩu mới<input type="password" value={next} onChange={event => setNext(event.target.value)} autoComplete="new-password" maxLength={128} required/></label>
        <label>Xác nhận mật khẩu mới<input type="password" value={confirm} onChange={event => setConfirm(event.target.value)} autoComplete="new-password" maxLength={128} required/></label>
        <p className="muted">Mật khẩu được đổi trực tiếp trên SQL Server. Phiên đăng nhập hiện tại sẽ tiếp tục hoạt động nếu SQL Server xác nhận thành công.</p>
        {error && <div className="business-error" role="alert"><AlertCircle size={15}/><span>{error}</span></div>}
        <div className="modal-actions"><button type="button" className="secondary-button" onClick={onClose} disabled={saving}>Hủy</button><button type="submit" className="primary-button" disabled={saving || !current || !next || !confirm}>{saving ? "Đang đổi..." : "Đổi mật khẩu"}</button></div>
      </form>
    </section>
  </div>;
}

function PlaceholderPage({ title }: { title: string }) {
  return <section className="module-placeholder">
    <div className="placeholder-icon"><Package size={24} /></div>
    <h2>{title}</h2>
    <p>Khung giao diện đã sẵn sàng. Chức năng và dữ liệu của phân hệ này sẽ được kết nối ở giai đoạn tiếp theo.</p>
  </section>;
}

function ManagementApp() {
  const [auth, setAuth] = useState<AuthResponse | null>(null);
  const [checking, setChecking] = useState(true);
  const [active, setActive] = useState<PageKey>("home");
  const [target, setTarget] = useState<{ order?: OrderFilter; product?: string }>({});
  const [menuOpen, setMenuOpen] = useState(false);
  const [notice, setNotice] = useState("");
  const [changePasswordOpen, setChangePasswordOpen] = useState(false);
  useEffect(() => {
    const handleSessionExpired = () => {
      clearSavedActivePage();
      setAuth(null);
      setActive("home");
      setMenuOpen(false);
      setNotice("Phiên đăng nhập đã hết hạn hoặc quyền SQL Server đã thay đổi. Vui lòng đăng nhập lại.");
    };
    window.addEventListener("bookstore:session-expired", handleSessionExpired);
    return () => window.removeEventListener("bookstore:session-expired", handleSessionExpired);
  }, []);
  useEffect(() => {
    let alive = true;
    api.me().then((result) => {
      if (alive) {
        setAuth(result);
        setActive(restoreActivePage(result.permissions));
      }
    }).catch((error: unknown) => {
      const status = (error as { status?: number })?.status;
      if (alive && status !== 401) setNotice(error instanceof Error ? error.message : "Không thể kiểm tra phiên đăng nhập.");
    }).finally(() => { if (alive) setChecking(false); });
    return () => { alive = false; };
  }, []);
  useEffect(() => { if (auth && !auth.permissions.includes(active)) setActive("home"); }, [auth, active]);
  async function logout() {
    try { await api.logout(); clearSavedActivePage(); setAuth(null); setActive("home"); setNotice(""); }
    catch (error) { setNotice(error instanceof Error ? error.message : "Không thể đăng xuất."); }
  }
  if (checking) return <main className="loading-screen"><div className="loading-spinner" /><span>Đang kiểm tra phiên đăng nhập...</span></main>;
  if (!auth) return <><LoginScreen onLogin={(result) => { clearSavedActivePage(); setAuth(result); setActive("home"); setNotice(""); }} />{notice && <div className="connection-notice" role="alert"><AlertCircle size={16} />{notice}</div>}</>;
  function navigateTo(page: PageKey, selection: typeof target = {}) {
    if (!auth || !auth.permissions.includes(page)) return;
    setTarget(selection);
    saveActivePage(page);
    setActive(page);
  }

  return <div className="app-shell">
    <Sidebar user={auth.user} permissions={auth.permissions} active={active} onNavigate={navigateTo} onLogout={logout} onChangePassword={() => setChangePasswordOpen(true)} open={menuOpen} onClose={() => setMenuOpen(false)} />
    <main className="main-area">
      <header className="topbar">
        <button className="icon-button menu-toggle" aria-label="Mở menu" onClick={() => setMenuOpen(true)}><Menu size={21} /></button>
        <h1 className="topbar-page-title">{pageTitles[active]}</h1>
      </header>
      <div className="page-content">
        {notice && <div className="inline-notice" role="status"><AlertCircle size={16} />{notice}<button type="button" onClick={() => setNotice("")} aria-label="Đóng thông báo"><X size={14} /></button></div>}
        {active === "home" ? (
          auth.permissions.includes("online_orders")
            ? <OverviewPage canSeeStock={auth.permissions.includes("products")}
                openOrders={order => navigateTo("online_orders", { order })}
                openProduct={product => navigateTo("products", { product })} />
            : <HomePage user={auth.user} />
        ) : active === "products" ? <ProductsPage initialCode={target.product} /> : active === "suppliers" ? <SuppliersPage /> : active === "imports" ? <ImportsPage /> : active === "invoices" ? <InvoicesPage /> : active === "promotions" ? <PromotionsPage /> : active === "returns" ? <ReturnsPage /> : active === "employees" ? <EmployeesPage /> : active === "shifts" ? <ShiftsPage user={auth.user} /> : active === "report_center" ? <ReportsPage /> : active === "online_orders" ? <OnlineOrdersPage user={auth.user} initial={target.order} /> : (["authors", "genres", "publishers", "brands", "book_categories"] as PageKey[]).includes(active) ? <CatalogPage catalogType={active as "authors" | "genres" | "publishers" | "brands" | "book_categories"} /> : <PlaceholderPage title={pageTitles[active]} />}
      </div>
    </main>
    {changePasswordOpen && <ChangePasswordModal onClose={() => setChangePasswordOpen(false)} onSuccess={(message) => { setChangePasswordOpen(false); setNotice(message); }} />}
  </div>;
}

export default function App() { return <ManagementApp />; }
