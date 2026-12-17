import { QuantityInput } from "./QuantityInput";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { AlertCircle, ArrowLeft, LoaderCircle, Plus, RefreshCw, Search, Trash2, X } from "lucide-react";
import { apiRequest } from "./api";
import { usePersistentState } from "./usePersistentState";

type ReturnRow = {
  mapdt: string;
  ngay: string;
  mahd: string;
  tennv: string;
  reason: string;
  quantity: number;
  refund: number | string;
};
type ReturnPermissions = { can_create: boolean; can_delete: boolean };
type ReturnListResponse = { items: ReturnRow[]; permissions: ReturnPermissions };
type ReturnInvoice = { mahd: string; ngaylap: string };
type InvoiceItem = {
  product_code: string;
  product_name: string;
  unit: string;
  purchased: number;
  processed: number;
  refunded: number;
  remaining: number;
  original_price: number | string;
  isbn?: string | null;
  publication_year?: number | null;
  publisher?: string | null;
  authors?: string | null;
  genres?: string | null;
  brand?: string | null;
  brand_origin?: string | null;
  manufactured_at?: string | null;
  image_url?: string | null;
};
type InvoiceItemsResponse = {
  invoice_code: string;
  invoice_date: string;
  discount_rate: number | string;
  items: InvoiceItem[];
};
type ReturnLine = InvoiceItem & { quantity: number; condition: 0 | 1; action: 0 | 1 };
type SelectedLine = { product_code: string; quantity: number; condition: 0 | 1; action: 0 | 1 };
type RestoreProduct = { product_code: string; product_name: string };
type ReturnPreview = {
  total_refund: number | string;
  before_total: number | string;
  after_total: number | string;
  deleted_products_to_restore: RestoreProduct[];
};
type ReturnHeader = {
  mapdt: string;
  ngay: string;
  reason: string;
  refund: number | string;
  mahd: string;
  manv: string;
  tennv: string;
  ngay_hd: string | null;
};
type ReturnDetailData = { header: ReturnHeader; items: Array<{
  masp: string; tensp: string; quantity: number; condition: string; action: string;
  isbn?: string | null; publication_year?: number | null; publisher?: string | null;
  authors?: string | null; genres?: string | null; brand?: string | null;
  brand_origin?: string | null; manufactured_at?: string | null; image_url?: string | null;
}>; permissions: { can_delete: boolean } };
type Direction = "asc" | "desc";
type SortKey = "mapdt" | "ngay" | "mahd" | "tennv" | "reason" | "quantity" | "refund";

