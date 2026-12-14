import { useEffect, useMemo, useState } from "react";
import "./storefront.css";
import {
  ArrowLeft, BookOpen, Check, ChevronRight, CreditCard, Minus, Plus,
  Search, ShoppingBag, ShoppingCart, Truck, UserRound, X,
} from "lucide-react";

type Product = {
  product_code: string;
  name: string;
  slug: string | null;
  short_description: string | null;
  price: number | string;
  vat: number | string;
  stock_quantity: number;
  image_url: string | null;
  publisher: string | null;
  authors: string | null;
};
type ProductDetail = {
  product_code: string; name: string; slug: string | null;
  short_description: string | null; description: string | null;
  unit: string; price: number | string; vat: number | string;
  stock_quantity: number; isbn: string | null; publication_year: number | null;
  publisher: string | null; authors: string[]; genres: string[];
  images: { url: string; alt: string | null; is_primary: boolean }[];
};
type CartItem = {
  product_code: string; name: string; slug: string | null;
  unit_price: number | string; quantity: number; image_url: string | null;
  available_quantity: number; line_total: number | string;
};
type Cart = { cart_id: number; items: CartItem[]; subtotal: number | string; item_count: number };
type Customer = { customer_code: string; full_name: string; email: string; phone: string | null };

const API = "/api/v1/storefront";
const money = (value: number | string | null | undefined) =>
  new Intl.NumberFormat("vi-VN", { style: "currency", currency: "VND", maximumFractionDigits: 0 }).format(Number(value || 0));
const cookie = (name: string) => {
  const prefix = encodeURIComponent(name) + "=";
  const entry = document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith(prefix));
  return entry ? decodeURIComponent(entry.slice(prefix.length)) : "";
};

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method || "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const token = cookie("bookstore_store_csrf");
    if (token) headers.set("X-CSRF-Token", token);
  }
  const response = await fetch(API + path, { ...init, method, headers, credentials: "include" });
  const payload = await response.json().catch(() => ({})) as T & { detail?: string };
  if (!response.ok) throw new Error(payload.detail || `Yêu cầu thất bại (${response.status}).`);
  return payload;
}

function StoreHeader({
  cartCount, customer, onCart, onAccount, onHome,
}: {
  cartCount: number; customer: Customer | null;
  onCart: () => void; onAccount: () => void; onHome: () => void;
}) {
  return <header className="store-header">
    <button className="store-brand" onClick={onHome} aria-label="BookHub trang chủ">
      <span className="store-brand-icon"><BookOpen size={25}/></span>
      <span><strong>BookHub</strong><small>Đọc sách, mở tương lai</small></span>
    </button>
    <div className="store-header-note"><Truck size={16}/> Giao hàng toàn quốc</div>
    <div className="store-header-actions">
      <button className="store-icon-action" onClick={onAccount} aria-label="Tài khoản">
        <UserRound size={19}/><span>{customer ? customer.full_name.split(" ").slice(-1)[0] : "Tài khoản"}</span>
      </button>
      <button className="store-icon-action store-cart-action" onClick={onCart} aria-label="Giỏ hàng">
        <ShoppingCart size={20}/><span>Giỏ hàng</span>{cartCount > 0 && <b>{cartCount}</b>}
      </button>
    </div>
  </header>;
}

