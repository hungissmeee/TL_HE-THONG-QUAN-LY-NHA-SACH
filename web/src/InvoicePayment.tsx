import { vietnamTime } from "./vietnamDates";
import { useEffect, useRef, useState } from "react";
import { Banknote, ExternalLink, Landmark, LoaderCircle, RefreshCw, X } from "lucide-react";
import { apiRequest } from "./api";
import { ModalDialog } from "./ModalDialog";
import "./invoice-payment.css";

export type PaymentMethod = "TIEN_MAT" | "CHUYEN_KHOAN";
export type PaymentMode = "live" | "sandbox" | "manual";
export type Payment = {
  reference: string; amount: number; expires_at: string; username: string;
  status: "CHO_THANH_TOAN" | "THANH_CONG" | "THAT_BAI" | "HET_HAN" | "DA_HUY" | "CAN_DOI_SOAT";
  payment_url?: string; mahd: string | null; transaction_no: string | null; mode: PaymentMode;
};
export type CheckoutResult = {mahd:string;payment_ref?:never} | {mahd?:never;payment_ref:string};

export function paymentLabel(invoice: {payment_method: PaymentMethod;transaction_no?: string|null}) {
  if (invoice.transaction_no) return "Chuyển khoản · VNPAY";
  return invoice.payment_method === "CHUYEN_KHOAN" ? "Chuyển khoản" : "Tiền mặt";
}

export function PaymentPicker({method, mode, disabled, change}: {
  method: PaymentMethod; mode: PaymentMode; disabled: boolean; change: (method:PaymentMethod)=>void;
}) {
  return <div className="pos-method">
    <strong>Hình thức thanh toán</strong>
    <div role="group" aria-label="Hình thức thanh toán">
      <button type="button" disabled={disabled} aria-pressed={method==="TIEN_MAT"} onClick={()=>change("TIEN_MAT")}>
        <Banknote size={17}/>Tiền mặt
      </button>
      <button type="button" disabled={disabled} aria-pressed={method==="CHUYEN_KHOAN"} onClick={()=>change("CHUYEN_KHOAN")}>
        <Landmark size={16}/>Chuyển khoản
      </button>
    </div>
    {method==="CHUYEN_KHOAN" && <p>
      {mode==="manual" ? "VNPAY chưa bật. Chỉ lưu hóa đơn khi tài khoản cửa hàng đã nhận đủ tiền."
        : mode==="sandbox" ? "VNPAY Sandbox · Chỉ dùng thử, không thu tiền thật."
        : "Chọn phương thức thanh toán trên trang VNPAY."}
    </p>}
  </div>;
}

// Open synchronously from the cashier's click. Navigating after the API call
// keeps the original checkout open and avoids opening a window on each poll.
export function useVnpayWindow() {
  const popup = useRef<Window | null>(null);
  function close() {
    popup.current?.close();
    popup.current = null;
  }
  useEffect(()=>close, []);
  function prepare() {
    close();
    const win = window.open("about:blank", "_blank", "popup,width=1024,height=820");
    if (!win) return; // The dialog also has a manual link for blocked popups.
    win.opener = null;
    win.document.title = "Thanh toán VNPAY";
    win.document.body.textContent = "Đang mở trang thanh toán VNPAY…";
    popup.current = win;
  }
  function show(url?: string) {
    const win = popup.current;
    if (!win || win.closed) return;
    if (!url) return close();
    // Once navigated, only the gateway window may close itself. Leaving
    // opener unset keeps the gateway isolated from the staff session.
    win.location.replace(url);
    popup.current = null;
  }
  return {prepare, show, close};
}

const messages = {
  CHO_THANH_TOAN: "Đang chờ VNPAY xác nhận",
  THANH_CONG: "Đã thanh toán",
  THAT_BAI: "VNPAY báo giao dịch không thành công.",
  HET_HAN: "Đã hết hạn giữ hàng. Kiểm tra tài khoản trước khi thu tiền lại.",
  DA_HUY: "Đã dừng chờ và trả hàng về kho khả dụng.",
  CAN_DOI_SOAT: "VNPAY đã thu tiền nhưng chưa lập được hóa đơn. Không thu lại. Báo quản lý để đối soát và hoàn tiền.",
};

