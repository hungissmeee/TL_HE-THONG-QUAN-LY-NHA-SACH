import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { CameraOff, ScanBarcode } from "lucide-react";

function cameraError(error: unknown) {
  if (error instanceof DOMException) {
    if (error.name === "NotAllowedError") return "Chưa có quyền dùng camera. Hãy cho phép trong cài đặt trang hoặc dùng máy quét.";
    if (error.name === "NotFoundError") return "Không tìm thấy camera. Hãy kết nối camera hoặc dùng máy quét.";
    if (error.name === "NotReadableError") return "Không mở được camera. Hãy đóng ứng dụng khác đang sử dụng camera.";
  }
  return "Không thể đọc mã từ camera. Hãy thử lại hoặc dùng máy quét.";
}

export function InvoiceCamera({onRead, close, clearFeedback}: {
  onRead: (code: string, upcA: boolean) => void; close: () => void; clearFeedback: () => void;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const [error, setError] = useState("");
  const [ready, setReady] = useState(false);
  const [scanned, setScanned] = useState("");
  const [attempt, setAttempt] = useState(0);
  const callbacks = useRef({onRead, close});
  useLayoutEffect(() => { callbacks.current = {onRead, close}; }, [onRead, close]);

  useEffect(() => {
    const preview = video.current!;
    let disposed = false;
    let stream: MediaStream | undefined;
    let timer: number | undefined;

    function stop() {
      window.clearInterval(timer);
      stream?.getTracks().forEach(track => { track.onended = null; track.stop(); });
      preview.srcObject = null;
    }
    function fail(reason: string) {
      stop();
      setReady(false);
      setError(reason);
    }
    function hide() {
      if (document.hidden) callbacks.current.close();
    }
    async function start() {
      if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
        fail("Camera cần HTTPS hoặc localhost và trình duyệt hỗ trợ. Bạn vẫn có thể dùng máy quét.");
        return;
      }
      try {
        const {createBarcodeReader} = await import("./readInvoiceBarcode");
        if (disposed) return;
        const read = createBarcodeReader();
        stream = await navigator.mediaDevices.getUserMedia({
          video:{facingMode:{ideal:"environment"},width:{ideal:1280},height:{ideal:720}},
          audio:false,
        });
        if (disposed) {
          stream.getTracks().forEach(track => track.stop());
          return;
        }
        stream.getVideoTracks()[0].onended = () => fail("Camera đã ngắt kết nối. Hãy thử lại.");
        preview.srcObject = stream;
        await preview.play();
        if (disposed) return;
        setReady(true);
        let previous = "";
        timer = window.setInterval(() => {
          if (document.hidden || disposed) return;
          try {
            const result = read(preview);
            // Chờ hai lần đọc liên tiếp khớp nhau rồi dừng để tránh cộng trùng.
            if (result && result.code === previous) {
              stop();
              setReady(false);
              setScanned(result.code);
              callbacks.current.onRead(result.code, result.upcA);
            }
            previous = result?.code ?? "";
          } catch (cause) {
            fail(cameraError(cause));
          }
        }, 200);
      } catch (cause) {
        if (!disposed) fail(cameraError(cause));
      }
    }
    void start();
    document.addEventListener("visibilitychange", hide);
    return () => {
      disposed = true;
      document.removeEventListener("visibilitychange", hide);
      stop();
    };
  }, [attempt]);

  function retry() {
    clearFeedback();
    setScanned("");
    setError("");
    setAttempt(n => n+1);
  }

  return <div className="invoice-camera">
    <div className="invoice-viewfinder" hidden={!!error || !!scanned}>
      <video ref={video} muted playsInline aria-label="Camera quét mã vạch"/>
      {ready ? <div aria-hidden="true"/> : <span role="status">Đang mở camera…</span>}
    </div>
    {error && <div className="invoice-scan-feedback failed" role="alert"><CameraOff size={16}/>{error}</div>}
    <div className="invoice-camera-actions">
      {error || scanned ? <button className="primary-button" type="button" onClick={retry}>
        <ScanBarcode size={16}/>{error ? "Thử lại" : "Quét tiếp"}
      </button> : <span>Đặt mã vạch nằm ngang, trọn trong khung.</span>}
      <button type="button" className="secondary-button" onClick={close}>{scanned || error ? "Về tìm kiếm" : "Đóng camera"}</button>
    </div>
  </div>;
}