function StorefrontApp() {
  const [ready, setReady] = useState(false);
  const [products, setProducts] = useState<Product[]>([]);
  const [keyword, setKeyword] = useState("");
  const [submittedKeyword, setSubmittedKeyword] = useState("");
  const [sort, setSort] = useState<"newest" | "price_asc" | "price_desc">("newest");
  const [cart, setCart] = useState<Cart | null>(null);
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [detail, setDetail] = useState<ProductDetail | null>(null);
  const [cartOpen, setCartOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const [checkoutOpen, setCheckoutOpen] = useState(false);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [paymentResult, setPaymentResult] = useState<string | null>(null);
  const [orderCode, setOrderCode] = useState("");

  const [authForm, setAuthForm] = useState({ full_name: "", email: "", phone: "", password: "" });
  const [checkout, setCheckout] = useState({
    receiver_name: "", receiver_phone: "", receiver_email: "",
    province: "", district: "", ward: "", address_detail: "", note: "",
    payment_method: "COD" as "COD" | "VNPAY",
  });

  const count = cart?.item_count || 0;
  const subtotal = Number(cart?.subtotal || 0);
  const resultParams = useMemo(() => new URLSearchParams(window.location.search), []);
  const cartHasUnavailable = (cart?.items || []).some(item => item.quantity > item.available_quantity);

  async function loadProducts(search = submittedKeyword, order = sort) {
    const query = new URLSearchParams({ keyword: search, sort: order, limit: "36", offset: "0" });
    const data = await request<{ items: Product[] }>(`/products?${query.toString()}`);
    setProducts(data.items);
  }

  async function loadCart() {
    const data = await request<Cart>("/cart");
    setCart(data);
  }

  async function loadCustomer() {
    const data = await request<{ authenticated: boolean; customer: Customer | null }>("/auth/me");
    setCustomer(data.customer);
    if (data.customer) {
      setCheckout(old => ({
        ...old,
        receiver_name: old.receiver_name || data.customer!.full_name,
        receiver_phone: old.receiver_phone || data.customer!.phone || "",
        receiver_email: old.receiver_email || data.customer!.email,
      }));
    }
  }

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const session = await request<{ ready: boolean }>("/session");
        if (!active) return;
        setReady(session.ready);
        const [catalog, cartData, account] = await Promise.all([
          request<{ items: Product[] }>("/products?limit=36&offset=0"),
          request<Cart>("/cart"),
          request<{ authenticated: boolean; customer: Customer | null }>("/auth/me"),
        ]);
        if (!active) return;
        setProducts(catalog.items);
        setCart(cartData);
        setCustomer(account.customer);
        if (account.customer) {
          setCheckout(old => ({
            ...old,
            receiver_name: account.customer!.full_name,
            receiver_phone: account.customer!.phone || "",
            receiver_email: account.customer!.email,
          }));
        }
      } catch (reason) {
        if (active) setError(reason instanceof Error ? reason.message : "Không thể tải cửa hàng.");
      }
    })();
    if (resultParams.has("payment")) {
      const result = resultParams.get("payment");
      const transaction = resultParams.get("transaction");
      if (result === "cod") {
        setPaymentResult("cod");
      } else if (transaction) {
        request<{status:string;order_code:string}>(`/payments/${encodeURIComponent(transaction)}`)
          .then(payment => {
            if (active) {
              setOrderCode(payment.order_code);
              setPaymentResult(payment.status);
            }
          })
          .catch(() => { if (active) setPaymentResult("processing"); });
      } else {
        setPaymentResult(result || "invalid");
      }
      window.history.replaceState({}, "", window.location.pathname);
    }
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!ready) return;
    loadProducts().catch(reason => setError(reason instanceof Error ? reason.message : "Không thể tải sản phẩm."));
  }, [submittedKeyword, sort, ready]);

  async function addToCart(code: string) {
    setBusy(true); setError(""); setNotice("");
    try {
      const data = await request<Cart>("/cart/items", {
        method: "POST", body: JSON.stringify({ product_code: code, quantity: 1 }),
      });
      setCart(data);
      setNotice("Đã thêm sản phẩm vào giỏ hàng.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Không thể thêm vào giỏ hàng."); }
    finally { setBusy(false); }
  }

  async function openProduct(key: string) {
    setBusy(true); setError("");
    try {
      const data = await request<{ item: ProductDetail }>(`/products/${encodeURIComponent(key)}`);
      setDetail(data.item);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Không thể tải sản phẩm."); }
    finally { setBusy(false); }
  }

  async function updateQuantity(code: string, quantity: number) {
    if (quantity < 1) return removeItem(code);
    setBusy(true); setError("");
    try {
      const data = await request<Cart>(`/cart/items/${encodeURIComponent(code)}`, {
        method: "PATCH", body: JSON.stringify({ product_code: code, quantity }),
      });
      setCart(data);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Không thể cập nhật giỏ hàng."); }
    finally { setBusy(false); }
  }

  async function removeItem(code: string) {
    setBusy(true);
    try {
      const data = await request<Cart>(`/cart/items/${encodeURIComponent(code)}`, { method: "DELETE" });
      setCart(data);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Không thể xóa sản phẩm."); }
    finally { setBusy(false); }
  }

  async function submitAuth(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const path = authMode === "register" ? "/auth/register" : "/auth/login";
      const body = authMode === "register"
        ? authForm
        : { email: authForm.email, password: authForm.password };
      await request(path, { method: "POST", body: JSON.stringify(body) });
      await Promise.all([loadCustomer(), loadCart()]);
      setAccountOpen(false);
      setAuthForm({ full_name: "", email: "", phone: "", password: "" });
      setNotice(authMode === "register" ? "Tạo tài khoản thành công." : "Đăng nhập thành công.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Không thể xác thực tài khoản."); }
    finally { setBusy(false); }
  }

  async function logout() {
    setBusy(true);
    try {
      await request("/auth/logout", { method: "POST" });
      setCustomer(null);
      setCart(null);
      setAccountOpen(false);
      window.location.reload();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Không thể đăng xuất."); }
    finally { setBusy(false); }
  }

  function beginCheckout() {
    setError("");
    setCheckoutOpen(true);
    setCartOpen(false);
    if (!customer) {
      setCheckout(old => ({
        ...old,
        receiver_name: old.receiver_name || "",
        receiver_email: old.receiver_email || "",
      }));
    }
  }

  async function placeOrder(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await request<{
        order_code: string; total: number; payment_method: string; payment_url?: string;
      }>("/orders", {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify(checkout),
      });
      setOrderCode(result.order_code);
      if (result.payment_url) {
        window.location.assign(result.payment_url);
        return;
      }
      setCheckoutOpen(false);
      setCart(null);
      await loadCart();
      setPaymentResult("cod");
      setNotice(`Đã đặt hàng thành công. Mã đơn: ${result.order_code}`);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Không thể đặt hàng."); }
    finally { setBusy(false); }
  }

  return <div className="storefront-shell">
    <StoreHeader
      cartCount={count}
      customer={customer}
      onCart={() => { setCartOpen(true); setError(""); }}
      onAccount={() => { setAccountOpen(true); setError(""); }}
      onHome={() => { setCartOpen(false); setCheckoutOpen(false); setDetail(null); window.scrollTo({ top: 0, behavior: "smooth" }); }}
    />
    <main className="store-main">
      <section className="store-hero">
        <div className="store-hero-copy">
          <span className="store-eyebrow">BOOKHUB ONLINE BOOKSTORE</span>
          <h1>Mỗi trang sách,<br/><em>một hành trình mới.</em></h1>
          <p>Khám phá thế giới tri thức, chọn cuốn sách bạn yêu và để BookHub giao đến tận nhà.</p>
          <button className="store-primary-button" onClick={() => document.getElementById("store-products")?.scrollIntoView({ behavior: "smooth" })}>
            Khám phá sách <ChevronRight size={17}/>
          </button>
        </div>
        <div className="store-hero-art" aria-hidden="true">
          <div className="store-book-stack"><span/><span/><span/><BookOpen size={76}/></div>
          <div className="store-hero-circle"/>
          <div className="store-hero-note">READ MORE<br/>LIVE MORE</div>
        </div>
      </section>

      <section className="store-benefits">
        <div><Truck size={20}/><span><b>Giao hàng toàn quốc</b><small>Nhận sách tại nhà</small></span></div>
        <div><CreditCard size={20}/><span><b>Thanh toán linh hoạt</b><small>COD hoặc VNPay online</small></span></div>
        <div><Check size={20}/><span><b>Đặt hàng dễ dàng</b><small>Hỗ trợ khách mua nhanh</small></span></div>
      </section>

      <section className="store-products-section" id="store-products">
        <div className="store-section-heading">
          <div><span className="store-eyebrow">GÓC SÁCH BOOKHUB</span><h2>Khám phá sách</h2></div>
          <div className="store-filters">
            <form className="store-search" onSubmit={event => { event.preventDefault(); setSubmittedKeyword(keyword.trim()); }}>
              <Search size={17}/><input value={keyword} onChange={event => setKeyword(event.target.value)} placeholder="Tìm tên sách, ISBN, tác giả..."/>
              <button aria-label="Tìm kiếm"><ChevronRight size={16}/></button>
            </form>
            <select value={sort} onChange={event => setSort(event.target.value as typeof sort)}>
              <option value="newest">Mới cập nhật</option>
              <option value="price_asc">Giá thấp đến cao</option>
              <option value="price_desc">Giá cao đến thấp</option>
            </select>
          </div>
        </div>
        {error && <div className="store-alert store-alert-error">{error}<button onClick={() => setError("")}><X size={14}/></button></div>}
        {notice && <div className="store-alert store-alert-success">{notice}<button onClick={() => setNotice("")}><X size={14}/></button></div>}
        <div className="store-product-grid">
          {products.map(product => (
            <article className="store-product-card" key={product.product_code}>
              <button className="store-product-image" onClick={() => openProduct(product.slug || product.product_code)}>
                {product.image_url
                  ? <img src={product.image_url} alt={product.name}/>
                  : <span className="store-placeholder-cover"><BookOpen size={42}/><small>BOOKHUB</small></span>}
              </button>
              <div className="store-product-info">
                <button className="store-product-title" onClick={() => openProduct(product.slug || product.product_code)}>{product.name}</button>
                <small>{product.authors || product.publisher || "Sách và tri thức"}</small>
                <strong className="store-price">{money(product.price)}</strong>
                <div className="store-card-bottom">
                  <span>{product.stock_quantity > 0 ? "Còn hàng" : "Tạm hết hàng"}</span>
                  <button disabled={busy || product.stock_quantity < 1} onClick={() => addToCart(product.product_code)} aria-label="Thêm vào giỏ hàng">
                    <ShoppingBag size={16}/>
                  </button>
                </div>
              </div>
            </article>
          ))}
        </div>
        {products.length === 0 && <div className="store-empty"><BookOpen size={32}/><b>Chưa tìm thấy sản phẩm</b><span>Thử một từ khóa khác nhé.</span></div>}
      </section>
    </main>

    <footer className="store-footer">
      <div className="store-brand"><span className="store-brand-icon"><BookOpen size={23}/></span><span><strong>BookHub</strong><small>Đọc sách, mở tương lai</small></span></div>
      <span>© {new Date().getFullYear()} BookHub · Nhà sách trực tuyến</span>
    </footer>

    {detail && <div className="store-overlay" onMouseDown={event => { if (event.target === event.currentTarget) setDetail(null); }}>
      <section className="store-modal store-detail-modal" role="dialog" aria-modal="true" aria-label="Chi tiết sản phẩm">
        <header><b>Chi tiết sách</b><button className="store-close" onClick={() => setDetail(null)}><X size={19}/></button></header>
        <div className="store-detail-content">
          <div className="store-detail-image">
            {detail.images[0]?.url ? <img src={detail.images[0].url} alt={detail.images[0].alt || detail.name}/> : <span className="store-placeholder-cover"><BookOpen size={48}/><small>BOOKHUB</small></span>}
          </div>
          <div className="store-detail-copy">
            <span className="store-eyebrow">{detail.publisher || "BOOKHUB"}</span>
            <h2>{detail.name}</h2>
            <p>{detail.authors.join(", ") || "Đang cập nhật tác giả"}</p>
            <strong className="store-detail-price">{money(detail.price)}</strong>
            <p>{detail.description || detail.short_description || "Thông tin giới thiệu đang được cập nhật."}</p>
            <dl>
              {detail.isbn && <div><dt>ISBN</dt><dd>{detail.isbn}</dd></div>}
              {detail.publication_year && <div><dt>Năm xuất bản</dt><dd>{detail.publication_year}</dd></div>}
              {detail.genres.length > 0 && <div><dt>Thể loại</dt><dd>{detail.genres.join(", ")}</dd></div>}
            </dl>
            <button className="store-primary-button" disabled={busy || detail.stock_quantity < 1} onClick={async () => { await addToCart(detail.product_code); setDetail(null); }}>
              <ShoppingCart size={17}/> Thêm vào giỏ hàng
            </button>
          </div>
        </div>
      </section>
    </div>}

    {cartOpen && <div className="store-overlay" onMouseDown={event => { if (event.target === event.currentTarget) setCartOpen(false); }}>
      <section className="store-modal store-cart-modal" role="dialog" aria-modal="true" aria-label="Giỏ hàng">
        <header><b>Giỏ hàng ({count})</b><button className="store-close" onClick={() => setCartOpen(false)}><X size={19}/></button></header>
        {!cart?.items.length ? <div className="store-empty"><ShoppingCart size={34}/><b>Giỏ hàng đang trống</b><span>Hãy chọn vài cuốn sách bạn yêu thích.</span></div> : <>
          <div className="store-cart-list">
            {cart.items.map(item => <div className="store-cart-row" key={item.product_code}>
              {item.image_url ? <img src={item.image_url} alt={item.name}/> : <span className="store-cart-placeholder"><BookOpen size={21}/></span>}
              <div className="store-cart-row-info"><b>{item.name}</b><small>{money(item.unit_price)}</small><span>{item.available_quantity > 0 ? `Còn có thể đặt: ${item.available_quantity}` : "Tạm hết hàng"}</span></div>
              <div className="store-quantity">
                <button disabled={busy || item.quantity <= 1} onClick={() => updateQuantity(item.product_code, item.quantity - 1)}><Minus size={13}/></button>
                <b>{item.quantity}</b>
                <button disabled={busy || item.quantity >= 50} onClick={() => updateQuantity(item.product_code, item.quantity + 1)}><Plus size={13}/></button>
              </div>
              <button className="store-remove" disabled={busy} onClick={() => removeItem(item.product_code)}><X size={15}/></button>
            </div>)}
          </div>
          <div className="store-cart-summary"><span>Tạm tính</span><strong>{money(subtotal)}</strong></div>
          <button className="store-primary-button store-full-button" disabled={busy || cartHasUnavailable} onClick={beginCheckout}>Tiến hành đặt hàng <ChevronRight size={17}/></button>
          {cartHasUnavailable && <small className="store-stock-warning">Vui lòng giảm số lượng sản phẩm vượt quá tồn khả dụng.</small>}
        </>}
      </section>
    </div>}

    {accountOpen && <div className="store-overlay" onMouseDown={event => { if (event.target === event.currentTarget) setAccountOpen(false); }}>
      <section className="store-modal store-account-modal" role="dialog" aria-modal="true" aria-label="Tài khoản khách hàng">
        <header><b>Tài khoản BookHub</b><button className="store-close" onClick={() => setAccountOpen(false)}><X size={19}/></button></header>
        {customer ? <div className="store-account-summary">
          <div className="store-account-avatar"><UserRound size={25}/></div><h3>{customer.full_name}</h3><p>{customer.email}</p><small>{customer.phone || "Chưa cập nhật số điện thoại"}</small>
          <button className="store-secondary-button" disabled={busy} onClick={logout}>Đăng xuất</button>
        </div> : <>
          <div className="store-tabs"><button className={authMode === "login" ? "active" : ""} onClick={() => setAuthMode("login")}>Đăng nhập</button><button className={authMode === "register" ? "active" : ""} onClick={() => setAuthMode("register")}>Tạo tài khoản</button></div>
          <form className="store-form" onSubmit={submitAuth}>
            {authMode === "register" && <>
              <label>Họ và tên<input required minLength={2} value={authForm.full_name} onChange={event => setAuthForm({ ...authForm, full_name: event.target.value })}/></label>
              <label>Số điện thoại<input required pattern="\+?[0-9]{9,15}" value={authForm.phone} onChange={event => setAuthForm({ ...authForm, phone: event.target.value })}/></label>
            </>}
            <label>Email<input type="email" required value={authForm.email} onChange={event => setAuthForm({ ...authForm, email: event.target.value })}/></label>
            <label>Mật khẩu<input type="password" required minLength={authMode === "register" ? 10 : 1} value={authForm.password} onChange={event => setAuthForm({ ...authForm, password: event.target.value })}/></label>
            {error && <p className="store-form-error">{error}</p>}
            <button className="store-primary-button store-full-button" disabled={busy}>{busy ? "Đang xử lý..." : authMode === "register" ? "Tạo tài khoản" : "Đăng nhập"}</button>
            <small>Khách hàng cũng có thể đặt hàng không cần đăng ký.</small>
          </form>
        </>}
      </section>
    </div>}

    {checkoutOpen && <div className="store-overlay" onMouseDown={event => { if (event.target === event.currentTarget && !busy) setCheckoutOpen(false); }}>
      <section className="store-modal store-checkout-modal" role="dialog" aria-modal="true" aria-label="Đặt hàng">
        <header><button className="store-back" onClick={() => { setCheckoutOpen(false); setCartOpen(true); }}><ArrowLeft size={17}/> Giỏ hàng</button><b>Thông tin giao hàng</b><button className="store-close" onClick={() => setCheckoutOpen(false)}><X size={19}/></button></header>
        <form onSubmit={placeOrder} className="store-form">
          <div className="store-checkout-grid">
            <label>Người nhận<input required maxLength={150} value={checkout.receiver_name} onChange={event => setCheckout({ ...checkout, receiver_name: event.target.value })}/></label>
            <label>Số điện thoại<input required pattern="\+?[0-9]{9,15}" value={checkout.receiver_phone} onChange={event => setCheckout({ ...checkout, receiver_phone: event.target.value })}/></label>
            <label className="store-wide">Email nhận thông báo<input type="email" value={checkout.receiver_email} onChange={event => setCheckout({ ...checkout, receiver_email: event.target.value })}/></label>
            <label>Tỉnh/Thành phố<input required value={checkout.province} onChange={event => setCheckout({ ...checkout, province: event.target.value })}/></label>
            <label>Quận/Huyện<input required value={checkout.district} onChange={event => setCheckout({ ...checkout, district: event.target.value })}/></label>
            <label>Phường/Xã<input value={checkout.ward} onChange={event => setCheckout({ ...checkout, ward: event.target.value })}/></label>
            <label className="store-wide">Địa chỉ chi tiết<input required value={checkout.address_detail} onChange={event => setCheckout({ ...checkout, address_detail: event.target.value })}/></label>
            <label className="store-wide">Ghi chú<textarea rows={2} value={checkout.note} onChange={event => setCheckout({ ...checkout, note: event.target.value })}/></label>
          </div>
          <div className="store-payment-options">
            <b>Phương thức thanh toán</b>
            <label className={checkout.payment_method === "COD" ? "selected" : ""}><input type="radio" name="payment" checked={checkout.payment_method === "COD"} onChange={() => setCheckout({ ...checkout, payment_method: "COD" })}/><span><b>Thanh toán khi nhận hàng (COD)</b><small>Thanh toán cho nhân viên giao hàng.</small></span></label>
            <label className={checkout.payment_method === "VNPAY" ? "selected" : ""}><input type="radio" name="payment" checked={checkout.payment_method === "VNPAY"} onChange={() => setCheckout({ ...checkout, payment_method: "VNPAY" })}/><span><b>Thanh toán online qua VNPay</b><small>Thẻ ngân hàng, ứng dụng ngân hàng hoặc VNPay-QR.</small></span><CreditCard size={20}/></label>
          </div>
          <div className="store-checkout-total"><span>Tạm tính</span><b>{money(subtotal)}</b><span>Phí vận chuyển</span><b>Theo cấu hình</b><small>Tổng tiền sẽ được máy chủ tính lại khi đặt hàng.</small></div>
          {error && <p className="store-form-error">{error}</p>}
          <button className="store-primary-button store-full-button" disabled={busy || !cart?.items.length || cartHasUnavailable}>
            {busy ? "Đang tạo đơn..." : checkout.payment_method === "VNPAY" ? "Tiếp tục thanh toán VNPay" : "Xác nhận đặt hàng"}
          </button>
        </form>
      </section>
    </div>}

    {paymentResult && <div className="store-overlay">
      <section className="store-modal store-payment-result">
        <div className={paymentResult === "failed" || paymentResult === "invalid" ? "store-result-icon failed" : "store-result-icon"}>{paymentResult === "cod" ? <Check size={32}/> : <CreditCard size={30}/>}</div>
        <h2>{paymentResult === "cod" ? "Đặt hàng thành công!" : paymentResult === "failed" ? "Thanh toán chưa thành công" : paymentResult === "invalid" ? "Không xác minh được giao dịch" : "Đã quay lại từ VNPay"}</h2>
        <p>{paymentResult === "cod"
          ? `Đơn hàng ${orderCode} đã được tiếp nhận. Nhà sách sẽ liên hệ xác nhận.`
          : "Kết quả cuối cùng được cập nhật từ máy chủ thanh toán. Vui lòng kiểm tra trạng thái đơn hàng trước khi thanh toán lại."}</p>
        <button className="store-primary-button" onClick={() => { setPaymentResult(null); setOrderCode(""); setCheckoutOpen(false); setCartOpen(false); loadCart().catch(() => undefined); }}>Tiếp tục mua sắm</button>
      </section>
    </div>}
  </div>;
}

export default StorefrontApp;
