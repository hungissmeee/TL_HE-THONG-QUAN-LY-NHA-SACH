import { vietnamTime } from "./vietnamDates";
import { BarcodeFormat, QRCodeWriter } from "@zxing/library";
import { useMemo, useEffect, useRef, useState } from "react";
import { Banknote, QrCode, LoaderCircle, RefreshCw, X } from "lucide-react";
import { apiRequest } from "./api";
import { ModalDialog } from "./ModalDialog";
import "./invoice-payment.css";

export type PaymentMethod = "TIEN_MAT" | "CHUYEN_KHOAN";
export type PaymentMode = "live" | "sandbox" | "simulation" | "disabled";
export type Payment = {
  reference: string; amount: number; expires_at: string; username: string;
  status: "CHO_THANH_TOAN" | "THANH_CONG" | "THAT_BAI" | "HET_HAN" | "DA_HUY" | "CAN_DOI_SOAT";
  server_now?: string; mahd: string | null; transaction_no: string | null; mode: PaymentMode;
};
export type CheckoutResult = {mahd:string;payment_ref?:never} | {mahd?:never;payment_ref:string};

export function paymentLabel(invoice: {payment_method: PaymentMethod;transaction_no?: string|null}) {
  if (invoice.transaction_no?.startsWith("TEST-")) return "Chuyển khoản · MÔ PHỎNG";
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
      <button type="button" disabled={disabled||mode==="disabled"} aria-pressed={method==="CHUYEN_KHOAN"} onClick={()=>change("CHUYEN_KHOAN")}>
        <QrCode size={16}/>Chuyển khoản QR
      </button>
    </div>
    {mode==="disabled" ? <p>QR VNPAY chưa bật. Quầy chỉ nhận tiền mặt.</p> :
      method==="CHUYEN_KHOAN" && <p>{mode==="simulation" ? "Staging · Mô phỏng, không chuyển tiền thật."
        : mode==="sandbox" ? "VNPAY Sandbox · Chỉ dùng thử, không thu tiền thật."
        : "Mã QR sẽ hiện ngay dưới tổng thanh toán."}</p>}
  </div>;
}

function PaymentQr({content}:{content:string}) {
  const image = useMemo(()=>{
    const matrix = new QRCodeWriter().encode(content, BarcodeFormat.QR_CODE, 0, 0, new Map());
    const size = matrix.getWidth();
    let path = "";
    for (let y=0; y<size; y++) for (let x=0; x<size; x++) {
      if (matrix.get(x,y)) path += "M"+x+" "+y+"h1v1h-1z";
    }
    return {size, path};
  },[content]);
  const element = useRef<SVGSVGElement>(null);
  useEffect(()=>{element.current?.scrollIntoView({block:"nearest"})},[]);
  return <svg ref={element} width="252" height="252" role="img" aria-label="Mã QR thanh toán" className="pos-qr"
    viewBox={"0 0 "+image.size+" "+image.size} shapeRendering="crispEdges">
    <rect width="100%" height="100%" fill="white"/><path d={image.path} fill="black"/>
  </svg>;
}

type QrResult = {state:"pending"|"ready"|"error"|"retry"|"closed"; content?:string};
function HostedQr({path}:{path:string}) {
  const [qr,setQr] = useState<QrResult>();
  const [attempt,setAttempt] = useState(0);
  useEffect(()=>{
    let active = true, timer = 0;
    async function load() {
      try {
        const result = await apiRequest<QrResult>(path+"/qr", {method:"POST"});
        if (!active) return;
        setQr(result);
        if (result.state==="pending") timer = window.setTimeout(load,1500);
      } catch {
        if (active) setQr({state:"retry"});
      }
    }
    timer = window.setTimeout(load,0);
    return ()=>{active=false;window.clearTimeout(timer)};
  },[path,attempt]);
  if (!qr || qr.state==="pending") return <p>Đang tạo mã QR…</p>;
  if (qr.state==="ready" && qr.content) return <>
    <PaymentQr content={qr.content}/>
    <p>Quét QR bằng ứng dụng ngân hàng. Kiểm tra số tiền và người nhận.</p>
  </>;
  if (qr.state==="retry") return <>
    <p role="alert">Không tải được QR. Giao dịch vẫn đang chờ.</p>
    <button type="button" className="secondary-button" onClick={()=>{setQr(undefined);setAttempt(n=>n+1)}}>Thử lại QR</button>
  </>;
  if (qr.state==="closed") return <p>Đang kiểm tra lại giao dịch…</p>;
  return <p role="alert">Không nhận được mã QR hợp lệ. Kiểm tra với VNPAY trước khi dừng chờ và tạo giao dịch mới.</p>;
}

const messages = {
  CHO_THANH_TOAN: "Đang chờ VNPAY xác nhận",
  THANH_CONG: "Đã thanh toán",
  THAT_BAI: "VNPAY báo giao dịch không thành công.",
  HET_HAN: "Đã hết hạn giữ hàng. Kiểm tra tài khoản trước khi thu tiền lại.",
  DA_HUY: "Đã dừng chờ và trả hàng về kho khả dụng.",
  CAN_DOI_SOAT: "VNPAY đã thu tiền nhưng chưa lập được hóa đơn. Không thu lại. Báo quản lý để đối soát và hoàn tiền.",
};

