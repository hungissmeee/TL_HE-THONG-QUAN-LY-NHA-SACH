import { MoneyInput } from "./MoneyInput";
import { defaultPageSize, type PageSize, Pagination } from "./Pagination";
import { vietnamTimeOptions } from "./vietnamDates";
import { productDiscount } from "./productDiscount";
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  Check,
  ChevronRight,
  FlaskConical,
  LoaderCircle,
  PackageCheck,
  Printer,
  RefreshCw,
  Search,
  Truck,
  X,
} from "lucide-react";
import { ModalBackdrop } from "./ModalDialog";
import { statusNames, paymentNames } from "./onlineOrderLabels";
import { returnEvents, isReturning } from "./returnStatus";
import type { Returns } from "./OrderSupport";
import { apiRequest, type User } from "./api";

const StaffReturns = lazy(() => import("./StaffReturns"));

const queueLabels = {
  failed: "Giao thất bại, chờ xử lý",
  cancel: "Chờ GHN xác nhận hủy",
  missing: "Đã xuất kho, thiếu mã vận đơn",
  restock: "Chờ kiểm nhận và nhập lại",
  cod: "COD chưa đối soát",
  refund: "Chờ hoàn tiền",
};

export type OrderFilter = { status?: string; code?: string };

type OnlineOrder = {
  order_code: string;
  created_at: string;
  receiver_name: string;
  receiver_phone: string;
  total: number | string;
  status: string;
  payment_status: string;
  payment_method: string | null;
  carrier_name: string | null;
  tracking_code: string | null;
  shipment_status: string | null;
  waiting_since: string | null;
  ghn_synced_at: string | null;
};

type ShipmentStatusHistory = {
  status: string;
  description: string | null;
  location: string | null;
  updated_at: string;
};

type DispatchResult = {
  shipment?: { tracking_code: string };
  shipment_error?: string;
};

type OnlineShipment = {
  ghn_status?: string;
  ghn_synced_at?: string | null;
  ghn_actions?: string[];
  manual?: boolean;
  manual_steps?: string[];
  id: number;
  carrier_name: string;
  tracking_code: string | null;
  tracking_url: string | null;
  shipping_fee: number | string;
  status: string;
  created_at: string;
  delivered_at: string | null;
  history: ShipmentStatusHistory[];
};

type OnlineOrderDetail = {
  internal_shipping?: boolean;
  returns?: Returns | null;
  ghn?: { ready: boolean; dispatched?: boolean; environment: string; weight: number; length: number; width: number; height: number } | null;
  header: {
    customer_code?: string | null;
    order_code: string;
    created_at: string;
    status: string;
    payment_status: string;
    receiver_name: string;
    receiver_phone: string;
    receiver_email: string | null;
    province: string;
    ward: string;
    address: string;
    note: string | null;
    cancellation_reason?: string | null;
    cancellation_pending?: boolean;
    cancellation_requested_at?: string | null;
    cancellation_refused_at?: string | null;
    awaiting_restock?: boolean;
    subtotal: number | string;
    voucher_code?: string | null;
    discount: number | string;
    shipping_discount?: number | string;
    shipping_fee: number | string;
    total: number | string;
  };
  items: Array<{
    product_code: string;
    product_name: string;
    makm?: string;
    original_price?: number | string;
    unit_price: number | string;
    quantity: number;
    discount?: number | string;
    line_total: number | string;
    image_url?: string | null;
    isbn?: string | null;
    publication_year?: number | null;
    publisher?: string | null;
    authors?: string | null;
    genres?: string | null;
    brand?: string | null;
    brand_origin?: string | null;
    manufactured_at?: string | null;
  }>;
  payments: Array<{
    id: number;
    method: string;
    gateway: string | null;
    gateway_transaction: string | null;
    amount: number | string;
    status: string;
  }>;
  history: Array<{
    from_status: string | null;
    to_status: string;
    source: string;
    updated_by: string | null;
    note: string | null;
    updated_at: string;
  }>;
  shipments: OnlineShipment[];
  permissions: { can_manage: boolean; can_prepare: boolean; can_cancel: boolean };
};

function paymentLabel(status: string, payment: string, method?: string | null) {
  return status === "DA_HUY" && payment === "THAT_BAI" && method === "COD"
    ? "Không thu COD" : paymentNames[payment] || payment;
}

const transitions: Record<string, string[]> = {
  CHO_XAC_NHAN: ["DA_XAC_NHAN"],
  DA_XAC_NHAN: ["DANG_CHUAN_BI"],
  DANG_CHUAN_BI: ["DANG_GIAO"],
  DANG_GIAO: [],
  DA_GIAO: [],
};

const carrierLabels: Record<string, string> = {
  cancel: "Đã hủy vận đơn", waiting_to_return: "Chờ trả hàng", return: "Đã yêu cầu trả hàng",
  return_transporting: "Đang trung chuyển hàng hoàn", return_sorting: "Đang phân loại hàng hoàn",
  returning: "Đang trả hàng", return_fail: "Trả hàng chưa thành công",
  sorting: "Đang phân loại", transporting: "Đang trung chuyển", picking: "Đang đến lấy hàng",
  exception: "Có sự cố", lost: "Thất lạc", damage: "Hư hỏng", scrap: "Đã tiêu hủy",
};

const shipmentStatusNames: Record<string, string> = {
  CHO_LAY_HANG: "Chờ lấy hàng",
  DA_LAY_HANG: "Đã lấy hàng",
  DANG_LUU_KHO: "Đang lưu kho",
  DANG_GIAO: "Đang giao",
  GIAO_THANH_CONG: "Giao thành công",
  GIAO_THAT_BAI: "Giao thất bại",
  DA_HOAN_VE: "Đã hoàn về",
};

function orderHistoryDisplay(entry: OnlineOrderDetail["history"][number]) {
  // Several shipment steps share the order status DANG_GIAO. The saved
  // event note identifies the step at that time, even after later updates.
  const channel = entry.source === "NHAN_VIEN" ? "Chuyển thủ công" : entry.source === "HE_THONG" ? "GHN" : null;
  if (entry.to_status === "DANG_GIAO" && channel) {
    const step = Object.values(shipmentStatusNames).find(label => entry.note === channel + " · " + label);
    if (step) {
      return { title: step === shipmentStatusNames.DA_LAY_HANG ? "Đã lấy hàng thành công" : step, note: channel };
    }
  }
  return { title: statusNames[entry.to_status] || returnEvents[entry.to_status] || entry.to_status, note: entry.note };
}

const shipmentTransitions: Record<string, string[]> = {
  CHO_LAY_HANG: ["DA_LAY_HANG", "GIAO_THAT_BAI"],
  DA_LAY_HANG: ["DANG_LUU_KHO", "DANG_GIAO", "GIAO_THAT_BAI"],
  DANG_LUU_KHO: ["DANG_GIAO", "GIAO_THAT_BAI"],
  DANG_GIAO: ["GIAO_THANH_CONG", "GIAO_THAT_BAI"],
  GIAO_THAT_BAI: ["DA_HOAN_VE"],
};

