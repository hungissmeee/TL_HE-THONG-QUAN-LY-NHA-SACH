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
};

type OnlineOrderDetail = {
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
};

const statusNames: Record<string, string> = {
  CHO_XAC_NHAN: "Chờ xác nhận",
  DA_XAC_NHAN: "Đã xác nhận",
  DANG_CHUAN_BI: "Đang chuẩn bị",
  DANG_GIAO: "Đang giao",
  DA_GIAO: "Đã giao",
  DA_HUY: "Đã hủy",
  YEU_CAU_HOAN_TRA: "Yêu cầu hoàn trả",
  DA_HOAN_TAT: "Hoàn tất",
};

const paymentNames: Record<string, string> = {
  CHUA_THANH_TOAN: "Chưa thanh toán",
  CHO_THANH_TOAN: "Chờ thanh toán",
  THANH_CONG: "Đã thanh toán",
  THAT_BAI: "Thất bại",
  COD_CHO_THU: "Chờ thu COD",
  COD_DA_THU: "Đã thu COD",
  CHO_HOAN_TIEN: "Chờ hoàn tiền",
  DA_HOAN_TIEN: "Đã hoàn tiền",
};

const transitions: Record<string, string[]> = {
  CHO_XAC_NHAN: ["DA_XAC_NHAN", "DA_HUY"],
  DA_XAC_NHAN: ["DANG_CHUAN_BI", "DA_HUY"],
  DANG_CHUAN_BI: ["DANG_GIAO", "DA_HUY"],
  DANG_GIAO: ["DA_GIAO"],
  DA_GIAO: ["DA_HOAN_TAT"],
};

const actionNames: Record<string, string> = {
  DA_XAC_NHAN: "Xác nhận đơn",
  DANG_CHUAN_BI: "Bắt đầu chuẩn bị",
  DANG_GIAO: "Bàn giao vận chuyển",
  DA_GIAO: "Xác nhận đã giao",
  DA_HOAN_TAT: "Hoàn tất đơn",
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

  const canManage = user?.role === "Quản lý" || user?.role === "Quản trị hệ thống";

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
          <p>Theo dõi đơn hàng từ cửa hàng BookHub.</p>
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
        <div className="inline-notice">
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

              <h3>Sản phẩm</h3>
              {detail.items.map((item) => (
                <div className="online-orders-item" key={item.product_code}>
                  <div>
                    <b>{item.product_name}</b>
                    <small>
                      {item.product_code} · Số lượng {item.quantity}
                    </small>
                  </div>
                  <strong>{formatMoney(item.line_total)}</strong>
                </div>
              ))}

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
              {(transitions[detail.header.status] || [])
                .filter((nextStatus) => nextStatus !== "DA_HUY" || canManage)
                .map((nextStatus) => (
                  <button
                    key={nextStatus}
                    className={
                      nextStatus === "DA_HUY" ? "danger-button" : "primary-button"
                    }
                    disabled={
                      saving ||
                      (nextStatus === "DANG_GIAO" &&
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
