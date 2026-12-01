import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { Ban, Eye, LoaderCircle, Pencil, Plus, RefreshCw, RotateCcw, Search, X } from "lucide-react";
import { apiRequest } from "./api";

type Supplier = {
  mancc: string;
  tenncc: string;
  sdt: string | null;
  diachi: string | null;
  mst: string | null;
  is_deleted: boolean;
};
type SupplierPermissions = { can_manage: boolean };
type SupplierListResponse = { items: Supplier[]; permissions: SupplierPermissions };
type SupplierSortKey = "mancc" | "tenncc" | "sdt" | "diachi" | "mst" | "is_deleted";
type SortDirection = "asc" | "desc";

function compareValues(a: unknown, b: unknown): number {
  if (a === null || a === undefined || a === "") return b === null || b === undefined || b === "" ? 0 : 1;
  if (b === null || b === undefined || b === "") return -1;
  if (typeof a === "boolean" && typeof b === "boolean") return Number(a) - Number(b);
  const left = String(a);
  const right = String(b);
  if (/^-?\d+(?:\.\d+)?$/.test(left) && /^-?\d+(?:\.\d+)?$/.test(right)) return Number(left) - Number(right);
  return new Intl.Collator("vi", { numeric: true, sensitivity: "base" }).compare(left, right);
}

function SortButton({ label, active, direction, onClick }: {
  label: string; active: boolean; direction: SortDirection; onClick: () => void;
}) {
  return <button type="button" className="table-sort-button" onClick={onClick}>
    {label}<span aria-hidden="true">{active ? (direction === "asc" ? "↑" : "↓") : "↕"}</span>
  </button>;
}

function SupplierModal({ supplier, codePreview, onClose, onSaved }: {
  supplier: Supplier | null; codePreview: string; onClose: () => void; onSaved: () => void;
}) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const editing = supplier !== null;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const name = String(form.get("name") || "").trim();
    const phone = String(form.get("phone") || "").trim() || null;
    const address = String(form.get("address") || "").trim() || null;
    const tax = String(form.get("tax") || "").trim() || null;
    if (!name) {
      setError("Vui lòng nhập tên nhà cung cấp.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      const payload = { name, phone, address, tax };
      if (supplier) {
        await apiRequest("/api/v1/suppliers/" + encodeURIComponent(supplier.mancc), {
          method: "PUT", body: JSON.stringify(payload),
        });
      } else {
        await apiRequest("/api/v1/suppliers", { method: "POST", body: JSON.stringify(payload) });
      }
      onSaved();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể lưu nhà cung cấp.");
    } finally {
      setSaving(false);
    }
  }

  return <div className="modal-backdrop" onMouseDown={event => { if (event.target === event.currentTarget) onClose(); }}>
    <section className="business-modal" role="dialog" aria-modal="true" aria-label={editing ? "Chỉnh sửa nhà cung cấp" : "Thêm nhà cung cấp"}>
      <header className="modal-header">
        <h2>{editing ? "Chỉnh sửa nhà cung cấp" : "Thêm nhà cung cấp"}</h2>
        <button className="icon-button" onClick={onClose} aria-label="Đóng"><X size={19}/></button>
      </header>
      <form className="business-form" onSubmit={submit}>
        {error && <div className="business-error">{error}</div>}
        <label>Mã nhà cung cấp<input value={supplier?.mancc || codePreview || "Tự động khi lưu"} readOnly/></label>
        <label>Tên nhà cung cấp *<input name="name" defaultValue={supplier?.tenncc || ""} maxLength={100} required autoFocus/></label>
        <label>Số điện thoại<input name="phone" defaultValue={supplier?.sdt || ""} maxLength={15}/></label>
        <label>Địa chỉ<input name="address" defaultValue={supplier?.diachi || ""} maxLength={255}/></label>
        <label>Mã số thuế<input name="tax" defaultValue={supplier?.mst || ""} maxLength={20}/></label>
        <div className="modal-actions">
          <button type="button" className="secondary-button" onClick={onClose}>Hủy</button>
          <button className="primary-button" disabled={saving}>{saving ? "Đang lưu..." : editing ? "Lưu thay đổi" : "Thêm nhà cung cấp"}</button>
        </div>
      </form>
    </section>
  </div>;
}