export function InvoicePayment({reference, paid, close, retry, inline=false}: {
  reference:string; paid:(code:string)=>void; close:()=>void; retry?:()=>void; inline?:boolean;
}) {
  const [data,setData] = useState<Payment>();
  const [error,setError] = useState("");
  const [busy,setBusy] = useState(false);
  const [refresh,setRefresh] = useState(0);
  const [action,setAction] = useState<""|"cancel"|"simulate">("");
  const [expired,setExpired] = useState(false);
  const onPaid = useRef(paid);
  onPaid.current = paid;
  const waiting = !data || data.status==="CHO_THANH_TOAN";
  const path = "/api/v1/invoices/payments/vnpay/"+encodeURIComponent(reference);
  useEffect(()=>{
    if (!data || !waiting) return;
    const remaining = Math.floor(Date.parse(data.expires_at)/1000)*1000 -
      (data.server_now ? Date.parse(data.server_now) : Date.now());
    const timer = window.setTimeout(()=>setExpired(true),Math.max(0,remaining));
    return ()=>window.clearTimeout(timer);
  },[data,waiting]);
  useEffect(()=>{
    let active = true, timer = 0;
    async function check() {
      setBusy(true);
      try {
        const result = await apiRequest<Payment>(path+(action?"/"+action:""), {method:action?"POST":"GET"});
        if (!active) return;
        setError("");
        setData(result);
        if (result.status==="THANH_CONG" && result.mahd) onPaid.current(result.mahd);
        if (result.status!=="CHO_THANH_TOAN") return;
      } catch (e) {
        if (active) setError((e as Error).message);
      } finally {
        if (active) {
          setBusy(false);
          if (action) setAction("");
        }
      }
      if (active && !action) timer = window.setTimeout(check,3500);
    }
    void check();
    return ()=>{active=false; window.clearTimeout(timer)};
  },[path,action,refresh]);

  function cancel(){
    if(window.confirm("Đã kiểm tra khách chưa bị trừ tiền? Dừng giữ hàng không hủy thanh toán bên ngân hàng.")){
      setAction("cancel");
    }
  }
  const canRetry = data && ["THAT_BAI","DA_HUY","HET_HAN"].includes(data.status);
  const simulated = data?.mode==="simulation";
  const body = <div className="pos-payment-body">
    {data?.mode==="sandbox" && <strong className="pos-test">Sandbox · Giao dịch thử nghiệm</strong>}
    {simulated && <strong className="pos-test">Staging · Mô phỏng, không chuyển tiền thật</strong>}
    {data && <strong className="pos-payment-amount">{Number(data.amount).toLocaleString("vi-VN")} ₫</strong>}
    <span className="pos-payment-ref">{reference}</span>
    <div role="status">{waiting && <LoaderCircle size={16} className="spin"/>}
      {!data ? "Đang kiểm tra giao dịch…" : waiting && expired ? "QR đã hết hạn. Đang kiểm tra giao dịch…"
        : waiting && simulated ? "Chờ xác nhận thử" : messages[data.status]}
    </div>
    {data?.transaction_no && <span>Mã giao dịch {data.transaction_no}</span>}
    {waiting && data && !expired && !action && !error && <>
      {simulated ? <div className="pos-test-qr">
        <PaymentQr content={"BOOKHUB TEST ONLY "+reference+" "+data.amount+" VND"}/>
        <div><button type="button" disabled={busy} className="primary-button" onClick={()=>setAction("simulate")}>Đã chuyển khoản</button>
        <small>Thử lập hóa đơn và trừ kho trên staging.</small></div>
      </div> : data.mode==="live" || data.mode==="sandbox" ? <HostedQr path={path}/> :
        <p role="alert">QR chưa bật cho giao dịch này.</p>}
      <small>Giữ hàng đến {vietnamTime.format(new Date(data.expires_at))} · Chỉ giao hàng khi đã có hóa đơn.</small>
    </>}
    {error && <div className="business-error" role="alert">{error}</div>}
    <div className="modal-actions">
      {waiting && data && !expired && <button type="button" className="danger-button" disabled={busy} onClick={cancel}>Dừng chờ</button>}
      {waiting && <button type="button" className="secondary-button" disabled={busy} onClick={()=>setRefresh(n=>n+1)}>
        <RefreshCw size={15}/>Kiểm tra
      </button>}
      {canRetry && retry && <button type="button" className="primary-button" onClick={retry}>Quay lại giỏ hàng</button>}
      <button type="button" className="secondary-button" onClick={close}>Về danh sách</button>
    </div>
  </div>;
  if (inline) return <section className="pos-payment-inline" aria-label="Thanh toán VNPAY">{body}</section>;
  return <ModalDialog className="business-modal pos-payment-dialog" label="Thanh toán VNPAY" onDismiss={close}>
    <header className="modal-header">
      <h2>Thanh toán VNPAY</h2>
      <button className="icon-button" type="button" onClick={close} aria-label="Đóng thanh toán"><X size={18}/></button>
    </header>
    {body}
  </ModalDialog>;
}