function compare(a: unknown, b: unknown): number {
  if (a == null || a === "") return b == null || b === "" ? 0 : 1;
  if (b == null || b === "") return -1;
  const x = String(a); const y = String(b);
  if (/^-?\d+(?:\.\d+)?$/.test(x) && /^-?\d+(?:\.\d+)?$/.test(y)) return Number(x) - Number(y);
  return new Intl.Collator("vi", { numeric: true, sensitivity: "base" }).compare(x, y);
}
function returnProductImage(code: string, imageUrl?: string | null): string {
  return imageUrl || "/assets/products/" + encodeURIComponent(code) + ".webp";
}
function returnProductAttributes(item: {
  isbn?: string | null; publication_year?: number | null; publisher?: string | null;
  authors?: string | null; genres?: string | null; brand?: string | null;
  brand_origin?: string | null; manufactured_at?: string | null;
}): string {
  return [
    item.isbn ? "ISBN " + item.isbn : null,
    item.publication_year ? "Năm XB " + item.publication_year : null,
    item.publisher, item.authors, item.genres, item.brand, item.brand_origin,
    item.manufactured_at ? "Ngày SX " + String(item.manufactured_at).slice(0, 10) : null,
  ].filter(Boolean).join(" · ");
}
function money(value: number | string): string {
  return Number(value || 0).toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
function dateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? String(value) : parsed.toLocaleString("vi-VN", {
    day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
  });
}
function localDate(value: Date): string {
  return value.getFullYear() + "-" + String(value.getMonth() + 1).padStart(2, "0") + "-" + String(value.getDate()).padStart(2, "0");
}
function dateRange(preset: string): readonly [string, string] {
  const today = new Date();
  const end = new Date(today);
  let start = new Date(today);
  if (preset === "yesterday") { start.setDate(today.getDate() - 1); end.setDate(today.getDate() - 1); }
  else if (preset === "last_7_days") start.setDate(today.getDate() - 6);
  else if (preset === "last_30_days") start.setDate(today.getDate() - 29);
  else if (preset === "this_week") start.setDate(today.getDate() - ((today.getDay() + 6) % 7));
  else if (preset === "this_month") start = new Date(today.getFullYear(), today.getMonth(), 1);
  else if (preset === "last_month") { const last = new Date(today.getFullYear(), today.getMonth(), 0); start = new Date(last.getFullYear(), last.getMonth(), 1); end.setTime(last.getTime()); }
  else if (preset === "this_year") start = new Date(today.getFullYear(), 0, 1);
  else if (preset === "all") start = new Date(1753, 0, 1);
  return [localDate(start), localDate(end)];
}
function Modal({ title, children, onClose, wide = false }: {
  title: string; children: React.ReactNode; onClose: () => void; wide?: boolean;
}) {
  return <div className="modal-backdrop" onMouseDown={event => { if (event.target === event.currentTarget) onClose(); }}>
    <section className={"business-modal " + (wide ? "business-modal-wide" : "")} role="dialog" aria-modal="true" aria-label={title}>
      <header className="modal-header"><h2>{title}</h2><button className="icon-button" onClick={onClose} aria-label="Đóng"><X size={18}/></button></header>
      {children}
    </section>
  </div>;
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

function ReturnCreator({ onClose, onSaved }: { onClose: () => void; onSaved: (message: string) => void }) {
  const [invoices, setInvoices] = useState<ReturnInvoice[]>([]);
  const [invoiceCode, setInvoiceCode] = useState("");
  const [invoiceSearch, setInvoiceSearch] = useState("");
  const [invoiceData, setInvoiceData] = useState<InvoiceItemsResponse | null>(null);
  const [lines, setLines] = useState<ReturnLine[]>([]);
  const [reason, setReason] = useState("");
  const [loadingInvoices, setLoadingInvoices] = useState(true);
  const [loadingItems, setLoadingItems] = useState(false);
  const [saving, setSaving] = useState(false);
  const [preview, setPreview] = useState<ReturnPreview | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [previewError, setPreviewError] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    apiRequest<{ items: ReturnInvoice[] }>("/api/v1/returns/eligible-invoices")
      .then(result => {
        if (cancelled) return;
        setInvoices(result.items);
        if (result.items.length) {
          setInvoiceCode(result.items[0].mahd);
          setInvoiceSearch(result.items[0].mahd + " | " + dateTime(result.items[0].ngaylap));
        }
      })
      .catch(reason => {
        if (!cancelled) setError(reason instanceof Error ? reason.message : "Không thể tải hóa đơn đủ điều kiện.");
      })
      .finally(() => { if (!cancelled) setLoadingInvoices(false); });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    if (!invoiceCode) {
      setInvoiceData(null); setLines([]); setPreview(null); return;
    }
    let cancelled = false;
    setLoadingItems(true); setError(""); setPreview(null);
    apiRequest<InvoiceItemsResponse>("/api/v1/returns/invoice/" + encodeURIComponent(invoiceCode) + "/items")
      .then(result => {
        if (cancelled) return;
        setInvoiceData(result);
        setLines(result.items.map(item => ({ ...item, quantity: 0, condition: 1, action: 0 })));
      })
      .catch(reason => {
        if (!cancelled) { setInvoiceData(null); setLines([]); setError(reason instanceof Error ? reason.message : "Không thể tải sản phẩm trong hóa đơn."); }
      })
      .finally(() => { if (!cancelled) setLoadingItems(false); });
    return () => { cancelled = true; };
  }, [invoiceCode]);

  const filteredInvoices = invoices.filter(item =>
    (item.mahd + " " + dateTime(item.ngaylap)).toLocaleLowerCase("vi").includes(invoiceSearch.trim().toLocaleLowerCase("vi"))
  ).sort((a, b) => a.mahd.localeCompare(b.mahd, "vi", { numeric: true, sensitivity: "base" }));

  function chooseInvoice(item: ReturnInvoice) {
    if (invoiceCode !== item.mahd) {
      setInvoiceData(null); setLines([]); setPreview(null); setPreviewing(false); setPreviewError("");
    }
    setInvoiceCode(item.mahd);
    setInvoiceSearch(item.mahd + " | " + dateTime(item.ngaylap));
  }

  function selectTypedInvoice() {
    const typed = invoiceSearch.trim().toLocaleLowerCase("vi");
    const match = invoices.find(item =>
      item.mahd.toLocaleLowerCase("vi") === typed ||
      (item.mahd + " | " + dateTime(item.ngaylap)).toLocaleLowerCase("vi") === typed
    );
    if (match) chooseInvoice(match);
    else if (typed) setInvoiceCode("");
  }

  const selected = useMemo<SelectedLine[]>(
    () => lines.filter(line => line.quantity > 0).map(line => ({
      product_code: line.product_code, quantity: line.quantity,
      condition: line.condition, action: line.action,
    })),
    [lines],
  );
  const selectedJson = useMemo(() => JSON.stringify(selected), [selected]);

  useEffect(() => {
    if (!invoiceCode || selected.length === 0) {
      setPreview(null); setPreviewing(false); setPreviewError("");
      return;
    }
    if (selected.some(item => item.action === 1 && item.condition !== 0)) {
      setPreview(null); setPreviewing(false);
      setPreviewError("Chỉ được đổi sản phẩm cùng mã khi hàng trả đã hỏng.");
      return;
    }
    let cancelled = false;
    setPreview(null);
    setPreviewing(true);
    setPreviewError("");
    apiRequest<ReturnPreview>("/api/v1/returns/preview", {
      method: "POST", body: JSON.stringify({ invoice_code: invoiceCode, items: selected }),
    }).then(result => {
      if (!cancelled) { setPreview(result); setPreviewError(""); }
    }).catch(reason => {
      if (!cancelled) {
        setPreview(null);
        setPreviewError(reason instanceof Error ? reason.message : "Không thể tính tiền hoàn.");
      }
    }).finally(() => {
      if (!cancelled) setPreviewing(false);
    });
    return () => { cancelled = true; };
  }, [invoiceCode, selectedJson]);

  function updateLine(code: string, field: "quantity" | "condition" | "action", value: string) {
    setPreview(null); setPreviewError(""); setPreviewing(true);
    setLines(old => old.map(line => {
      if (line.product_code !== code) return line;
      if (field === "quantity") return { ...line, quantity: Math.max(0, Math.min(line.remaining, Math.trunc(Number(value) || 0))) };
      if (field === "condition") return { ...line, condition: Number(value) as 0 | 1 };
      return { ...line, action: Number(value) as 0 | 1 };
    }));
  }

  async function submit() {
    if (!invoiceCode) { setError("Vui lòng chọn hóa đơn."); return; }
    if (!reason.trim()) { setError("Vui lòng nhập lý do đổi trả."); return; }
    if (!selected.length) { setError("Vui lòng chọn ít nhất một sản phẩm cần xử lý."); return; }
    if (selected.some(item => item.action === 1 && item.condition !== 0)) {
      setError("Chỉ được đổi sản phẩm cùng mã khi hàng trả đã hỏng."); return;
    }
    if (!preview) { setError(previewError || "Chưa tính được tiền hoàn. Vui lòng kiểm tra lại các dòng hàng."); return; }

    let confirmedRestoreCodes: string[] = [];
    const restoreProducts = preview.deleted_products_to_restore || [];
    if (restoreProducts.length) {
      const listing = restoreProducts.map(item => "• " + item.product_name + " (" + item.product_code + ")").join("\n");
      const confirmed = window.confirm(
        "Các sản phẩm sau đã ngừng kinh doanh hoặc bị xóa mềm:\n\n" + listing +
        "\n\nHoàn hàng nguyên vẹn sẽ khôi phục sản phẩm và cộng lại tồn kho. Bạn có chắc chắn muốn tiếp tục?",
      );
      if (!confirmed) return;
      confirmedRestoreCodes = restoreProducts.map(item => item.product_code);
    }

    setSaving(true); setError("");
    try {
      const result = await apiRequest<{ mapdt: string; mahd: string; total_refund: number | string; restored_products: string[] }>(
        "/api/v1/returns",
        { method: "POST", body: JSON.stringify({
          invoice_code: invoiceCode, reason: reason.trim(), items: selected,
          confirmed_restore_codes: confirmedRestoreCodes,
        }) },
      );
      const restored = result.restored_products?.length
        ? " Đã khôi phục sản phẩm: " + result.restored_products.join(", ") + "."
        : "";
      onSaved("Đã lập phiếu " + result.mapdt + " cho hóa đơn " + result.mahd +
        ". Tổng tiền hoàn: " + money(result.total_refund) + " đ." + restored);
    } catch (reasonValue) {
      setError(reasonValue instanceof Error ? reasonValue.message : "Không thể lập phiếu đổi trả.");
    } finally { setSaving(false); }
  }

  const selectedQuantity = selected.reduce((sum, item) => sum + item.quantity, 0);
  return <section className="pos-page-shell return-pos-page" aria-label="Lập phiếu đổi trả">
    <div className="pos-page-header">
      <div><h2>Lập phiếu đổi trả</h2><p>Chọn hóa đơn gốc, xác định hàng trả và kiểm tra khoản hoàn trước khi lưu</p></div>
      <button type="button" className="secondary-button" onClick={onClose} disabled={saving}><ArrowLeft size={16}/> Quay lại</button>
    </div>
    <div className="pos-page-content">
      <div className="business-form pos-layout return-pos-layout">
        <section className="pos-main">
          <section className="pos-panel return-invoice-panel">
            <div className="pos-panel-heading">
              <div><h3>Hóa đơn gốc</h3><p>Tìm theo mã hóa đơn để tải các mặt hàng còn đủ điều kiện đổi trả</p></div>
              {invoiceCode && <span className="pos-count">{invoiceCode}</span>}
            </div>
            <label className="pos-search-field">
              <span>Tìm hóa đơn gốc *</span>
              <div className="pos-search-control"><Search size={17}/><input aria-label="Hóa đơn gốc" value={invoiceSearch} onChange={event => { setInvoiceSearch(event.target.value); setInvoiceCode(""); }} onBlur={selectTypedInvoice} onKeyDown={event => { if (event.key === "Enter") { event.preventDefault(); selectTypedInvoice(); } }} disabled={loadingInvoices || !invoices.length} placeholder="Nhập mã hóa đơn..."/></div>
              {invoiceSearch.trim() && !invoices.some(item => item.mahd === invoiceCode) && <div className="return-invoice-results">{filteredInvoices.map(item => <button type="button" key={item.mahd} onMouseDown={event => event.preventDefault()} onClick={() => chooseInvoice(item)}><strong>{item.mahd}</strong><small>{dateTime(item.ngaylap)}</small></button>)}</div>}
            </label>
            {loadingInvoices && <div className="return-loading"><LoaderCircle size={16} className="spin"/> Đang tải hóa đơn đủ điều kiện...</div>}
            {invoiceData && <div className="return-invoice-banner">
              <div><span>Hóa đơn</span><strong>{invoiceData.invoice_code}</strong></div>
              <div><span>Ngày lập</span><strong>{dateTime(invoiceData.invoice_date)}</strong></div>
              <div><span>Giảm giá gốc</span><strong>{money(invoiceData.discount_rate)}%</strong></div>
            </div>}
            {!loadingInvoices && !invoices.length && <div className="return-empty-state">Không có hóa đơn nào đủ điều kiện đổi trả.</div>}
          </section>

          <section className="pos-panel return-lines-panel">
            <div className="pos-panel-heading">
              <div><h3>Sản phẩm trong hóa đơn</h3><p>Đối chiếu số lượng đã mua, đã xử lý và số lượng còn có thể trả</p></div>
              <span className="pos-count">{selected.length} dòng · {selectedQuantity} sản phẩm trả</span>
            </div>
            {loadingItems ? <div className="return-loading"><LoaderCircle size={16} className="spin"/> Đang tải sản phẩm...</div> :
              invoiceData ? <div className="table-card pos-cart-card return-cart-card">
                <div className="table-scroll">
                  <table className="data-table return-cart-table">
                    <thead><tr><th>Mã SP</th><th>Sản phẩm</th><th>Đã mua</th><th>Đã xử lý</th><th>Còn lại</th><th>Số lượng trả</th><th>Tình trạng hàng</th><th>Hình thức xử lý</th></tr></thead>
                    <tbody>
                      {lines.map(line => <tr key={line.product_code} className={line.quantity > 0 ? "return-selected-row" : ""}>
                        <td className="code-cell">{line.product_code}</td><td><div className="catalog-cart-product"><img src={returnProductImage(line.product_code,line.image_url)} alt="" loading="lazy" onError={event=>{event.currentTarget.src="/assets/products/placeholder.svg";}}/><span>{line.product_name}{returnProductAttributes(line)&&<small>{returnProductAttributes(line)}</small>}</span></div></td>
                        <td data-label="Đã mua">{line.purchased}</td>
                        <td data-label="Đã xử lý">{line.processed}</td>
                        <td data-label="Còn lại">{line.remaining}</td>
                        <td data-label="Số lượng trả"><QuantityInput label={"Số lượng trả " + line.product_code}
                          min={0} max={Math.min(line.remaining, 999999)} value={line.quantity} disabled={saving || !line.remaining}
                          onChange={n => updateLine(line.product_code, "quantity", String(n))}/></td>
                        <td data-label="Tình trạng hàng"><select aria-label={"Tình trạng " + line.product_code} value={line.condition} onChange={event => updateLine(line.product_code, "condition", event.target.value)}><option value={1}>Còn nguyên vẹn</option><option value={0}>Đã hỏng</option></select></td>
                        <td data-label="Hình thức xử lý"><select aria-label={"Hình thức " + line.product_code} value={line.action} onChange={event => updateLine(line.product_code, "action", event.target.value)}><option value={0}>Hoàn tiền</option><option value={1}>Đổi cùng mã</option></select></td>
                      </tr>)}
                      {!lines.length && <tr><td colSpan={8} className="empty-cell">Hóa đơn này không còn sản phẩm đủ điều kiện đổi trả.</td></tr>}
                    </tbody>
                  </table>
                </div>
              </div> : <div className="return-empty-state">Chọn hóa đơn gốc để hiển thị các mặt hàng có thể xử lý.</div>}
          </section>
        </section>

        <aside className="pos-side return-pos-side">
          <section className="pos-panel return-reason-panel">
            <div className="pos-panel-heading"><div><h3>Thông tin xử lý</h3><p>Ghi rõ nguyên nhân khách trả hàng</p></div></div>
            <label className="pos-fields return-reason-field">Lý do đổi trả *
              <input aria-label="Lý do đổi trả" value={reason} onChange={event => setReason(event.target.value)} maxLength={255} placeholder="Ví dụ: Sách bị lỗi, in thiếu trang..."/>
            </label>
            <div className="return-policy-hint">Mỗi mặt hàng cần chọn tình trạng thực tế. Hàng đổi cùng mã chỉ áp dụng khi sản phẩm trả đã hỏng.</div>
          </section>

          <section className="pos-panel return-summary-panel">
            <div className="pos-panel-heading"><div><h3>Tổng kết đổi trả</h3><p>Giá trị được hệ thống tính từ hóa đơn gốc</p></div></div>
            <div className="return-summary-stats">
              <div><span>Dòng hàng chọn</span><strong>{selected.length}</strong></div>
              <div><span>Tổng số lượng trả</span><strong>{selectedQuantity}</strong></div>
            </div>
            {previewing && <div className="return-loading"><LoaderCircle size={15} className="spin"/> Đang tính tiền hoàn...</div>}
            {previewError && <ErrorText message={previewError}/>}
            {preview && <>
              <div className="return-summary-values">
                <div><span>Tổng trước khi trả</span><strong>{money(preview.before_total)} đ</strong></div>
                <div><span>Tổng sau khi trả</span><strong>{money(preview.after_total)} đ</strong></div>
                <div className="return-refund-total"><span>Tiền hoàn dự kiến</span><strong>{money(preview.total_refund)} đ</strong></div>
              </div>
              {preview.deleted_products_to_restore.length > 0 && <div className="inline-notice" role="status">Sản phẩm đã ngừng kinh doanh sẽ yêu cầu xác nhận khôi phục trước khi hoàn hàng.</div>}
            </>}
            {!preview && !previewing && !previewError && <div className="return-summary-empty">Chọn số lượng trả ở bảng bên trái để tính khoản hoàn dự kiến.</div>}
            <ErrorText message={error}/>
            <div className="pos-actions pos-actions-stack return-pos-actions">
              <button type="button" className="secondary-button" onClick={onClose} disabled={saving}>Quay lại danh sách</button>
              <button type="button" className="primary-button" disabled={saving || previewing || loadingInvoices || loadingItems || !selected.length || !preview || !reason.trim()} onClick={() => void submit()}>
                {saving ? "Đang lập phiếu..." : previewing ? "Đang tính tiền..." : "Xác nhận lập phiếu"}
              </button>
            </div>
          </section>
        </aside>
      </div>
    </div>
  </section>;
}