function SupplierDetailModal({ supplier, canManage, onEdit, onToggleStatus, onClose }: {
  supplier: Supplier; canManage: boolean; onEdit: () => void; onToggleStatus: () => void; onClose: () => void;
}) {
  const fields: Array<[string, string]> = [
    ["Mã nhà cung cấp", supplier.mancc],
    ["Tên nhà cung cấp", supplier.tenncc],
    ["Số điện thoại", supplier.sdt || "—"],
    ["Địa chỉ", supplier.diachi || "—"],
    ["Mã số thuế", supplier.mst || "—"],
    ["Trạng thái", supplier.is_deleted ? "Ngừng hoạt động" : "Đang hoạt động"],
  ];
  return <div className="modal-backdrop" onMouseDown={event => { if (event.target === event.currentTarget) onClose(); }}>
    <section className="business-modal" role="dialog" aria-modal="true" aria-label="Chi tiết nhà cung cấp">
      <header className="modal-header">
        <h2>Chi tiết nhà cung cấp</h2>
        <button className="icon-button" onClick={onClose} aria-label="Đóng"><X size={19}/></button>
      </header>
      <div className="detail-content">
        <div className="detail-grid">
          {fields.map(([label, value]) => <div className="detail-field" key={label}><span>{label}</span><strong>{value}</strong></div>)}
        </div>
        <div className="modal-actions">
          {canManage && !supplier.is_deleted && <button className="secondary-button" onClick={onEdit}><Pencil size={15}/>Chỉnh sửa</button>}
          {canManage && <button className={supplier.is_deleted ? "secondary-button" : "danger-button"} onClick={onToggleStatus}>
            {supplier.is_deleted ? <RotateCcw size={15}/> : <Ban size={15}/>}
            {supplier.is_deleted ? "Kích hoạt lại" : "Ngừng hoạt động"}
          </button>}
          <button className="secondary-button" onClick={onClose}>Đóng</button>
        </div>
      </div>
    </section>
  </div>;
}

