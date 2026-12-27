export interface User {
  username: string;
  employee_code: string;
  employee_name: string;
  role: string;
  phone: string | null;
}
export interface AuthResponse { authenticated: boolean; user: User; permissions: string[]; csrf_cookie_name?: string; }
type ApiValidationIssue = {
  loc?: Array<string | number>;
  msg?: string;
  type?: string;
  ctx?: Record<string, unknown>;
};

const validationFieldLabels: Record<string, string> = {
  username: "Tài khoản",
  employee_code: "Mã nhân viên",
  contact: "Số điện thoại hoặc email",
  additional_contact: "Thông tin liên hệ bổ sung",
  customer_code: "Mã khách hàng",
  employee_name: "Họ và tên",
  full_name: "Họ và tên",
  name: "Tên",
  email: "Email",
  phone: "Số điện thoại",
  password: "Mật khẩu",
  current_password: "Mật khẩu hiện tại",
  new_password: "Mật khẩu mới",
  confirm_password: "Xác nhận mật khẩu",
  token: "Liên kết xác nhận",
  quantity: "Số lượng",
  product_code: "Mã sản phẩm",
  supplier_code: "Mã nhà cung cấp",
  promotion_code: "Mã khuyến mãi",
  voucher_code: "Mã khuyến mãi",
  per_account_limit: "Lượt mỗi tài khoản",
  usage_limit: "Tổng số lượt dùng",
  minimum_quantity: "Số lượng tối thiểu",
  minimum_subtotal: "Giá trị đơn tối thiểu",
  budget: "Ngân sách chương trình",
  max_discount: "Mức giảm tối đa",
  require_bundle: "Điều kiện mua đủ bộ",
  is_public: "Hiển thị trong kho voucher",
  invoice_code: "Mã hóa đơn",
  order_code: "Mã đơn hàng",
  receiver_name: "Tên người nhận",
  receiver_phone: "Số điện thoại người nhận",
  receiver_email: "Email người nhận",
  province_id: "Tỉnh/thành phố",
  ward_id: "Phường/xã",
  address_detail: "Địa chỉ chi tiết",
  payment_method: "Phương thức thanh toán",
  start_date: "Ngày bắt đầu",
  end_date: "Ngày kết thúc",
  from_date: "Từ ngày",
  to_date: "Đến ngày",
  date: "Ngày",
  status: "Trạng thái",
  role: "Vai trò",
  price: "Đơn giá",
  amount: "Số tiền",
  cash: "Tiền khách đưa",
  discount_rate: "Tỷ lệ giảm giá",
  expected_price: "Giá bán khi lập hóa đơn",
  expected_vat: "VAT khi lập hóa đơn",
  expected_discount_rate: "Tỷ lệ giảm khi lập hóa đơn",
  shipping_fee: "Phí vận chuyển",
  ma: "Mã",
  manv: "Mã nhân viên",
  tennv: "Họ tên nhân viên",
  sdt: "Số điện thoại",
  diachi: "Địa chỉ",
  mst: "Mã số thuế",
  mancc: "Mã nhà cung cấp",
  tenncc: "Tên nhà cung cấp",
  masp: "Mã sản phẩm",
  tensp: "Tên sản phẩm",
  loai: "Loại sản phẩm",
  dvt: "Đơn vị tính",
  gianhap: "Giá nhập",
  giaban: "Giá bán",
  slton: "Số lượng tồn",
  vat: "Thuế VAT",
  weight_g: "Khối lượng (g)",
  length_mm: "Chiều dài (mm)",
  width_mm: "Chiều rộng (mm)",
  height_mm: "Độ dày hoặc chiều cao (mm)",
  barcode: "Mã vạch",
  isbn: "ISBN",
  namxb: "Năm xuất bản",
  manxb: "Nhà xuất bản",
  math: "Thương hiệu",
  makm: "Mã khuyến mãi",
  tenkm: "Tên khuyến mãi",
  tylegiam: "Tỷ lệ giảm giá",
  ngaybd: "Ngày bắt đầu",
  ngaykt: "Ngày kết thúc",
  mahd: "Mã hóa đơn",
  mahd_goc: "Mã hóa đơn gốc",
  mapn: "Mã phiếu nhập",
  mapdt: "Mã phiếu đổi trả",
  ngaylap: "Ngày lập",
  maca: "Mã ca",
  soca: "Số ca",
  tgmo: "Giờ mở ca",
  tgdong: "Giờ đóng ca",
  tien_dau_ca: "Tiền đầu ca",
  tien_cuoi_ca: "Tiền cuối ca",
  receiver_address: "Địa chỉ nhận hàng",
  address: "Địa chỉ",
  ward: "Phường/xã",
  district: "Quận/huyện",
  province: "Tỉnh/thành phố",
  carrier_name: "Đơn vị vận chuyển",
  tracking_code: "Mã vận đơn",
  tracking_url: "Đường dẫn tra cứu",
  reason: "Lý do",
  condition: "Tình trạng sản phẩm",
  action: "Hình thức xử lý",
  alt: "Mô tả ảnh",
  image_url: "Đường dẫn ảnh",
};