const actionNames: Record<string, string> = {
  DA_XAC_NHAN: "Xác nhận đơn",
  DANG_CHUAN_BI: "Chuẩn bị hàng",
  DANG_GIAO: "Bàn giao vận chuyển",
};

function formatMoney(value: unknown): string {
  return new Intl.NumberFormat("vi-VN", {
    style: "currency",
    currency: "VND",
    maximumFractionDigits: 0,
  }).format(Number(value || 0));
}

function CarrierFeeDifference({ shipment, agreed, saving }: {
  shipment: OnlineShipment; agreed: number | string; saving?: number | string;
}) {
  const difference = Number(shipment.shipping_fee) - Number(agreed) - Number(saving || 0);
  if (!shipment.ghn_status || !difference) return null;
  return <span>Cước GHN {difference > 0 ? "cao" : "thấp"} hơn {Number(saving) ? "phí báo trước giảm" : "phí khách trả"} {formatMoney(Math.abs(difference))}</span>;
}

function formatDateTime(value: string): string {
  return new Date(value).toLocaleString("vi-VN", vietnamTimeOptions);
}

function waitLabel(since: string, now: number) {
  const minutes = Math.floor((now - Date.parse(since)) / 60000);
  if (minutes < 1) return "Chờ dưới 1 phút";
  if (minutes < 60) return `Đã chờ ${minutes} phút`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `Đã chờ ${hours} giờ ${minutes % 60} phút`;
  return `Đã chờ ${Math.floor(hours / 24)} ngày ${hours % 24} giờ`;
}

function lastSync(value?: string | null) {
  return value ? "Đồng bộ GHN gần nhất lúc " + formatDateTime(value) : "Chưa ghi nhận lần đồng bộ GHN";
}

function orderItemImage(item: OnlineOrderDetail["items"][number]): string {
  return item.image_url || "/assets/products/" + encodeURIComponent(item.product_code) + ".webp";
}
function orderItemAttributes(item: OnlineOrderDetail["items"][number]): string {
  return [
    item.isbn ? "ISBN " + item.isbn : null,
    item.publication_year ? "Năm XB " + item.publication_year : null,
    item.publisher, item.authors, item.genres, item.brand, item.brand_origin,
    item.manufactured_at ? "Ngày SX " + String(item.manufactured_at).slice(0, 10) : null,
  ].filter(Boolean).join(" · ");
}

function CancelOrderForm({ detail, saving, onBack, onConfirm }: {
  detail: OnlineOrderDetail;
  saving: boolean;
  onBack: () => void;
  onConfirm: (reason: string) => void;
}) {
  const [reason, setReason] = useState("");
  const {header, shipments, ghn} = detail;
  const awaitingPickup = shipments[0]?.status === "CHO_LAY_HANG";
  return (
    <form className="business-form order-cancel-form" onSubmit={event => {
      event.preventDefault();
      if (reason.trim() && !saving) onConfirm(reason.trim());
    }}>
      <div>
        <h3>Hủy đơn hàng</h3>
        <p>Đơn đã hủy không thể mở lại. Khách cần đặt đơn mới nếu vẫn muốn mua.</p>
        {awaitingPickup && <p>BookHub sẽ gửi yêu cầu đến GHN{ghn?.environment === "staging" ? " thử nghiệm" : ""} và chỉ hủy đơn khi GHN xác nhận. Vui lòng giữ kiện hàng tại kho.</p>}
        {header.payment_status === "THANH_CONG" && <p>Đơn đã thanh toán sẽ chuyển sang chờ hoàn tiền. Cần hoàn tiền và đối soát riêng.</p>}
        {shipments.length > 0 && <p>Hàng đã xuất cần kiểm đếm trước khi nhập lại kho.</p>}
      </div>
      <label htmlFor="order-cancel-reason">Lý do hủy đơn hàng</label>
      {header.status === "YEU_CAU_HOAN_TRA" && <button className="secondary-button" type="button" disabled={saving}
        onClick={() => setReason("Khách không nhận hàng. Đơn vị vận chuyển đã hoàn kiện về nhà sách.")}>
        Khách không nhận hàng
      </button>}
      <textarea id="order-cancel-reason" autoFocus required rows={4} maxLength={500} disabled={saving}
        value={reason} onChange={event => setReason(event.target.value)} aria-describedby="order-cancel-help"
        placeholder="Ví dụ, sách bị hỏng khi đóng gói và nhà sách chưa có bản thay thế." />
      <small id="order-cancel-help">Khách sẽ thấy lý do này trong chi tiết đơn hàng. Không ghi thông tin nội bộ. · {reason.length}/500</small>
      <div className="modal-actions">
        <button type="button" className="secondary-button" disabled={saving} onClick={onBack}>Quay lại</button>
        <button type="submit" className="danger-button" disabled={saving || !reason.trim()}>
          {saving ? "Đang xử lý…" : "Xác nhận hủy đơn"}
        </button>
      </div>
    </form>
  );
}

function ManualShipmentAction({ shipment, header, saving, run }: {
  shipment: OnlineShipment;
  header: OnlineOrderDetail["header"];
  saving: boolean;
  run: (action: () => Promise<string>) => Promise<boolean>;
}) {
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState("");
  const steps = shipment.manual_steps ?? [];
  if (!steps.length) return null;
  const status = steps.includes(selected) ? selected : steps[0];
  if (!open) return (
    <button type="button" className="secondary-button" disabled={saving}
      onClick={() => setOpen(true)}><FlaskConical size={15} /> Chuyển trạng thái</button>
  );

  async function confirmStep() {
    const path = "/api/v1/online-orders/" + encodeURIComponent(header.order_code) + "/ghn/" + shipment.id;
    await apiRequest(path + "/staging-status", {
      method: "PATCH", body: JSON.stringify({ previous_status: shipment.status, status }),
    });
    return "Đã chuyển vận đơn sang “" + shipmentStatusNames[status] + "” trên BookHub staging.";
  }

  return (
    <form className="online-manual-shipment" onSubmit={event => {
      event.preventDefault();
      void run(confirmStep);
    }}>
      <b>Chuyển trạng thái trên staging</b>
      <p>{shipment.manual ? "Chỉ cập nhật trong BookHub." :
        "BookHub sẽ dừng đồng bộ GHN cho vận đơn này đến hết quy trình. Trạng thái bên GHN vẫn giữ nguyên."}</p>
      <div className="online-shipment-actions">
        <select autoFocus aria-label="Trạng thái vận đơn tiếp theo" value={status} disabled={saving}
          onChange={event => setSelected(event.target.value)}>
          {steps.map(step => <option key={step} value={step}>{shipmentStatusNames[step]}</option>)}
        </select>
        <button type="button" className="secondary-button" disabled={saving}
          onClick={() => { setSelected(""); setOpen(false); }}>Quay lại</button>
        <button type="submit" className="primary-button" disabled={saving}>Xác nhận chuyển</button>
      </div>
      <p aria-live="polite">
        {status === "GIAO_THANH_CONG" ? "Đơn sẽ chuyển sang Đã giao." +
          (header.payment_status === "COD_CHO_THU" ? " Bạn vẫn cần xác nhận thu COD riêng." : "")
          : status === "DA_HOAN_VE" ? "Đơn sẽ chờ kiểm nhận hàng hoàn. Tồn kho chưa thay đổi."
          : status === "GIAO_THAT_BAI" ? "Bước tiếp theo là xác nhận hàng đã hoàn về."
          : header.status === "DANG_CHUAN_BI" ? "Đơn sẽ chuyển sang Đang giao." : "Đơn vẫn ở trạng thái Đang giao."}
      </p>
    </form>
  );
}