export function SuppliersPage() {
  const [items, setItems] = useState<Supplier[]>([]);
  const [canManage, setCanManage] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [query, setQuery] = useState("");
  const [showInactive, setShowInactive] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState<Supplier | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [codePreview, setCodePreview] = useState("");
  const [viewing, setViewing] = useState<Supplier | null>(null);
  const [confirmStatus, setConfirmStatus] = useState<Supplier | null>(null);
  const [busy, setBusy] = useState(false);
  const [sortKey, setSortKey] = useState<SupplierSortKey>("mancc");
  const [sortDirection, setSortDirection] = useState<SortDirection>("asc");
  const sortedItems = useMemo(
    () => [...items].sort((a, b) => compareValues(a[sortKey], b[sortKey]) * (sortDirection === "asc" ? 1 : -1)),
    [items, sortKey, sortDirection],
  );

  const load = useCallback(async (term: string, includeInactive: boolean) => {
    setLoading(true);
    setError("");
    try {
      const result = await apiRequest<SupplierListResponse>(
        "/api/v1/suppliers?keyword=" + encodeURIComponent(term) + "&show_inactive=" + String(includeInactive),
      );
      setItems(result.items);
      setCanManage(result.permissions.can_manage);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể tải danh sách nhà cung cấp.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void load("", false); }, [load]);

  function search(event: FormEvent) {
    event.preventDefault();
    const term = keyword.trim();
    setQuery(term);
    void load(term, showInactive);
  }

  async function addSupplier() {
    setError("");
    try {
      const result = await apiRequest<{ code: string }>("/api/v1/suppliers/next-code");
      setCodePreview(result.code);
    } catch (reason) {
      setCodePreview("");
      setError(reason instanceof Error ? reason.message : "Mã sẽ được tạo tự động khi lưu.");
    }
    setEditing(null);
    setFormOpen(true);
  }

  async function openDetail(code: string) {
    setError("");
    try {
      const result = await apiRequest<{ item: Supplier }>("/api/v1/suppliers/" + encodeURIComponent(code));
      setViewing(result.item);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể tải chi tiết nhà cung cấp.");
    }
  }

  async function openEdit(supplier: Supplier) {
    setError("");
    try {
      const result = await apiRequest<{ item: Supplier }>("/api/v1/suppliers/" + encodeURIComponent(supplier.mancc));
      if (result.item.is_deleted) {
        setError("Nhà cung cấp đã ngừng hoạt động; hãy kích hoạt lại trước khi chỉnh sửa.");
        return;
      }
      setEditing(result.item);
      setViewing(null);
      setFormOpen(true);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể tải nhà cung cấp để chỉnh sửa.");
    }
  }

  async function changeStatus() {
    if (!confirmStatus) return;
    setBusy(true);
    setError("");
    const inactive = !confirmStatus.is_deleted;
    try {
      await apiRequest("/api/v1/suppliers/" + encodeURIComponent(confirmStatus.mancc) + "/status", {
        method: "PATCH", body: JSON.stringify({ inactive }),
      });
      setConfirmStatus(null);
      setViewing(null);
      await load(query, showInactive);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể thay đổi trạng thái nhà cung cấp.");
    } finally {
      setBusy(false);
    }
  }

  function toggleSort(key: SupplierSortKey) {
    if (sortKey === key) setSortDirection(value => value === "asc" ? "desc" : "asc");
    else { setSortKey(key); setSortDirection("asc"); }
  }

  return <section className="business-page">
    <div className="business-toolbar">
      <p className="business-description">Quản lý thông tin nhà cung cấp. Nhà cung cấp đã có phiếu nhập được giữ lịch sử bằng trạng thái ngừng hoạt động, không xóa vật lý.</p>
      <div className="toolbar-actions">
        {canManage && <button className="primary-button action-button" onClick={() => void addSupplier()}><Plus size={16}/>Thêm nhà cung cấp</button>}
        <button className="secondary-button action-button" onClick={() => void load(query, showInactive)}><RefreshCw size={15}/>Làm mới</button>
      </div>
    </div>
    <form className="search-bar" onSubmit={search}>
      <div className="search-input-wrap"><Search size={17}/><input value={keyword} onChange={event => setKeyword(event.target.value)} placeholder="Tìm theo mã, tên, số điện thoại, địa chỉ hoặc mã số thuế..."/></div>
      <button className="secondary-button">Tìm kiếm</button>
      <button type="button" className="text-button" onClick={() => { setKeyword(""); setQuery(""); void load("", showInactive); }}>Xóa tìm kiếm</button>
    </form>
    <label className="supplier-filter"><input type="checkbox" checked={showInactive} onChange={event => { setShowInactive(event.target.checked); void load(query, event.target.checked); }}/>Hiện cả nhà cung cấp đã ngừng hoạt động</label>
    {error && <div className="business-error"><span>{error}</span><button onClick={() => setError("")} aria-label="Đóng"><X size={15}/></button></div>}
    <div className="table-card">
      {loading ? <div className="business-loading"><LoaderCircle size={19} className="spin"/>Đang tải dữ liệu...</div> : <div className="table-scroll">
        <table className="data-table">
          <thead><tr>
            <th><SortButton label="Mã NCC" active={sortKey==="mancc"} direction={sortDirection} onClick={()=>toggleSort("mancc")}/></th>
            <th><SortButton label="Tên nhà cung cấp" active={sortKey==="tenncc"} direction={sortDirection} onClick={()=>toggleSort("tenncc")}/></th>
            <th><SortButton label="Số điện thoại" active={sortKey==="sdt"} direction={sortDirection} onClick={()=>toggleSort("sdt")}/></th>
            <th><SortButton label="Địa chỉ" active={sortKey==="diachi"} direction={sortDirection} onClick={()=>toggleSort("diachi")}/></th>
            <th><SortButton label="Mã số thuế" active={sortKey==="mst"} direction={sortDirection} onClick={()=>toggleSort("mst")}/></th>
            <th><SortButton label="Trạng thái" active={sortKey==="is_deleted"} direction={sortDirection} onClick={()=>toggleSort("is_deleted")}/></th>
            <th className="actions-heading">Thao tác</th>
          </tr></thead>
          <tbody>
            {sortedItems.map(item => <tr key={item.mancc}>
              <td className="code-cell">{item.mancc}</td>
              <td><button className="table-link" onClick={()=>void openDetail(item.mancc)}>{item.tenncc}</button></td>
              <td>{item.sdt || "—"}</td><td>{item.diachi || "—"}</td><td>{item.mst || "—"}</td>
              <td><span className={"supplier-status " + (item.is_deleted ? "supplier-status-inactive" : "supplier-status-active")}>{item.is_deleted ? "Ngừng hoạt động" : "Đang hoạt động"}</span></td>
              <td><div className="row-actions">
                <button className="small-icon-button" title="Xem chi tiết" onClick={()=>void openDetail(item.mancc)}><Eye size={15}/></button>
                {canManage && !item.is_deleted && <button className="small-icon-button" title="Chỉnh sửa" onClick={()=>void openEdit(item)}><Pencil size={15}/></button>}
              </div></td>
            </tr>)}
            {!items.length && <tr><td colSpan={7} className="empty-cell">Không có nhà cung cấp phù hợp.</td></tr>}
          </tbody>
        </table>
      </div>}
      <footer className="table-footer">Tổng số nhà cung cấp: {items.length}</footer>
    </div>
    {formOpen && <SupplierModal key={editing?.mancc || "new"} supplier={editing} codePreview={codePreview} onClose={()=>{setFormOpen(false);setEditing(null);}} onSaved={()=>{setFormOpen(false);setEditing(null);void load(query,showInactive);}}/>}
    {viewing && <SupplierDetailModal supplier={viewing} canManage={canManage} onClose={()=>setViewing(null)} onEdit={()=>void openEdit(viewing)} onToggleStatus={()=>{setConfirmStatus(viewing);setViewing(null);}}/>}
    {confirmStatus && <div className="modal-backdrop">
      <section className="business-modal" role="dialog" aria-modal="true" aria-label="Xác nhận trạng thái nhà cung cấp">
        <header className="modal-header"><h2>Xác nhận</h2><button className="icon-button" onClick={()=>setConfirmStatus(null)} aria-label="Đóng"><X size={19}/></button></header>
        <div className="confirm-content">
          <p>Bạn có chắc muốn {confirmStatus.is_deleted ? "kích hoạt lại" : "ngừng hoạt động"} nhà cung cấp <strong>{confirmStatus.mancc} – {confirmStatus.tenncc}</strong>?</p>
          <p>Lịch sử phiếu nhập và các liên kết dữ liệu vẫn được giữ nguyên.</p>
          <div className="modal-actions"><button className="secondary-button" onClick={()=>setConfirmStatus(null)}>Hủy</button><button className={confirmStatus.is_deleted ? "primary-button" : "danger-button"} disabled={busy} onClick={()=>void changeStatus()}>{busy?"Đang xử lý...":confirmStatus.is_deleted?"Kích hoạt lại":"Ngừng hoạt động"}</button></div>
        </div>
      </section>
    </div>}
  </section>;
}