const validationLocationMarkers = ["body", "query", "path", "header", "cookie"];

export function apiErrorMessage(payload: unknown, status: number): string {
  const body = payload && typeof payload === "object"
    ? payload as { detail?: unknown; message?: unknown }
    : {};
  const detail = body.detail;

  if (typeof detail === "string" && detail.trim()) return detail.trim();

  if (Array.isArray(detail)) {
    const messages = detail.map((value: unknown) => {
      if (!value || typeof value !== "object") return "";
      const issue = value as ApiValidationIssue;
      const location = Array.isArray(issue.loc) ? issue.loc : [];
      const field = [...location].reverse().find(
        part => typeof part === "string" && !validationLocationMarkers.includes(part),
      );
      const fieldName = typeof field === "string" ? field : "";
      const label = validationFieldLabels[fieldName]
        || (fieldName ? fieldName.replace(/_/g, " ") : "");
      const type = String(issue.type || "");
      const context = issue.ctx || {};
      let reason = "";

      if (type === "missing") reason = "là thông tin bắt buộc.";
      else if (type === "string_too_short") reason = "phải có ít nhất " + String(context.min_length ?? "một số tối thiểu") + " ký tự.";
      else if (type === "string_too_long") reason = "không được vượt quá " + String(context.max_length ?? "giới hạn cho phép") + " ký tự.";
      else if (type === "string_pattern_mismatch") {
        if (["phone", "receiver_phone"].includes(fieldName)) reason = "phải gồm 9–15 chữ số và có thể bắt đầu bằng dấu +.";
        else if (["email", "receiver_email"].includes(fieldName)) reason = "chưa đúng định dạng. Ví dụ: ten@example.com.";
        else if (fieldName === "province_id") reason = "chưa đúng mã tỉnh/thành phố.";
        else if (fieldName === "ward_id") reason = "chưa đúng mã phường/xã.";
        else reason = "chưa đúng định dạng.";
      } else if (type === "greater_than") reason = "phải lớn hơn " + String(context.gt ?? "giá trị tối thiểu") + ".";
      else if (type === "greater_than_equal") reason = "phải lớn hơn hoặc bằng " + String(context.ge ?? "giá trị tối thiểu") + ".";
      else if (type === "less_than") reason = "phải nhỏ hơn " + String(context.lt ?? "giá trị tối đa") + ".";
      else if (type === "less_than_equal") reason = "phải nhỏ hơn hoặc bằng " + String(context.le ?? "giá trị tối đa") + ".";
      else if (["int_parsing", "int_type"].includes(type)) reason = "phải là số nguyên hợp lệ.";
      else if (["float_parsing", "float_type"].includes(type)) reason = "phải là số hợp lệ.";
      else if (type === "extra_forbidden") reason = "không được hỗ trợ. Hãy kiểm tra lại dữ liệu gửi lên.";
      else if (type === "json_invalid") reason = "Dữ liệu gửi lên không đúng định dạng JSON. Vui lòng tải lại trang và thử lại.";
      else if (type === "value_error") {
        const customMessage = String(issue.msg || "").replace(/^Value error,\s*/i, "").trim();
        if (customMessage && !/^(input should|string should)/i.test(customMessage)) {
          return label ? label + ": " + customMessage : customMessage;
        }
        reason = "có giá trị không hợp lệ.";
      } else reason = "có giá trị không hợp lệ.";

      return label ? label + ": " + reason : reason;
    }).filter(Boolean);
    if (messages.length) return "Vui lòng kiểm tra lại thông tin: " + messages.join(" ");
  }

  if (typeof body.message === "string" && body.message.trim()) return body.message.trim();

  const fallbacks: Record<number, string> = {
    400: "Yêu cầu không hợp lệ. Vui lòng kiểm tra thông tin và thử lại.",
    401: "Phiên đăng nhập không còn hợp lệ. Vui lòng đăng nhập lại.",
    403: "Bạn không có quyền thực hiện thao tác này hoặc yêu cầu bảo mật không hợp lệ.",
    404: "Không tìm thấy dữ liệu được yêu cầu.",
    409: "Dữ liệu vừa thay đổi hoặc thao tác hiện không được phép. Vui lòng tải lại và thử lại.",
    422: "Thông tin gửi lên chưa hợp lệ. Vui lòng kiểm tra các trường bắt buộc và định dạng.",
    429: "Bạn đã thực hiện quá nhiều yêu cầu. Vui lòng chờ rồi thử lại.",
    500: "Máy chủ gặp sự cố khi xử lý yêu cầu. Vui lòng thử lại sau.",
    503: "Dịch vụ hiện tạm thời chưa sẵn sàng. Vui lòng thử lại sau.",
  };
  return fallbacks[status] || "Yêu cầu chưa thực hiện được (mã " + status + "). Vui lòng thử lại.";
}

