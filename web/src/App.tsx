import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle, BookOpen, ContactRound, Boxes, Building2, ChevronDown, ClipboardList, Search, ShieldCheck,
  FileBarChart, FileInput, FileOutput, FileText, Home, Layers, LogOut, Menu, MessageCircle, Package, ShoppingBag,
  Percent, RotateCcw, Tags, Trophy, UserRound, Users, Warehouse, X, LockKeyhole,
} from "lucide-react";
import { ModalBackdrop } from "./ModalDialog";
import { BookstoreBrand } from "./BookstoreBrand";
import { SystemClock } from "./SystemClock";
import { PasswordField } from "./PasswordField";
import { CustomerMessagesPage, useStaffChat } from "./CustomerMessagesPage";
import { api, type AuthResponse, type User } from "./api";
import { EmployeesPage, type Employee } from "./EmployeesPage";
import type { OrderFilter } from "./OnlineOrdersPage";
import { OverviewPage } from "./OverviewPage";

const ReportsPage = lazy(() => import("./ReportsPage").then(module => ({default:module.ReportsPage})));
const ImportsPage = lazy(() => import("./ImportsPage").then(module => ({default:module.ImportsPage})));
const ReturnsPage = lazy(() => import("./ReturnsPage").then(module => ({default:module.ReturnsPage})));
const PromotionsPage = lazy(() => import("./PromotionsPage").then(module => ({default:module.PromotionsPage})));
const BookVoteAdmin = lazy(() => import("./BookVoteAdmin").then(module => ({default:module.BookVoteAdmin})));
const ShiftsPage = lazy(() => import("./ShiftsPage").then(module => ({default:module.ShiftsPage})));
const OnlineOrdersPage = lazy(() => import("./OnlineOrdersPage").then(module => ({default:module.OnlineOrdersPage})));
const ProductGroupsPage = lazy(() => import("./ProductGroups").then(module => ({default:module.ProductGroupsPage})));
const SuppliersPage = lazy(() => import("./SupplierPage").then(module => ({default:module.SuppliersPage})));
const CustomersPage = lazy(() => import("./CustomersPage"));
const ProductsPage = lazy(() => import("./BusinessPages").then(module => ({default:module.ProductsPage})));
const CatalogPage = lazy(() => import("./BusinessPages").then(module => ({default:module.CatalogPage})));
const StockIssuesPage = lazy(() => import("./StockIssuesPage").then(module => ({default:module.StockIssuesPage})));
const InvoicesPage = lazy(() => import("./InvoicesPage").then(module => ({default:module.InvoicesPage})));

type PageKey = "home" | "customers" | "invoices" | "returns" | "promotions" | "products" | "product_groups" | "suppliers" | "imports" | "stock_issues" | "authors" | "genres" | "publishers" | "brands" | "book_categories" | "report_center" | "employees" | "shifts" | "online_orders" | "chat" | "book_vote";
type NavItem = { key: PageKey; label: string; icon: typeof Home };
type NavGroup = { key: string; title: string; items: NavItem[]; expanded: boolean };

const navGroups: NavGroup[] = [
  { key: "overview", title: "TỔNG QUAN", expanded: true, items: [{ key: "home", label: "Tổng quan", icon: Home }] },
  { key: "sales", title: "BÁN HÀNG", expanded: true, items: [
    { key: "online_orders", label: "Đơn hàng online", icon: ShoppingBag },
    { key: "chat", label: "Tin nhắn khách hàng", icon: MessageCircle },
    { key: "customers", label: "Khách hàng", icon: ContactRound },
    { key: "invoices", label: "Hóa đơn", icon: FileText },
    { key: "returns", label: "Đổi trả", icon: RotateCcw },
    { key: "promotions", label: "Khuyến mãi", icon: Percent },
    { key: "book_vote", label: "Bình chọn sách", icon: Trophy },
  ] },
  { key: "inventory", title: "QUẢN LÝ KHO", expanded: true, items: [
    { key: "products", label: "Sản phẩm", icon: Package },
    { key: "product_groups", label: "Nhóm sản phẩm", icon: Layers },
    { key: "suppliers", label: "Nhà cung cấp", icon: Building2 },
    { key: "imports", label: "Phiếu nhập", icon: FileInput },
    { key: "stock_issues", label: "Phiếu xuất", icon: FileOutput },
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
  home:"Tổng quan", customers:"Khách hàng", book_vote:"Bình chọn sách", chat:"Tin nhắn khách hàng", invoices:"Hóa đơn", returns:"Đổi trả", promotions:"Khuyến mãi",
  products:"Sản phẩm", product_groups:"Nhóm sản phẩm", suppliers:"Nhà cung cấp", imports:"Phiếu nhập", stock_issues:"Phiếu xuất",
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
      <div className="shop-brand"><BookstoreBrand/></div>
      <div className="login-divider" />
      <h1>Đăng nhập quản trị</h1>
      <p className="muted">Dùng tài khoản nhân viên được cấp.</p>
      <label htmlFor="username">Tài khoản</label>
      <input id="username" autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} placeholder="Nhập tài khoản" required autoFocus />
      <PasswordField id="password" label="Mật khẩu" autoComplete="current-password" value={password}
        onChange={setPassword} placeholder="Nhập mật khẩu"/>
      {error && <div className="form-error" role="alert"><AlertCircle size={16} />{error}</div>}
      <button className="primary-button login-button" type="submit" disabled={submitting || !username.trim() || !password}>{submitting ? "Đang xác thực..." : "Đăng nhập"}</button>
    </form>
  </main>;
}

function navigationText(text: string) {
  return text.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "").replace(/đ/g, "d").trim();
}