function ReturnDetail({ data, error, onClose, onDelete }: {
  data: ReturnDetailData; error: string; onClose: () => void; onDelete: () => void;
}) {
  const header = data.header;
  return <Modal title={"Chi tiết phiếu " + header.mapdt} onClose={onClose} wide>
    <div className="detail-content">
      <ErrorText message={error}/>
      <div className="detail-grid">
        <div className="detail-field"><span>Mã phiếu</span><strong>{header.mapdt}</strong></div>
        <div className="detail-field"><span>Ngày xử lý</span><strong>{dateTime(header.ngay)}</strong></div>
        <div className="detail-field"><span>Hóa đơn gốc</span><strong>{header.mahd} · {dateTime(header.ngay_hd)}</strong></div>
        <div className="detail-field"><span>Nhân viên xử lý</span><strong>{header.tennv} ({header.manv})</strong></div>
        <div className="detail-field"><span>Lý do</span><strong>{header.reason}</strong></div>
        <div className="detail-field"><span>Tổng tiền hoàn</span><strong>{money(header.refund)} đ</strong></div>
      </div>
      <h3 className="return-detail-heading">Chi tiết sản phẩm</h3>
      <div className="table-scroll">
        <table className="data-table return-detail-table"><thead><tr><th>Mã SP</th><th>Sản phẩm</th><th>Số lượng</th><th>Tình trạng hàng</th><th>Hình thức xử lý</th></tr></thead>
          <tbody>{data.items.map((item, index) => <tr key={item.masp + "-" + index}><td>{item.masp}</td><td><div className="catalog-cart-product"><img src={returnProductImage(item.masp,item.image_url)} alt="" loading="lazy" onError={event=>{event.currentTarget.src="/assets/products/placeholder.svg";}}/><span>{item.tensp}{returnProductAttributes(item)&&<small>{returnProductAttributes(item)}</small>}</span></div></td><td>{item.quantity}</td><td>{item.condition}</td><td>{item.action}</td></tr>)}</tbody>
        </table>
      </div>
      <div className="modal-actions">
        {data.permissions.can_delete && <button className="danger-button" onClick={onDelete}><Trash2 size={15}/>Xóa phiếu và đảo tồn kho</button>}
        <button className="secondary-button" onClick={onClose}>Đóng</button>
      </div>
    </div>
  </Modal>;
}