type InternalShipping = { available: true; enabled: boolean; fee: number } | { available: false; reason?: string };
const shippingSettingsPath = "/api/v1/online-orders/settings/internal-shipping";

function InternalShippingControl() {
  const [settings, setSettings] = useState<InternalShipping | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    apiRequest<InternalShipping>(shippingSettingsPath, { signal: controller.signal, cache: "no-store" })
      .then(data => { if (!controller.signal.aborted) setSettings(data); })
      .catch(reason => {
        if (controller.signal.aborted) return;
        setError(reason.status === 404
          ? "Backend chưa có cấu hình giao nội bộ. Hãy cập nhật và khởi động lại backend."
          : "Không tải được cấu hình vận chuyển nội bộ. Bấm Làm mới để thử lại.");
      });
    return () => controller.abort();
  }, []);

  async function toggle() {
    if (!settings?.available || saving) return;
    setSaving(true);
    setError("");
    try {
      const result = await apiRequest<InternalShipping>(shippingSettingsPath, {
        method: "PUT", body: JSON.stringify({ enabled: !settings.enabled, fee: settings.fee }),
      });
      setSettings(result);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không lưu được cấu hình vận chuyển.");
    } finally {
      setSaving(false);
    }
  }

  const active = settings?.available && settings.enabled;
  return (
    <form className="internal-shipping" onSubmit={event => { event.preventDefault(); void toggle(); }}>
      <FlaskConical size={19} aria-hidden="true" />
      <div role="status">
        <b>Giao hàng nội bộ · Thử nghiệm</b>
        {!error && !settings && <small>Đang tải cấu hình…</small>}
        {settings && !settings.available && <small>{settings.reason ||
          "Kiểm tra cấu hình GHN staging của ứng dụng và cơ sở dữ liệu, sau đó bấm Làm mới."}</small>}
        {settings?.available && <small>{settings.enabled
          ? "Đang bật · Đơn mới áp dụng " + formatMoney(settings.fee) + "/đơn và không gửi sang GHN."
          : "Đang tắt · Bật để thử đặt đơn với phí cố định thay cho GHN."}</small>}
      </div>
      {settings?.available && !settings.enabled && <label>Phí mỗi đơn (đ)
        <MoneyInput min={1} max={5000000} required disabled={saving}
          value={settings.fee || ""} onChange={fee => setSettings({ ...settings, fee: Number(fee) })} />
      </label>}
      <button className={active ? "secondary-button" : "primary-button"} disabled={!settings?.available || saving}>
        {saving ? "Đang lưu…" : active ? "Tắt giao nội bộ" : "Bật giao nội bộ"}
      </button>
      {error && <small role="alert">{error}</small>}
    </form>
  );
}