let csrfCookieName = "bookstore_csrf";

function readCookie(name: string): string | null {
  const prefix = encodeURIComponent(name) + "=";
  const item = document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith(prefix));
  return item ? decodeURIComponent(item.slice(prefix.length)) : null;
}

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(typeof FormData !== "undefined" && init.body instanceof FormData) && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const method = (init.method || "GET").toUpperCase();
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrf = readCookie(csrfCookieName);
    if (csrf) headers.set("X-CSRF-Token", csrf);
  }
  let response: Response;
  try {
    response = await fetch(path, { ...init, method, headers, credentials: "include" });
  } catch {
    throw new Error("Không thể kết nối backend. Hãy kiểm tra FastAPI và thử lại.");
  }
  const payload = await response.json().catch(() => null) as unknown;
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith("/api/v1/auth/") && typeof window !== "undefined") {
      window.dispatchEvent(new Event("bookstore:session-expired"));
    }
    const error = new Error(apiErrorMessage(payload, response.status)) as Error & { status?: number };
    error.status = response.status;
    throw error;
  }
  return (payload ?? {}) as T;
}

function rememberCsrfCookieName(result: AuthResponse): AuthResponse {
  if (result.csrf_cookie_name?.trim()) csrfCookieName = result.csrf_cookie_name;
  return result;
}

export const api = {
  login: async (username: string, password: string) => rememberCsrfCookieName(await apiRequest<AuthResponse>("/api/v1/auth/login", { method: "POST", body: JSON.stringify({ username, password }) })),
  me: async () => rememberCsrfCookieName(await apiRequest<AuthResponse>("/api/v1/auth/me")),
  logout: () => apiRequest<{ authenticated: false }>("/api/v1/auth/logout", { method: "POST" }),
  changePassword: (current_password: string, new_password: string, confirm_password: string) => apiRequest<{ changed: true; message: string }>("/api/v1/auth/change-password", { method: "POST", body: JSON.stringify({ current_password, new_password, confirm_password }) }),
};