export function ReturnsPage() {
  const today = new Date();
  const [startDate, setStartDate] = usePersistentState("bookhub.pageState.returns.startDate", () => localDate(new Date(today.getFullYear(), today.getMonth(), 1)));
  const [endDate, setEndDate] = usePersistentState("bookhub.pageState.returns.endDate", () => localDate(today));
  const [quick, setQuick] = usePersistentState("bookhub.pageState.returns.quick", "this_month");
  const [keyword, setKeyword] = usePersistentState("bookhub.pageState.returns.keyword", "");
  const [items, setItems] = useState<ReturnRow[]>([]);
  const [permissions, setPermissions] = useState<ReturnPermissions>({ can_create: false, can_delete: false });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [creating, setCreating] = useState(false);
  const [detail, setDetail] = useState<ReturnDetailData | null>(null);
  const [sortKey, setSortKey] = usePersistentState<SortKey>("bookhub.pageState.returns.sortKey", "ngay");
  const [direction, setDirection] = usePersistentState<Direction>("bookhub.pageState.returns.direction", "desc");

  const sorted = useMemo(
    () => [...items].sort((a, b) => compare(a[sortKey], b[sortKey]) * (direction === "asc" ? 1 : -1)),
    [items, sortKey, direction],
  );

  const load = useCallback(async (from: string, to: string, term: string) => {
    if (!from || !to || from > to) { setError("Ngày bắt đầu không được lớn hơn ngày kết thúc."); return; }
    setLoading(true); setError("");
    try {
      const result = await apiRequest<ReturnListResponse>(
        "/api/v1/returns?start_date=" + from + "&end_date=" + to + "&keyword=" + encodeURIComponent(term),
      );
      setItems(result.items);
      setPermissions(result.permissions);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể tải danh sách phiếu đổi trả.");
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { void load(startDate, endDate, keyword.trim()); }, [load]);

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void load(startDate, endDate, keyword.trim());
  }
  function applyQuick(preset: string) {
    setQuick(preset);
    if (preset === "custom") return;
    const [from, to] = dateRange(preset);
    setStartDate(from); setEndDate(to);
    void load(from, to, keyword.trim());
  }

  async function openDetail(code: string) {
    setError("");
    try {
      const result = await apiRequest<ReturnDetailData>("/api/v1/returns/" + encodeURIComponent(code));
      setDetail(result);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể tải chi tiết phiếu đổi trả.");
    }
  }

  async function deleteCurrentReturn() {
    if (!detail) return;
    const code = detail.header.mapdt;
    const confirmed = window.confirm(
      "Xóa phiếu " + code + "? Hệ thống sẽ đảo ngược biến động tồn kho do phiếu tạo ra. " +
      "Khoản tiền đã hoàn thực tế cho khách không tự được thu hồi.",
    );
    if (!confirmed) return;
    setError("");
    try {
      await apiRequest("/api/v1/returns/" + encodeURIComponent(code), { method: "DELETE" });
      setDetail(null);
      setNotice("Đã xóa phiếu " + code + " và đảo biến động tồn kho.");
      await load(startDate, endDate, keyword.trim());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể xóa phiếu đổi trả.");
    }
  }

  function changeSort(key: SortKey) {
    if (sortKey === key) setDirection(old => old === "asc" ? "desc" : "asc");
    else { setSortKey(key); setDirection("asc"); }
  }

  return <section className="business-page">
    <div className="business-toolbar return-list-toolbar">
      <form className="search-bar import-filter" onSubmit={search}>
        <div className="search-input-wrap"><Search size={16}/><input value={keyword} onChange={event => setKeyword(event.target.value)} placeholder="Tìm mã phiếu, mã hóa đơn, lý do hoặc nhân viên..."/></div>
        <label className="quick-date-filter">Lọc nhanh<select aria-label="Lọc nhanh" value={quick} onChange={event => applyQuick(event.target.value)}><option value="custom">Tùy chỉnh</option><option value="today">Hôm nay</option><option value="yesterday">Hôm qua</option><option value="last_7_days">7 ngày qua</option><option value="last_30_days">30 ngày qua</option><option value="this_week">Tuần này</option><option value="this_month">Tháng này</option><option value="last_month">Tháng trước</option><option value="this_year">Năm nay</option><option value="all">Toàn bộ</option></select></label>
        <label>Từ ngày<input type="date" value={startDate} onChange={event => {setStartDate(event.target.value);setQuick("custom");}}/></label>
        <label>Đến ngày<input type="date" value={endDate} onChange={event => {setEndDate(event.target.value);setQuick("custom");}}/></label>
        <button className="secondary-button" type="submit">Tìm kiếm</button>
        <button type="button" className="text-button" onClick={() => {setKeyword("");setQuick("all");const [from,to]=dateRange("all");setStartDate(from);setEndDate(to);void load(from,to,"");}}>Xóa lọc</button>
      </form>
      <div className="toolbar-actions return-list-actions">
        <button className="secondary-button" onClick={() => void load(startDate, endDate, keyword.trim())} disabled={loading}><RefreshCw size={15}/>Làm mới</button>
        {permissions.can_create && <button className="primary-button" onClick={() => setCreating(true)}><Plus size={16}/>Lập phiếu đổi trả</button>}
      </div>
    </div>

    {notice && <div className="inline-notice" role="status">{notice}<button type="button" onClick={() => setNotice("")} aria-label="Đóng thông báo"><X size={14}/></button></div>}
    <ErrorText message={error}/>
    <div className="table-card">
      <div className="table-footer">Tổng số phiếu đổi trả: {items.length}</div>
      <div className="table-scroll"><table className="data-table return-list-table">
        <thead><tr>
          <th><SortHead label="Mã phiếu" active={sortKey === "mapdt"} direction={direction} onClick={() => changeSort("mapdt")}/></th>
          <th><SortHead label="Ngày đổi trả" active={sortKey === "ngay"} direction={direction} onClick={() => changeSort("ngay")}/></th>
          <th><SortHead label="Mã hóa đơn" active={sortKey === "mahd"} direction={direction} onClick={() => changeSort("mahd")}/></th>
          <th><SortHead label="Nhân viên" active={sortKey === "tennv"} direction={direction} onClick={() => changeSort("tennv")}/></th>
          <th><SortHead label="Lý do" active={sortKey === "reason"} direction={direction} onClick={() => changeSort("reason")}/></th>
          <th><SortHead label="Số lượng" active={sortKey === "quantity"} direction={direction} onClick={() => changeSort("quantity")}/></th>
          <th><SortHead label="Tiền hoàn" active={sortKey === "refund"} direction={direction} onClick={() => changeSort("refund")}/></th>
        </tr></thead>
        <tbody>
          {loading ? <tr><td colSpan={7} className="empty-cell"><LoaderCircle size={16}/> Đang tải dữ liệu...</td></tr>
            : sorted.length === 0 ? <tr><td colSpan={7} className="empty-cell">Không có phiếu đổi trả trong khoảng ngày đã chọn.</td></tr>
            : sorted.map(item => <tr key={item.mapdt} onClick={() => void openDetail(item.mapdt)} className="interactive-row">
              <td><button className="table-link" onClick={event => { event.stopPropagation(); void openDetail(item.mapdt); }}>{item.mapdt}</button></td><td>{dateTime(item.ngay)}</td><td>{item.mahd}</td>
              <td>{item.tennv}</td><td>{item.reason}</td><td>{item.quantity}</td><td>{money(item.refund)} đ</td>
              
            </tr>)}
        </tbody>
      </table></div>
    </div>
    {creating && <ReturnCreator onClose={() => setCreating(false)} onSaved={message => {
      setCreating(false); setNotice(message); void load(startDate, endDate, keyword.trim());
    }}/>}
    {detail && <ReturnDetail data={detail} error={error} onClose={() => setDetail(null)} onDelete={() => void deleteCurrentReturn()}/>}
  </section>;
}
