import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  Check,
  ChevronRight,
  LoaderCircle,
  PackageCheck,
  RefreshCw,
  Search,
  Truck,
  X,
} from "lucide-react";
import { apiRequest, type User } from "./api";

type OnlineOrder = {
  order_code: string;
  created_at: string;
  receiver_name: string;
  receiver_phone: string;
  total: number | string;
  status: string;
  payment_status: string;
  carrier_name: string | null;
  tracking_code: string | null;
  shipment_status: string | null;
};

type ShipmentStatusHistory = {
  status: string;
  description: string | null;
  location: string | null;
  updated_at: string;
};

type OnlineShipment = {
  ghn_status?: string;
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
  ghn?: { environment: string; weight: number; length: number; width: number; height: number } | null;
  header: {
    order_code: string;
    created_at: string;
    status: string;
    payment_status: string;
    receiver_name: string;
    receiver_phone: string;
    receiver_email: string | null;
    province: string;
    district: string;
    ward: string | null;
    address: string;
    note: string | null;
    subtotal: number | string;
    discount: number | string;
    shipping_fee: number | string;
    total: number | string;
  };
  items: Array<{
    product_code: string;
    product_name: string;
    unit_price: number | string;
    quantity: number;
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
  permissions: { can_manage: boolean; can_prepare: boolean };
};

const statusNames: Record<string, string> = {
  CHO_XAC_NHAN: "Chờ xác nhận",
  DA_XAC_NHAN: "Đã xác nhận",
  DANG_CHUAN_BI: "Đang chuẩn bị",
  DANG_GIAO: "Đang giao",
  DA_GIAO: "Đã giao",
  DA_HUY: "Đã hủy",
  YEU_CAU_HOAN_TRA: "Chờ kiểm nhận hàng hoàn",
  DA_HOAN_TAT: "Hoàn tất",
};

const paymentNames: Record<string, string> = {
  CHUA_THANH_TOAN: "Chưa thanh toán",
  CHO_THANH_TOAN: "Chờ thanh toán",
  THANH_CONG: "Đã thanh toán",
  THAT_BAI: "Thất bại",
  HET_HAN: "Đã hết hạn",
  COD_CHO_THU: "Chờ thu COD",
  COD_DA_THU: "Đã thu COD",
  CHO_HOAN_TIEN: "Chờ hoàn tiền",
  DA_HOAN_TIEN: "Đã hoàn tiền",
};

const transitions: Record<string, string[]> = {
  CHO_XAC_NHAN: ["DA_XAC_NHAN", "DA_HUY"],
  DA_XAC_NHAN: ["DANG_CHUAN_BI", "DA_HUY"],
  DANG_CHUAN_BI: ["DANG_GIAO", "DA_HUY"],
  DANG_GIAO: [],
  DA_GIAO: [],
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

const shipmentTransitions: Record<string, string[]> = {
  CHO_LAY_HANG: ["DA_LAY_HANG", "GIAO_THAT_BAI"],
  DA_LAY_HANG: ["DANG_LUU_KHO", "DANG_GIAO", "GIAO_THAT_BAI"],
  DANG_LUU_KHO: ["DANG_GIAO", "GIAO_THAT_BAI"],
  DANG_GIAO: ["GIAO_THANH_CONG", "GIAO_THAT_BAI"],
  GIAO_THAT_BAI: ["DANG_GIAO", "DA_HOAN_VE"],
};

const actionNames: Record<string, string> = {
  DA_XAC_NHAN: "Xác nhận đơn",
  DANG_CHUAN_BI: "Bắt đầu chuẩn bị",
  DANG_GIAO: "Bàn giao vận chuyển",
  DA_HUY: "Hủy đơn",
};

function formatMoney(value: unknown): string {
  return new Intl.NumberFormat("vi-VN", {
    style: "currency",
    currency: "VND",
    maximumFractionDigits: 0,
  }).format(Number(value || 0));
}

function formatDateTime(value: string): string {
  return new Date(value).toLocaleString("vi-VN");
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

export function OnlineOrdersPage({ user }: { user?: User }) {
  const [items, setItems] = useState<OnlineOrder[]>([]);
  const [total, setTotal] = useState(0);
  const [status, setStatus] = useState("");
  const [keyword, setKeyword] = useState("");
  const [page, setPage] = useState(0);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [detail, setDetail] = useState<OnlineOrderDetail | null>(null);
  const [shipmentDraft, setShipmentDraft] = useState({
    carrierName: "Đội giao hàng Lạc Việt",
    trackingCode: "",
    trackingUrl: "",
    shippingFee: "0",
  });
  const [editingShipmentId, setEditingShipmentId] = useState<number | null>(null);
  const [shipmentEditDraft, setShipmentEditDraft] = useState({
    carrierName: "Đội giao hàng Lạc Việt",
    trackingCode: "",
    trackingUrl: "",
    shippingFee: "0",
  });

  const canManage = user?.role === "Quản lý" || user?.username?.toLowerCase() === "admin";

  const filters = useMemo(() => Object.entries(statusNames), []);

  const loadOrders = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const query = new URLSearchParams({
        limit: "25",
        offset: String(page * 25),
      });
      if (status) query.set("status", status);
      if (keyword.trim()) query.set("keyword", keyword.trim());

      const response = await apiRequest<{ items: OnlineOrder[]; total: number }>(
        "/api/v1/online-orders?" + query.toString(),
      );
      setItems(response.items);
      setTotal(response.total);
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "Không thể tải đơn hàng online.",
      );
    } finally {
      setLoading(false);
    }
  }, [keyword, page, status]);

  useEffect(() => {
    void loadOrders();
  }, [loadOrders]);

  async function openOrder(orderCode: string) {
    setError("");

    try {
      const response = await apiRequest<OnlineOrderDetail>(
        "/api/v1/online-orders/" + encodeURIComponent(orderCode),
      );
      setDetail(response);
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "Không thể tải chi tiết đơn.",
      );
    }
  }

  async function updateStatus(orderCode: string, nextStatus: string) {
    if (nextStatus === "DA_HUY" && detail?.header.payment_status === "THANH_CONG"
        && !window.confirm("Đơn đã thanh toán. Hủy đơn sẽ giải phóng hàng và chuyển sang chờ hoàn tiền. Tiếp tục?")) return;
    setSaving(true);
    setError("");

    try {
      await apiRequest(
        "/api/v1/online-orders/" + encodeURIComponent(orderCode) + "/status",
        {
          method: "PATCH",
          body: JSON.stringify({ status: nextStatus }),
        },
      );
      setNotice("Đã cập nhật trạng thái đơn hàng.");
      await loadOrders();
      await openOrder(orderCode);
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

  async function handleGhn(action: "create" | "sync" | "cancel", shipmentId?: number) {
    if (!detail?.ghn) return;
    if (action === "cancel" && !window.confirm("Hủy vận đơn GHN và chuyển đơn sang chờ kiểm nhận hàng?")) return;
    if (action === "create" && detail.ghn.environment === "production" &&
        !window.confirm("Xác nhận thông số kiện hàng và gửi yêu cầu lấy hàng thật cho GHN?")) return;
    const orderCode = detail.header.order_code;
    const suffix = action === "create"
      ? "?previous_shipment_id=" + (detail.shipments[0]?.id ?? 0)
      : "/" + shipmentId + "/" + action;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const result = await apiRequest<{ghn_status?: string}>(
        "/api/v1/online-orders/" + encodeURIComponent(orderCode) + "/ghn" + suffix,
        {method: "POST"},
      );
      setNotice(action === "create" ? "Đã tạo vận đơn GHN." :
        action === "cancel" && result.ghn_status !== "cancel"
          ? "Đang chờ GHN xác nhận hủy. Hãy đồng bộ lại."
          : "Đã đồng bộ với GHN.");
      await loadOrders();
      await openOrder(orderCode);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể kết nối GHN.");
    } finally {
      setSaving(false);
    }
  }

  async function createShipment(orderCode: string) {
    setSaving(true);
    setError("");
    try {
      await apiRequest(
        "/api/v1/online-orders/" + encodeURIComponent(orderCode) + "/shipments",
        {
          method: "POST",
          body: JSON.stringify({
            carrier_name: shipmentDraft.carrierName.trim(),
            tracking_code: shipmentDraft.trackingCode.trim() || null,
            tracking_url: shipmentDraft.trackingUrl.trim() || null,
            shipping_fee: shipmentDraft.shippingFee || "0",
            note: "Nhân viên tạo vận đơn.",
          }),
        },
      );
      setNotice("Đã tạo vận đơn.");
      setShipmentDraft({
        carrierName: "Đội giao hàng Lạc Việt",
        trackingCode: "",
        trackingUrl: "",
        shippingFee: "0",
      });
      await loadOrders();
      await openOrder(orderCode);
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Không thể tạo vận đơn.",
      );
    } finally {
      setSaving(false);
    }
  }

  function beginEditShipment(shipment: OnlineShipment) {
    setEditingShipmentId(shipment.id);
    setShipmentEditDraft({
      carrierName: shipment.carrier_name,
      trackingCode: shipment.tracking_code || "",
      trackingUrl: shipment.tracking_url || "",
      shippingFee: String(shipment.shipping_fee || 0),
    });
  }

  async function saveShipmentDetails(orderCode: string, shipmentId: number) {
    setSaving(true);
    setError("");
    try {
      await apiRequest(
        "/api/v1/online-orders/" +
          encodeURIComponent(orderCode) +
          "/shipments/" +
          shipmentId,
        {
          method: "PATCH",
          body: JSON.stringify({
            carrier_name: shipmentEditDraft.carrierName.trim(),
            tracking_code: shipmentEditDraft.trackingCode.trim() || null,
            tracking_url: shipmentEditDraft.trackingUrl.trim() || null,
            shipping_fee: shipmentEditDraft.shippingFee || "0",
          }),
        },
      );
      setEditingShipmentId(null);
      setNotice("Đã cập nhật thông tin vận đơn.");
      await loadOrders();
      await openOrder(orderCode);
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : "Không thể cập nhật thông tin vận đơn.",
      );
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

  async function reconcile(orderCode: string, action: "restock" | "redeliver" | "confirm_refund") {
    const instruction = {
      restock: "Chỉ nhập kho khi đã kiểm đủ toàn bộ hàng và có thể bán lại. Đơn sẽ bị hủy. Nhập mã biên bản kiểm nhận.",
      redeliver: "Giữ nguyên số hàng đã xuất để giao lại. Nhập mã biên bản kiểm nhận.",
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
    try {
      await apiRequest("/api/v1/online-orders/" + encodeURIComponent(orderCode) + "/reconcile", {
        method: "POST",
        body: JSON.stringify({ action, reference }),
      });
      setNotice(action === "redeliver" ? "Đã xác nhận giao lại. Hãy tạo vận đơn mới." : "Đã ghi nhận đối soát.");
      await loadOrders();
      await openOrder(orderCode);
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
          <h2>Đơn hàng online</h2>
          <p>Theo dõi đơn hàng từ Nhà sách Lạc Việt.</p>
        </div>
        <button
          className="secondary-button"
          onClick={() => void loadOrders()}
          disabled={loading}
        >
          <RefreshCw size={15} />
          Làm mới
        </button>
      </div>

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
          value={status}
          onChange={(event) => {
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
      </div>

      <div className="online-orders-count">
        {total.toLocaleString("vi-VN")} đơn hàng
      </div>

      {loading ? (
        <div className="online-orders-empty" aria-live="polite">
          <LoaderCircle className="online-spin" />
          Đang tải đơn hàng...
        </div>
      ) : items.length === 0 ? (
        <div className="online-orders-empty">
          <PackageCheck size={30} />
          <b>Chưa có đơn hàng</b>
          <span>Đơn khách đặt trên Shop sẽ xuất hiện tại đây.</span>
        </div>
      ) : (
        <div className="online-orders-list">
          {items.map((order) => (
            <button
              key={order.order_code}
              className="online-orders-row"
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
                  {paymentNames[order.payment_status] || order.payment_status}
                </small>
                {order.carrier_name && (
                  <small>
                    {order.carrier_name} · {order.tracking_code || shipmentStatusNames[order.shipment_status || ""] || "Chưa có mã vận đơn"}
                  </small>
                )}
              </div>
              <ChevronRight size={18} />
            </button>
          ))}
        </div>
      )}

      <div className="online-orders-pager">
        <button
          className="secondary-button"
          disabled={page === 0 || loading}
          onClick={() => setPage((current) => current - 1)}
        >
          Trước
        </button>
        <span>Trang {page + 1}</span>
        <button
          className="secondary-button"
          disabled={(page + 1) * 25 >= total || loading}
          onClick={() => setPage((current) => current + 1)}
        >
          Tiếp
        </button>
      </div>

      {detail && (
        <div
          className="modal-backdrop"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setDetail(null);
          }}
        >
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
                onClick={() => setDetail(null)}
                aria-label="Đóng chi tiết đơn hàng"
              >
                <X size={18} />
              </button>
            </header>

            {notice && <div className="inline-notice" role="status">{notice}<button type="button" onClick={()=>setNotice("")} aria-label="Đóng thông báo"><X size={14}/></button></div>}
            {error && <div className="business-error" role="alert"><AlertCircle size={16}/>{error}<button type="button" onClick={()=>setError("")} aria-label="Đóng thông báo"><X size={14}/></button></div>}
            <div className="online-orders-body">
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
                    {paymentNames[detail.header.payment_status] ||
                      detail.header.payment_status}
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
                      detail.header.district,
                      detail.header.province,
                    ]
                      .filter(Boolean)
                      .join(", ")}
                  </b>
                </div>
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
                      <small>{item.product_code} · Số lượng {item.quantity}</small>
                      {orderItemAttributes(item)&&<small>{orderItemAttributes(item)}</small>}
                    </span>
                  </div>
                  <strong>{formatMoney(item.line_total)}</strong>
                </div>
              ))}

              <h3>Vận đơn và theo dõi giao hàng</h3>
              {detail.ghn && (
                <section className="online-shipment-card">
                  <b>Giao Hàng Nhanh {detail.ghn.environment === "staging" ? "· Thử nghiệm" : "· Đơn thật"}</b>
                  <p>Kiện ước tính {detail.ghn.weight} g · {detail.ghn.length} × {detail.ghn.width} × {detail.ghn.height} cm
                    · Thu hộ {formatMoney(detail.header.payment_status === "COD_CHO_THU" ? detail.header.total : 0)}</p>
                  {detail.header.status === "DANG_GIAO" && detail.permissions.can_prepare &&
                    (!detail.shipments.length || detail.shipments[0].status === "DA_HOAN_VE") && (
                    <button className="primary-button" disabled={saving} onClick={() => void handleGhn("create")}>
                      Tạo vận đơn GHN
                    </button>
                  )}
                </section>
              )}
              {detail.shipments.length === 0 ? (
                <div className="online-shipment-empty">
                  Chưa tạo vận đơn cho đơn hàng này.
                </div>
              ) : (
                detail.shipments.map((shipment) => (
                  <section className="online-shipment-card" key={shipment.id}>
                    <div className="online-shipment-top">
                      <div>
                        <b>{shipment.carrier_name}</b>
                        <small>
                          {"Mã vận đơn" + (detail.ghn ? " GHN" : " nội bộ") + ": "}{shipment.tracking_code || "Chưa có"}
                        </small>
                      </div>
                      <span className={"online-shipment-status shipment-" + shipment.status.toLowerCase()}>
                        {shipment.ghn_status === "cancel" ? "Đã hủy vận đơn" : shipmentStatusNames[shipment.status] || shipment.status}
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

                    {editingShipmentId === shipment.id ? (
                      <div className="online-shipment-form">
                        <label>
                          Đội giao hàng nội bộ
                          <input
                            value={shipmentEditDraft.carrierName}
                            onChange={(event) =>
                              setShipmentEditDraft((current) => ({
                                ...current,
                                carrierName: event.target.value,
                              }))
                            }
                          />
                        </label>
                        <label>
                          Mã vận đơn nội bộ
                          <input
                            value={shipmentEditDraft.trackingCode}
                            onChange={(event) =>
                              setShipmentEditDraft((current) => ({
                                ...current,
                                trackingCode: event.target.value,
                              }))
                            }
                          />
                        </label>
                        <label>
                          Link tra cứu nội bộ (nếu có)
                          <input
                            value={shipmentEditDraft.trackingUrl}
                            onChange={(event) =>
                              setShipmentEditDraft((current) => ({
                                ...current,
                                trackingUrl: event.target.value,
                              }))
                            }
                            placeholder="https://..."
                          />
                        </label>
                        <label>
                          Phí vận chuyển (VND)
                          <input
                            type="number"
                            min="0"
                            step="1"
                            value={shipmentEditDraft.shippingFee}
                            onChange={(event) =>
                              setShipmentEditDraft((current) => ({
                                ...current,
                                shippingFee: event.target.value,
                              }))
                            }
                          />
                        </label>
                        <div className="online-shipment-actions">
                          <button
                            className="primary-button"
                            disabled={saving || !shipmentEditDraft.carrierName.trim()}
                            onClick={() =>
                              void saveShipmentDetails(detail.header.order_code, shipment.id)
                            }
                          >
                            Lưu thông tin
                          </button>
                          <button
                            className="secondary-button"
                            disabled={saving}
                            onClick={() => setEditingShipmentId(null)}
                          >
                            Hủy
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="online-shipment-meta">
                        <span>Phí vận chuyển: {formatMoney(shipment.shipping_fee)}</span>
                        {shipment.delivered_at && (
                          <span>Giao lúc: {formatDateTime(shipment.delivered_at)}</span>
                        )}
                      </div>
                    )}

                    {detail.ghn && detail.permissions.can_prepare && detail.header.status === "DANG_GIAO" &&
                      !["GIAO_THANH_CONG", "DA_HOAN_VE"].includes(shipment.status) && (
                       <div className="online-shipment-actions">
                         <button className="secondary-button" disabled={saving}
                           onClick={() => void handleGhn("sync", shipment.id)}>Đồng bộ GHN</button>
                         {detail.permissions.can_manage && shipment.status === "CHO_LAY_HANG" && (
                           <button className="secondary-button" disabled={saving}
                             onClick={() => void handleGhn("cancel", shipment.id)}>Hủy vận đơn GHN</button>
                         )}
                       </div>
                    )}
                    {!detail.ghn && detail.permissions.can_prepare &&
                      !["GIAO_THANH_CONG", "DA_HOAN_VE"].includes(shipment.status) &&
                      editingShipmentId !== shipment.id && (
                        <button
                          className="secondary-button"
                          disabled={saving}
                          onClick={() => beginEditShipment(shipment)}
                        >
                          Sửa thông tin vận đơn
                        </button>
                      )}

                    <div className="online-shipment-history">
                      {shipment.history.map((entry, index) => (
                        <div className="online-orders-history" key={index}>
                          <b>{shipmentStatusNames[entry.status] || entry.status}</b>
                          <small>
                            {formatDateTime(entry.updated_at)}
                            {entry.location ? " · " + entry.location : ""}
                          </small>
                          {entry.description && <span>{entry.description}</span>}
                        </div>
                      ))}
                    </div>

                    {!detail.ghn && detail.permissions.can_prepare &&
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

              {!detail.ghn && detail.permissions.can_prepare &&
                detail.header.status === "DANG_GIAO" &&
                !detail.shipments.some(
                  (shipment) => !["GIAO_THANH_CONG", "DA_HOAN_VE"].includes(shipment.status),
                ) && (
                  <section className="online-shipment-create">
                    <b>Tạo vận đơn mới</b>
                    <div className="online-shipment-form">
                      <label>
                        Đội giao hàng nội bộ
                        <input
                          value={shipmentDraft.carrierName}
                          onChange={(event) =>
                            setShipmentDraft((current) => ({
                              ...current,
                              carrierName: event.target.value,
                            }))
                          }
                          placeholder="Ví dụ: Đội giao hàng Lạc Việt"
                        />
                      </label>
                      <label>
                        Mã vận đơn nội bộ
                        <input
                          value={shipmentDraft.trackingCode}
                          onChange={(event) =>
                            setShipmentDraft((current) => ({
                              ...current,
                              trackingCode: event.target.value,
                            }))
                          }
                          placeholder="Nhập mã vận đơn"
                        />
                      </label>
                      <label>
                        Link tra cứu nội bộ (nếu có)
                        <input
                          value={shipmentDraft.trackingUrl}
                          onChange={(event) =>
                            setShipmentDraft((current) => ({
                              ...current,
                              trackingUrl: event.target.value,
                            }))
                          }
                          placeholder="https://..."
                        />
                      </label>
                      <label>
                        Phí vận chuyển (VND)
                        <input
                          type="number"
                          min="0"
                          step="1"
                          value={shipmentDraft.shippingFee}
                          onChange={(event) =>
                            setShipmentDraft((current) => ({
                              ...current,
                              shippingFee: event.target.value,
                            }))
                          }
                        />
                      </label>
                    </div>
                    <button
                      className="primary-button"
                      disabled={saving || shipmentDraft.carrierName.trim().length < 2}
                      onClick={() => void createShipment(detail.header.order_code)}
                    >
                      Tạo vận đơn
                    </button>
                  </section>
                )}

              <div className="online-orders-totals">
                <span>Tiền hàng</span>
                <b>{formatMoney(detail.header.subtotal)}</b>
                <span>Giảm giá</span>
                <b>{formatMoney(detail.header.discount)}</b>
                <span>Phí vận chuyển</span>
                <b>{formatMoney(detail.header.shipping_fee)}</b>
                <span>Tổng thanh toán</span>
                <strong>{formatMoney(detail.header.total)}</strong>
              </div>

              <h3>Lịch sử xử lý</h3>
              {detail.history.map((entry, index) => (
                <div className="online-orders-history" key={index}>
                  <b>
                    {statusNames[entry.to_status] || entry.to_status}
                  </b>
                  <small>
                    {formatDateTime(entry.updated_at)} ·{" "}
                    {entry.updated_by || entry.source}
                  </small>
                  {entry.note && <span>{entry.note}</span>}
                </div>
              ))}

              {detail.payments.length > 0 && (
                <>
                  <h3>Giao dịch thanh toán</h3>
                  {detail.payments.map((payment) => (
                    <div className="online-orders-item" key={payment.id}>
                      <div>
                        <b>
                          {payment.method} ·{" "}
                          {paymentNames[payment.status] || payment.status}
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
              {canManage && detail.header.status === "YEU_CAU_HOAN_TRA" && <>
                <button className="primary-button" disabled={saving}
                  onClick={() => void reconcile(detail.header.order_code, "redeliver")}>Giao lại</button>
                <button className="danger-button" disabled={saving}
                  onClick={() => void reconcile(detail.header.order_code, "restock")}>Nhập lại toàn bộ và hủy đơn</button>
              </>}
              {canManage && detail.header.status === "DA_HUY" && detail.header.payment_status === "CHO_HOAN_TIEN" &&
                <button className="primary-button" disabled={saving}
                  onClick={() => void reconcile(detail.header.order_code, "confirm_refund")}>Xác nhận đã hoàn tiền</button>}
              {(transitions[detail.header.status] || [])
                .filter((nextStatus) => (nextStatus !== "DA_HUY" || canManage) && (nextStatus !== "DA_HOAN_TAT" || canManage))
                .map((nextStatus) => (
                  <button
                    key={nextStatus}
                    className={
                      nextStatus === "DA_HUY" ? "danger-button" : "primary-button"
                    }
                    disabled={
                      saving ||
                      (nextStatus !== "DA_HUY" &&
                        detail.header.payment_status === "CHO_THANH_TOAN")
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
                ["DA_GIAO", "DA_HOAN_TAT"].includes(detail.header.status) && (
                  <button
                    className="primary-button"
                    disabled={saving}
                    onClick={() => void collectCod(detail.header.order_code)}
                  >
                    Xác nhận đã thu COD
                  </button>
                )}
            </footer>
          </section>
        </div>
      )}
    </section>
  );
}