function Navigation({ user, permissions, pendingChats, active, onNavigate, onLogout, onChangePassword, open, onClose, onOpen }: {
  user: User; permissions: string[]; pendingChats: number; active: PageKey; onNavigate: (key: PageKey) => void;
  onLogout: () => void; onChangePassword: () => void; open: boolean; onClose: () => void; onOpen: () => void;
}) {
  const drawer = useRef<HTMLElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const mobile = window.matchMedia("(max-width: 850px)");
    const update = () => {
      if (!drawer.current) return;
      drawer.current.inert = mobile.matches && !open;
      if (open && mobile.matches) drawer.current.querySelector<HTMLButtonElement>(".sidebar-close")?.focus({ preventScroll: true });
    };
    update();
    mobile.addEventListener("change", update);
    return () => mobile.removeEventListener("change", update);
  }, [open]);
  const [search, setSearch] = useState("");
  const keyword = navigationText(search);
  const groups = useMemo(() => navGroups.map(group => ({
    ...group,
    items: group.items.filter(item => permissions.includes(item.key)
      && navigationText(item.label).includes(keyword)),
  })).filter(group => group.items.length), [permissions, keyword]);
  const [expanded, setExpanded] = useState<Record<string, boolean>>(
    () => Object.fromEntries(navGroups.map(group => [
      group.key, group.expanded || group.items.some(item => item.key === active),
    ])),
  );
  function closeMenu() {
    setSearch("");
    if (open) menuButton.current?.focus({ preventScroll: true });
    onClose();
  }
  function visit(key: PageKey) {
    const group = groups.find(group => group.items.some(item => item.key === key));
    if (group && !expanded[group.key]) setExpanded(old => ({ ...old, [group.key]: true }));
    onNavigate(key);
    closeMenu();
  }

  const searchForm = <form className="nav-search" role="search" onSubmit={event => {
    event.preventDefault();
    if (keyword && groups.length) visit(groups[0].items[0].key);
    else event.currentTarget.querySelector("input")?.focus();
  }}>
    <input type="search" aria-label="Tìm chức năng" value={search} placeholder="Tìm chức năng…"
      onChange={event => setSearch(event.target.value)}
      onKeyDown={event => { if (event.key === "Escape") setSearch(""); }}/>
    <button type="submit" aria-label="Mở chức năng đầu tiên" disabled={!groups.length}><Search size={17}/></button>
  </form>;

  return <>
    <header className="admin-header">
      <div className="admin-strip">
        <strong><ShieldCheck size={15}/> QUẢN TRỊ NHÀ SÁCH</strong>
        <SystemClock/>
        <span><UserRound size={14}/><b>{user.employee_name || user.username}</b>
          <span>{[user.role, user.employee_code, user.phone].filter(Boolean).join(" · ")}</span>
        </span>
      </div>
      <div className="admin-masthead">
        <button ref={menuButton} className="menu-toggle" aria-label="Mở menu" aria-expanded={open} aria-controls="staff-navigation"
          onClick={onOpen}><Menu size={22}/></button>
        {searchForm}
        <button className="shop-brand" aria-label="Nhà sách Lạc Việt – Trang quản trị" onClick={() => visit("home")}>
          <BookstoreBrand/>
        </button>
        <div className="admin-actions">
          {permissions.includes("chat") && <button className="inbox-link" type="button" title="Tin nhắn khách hàng"
            aria-label="Mở hộp thư khách hàng" onClick={() => visit("chat")}>
            <MessageCircle size={21}/>
            {pendingChats > 0 && <b aria-label={pendingChats + " cuộc trò chuyện chờ trả lời"}>{pendingChats}</b>}
          </button>}
          <button aria-label="Đổi mật khẩu" title="Đổi mật khẩu" onClick={onChangePassword}>
            <LockKeyhole size={18}/><span>Đổi mật khẩu</span>
          </button>
          <button aria-label="Đăng xuất" title="Đăng xuất" onClick={onLogout}>
            <LogOut size={18}/><span>Đăng xuất</span>
          </button>
        </div>
      </div>
    </header>
    {open && <button type="button" className="sidebar-backdrop" aria-hidden="true" tabIndex={-1} onClick={closeMenu} />}
    <aside ref={drawer} id="staff-navigation" className={"sidebar " + (open ? "sidebar-open" : "")}
      onKeyDown={event => { if (event.key === "Escape") closeMenu(); }}>
      <div className="drawer-search">
        {searchForm}
        <button className="icon-button sidebar-close" aria-label="Đóng menu" onClick={closeMenu}><X size={19} /></button>
      </div>
      <nav className="sidebar-nav" aria-label="Điều hướng chính">
        {!groups.length && <p className="nav-empty" role="status">Không tìm thấy chức năng.</p>}
        {groups.map(group => {
          const isOpen = Boolean(keyword || expanded[group.key] || group.key === "overview");
          return <section className="nav-group" key={group.key}>
            {group.key !== "overview" && !keyword && <button
              type="button"
              className="nav-group-toggle"
              aria-expanded={isOpen}
              onClick={() => setExpanded(old => ({ ...old, [group.key]: !old[group.key] }))}
            >
              <span>{group.title}</span>
              <ChevronDown size={14} className={isOpen ? "nav-group-chevron expanded" : "nav-group-chevron"} />
            </button>}
            {isOpen && group.items.map(({ key, label, icon: Icon }) => <button key={key}
              className={"nav-item " + (active === key ? "nav-item-active" : "")}
              aria-current={active === key ? "page" : undefined} onClick={() => visit(key)}>
              <Icon size={17} strokeWidth={1.8} /><span>{label}</span>
            </button>)}
          </section>;
        })}
      </nav>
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
  return <ModalBackdrop onDismiss={saving ? undefined : onClose}>
    <section className="business-modal" role="dialog" aria-modal="true" aria-label="Đổi mật khẩu">
      <header className="modal-header"><h2>Đổi mật khẩu SQL Server</h2><button className="icon-button" onClick={onClose} aria-label="Đóng" disabled={saving}><X size={18}/></button></header>
      <form className="business-form" onSubmit={submit}>
        <PasswordField label="Mật khẩu hiện tại" value={current} onChange={setCurrent} autoComplete="current-password" autoFocus/>
        <PasswordField label="Mật khẩu mới" value={next} onChange={setNext} autoComplete="new-password"/>
        <PasswordField label="Xác nhận mật khẩu mới" value={confirm} onChange={setConfirm} autoComplete="new-password"/>
        <p className="muted">Mật khẩu được đổi trực tiếp trên SQL Server. Phiên đăng nhập hiện tại sẽ tiếp tục hoạt động nếu SQL Server xác nhận thành công.</p>
        {error && <div className="business-error" role="alert"><AlertCircle size={15}/><span>{error}</span></div>}
        <div className="modal-actions"><button type="button" className="secondary-button" onClick={onClose} disabled={saving}>Hủy</button><button type="submit" className="primary-button" disabled={saving || !current || !next || !confirm}>{saving ? "Đang đổi..." : "Đổi mật khẩu"}</button></div>
      </form>
    </section>
  </ModalBackdrop>;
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
  const chat = useStaffChat(Boolean(auth?.permissions.includes("chat")), active === "chat");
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
  function updateProfile(item: Employee) {
    setAuth(current => current && current.user.employee_code === item.manv
      ? { ...current, user: { ...current.user, employee_name: item.tennv, phone: item.sdt } }
      : current);
  }
  async function logout() {
    try { await api.logout(); clearSavedActivePage(); setAuth(null); setMenuOpen(false); setActive("home"); setNotice(""); }
    catch (error) { setNotice(error instanceof Error ? error.message : "Không thể đăng xuất."); }
  }
  if (checking) return <main className="loading-screen"><div className="loading-spinner" /><span>Đang kiểm tra phiên đăng nhập...</span></main>;
  if (!auth) return <><LoginScreen onLogin={(result) => { clearSavedActivePage(); setAuth(result); setActive("home"); setNotice(""); }} />{notice && <div className="connection-notice" role="alert"><AlertCircle size={16} />{notice}</div>}</>;
  function navigateTo(page: PageKey, selection: typeof target = {}) {
    if (!auth || !auth.permissions.includes(page)) return;
    setTarget(selection);
    window.scrollTo(0, 0);
    saveActivePage(page);
    setActive(page);
  }

  const canSeeOrders = auth.permissions.includes("online_orders");
  const canSeeSales = auth.permissions.includes("report_center");
  const hasDashboard = canSeeOrders || canSeeSales;
  return <div className="app-shell">
    <Navigation pendingChats={chat.pending} onOpen={() => setMenuOpen(true)} user={auth.user} permissions={auth.permissions} active={active} onNavigate={navigateTo} onLogout={logout} onChangePassword={() => setChangePasswordOpen(true)} open={menuOpen} onClose={() => setMenuOpen(false)} />
    <main className="main-area">
      <div className="page-content">
        {active !== "chat" && active !== "online_orders" && (active !== "home" || !hasDashboard) &&
          <h1 className="topbar-page-title">{pageTitles[active]}</h1>}
        {notice && <div className="inline-notice" role="status"><AlertCircle size={16} />{notice}<button type="button" onClick={() => setNotice("")} aria-label="Đóng thông báo"><X size={14} /></button></div>}
        <Suspense fallback={<div className="business-loading">Đang tải…</div>}>
        {active === "chat" && auth.permissions.includes("chat") ? (
          <CustomerMessagesPage chat={chat}/>
        ) : active === "customers" && auth.permissions.includes("customers") ? (
          <Suspense fallback={<div className="business-loading">Đang tải khách hàng…</div>}>
            <CustomersPage/>
          </Suspense>
        ) : active === "book_vote" && auth.permissions.includes("book_vote") ? (
          <BookVoteAdmin/>
        ) : active === "product_groups" && auth.permissions.includes("product_groups") ? (
          <ProductGroupsPage/>
        ) : active === "home" ? (
          hasDashboard
            ? <OverviewPage canSeeStock={canSeeOrders && auth.permissions.includes("products")}
                canSeeSales={canSeeSales} canSeeOrders={canSeeOrders}
                openOrders={order => navigateTo("online_orders", { order })}
                openProduct={product => navigateTo("products", { product })} />
            : <HomePage user={auth.user} />
        ) : active === "products" ? (
          <Suspense fallback={<div className="business-loading">Đang tải sản phẩm…</div>}>
            <ProductsPage username={auth.user.username} initialCode={target.product}
              canManageLabels={auth.user.role === "Quản lý" || auth.user.username.toLowerCase() === "admin"} />
          </Suspense>
        ) : active === "suppliers" ? <SuppliersPage /> : active === "stock_issues" ? <Suspense fallback={<div className="business-loading">Đang tải phiếu xuất…</div>}><StockIssuesPage username={auth.user.username} /></Suspense> : active === "imports" ? <ImportsPage username={auth.user.username} /> : active === "invoices" ? <Suspense fallback={<div className="business-loading">Đang tải hóa đơn...</div>}><InvoicesPage username={auth.user.username} /></Suspense> : active === "promotions" ? <PromotionsPage /> : active === "returns" ? <ReturnsPage /> : active === "employees" ? <EmployeesPage onProfileSaved={updateProfile} /> : active === "shifts" ? <ShiftsPage user={auth.user} /> : active === "report_center" ? <ReportsPage /> : active === "online_orders" ? <OnlineOrdersPage user={auth.user} initial={target.order} /> : (["authors", "genres", "publishers", "brands", "book_categories"] as PageKey[]).includes(active) ? (
          <Suspense fallback={<div className="business-loading">Đang tải danh mục…</div>}>
            <CatalogPage key={active} catalogType={active as "authors" | "genres" | "publishers" | "brands" | "book_categories"} />
          </Suspense>
        ) : <PlaceholderPage title={pageTitles[active]} />}
        </Suspense>
      </div>
    </main>
    {changePasswordOpen && <ChangePasswordModal onClose={() => setChangePasswordOpen(false)} onSuccess={(message) => { setChangePasswordOpen(false); setNotice(message); }} />}
  </div>;
}

export default function App() { return <ManagementApp />; }