export function InvoicePayment({reference, paid, close, retry, showPayment}: {
  reference:string; paid:(code:string)=>void; close:()=>void; retry?:()=>void; showPayment?:(url?:string)=>void;
}) {
  const [data,setData] = useState<Payment>();
  const [error,setError] = useState("");
  const [busy,setBusy] = useState(false);
  const [refresh,setRefresh] = useState(0);
  const [cancelling,setCancelling] = useState(false);
  const onPaid = useRef(paid);
  onPaid.current = paid;
  const onShowPayment = useRef(showPayment);
  onShowPayment.current = showPayment;
  const waiting = !data || data.status==="CHO_THANH_TOAN";
  const path = "/api/v1/invoices/payments/vnpay/"+encodeURIComponent(reference);
  useEffect(()=>{
    let active = true;
    let timer = 0;
    async function check() {
      setBusy(true);
      try {
        const result = await apiRequest<Payment>(path+(cancelling?"/cancel":""), {method:cancelling?"POST":"GET"});
        if (!active) return;
        setError("");
        setData(result);
        onShowPayment.current?.(result.status==="CHO_THANH_TOAN" ? result.payment_url : undefined);
        if (result.status==="THANH_CONG" && result.mahd) onPaid.current(result.mahd);
        if (result.status!=="CHO_THANH_TOAN") return;
      } catch (e) {
        if (active) {
          onShowPayment.current?.();
          setError((e as Error).message);
        }
      } finally {
        if (active) {
          setBusy(false);
          if (cancelling) setCancelling(false);
        }
      }
      if (active && !cancelling) timer = window.setTimeout(check,3500);
    }
    void check();
    return ()=>{active=false; window.clearTimeout(timer)};
  },[path,cancelling,refresh]);

  function cancel(){
    if(window.confirm("Đã đóng trang VNPAY và kiểm tra với khách chưa? Giao dịch vẫn có thể hoàn tất sau khi dừng chờ. Chọn OK để dừng giữ hàng.")){
      setCancelling(true);
    }
  }
  const canRetry = data && ["THAT_BAI","DA_HUY","HET_HAN"].includes(data.status);
  return <ModalDialog className="business-modal pos-payment-dialog" label="Thanh toán VNPAY" onDismiss={close}>
    <header className="modal-header">
      <h2>Thanh toán VNPAY</h2>
      <button className="icon-button" type="button" onClick={close} aria-label="Đóng thanh toán"><X size={18}/></button>
    </header>
    <div className="pos-payment-body">
      {data?.mode==="sandbox" && <strong className="pos-test">Sandbox · Giao dịch thử nghiệm</strong>}
      {data && <strong className="pos-payment-amount">{Number(data.amount).toLocaleString("vi-VN")} ₫</strong>}
      <span className="pos-payment-ref">{reference}</span>
      <div role="status">{waiting && <LoaderCircle size={16} className="spin"/>}
        {data ? messages[data.status] : "Đang kiểm tra giao dịch…"}
      </div>
      {data?.transaction_no && <span>Mã VNPAY {data.transaction_no}</span>}
      {waiting && data && <>
        {data.payment_url ? <>
          <p>Chọn phương thức thanh toán trên trang VNPAY. Nếu cửa sổ chưa hiện, bấm nút bên dưới.</p>
          <a className="primary-button" href={data.payment_url} target="_blank" rel="noopener noreferrer">
            Mở trang VNPAY <ExternalLink size={15}/>
          </a>
        </> : <p>Không thể mở liên kết. Hãy kiểm tra cấu hình VNPAY.</p>}
        <small>Giữ hàng đến {vietnamTime.format(new Date(data.expires_at))} · Chỉ giao hàng khi đã có hóa đơn.</small>
      </>}
      {error && <div className="business-error" role="alert">{error}</div>}
      <div className="modal-actions">
        {waiting && data && <button type="button" className="danger-button" disabled={busy} onClick={cancel}>Dừng chờ</button>}
        {waiting && <button type="button" className="secondary-button" disabled={busy} onClick={()=>setRefresh(n=>n+1)}>
          <RefreshCw size={15}/>Kiểm tra
        </button>}
        {canRetry && retry && <button type="button" className="primary-button" onClick={retry}>Quay lại giỏ hàng</button>}
        <button type="button" className="secondary-button" onClick={close}>Về danh sách</button>
      </div>
    </div>
  </ModalDialog>;
}