export function OnlineOrdersPage({ user, initial }: { user?: User; initial?: OrderFilter }) {
  const [settingsRevision, setSettingsRevision] = useState(0);
  const [items, setItems] = useState<OnlineOrder[]>([]);
  const [total, setTotal] = useState(0);
  const [status, setStatus] = useState(initial?.status ?? "");
  const [queue, setQueue] = useState("");
  const [fromOverview, setFromOverview] = useState(Boolean(initial?.status));
  const selectedCode = useRef(initial?.code);
  const [now, setNow] = useState(Date.now);
  const listRequest = useRef<AbortController | null>(null);
  const [keyword, setKeyword] = useState(initial?.code ?? "");
  const [page, setPage] = useState(0);
  const [size,setSize] = useState<PageSize>(defaultPageSize);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [detail, setDetail] = useState<OnlineOrderDetail | null>(null);
  const canManage = user?.role === "Quản lý" || user?.username?.toLowerCase() === "admin";

  const filters = useMemo(() => Object.entries(statusNames), []);

  const showingWait = Boolean(queue || detail?.header.cancellation_requested_at);
  useEffect(() => {
    if (!showingWait) return;
    setNow(Date.now());
    const timer = window.setInterval(() => setNow(Date.now()), 30000);
    return () => window.clearInterval(timer);
  }, [showingWait]);

  const loadOrders = useCallback(async () => {
    listRequest.current?.abort();
    const controller = new AbortController();
    listRequest.current = controller;
    setLoading(true);
    setError("");

    try {
      const offset = size==="all" ? 0 : page*size;
      const query = new URLSearchParams();
      if (fromOverview) query.set("from_overview", "true");
      if (status) query.set("status", status);
      if (queue) query.set("queue", queue);
      if (keyword.trim()) query.set("keyword", keyword.trim());

      query.set("offset",String(offset));
      query.set("limit",String(size==="all" ? 100 : size));
      const read = <T,>() => apiRequest<T>("/api/v1/online-orders?"+query,{signal:controller.signal});
      const response = await read<{items:OnlineOrder[];total:number}>();
      if (size==="all") {
        // Use the unmodified server timestamp, including milliseconds and GMT+7.
        // A queue can change while it is open. Never show a duplicate as a new order.
        const seen = new Set(response.items.map(row=>row.order_code));
        while (response.items.length && response.items.length < response.total) {
          const last = response.items[response.items.length-1];
          const time = queue ? last.waiting_since : last.created_at;
          if (!time) throw new Error("Thiếu thời điểm đơn hàng. Hãy làm mới danh sách.");
          query.set("after_time",time);
          query.set("after_code",last.order_code);
          const next = await read<{items:OnlineOrder[];has_more:boolean}>();
          for (const order of next.items) {
            if (seen.has(order.order_code)) throw new Error("Danh sách đã thay đổi. Hãy làm mới danh sách.");
            seen.add(order.order_code);
            response.items.push(order);
          }
          if (!next.has_more || !next.items.length) break;
        }
        response.total = response.items.length;
      }
      if (controller.signal.aborted) return;
      if (size!=="all" && page > 0 && offset >= response.total) {
        setPage(Math.max(0, Math.ceil(response.total / size) - 1));
        return;
      }
      setItems(response.items);
      setTotal(response.total);
    } catch (reason) {
      if (controller.signal.aborted) return;
      setItems([]);
      setTotal(0);
      setError(
        reason instanceof Error
          ? reason.message
          : "Không thể tải đơn hàng online.",
      );
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, [keyword, page, size, status, queue, fromOverview]);

  useEffect(() => {
    void loadOrders();
    return () => listRequest.current?.abort();
  }, [loadOrders]);

  useEffect(() => {
    if (!detail || saving) return;
    const activeDelivery = detail.ghn?.ready && ["DANG_CHUAN_BI", "DANG_GIAO"].includes(detail.header.status);
    if (!activeDelivery && !(isReturning(detail.header.status) && detail.header.status !== "DA_HOAN_TIEN")) return;
    const code = detail.header.order_code;
    const controller = new AbortController();
    let pending = false;
    const timer = window.setInterval(async () => {
      if (document.hidden || !navigator.onLine || pending) return;
      pending = true;
      try {
        const current = await apiRequest<OnlineOrderDetail>("/api/v1/online-orders/" + encodeURIComponent(code),
          { signal: controller.signal, headers: {"X-Report-Refresh":"1"} });
        if (!controller.signal.aborted) {
          setDetail(current);
          if (detail.header.cancellation_pending && !current.header.cancellation_pending) setNotice("");
          if (current.header.status !== detail.header.status ||
              current.header.cancellation_pending !== detail.header.cancellation_pending ||
              (queue && current.shipments[0]?.ghn_synced_at !== detail.shipments[0]?.ghn_synced_at)) {
            void loadOrders();
          }
        }
      } catch {
        // Keep the latest visible data until the next refresh.
      } finally { pending = false; }
    }, 30000);
    return () => { controller.abort(); window.clearInterval(timer); };
  }, [detail, saving, queue, loadOrders]);

  // Only open the selected result once. Refreshing after an action must not reopen it.
  useEffect(() => {
    const code = selectedCode.current;
    if (!code || !items.some(item => item.order_code === code)) return;
    selectedCode.current = undefined;
    void openOrder(code);
  }, [items]);

  async function openOrder(orderCode: string) {
    if (!detail || detail.header.order_code !== orderCode) {
      setNotice("");
      setCancelling(false);
    }
    setError("");

    try {
      const response = await apiRequest<OnlineOrderDetail>(
        "/api/v1/online-orders/" + encodeURIComponent(orderCode),
      );
      setDetail(response);
      return response;
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "Không thể tải chi tiết đơn.",
      );
    }
  }

  async function runOrderAction(action: () => Promise<string>) {
    if (saving || !detail) return false;
    const code = detail.header.order_code;
    setSaving(true);
    setNotice("");
    setError("");
    try {
      const message = await action();
      await loadOrders();
      await openOrder(code);
      setNotice(message);
      return true;
    } catch (error) {
      if ((error as { status?: number }).status === 409) {
        await loadOrders();
        await openOrder(code);
      }
      setError(error instanceof Error ? error.message : "Không thể cập nhật đơn hàng.");
      return false;
    } finally { setSaving(false); }
  }

  async function showDispatch(orderCode: string, result: DispatchResult, fallback: string) {
    await loadOrders();
    await openOrder(orderCode);
    if (result.shipment_error) {
      setError("Đã ghi nhận xuất kho. " + result.shipment_error +
        " Nếu vẫn thiếu mã, chọn Kiểm tra mã GHN. Thao tác này không tạo vận đơn hoặc trừ kho lần nữa.");
    } else {
      setNotice(result.shipment ? "GHN đã cấp mã " + result.shipment.tracking_code + ". Đang chờ lấy hàng." : fallback);
    }
  }

  async function updateStatus(orderCode: string, nextStatus: string) {
    if (saving) return;
    const production = ["DANG_CHUAN_BI", "DANG_GIAO"].includes(nextStatus) && detail?.ghn?.environment === "production";
    if (production && !window.confirm("Xuất kho và gửi yêu cầu lấy hàng thật cho GHN ngay bây giờ?")) return;
    setSaving(true);
    setError("");

    setNotice("");
    try {
      const result = await apiRequest<DispatchResult>(
        "/api/v1/online-orders/" + encodeURIComponent(orderCode) + "/status",
        {
          method: "PATCH",
          body: JSON.stringify({ status: nextStatus, confirm_ghn: production || undefined }),
        },
      );
      await showDispatch(orderCode, result, "Đã cập nhật trạng thái đơn hàng.");
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "Không thể cập nhật đơn.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function cancelOrder(reason: string) {
    if (!detail?.permissions.can_cancel || saving) return;
    const code = detail.header.order_code;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const result = await apiRequest<{status: string; accepted?: boolean | null}>(
        "/api/v1/online-orders/" + encodeURIComponent(code) + "/cancel", {
          method: "POST", body: JSON.stringify({reason, shipment_id: detail.shipments[0]?.id}),
        });
      setCancelling(false);
      await loadOrders();
      const current = await openOrder(code);
      if (!current) return;
      if (current.header.status === "DA_HUY") {
        setNotice("Đã hủy đơn hàng. Khách có thể xem lý do trong chi tiết đơn.");
      } else if (current.header.cancellation_pending) {
        setNotice(result.accepted
          ? "GHN đã nhận yêu cầu. Đơn hàng vẫn đang chờ xác nhận hủy."
          : "BookHub đã lưu yêu cầu. Chưa rõ GHN đã nhận được hay chưa.");
      } else {
        setNotice("Trạng thái vận đơn đã thay đổi. Đơn chưa hủy, hãy kiểm tra lại với GHN.");
      }
    } catch (err) {
      await loadOrders();
      const current = await openOrder(code);
      if (current?.header.cancellation_refused_at || !current?.permissions.can_cancel) setCancelling(false);
      setError(err instanceof Error ? err.message : "Chưa thể hủy đơn hàng. Hãy kiểm tra lại trạng thái.");
    } finally {
      setSaving(false);
    }
  }

  async function handleGhn(action: "prepare" | "preview" | "create" | "recover" | "sync" | "return", shipmentId?: number) {
    if (!detail || saving) return;
    if (action === "prepare" && !window.confirm("Gửi địa chỉ đơn cũ cho GHN để kiểm tra tuyến? Khách vẫn trả đúng tổng đã đặt. Bước này chưa tạo vận đơn.")) return;
    const command = action === "return";
    if (command) {
      const environment = detail.ghn?.environment === "production" ? "Đơn thật" : "Thử nghiệm";
      if (!window.confirm(environment + " · " + detail.header.order_code + "\n" + "Yêu cầu GHN trả kiện hàng về kho? Cần kiểm nhận hàng trước khi nhập lại.")) return;
    }
    if (action === "create" && detail.ghn?.environment === "production" &&
        !window.confirm("Xác nhận thông số kiện hàng và gửi yêu cầu lấy hàng thật cho GHN?")) return;
    const orderCode = detail.header.order_code;
    const suffix = action === "prepare" || action === "recover" ? "/" + action : action === "create" || action === "preview"
      ? (action === "preview" ? "/preview" : "") + "?previous_shipment_id=" + (detail.shipments[0]?.id ?? 0)
      : "/" + shipmentId + "/" + action;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const result = await apiRequest<{ghn_status?: string; carrier_fee?: number; pending_sync?: boolean}>(
        "/api/v1/online-orders/" + encodeURIComponent(orderCode) + "/ghn" + suffix,
        {method: "POST"},
      );
      if (action === "preview") {
        if (typeof result.carrier_fee !== "number") throw new Error("GHN chưa trả cước dự kiến.");
        setNotice("GHN báo cước dự kiến " + formatMoney(result.carrier_fee) + " cho " + orderCode + ". Chưa tạo vận đơn. Tổng tiền khách trả giữ nguyên.");
        return;
      }
      setNotice(action === "prepare" ? "Đã kiểm tra tuyến GHN. Cước dự kiến " + formatMoney(result.carrier_fee ?? 0) :
        action === "recover" ? "Đã khôi phục mã và trạng thái vận đơn từ GHN." :
        action === "create" ? "Đã tạo vận đơn GHN." :
        result.pending_sync ? "GHN đã nhận yêu cầu. Đang chờ đồng bộ, không cần gửi lại." :
        action === "return" ? "GHN đã nhận yêu cầu trả hàng. Chờ hàng về trước khi kiểm nhận." :
        "Đã đồng bộ với GHN.");
      await loadOrders();
      await openOrder(orderCode);
    } catch (reason) {
      if (command || action === "recover" || action === "create") await openOrder(orderCode);
      setError(reason instanceof Error ? reason.message : "Không thể kết nối GHN.");
    } finally {
      setSaving(false);
    }
  }

  async function printLabel(shipmentId: number) {
    if (!detail || saving) return;
    const popup = window.open("about:blank", "_blank");
    if (!popup) {
      setError("Hãy cho phép mở cửa sổ mới để in nhãn GHN.");
      return;
    }
    popup.opener = null;
    setSaving(true);
    setError("");
    try {
      const result = await apiRequest<{ url: string }>(
        "/api/v1/online-orders/" + encodeURIComponent(detail.header.order_code) + "/ghn/" + shipmentId + "/label",
        { method: "POST" },
      );
      const url = new URL(result.url);
      const host = detail.ghn?.environment === "staging" ? "dev-online-gateway.ghn.vn" : "online-gateway.ghn.vn";
      if (url.origin !== "https://" + host || url.pathname !== "/a5/public-api/printA5")
        throw new Error("Đường dẫn in GHN không hợp lệ.");
      popup.location.replace(url.href);
    } catch (reason) {
      popup.close();
      setError(reason instanceof Error ? reason.message : "Không thể mở nhãn in GHN.");
    } finally {
      setSaving(false);
    }
  }

  async function updateShipmentStatus(
    orderCode: string,
    shipmentId: number,
    nextStatus: string,
  ) {
    setSaving(true);
    setError("");
    try {
      await apiRequest(
        "/api/v1/online-orders/" +
          encodeURIComponent(orderCode) +
          "/shipments/" +
          shipmentId +
          "/status",
        {
          method: "PATCH",
          body: JSON.stringify({
            status: nextStatus,
            description: "Cập nhật trạng thái vận chuyển.",
          }),
        },
      );
      setNotice(
        nextStatus === "GIAO_THANH_CONG"
          ? "Vận đơn giao thành công. Đơn hàng đã chuyển sang Đã giao."
          : "Đã cập nhật trạng thái vận đơn.",
      );
      await loadOrders();
      await openOrder(orderCode);
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "Không thể cập nhật trạng thái vận đơn.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function reconcile(orderCode: string, action: "restock" | "confirm_refund") {
    const instruction = {
      restock: "Chỉ nhập kho khi đã kiểm đủ toàn bộ hàng và có thể bán lại. Nhập mã biên bản kiểm nhận.",
      confirm_refund: "Chỉ xác nhận khi VNPay đã hoàn đủ tiền. Thao tác này chỉ ghi nhận kết quả. Nhập mã chứng từ hoàn tiền.",
    };
    const reference = window.prompt(instruction[action])?.trim();
    if (!reference) return;
    if (reference.length < 3 || reference.length > 150) {
      setError("Mã đối soát cần từ 3 đến 150 ký tự.");
      return;
    }
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const result = await apiRequest<DispatchResult>("/api/v1/online-orders/" + encodeURIComponent(orderCode) + "/reconcile", {
        method: "POST",
        body: JSON.stringify({ action, reference }),
      });
      await showDispatch(orderCode, result, "Đã ghi nhận đối soát.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể đối soát đơn.");
    } finally {
      setSaving(false);
    }
  }

  async function collectCod(orderCode: string) {
    setSaving(true);
    setError("");

    try {
      await apiRequest(
        "/api/v1/online-orders/" +
          encodeURIComponent(orderCode) +
          "/cod-collected",
        { method: "POST" },
      );
      setNotice("Đã xác nhận thu COD.");
      await loadOrders();
      await openOrder(orderCode);
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "Không thể xác nhận COD.",
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="online-orders-page">
      <div className="online-orders-heading">
        <div>
          <h1 className="topbar-page-title">Đơn hàng online</h1>
          <p>Theo dõi đơn hàng từ Nhà sách Lạc Việt.</p>
        </div>
        <button
          className="secondary-button"
          onClick={() => { setSettingsRevision(n => n + 1); void loadOrders(); }}
          disabled={loading}
        >
          <RefreshCw size={15} />
          Làm mới
        </button>
      </div>

      {user?.username?.trim().toLowerCase() === "admin" && <InternalShippingControl key={settingsRevision} />}
      {notice && (
        <div className="inline-notice" role="status">
          <Check size={15} />
          {notice}
          <button onClick={() => setNotice("")} aria-label="Đóng thông báo">
            <X size={14} />
          </button>
        </div>
      )}

      {error && (
        <div className="business-error" role="alert">
          <AlertCircle size={16} />
          {error}
        </div>
      )}

      <div className="online-orders-filter">
        <label>
          <Search size={16} />
          <input
            value={keyword}
            placeholder="Tìm mã đơn, người nhận hoặc số điện thoại"
            onChange={(event) => {
              setKeyword(event.target.value);
              setPage(0);
            }}
          />
        </label>
        <select
          aria-label="Trạng thái đơn hàng"
          value={status}
          onChange={(event) => {
            setFromOverview(false);
            setStatus(event.target.value);
            setPage(0);
          }}
        >
          <option value="">Tất cả trạng thái</option>
          {filters.map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
        {canManage && (
          <select aria-label="Việc cần xử lý" value={queue}
            onChange={event => { setFromOverview(false); setQueue(event.target.value); setPage(0); }}>
            <option value="">Tất cả công việc</option>
            {Object.entries(queueLabels).map(([key, label]) => (
              <option key={key} value={key}>{label}</option>
            ))}
          </select>
        )}
      </div>

      <div className="online-orders-count" aria-live="polite">
        {total.toLocaleString("vi-VN")} đơn hàng{fromOverview && " · Đơn từ Tổng quan"}{queue && " · Ưu tiên đơn chờ lâu nhất"}
        {Boolean(queue || status || keyword) && (
          <button className="text-button" onClick={() => {
            setFromOverview(false); setQueue(""); setStatus(""); setKeyword(""); setPage(0);
          }}>Xóa bộ lọc</button>
        )}
      </div>

      <Pagination total={total} page={page} size={size} onPage={setPage}
        onSize={next=>{setSize(next);setPage(0)}}>
      {loading ? (
        <div className="online-orders-empty" aria-live="polite">
          <LoaderCircle className="online-spin" />
          Đang tải đơn hàng...
        </div>
      ) : items.length === 0 ? (
        <div className="online-orders-empty">
          <PackageCheck size={30} />
          {queue || status || keyword ? <b>Không có đơn hàng phù hợp với bộ lọc</b> : <>
            <b>Chưa có đơn hàng</b>
            <span>Đơn khách đặt trên Shop sẽ xuất hiện tại đây.</span>
          </>}
        </div>
      ) : (
        <div className="online-orders-list">
          {items.map((order) => (
            <button
              key={order.order_code}
              className={queue && order.waiting_since ? "online-orders-row is-queued" : "online-orders-row"}
              onClick={() => void openOrder(order.order_code)}
            >
              <div>
                <b>{order.order_code}</b>
                <small>{formatDateTime(order.created_at)}</small>
                <strong>{order.receiver_name}</strong>
                <small>{order.receiver_phone}</small>
              </div>
              <div>
                <b>{formatMoney(order.total)}</b>
                <span
                  className={
                    "online-orders-status status-" +
                    order.status.toLowerCase()
                  }
                >
                  {statusNames[order.status] || order.status}
                </span>
                <small>
                  {paymentLabel(order.status, order.payment_status, order.payment_method)}
                </small>
                {order.carrier_name && (
                  <small>
                    {order.carrier_name} · {order.tracking_code || shipmentStatusNames[order.shipment_status || ""] || "Chưa có mã vận đơn"}
                  </small>
                )}
              </div>
              {queue && order.waiting_since && (
                <div className="order-queue-time">
                  <time className="order-wait" dateTime={order.waiting_since} title={formatDateTime(order.waiting_since)}>
                    {waitLabel(order.waiting_since, now)}
                  </time>
                  {!isReturning(order.status) && order.carrier_name === "GHN" && <small>{lastSync(order.ghn_synced_at)}</small>}
                </div>
              )}
              <ChevronRight size={18} />
            </button>
          ))}
        </div>
      )}
      </Pagination>

      {detail && (
        <ModalBackdrop onDismiss={saving ? undefined : () => setDetail(null)}>
          <section
            className="business-modal online-orders-modal"
            role="dialog"
            aria-modal="true"
            aria-label={"Chi tiết đơn " + detail.header.order_code}
          >
            <header className="modal-header">
              <div>
                <h2>Đơn {detail.header.order_code}</h2>
                <small>{formatDateTime(detail.header.created_at)}</small>
              </div>
              <button
                className="icon-button"
                disabled={saving}
                onClick={() => setDetail(null)}
                aria-label="Đóng chi tiết đơn hàng"
              >
                <X size={18} />
              </button>
            </header>

            {notice && <div className="inline-notice" role="status">{notice}<button type="button" onClick={()=>setNotice("")} aria-label="Đóng thông báo"><X size={14}/></button></div>}
            {error && <div className="business-error" role="alert"><AlertCircle size={16}/>{error}<button type="button" onClick={()=>setError("")} aria-label="Đóng thông báo"><X size={14}/></button></div>}
            {cancelling && detail.permissions.can_cancel ? (
              <CancelOrderForm detail={detail} saving={saving} onBack={() => {setCancelling(false); setError("");}}
                onConfirm={reason => void cancelOrder(reason)} />
            ) : <>
            <div className="online-orders-body">
              {detail.permissions.can_manage && detail.header.cancellation_refused_at && (
                <div className="order-cancel-summary">
                  <b>GHN đã từ chối yêu cầu hủy lúc {formatDateTime(detail.header.cancellation_refused_at)}</b>
                  <p>Đơn vẫn đang hoạt động. Chọn <strong>Đồng bộ GHN</strong> rồi kiểm tra nguyên nhân với GHN.
                    Chỉ yêu cầu hủy lại nếu kiện hàng vẫn ở kho và đã xử lý nguyên nhân bị từ chối.</p>
                </div>
              )}
              {(detail.header.cancellation_pending || detail.header.cancellation_reason) && (
                <div className="order-cancel-summary">
                  <b>{detail.header.cancellation_pending ? "Đang chờ GHN xác nhận hủy đơn" : "Lý do hủy đơn hàng"}</b>
                  {detail.header.cancellation_requested_at && (
                    <p>Ghi nhận lúc {formatDateTime(detail.header.cancellation_requested_at)} · <strong>
                      {waitLabel(detail.header.cancellation_requested_at, now)}
                    </strong></p>
                  )}
                  {detail.header.cancellation_reason && <p>{detail.header.cancellation_reason}</p>}
                  {detail.header.cancellation_pending && (
                    <p>Giữ kiện hàng tại kho. Chọn <strong>Đồng bộ GHN</strong> để kiểm tra, không gửi lại yêu cầu.
                      {detail.permissions.can_manage && " Nếu vẫn chưa có kết quả, liên hệ GHN với mã vận đơn và thời điểm ghi nhận."}</p>
                  )}
                </div>
              )}
              <div className="online-orders-info">
                <div>
                  <small>Trạng thái</small>
                  <b>
                    {statusNames[detail.header.status] || detail.header.status}
                  </b>
                </div>
                <div>
                  <small>Thanh toán</small>
                  <b>
                    {paymentLabel(detail.header.status, detail.header.payment_status, detail.payments[0]?.method)}
                  </b>
                </div>
                <div>
                  <small>Người nhận</small>
                  <b>{detail.header.receiver_name}</b>
                  <span>{detail.header.receiver_phone}</span>
                </div>
                <div>
                  <small>Địa chỉ giao hàng</small>
                  <b>
                    {[
                      detail.header.address,
                      detail.header.ward,
                      detail.header.province,
                    ]
                      .filter(Boolean)
                      .join(", ")}
                  </b>
                </div>
                {detail.returns && <Suspense fallback={<p>Đang tải phiếu trả hàng…</p>}>
                  <StaffReturns key={detail.header.order_code} code={detail.header.order_code}
                    status={detail.header.status} total={Number(detail.header.total)} internal={!!detail.internal_shipping}
                    paymentMethod={detail.payments.find(p => p.status === "THANH_CONG")?.method || detail.payments[0]?.method}
                    info={detail.returns} products={detail.items} canManage={!!canManage && detail.permissions.can_manage}
                    saving={saving} run={runOrderAction} />
                </Suspense>}
              </div>

              {detail.header.status === "DA_GIAO" && (
                <div className="online-shipment-empty">
                  Đơn sẽ tự động hoàn tất sau 24 giờ kể từ thời điểm giao thành công, hoặc khách hàng có thể chủ động bấm Hoàn tất đơn trên Shop.
                </div>
              )}

              <h3>Sản phẩm</h3>
              {detail.items.map((item) => (
                <div className="online-orders-item" key={item.product_code}>
                  <div className="online-orders-item-product">
                    <img src={orderItemImage(item)} alt={item.product_name} loading="lazy" onError={event=>{event.currentTarget.src="/assets/products/placeholder.svg";}}/>
                    <span>
                      <b>{item.product_name}</b>
                      {item.makm && <small>{productDiscount(item) && "Giảm "+productDiscount(item)+" · "}{item.makm}
                        {Number(item.original_price)>0 && " · Giá gốc "+formatMoney(item.original_price!)}</small>}
                      <small>{item.product_code} · Số lượng {item.quantity}</small>
                      {Number(item.discount) > 0 && <small>Đã giảm {formatMoney(item.discount!)}</small>}
                      {orderItemAttributes(item)&&<small>{orderItemAttributes(item)}</small>}
                    </span>
                  </div>
                  <strong>{formatMoney(item.line_total)}</strong>
                </div>
              ))}

              <h3>Vận đơn và theo dõi giao hàng</h3>
              {detail.internal_shipping && !detail.shipments.length && (
                <section className="online-shipment-card">
                  <b>Giao hàng nội bộ · Thử nghiệm</b>
                  <p>Khi bàn giao, hệ thống sẽ xuất kho và cấp mã vận đơn nội bộ.</p>
                </section>
              )}
              {!detail.internal_shipping && !detail.ghn && ["DANG_CHUAN_BI", "DANG_GIAO"].includes(detail.header.status) &&
                !detail.shipments.length && (
                  <section className="online-shipment-card">
                    <b>Đơn cũ chưa có thông tin GHN</b>
                    <p>Quản lý cần kiểm tra tuyến trước khi gửi hàng. Tổng tiền khách đã đặt được giữ nguyên.</p>
                    {detail.permissions.can_manage &&
                      <button className="primary-button" disabled={saving} onClick={() => void handleGhn("prepare")}>
                        Chuẩn bị giao qua GHN
                      </button>}
                  </section>
              )}
              {detail.ghn && (
                <section className="online-shipment-card">
                  <b>Giao Hàng Nhanh {detail.ghn.environment === "staging" ? "· Thử nghiệm" : "· Đơn thật"}</b>
                  <p>Kiện đã chốt {detail.ghn.weight} g · {detail.ghn.length} × {detail.ghn.width} × {detail.ghn.height} cm
                    · Thu hộ {formatMoney(detail.payments[0]?.method === "COD" || ["COD_CHO_THU", "COD_DA_THU"].includes(detail.header.payment_status) ? detail.header.total : 0)}</p>
                  {!detail.ghn.ready && <p role="alert">Kiểm tra cấu hình GHN của cửa hàng trước khi xử lý đơn.</p>}
                  {detail.ghn.ready && detail.header.status === "DA_XAC_NHAN" && (
                    <small>Chọn Chuẩn bị hàng để xuất kho và nhận mã vận đơn tự động từ GHN.</small>
                  )}
                  {detail.ghn.ready && ["DA_XAC_NHAN", "DANG_CHUAN_BI", "DANG_GIAO"].includes(detail.header.status) && detail.permissions.can_prepare &&
                    !detail.shipments.length && (
                    <div className="online-shipment-actions">
                      {detail.ghn.dispatched && (
                        <button className="primary-button" disabled={saving} onClick={() => void handleGhn("recover")}>
                          Kiểm tra mã GHN
                        </button>
                      )}
                      <button className="secondary-button" disabled={saving} onClick={() => void handleGhn("preview")}>
                        Xem trước vận đơn GHN
                      </button>
                      {(detail.ghn.dispatched || detail.header.status === "DANG_GIAO") && (
                        <button className="secondary-button" disabled={saving} onClick={() => void handleGhn("create")}>
                          Tạo vận đơn GHN
                        </button>
                      )}
                    </div>
                  )}
                </section>
              )}
              {detail.shipments.length === 0 ? (
                <div className="online-shipment-empty">
                  {detail.ghn?.dispatched
                    ? "Đã xuất kho, chưa lưu được mã vận đơn. Kiểm tra mã GHN trước khi hủy hoặc bàn giao hàng. Chỉ tạo vận đơn nếu GHN xác nhận chưa cấp mã."
                    : "Chưa tạo vận đơn cho đơn hàng này."}
                </div>
              ) : (
                detail.shipments.map((shipment) => (
                  <section className="online-shipment-card" key={shipment.id}>
                    <div className="online-shipment-top">
                      <div>
                        <b>{shipment.carrier_name}</b>
                        <small>
                          {"Mã vận đơn" + (shipment.ghn_status ? " GHN" : "") + ": "}{shipment.tracking_code || "Chưa có"}
                        </small>
                      </div>
                      <span className={"online-shipment-status shipment-" + shipment.status.toLowerCase()}>
                        {!shipment.manual && shipment.ghn_status && carrierLabels[shipment.ghn_status] || shipmentStatusNames[shipment.status] || shipment.status}
                      </span>
                    </div>

                    {shipment.tracking_url && (
                      <a
                        href={shipment.tracking_url}
                        target="_blank"
                        rel="noreferrer noopener"
                      >
                        Mở trang tra cứu vận đơn
                      </a>
                    )}

                      <div className="online-shipment-meta">
                        <span>Phí vận chuyển: {formatMoney(shipment.shipping_fee)}</span>
                        {detail.permissions.can_manage && !detail.internal_shipping &&
                          <CarrierFeeDifference shipment={shipment} agreed={detail.header.shipping_fee} saving={detail.header.shipping_discount} />}
                        {shipment.manual
                          ? <strong className="online-manual-label">Staging · Thủ công · Đã dừng đồng bộ GHN</strong>
                          : shipment.ghn_status && <span>{lastSync(shipment.ghn_synced_at)}</span>}
                        {shipment.delivered_at && (
                          <span>Giao lúc: {formatDateTime(shipment.delivered_at)}</span>
                        )}
                      </div>

                    {!shipment.manual && ["delivery_fail", "waiting_to_return"].includes(shipment.ghn_status || "") &&
                      <p>Nếu khách từ chối nhận, hãy xác minh với khách rồi yêu cầu GHN trả kiện về kho trên vận đơn này.
                        Chỉ kiểm nhận khi GHN báo đã hoàn về.</p>}
                    {!shipment.manual && ["return", "return_transporting", "return_sorting", "returning"].includes(shipment.ghn_status || "") &&
                      <p>GHN đang hoàn kiện về nhà sách. Chờ hàng về kho để kiểm nhận.</p>}
                    {shipment.status === "DA_HOAN_VE" && detail.header.status === "YEU_CAU_HOAN_TRA" &&
                      <p>Kiện đã hoàn về. Quản lý cần kiểm tra hàng thực nhận, chốt hủy đơn với lý do phù hợp rồi nhập lại kho.</p>}
                    {detail.ghn?.ready && shipment.ghn_status && detail.permissions.can_prepare &&
                      detail.shipments[0].id === shipment.id && ["DANG_CHUAN_BI", "DANG_GIAO"].includes(detail.header.status) &&
                      !["GIAO_THANH_CONG", "DA_HOAN_VE"].includes(shipment.status) && (
                       <div className="online-shipment-actions">
                         {!shipment.manual && shipment.status === "CHO_LAY_HANG" && !detail.header.cancellation_pending && (
                           <button className="primary-button" disabled={saving}
                             onClick={() => void printLabel(shipment.id)}><Printer size={15} /> In nhãn A5</button>
                         )}
                         {!shipment.manual && <button className="secondary-button" disabled={saving}
                           onClick={() => void handleGhn("sync", shipment.id)}>Đồng bộ GHN</button>}
                         {!shipment.manual && detail.permissions.can_manage && shipment.ghn_actions?.includes("return") && (
                           <button className="secondary-button" disabled={saving}
                             onClick={() => void handleGhn("return", shipment.id)}>Yêu cầu GHN trả hàng</button>
                         )}
                         {canManage && detail.permissions.can_manage && detail.ghn.environment === "staging" &&
                           !detail.header.cancellation_pending && (
                             <ManualShipmentAction key={shipment.status} header={detail.header}
                               shipment={shipment} saving={saving} run={runOrderAction} />
                         )}
                       </div>
                    )}
                    <div className="online-shipment-history">
                      {shipment.history.map((entry, index) => (
                        <div className="online-orders-history" key={index}>
                          <b>{entry.status === "DA_HOAN_VE" && shipment.ghn_status === "cancel"
                            ? "Hủy trước khi lấy hàng" : shipmentStatusNames[entry.status] || entry.status}</b>
                          <small>
                            {formatDateTime(entry.updated_at)}
                            {entry.location ? " · " + entry.location : ""}
                          </small>
                          {entry.description && <span>{entry.description}</span>}
                        </div>
                      ))}
                    </div>

                    {!detail.ghn && detail.header.status === "DANG_GIAO" && detail.permissions.can_prepare &&
                      (shipmentTransitions[shipment.status] || []).length > 0 && (
                        <div className="online-shipment-actions">
                          {(shipmentTransitions[shipment.status] || []).map((nextStatus) => (
                            <button
                              key={nextStatus}
                              className={nextStatus === "GIAO_THAT_BAI" || nextStatus === "DA_HOAN_VE" ? "danger-button" : "secondary-button"}
                              disabled={saving}
                              onClick={() =>
                                void updateShipmentStatus(
                                  detail.header.order_code,
                                  shipment.id,
                                  nextStatus,
                                )
                              }
                            >
                              {shipmentStatusNames[nextStatus]}
                            </button>
                          ))}
                        </div>
                      )}
                  </section>
                ))
              )}

              <div className="online-orders-totals">
                <span>Tiền hàng</span>
                <b>{formatMoney(detail.header.subtotal)}</b>
                {!Number(detail.header.shipping_discount)&&<><span style={{overflowWrap: "anywhere"}}>{detail.header.voucher_code ? "Voucher " + detail.header.voucher_code : "Giảm giá"}</span>
                <b>{formatMoney(detail.header.discount)}</b></>}
                <span>Phí vận chuyển</span>
                <b>{formatMoney(Number(detail.header.shipping_fee)+Number(detail.header.shipping_discount||0))}</b>
                {!!Number(detail.header.shipping_discount)&&<>
                  <span>Giảm phí giao · {detail.header.voucher_code}</span>
                  <b>−{formatMoney(detail.header.shipping_discount!)}</b>
                </>}
                <span>Tổng thanh toán</span>
                <strong>{formatMoney(detail.header.total)}</strong>
              </div>

              <h3>Lịch sử xử lý</h3>
              {detail.history.map((entry, index) => {
                const { title, note } = orderHistoryDisplay(entry);
                return (
                  <div className="online-orders-history" key={index}>
                    <b>{title}</b>
                    <small>
                      {formatDateTime(entry.updated_at)} ·{" "}
                      {entry.updated_by || entry.source}
                    </small>
                    {note && <span>{note}</span>}
                  </div>
                );
              })}

              {detail.payments.length > 0 && (
                <>
                  <h3>{isReturning(detail.header.status) ? "Giao dịch thanh toán ban đầu" : "Giao dịch thanh toán"}</h3>
                  {detail.payments.map((payment) => (
                    <div className="online-orders-item" key={payment.id}>
                      <div>
                        <b>
                          {payment.method} ·{" "}
                          {paymentLabel(detail.header.status, payment.status, payment.method)}
                        </b>
                        <small>
                          {payment.gateway || "COD"}{" "}
                          {payment.gateway_transaction || ""}
                        </small>
                      </div>
                      <strong>{formatMoney(payment.amount)}</strong>
                    </div>
                  ))}
                </>
              )}
            </div>

            <footer className="modal-actions">
              {canManage && detail.permissions.can_cancel &&
                <button className="danger-button" disabled={saving}
                  onClick={() => {setNotice(""); setError(""); setCancelling(true);}}>Hủy đơn hàng</button>}
              {canManage && detail.header.awaiting_restock &&
                <button className="primary-button" disabled={saving}
                  onClick={() => void reconcile(detail.header.order_code, "restock")}>Kiểm nhận và nhập lại kho</button>}
              {canManage && detail.header.status === "DA_HUY" && detail.header.payment_status === "CHO_HOAN_TIEN" &&
                <button className="primary-button" disabled={saving}
                  onClick={() => void reconcile(detail.header.order_code, "confirm_refund")}>Xác nhận đã hoàn tiền</button>}
              {(detail.ghn?.dispatched || detail.shipments.length ? [] : transitions[detail.header.status] || [])
                .map((nextStatus) => (
                  <button
                    key={nextStatus}
                    className="primary-button"
                    disabled={
                      saving || (nextStatus === "DANG_GIAO" && !detail.ghn?.ready && !detail.internal_shipping) ||
                      (nextStatus === "DANG_CHUAN_BI" && detail.ghn?.ready === false) ||
                      detail.header.payment_status === "CHO_THANH_TOAN"
                    }
                    onClick={() =>
                      void updateStatus(detail.header.order_code, nextStatus)
                    }
                  >
                    {saving ? (
                      <LoaderCircle size={14} />
                    ) : nextStatus === "DANG_GIAO" ? (
                      <Truck size={14} />
                    ) : (
                      <Check size={14} />
                    )}
                    {" " + actionNames[nextStatus]}
                  </button>
                ))}

              {canManage &&
                detail.header.payment_status === "COD_CHO_THU" &&
                (["DA_GIAO", "DA_HOAN_TAT"].includes(detail.header.status) || isReturning(detail.header.status)) && (
                  <button
                    className="primary-button"
                    disabled={saving}
                    onClick={() => void collectCod(detail.header.order_code)}
                  >
                    Xác nhận đã thu COD
                  </button>
                )}
            </footer>
            </>}
          </section>
        </ModalBackdrop>
      )}
    </section>
  );
}
