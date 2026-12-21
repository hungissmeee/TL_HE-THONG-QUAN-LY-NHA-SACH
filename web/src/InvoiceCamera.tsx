import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { CameraOff, Focus, ScanBarcode, ZoomIn } from "lucide-react";
import type { cameraControls, Lens } from "./invoiceCameraControls";

type Camera = ReturnType<typeof cameraControls> & {
  track: MediaStreamTrack;
  read: ReturnType<typeof import("./readInvoiceBarcode").createBarcodeReader>;
  stop: () => void;
  fail: (reason: string) => void;
};

function cameraError(error: unknown) {
  if (error instanceof DOMException) {
    if (error.name === "NotAllowedError") return "Chưa có quyền dùng camera. Hãy cho phép trong cài đặt trang hoặc dùng máy quét.";
    if (error.name === "NotFoundError") return "Không tìm thấy camera. Hãy kết nối camera hoặc dùng máy quét.";
    if (error.name === "NotReadableError") return "Không mở được camera. Hãy đóng ứng dụng khác đang sử dụng camera.";
  }
  return "Không thể đọc mã từ camera. Hãy thử lại hoặc dùng máy quét.";
}

export function InvoiceCamera({onRead, close, clearFeedback, waiting=false, backLabel="Về tìm kiếm"}: {
  onRead: (code: string, upcA: boolean) => void; close: () => void; clearFeedback: () => void;
  waiting?: boolean; backLabel?: string;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const [error, setError] = useState("");
  const [camera, setCamera] = useState<Camera | null>(null);
  const [lens, setLens] = useState<Lens>({zoom:2, focus:null});
  const [digitalZoom, setDigitalZoom] = useState(1);
  const [notice, setNotice] = useState("");
  const pending = useRef(Promise.resolve());
  const [scanned, setScanned] = useState("");
  const [attempt, setAttempt] = useState(0);
  const callbacks = useRef({onRead, close});
  useLayoutEffect(() => { callbacks.current = {onRead, close}; }, [onRead, close]);

  useEffect(() => {
    const preview = video.current!;
    let disposed = false;
    let stream: MediaStream | undefined;

    function stop() {
      stream?.getTracks().forEach(track => { track.onended = null; track.stop(); });
      preview.srcObject = null;
    }
    function fail(reason: string) {
      stop();
      setCamera(null);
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
        const [{createBarcodeReader}, {cameraControls}] = await Promise.all([
          import("./readInvoiceBarcode"), import("./invoiceCameraControls"),
        ]);
        if (disposed) return;
        const read = createBarcodeReader();
        const videoConstraints = {
          facingMode:{ideal:"environment"}, width:{ideal:1920}, height:{ideal:1080},
          focusMode:{ideal:"continuous"},
        };
        stream = await navigator.mediaDevices.getUserMedia({video:videoConstraints, audio:false});
        if (disposed) {
          stream.getTracks().forEach(track => track.stop());
          return;
        }
        const track = stream.getVideoTracks()[0];
        track.onended = () => fail("Camera đã ngắt kết nối. Hãy thử lại.");
        preview.srcObject = stream;
        await preview.play();
        if (disposed || track.readyState === "ended") return;
        const controls = cameraControls(track);
        pending.current = Promise.resolve();
        setLens(current => ({
          zoom:current.zoom,
          focus:controls.manual ? (typeof current.focus === "number" ? current.focus :
            controls.auto ? null : controls.manual.current()) : null,
        }));
        setCamera({...controls, track, read, stop, fail});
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

  // Khi đổi zoom hoặc lấy nét, giữ luồng camera nhưng xác nhận lại mã
  // từ đầu. Chờ lệnh trước hoàn tất để thao tác kéo nhanh không bị đảo thứ tự.
  useEffect(() => {
    if (!camera) return;
    const {track, read, stop, fail, apply} = camera;
    let cancelled = false;
    let timer: number | undefined;
    async function configure() {
      if (cancelled || track.readyState !== "live") return;
      const {digitalZoom, focusFailed, nativeZoom} = await apply(lens);
      if (cancelled || track.readyState !== "live") return;
      setDigitalZoom(digitalZoom);
      setNotice(focusFailed ? "Camera chưa áp dụng được chế độ lấy nét này." :
        nativeZoom > lens.zoom + .01 ? "Camera không hỗ trợ thu nhỏ hơn." : "");
      let previous = "";
      let lastRead = 0;
      timer = window.setInterval(() => {
        if (document.hidden || cancelled || track.readyState !== "live") return;
        try {
          const result = read(video.current!, digitalZoom);
          if (!result) return;
          // Vẫn xác nhận hai lần, cho phép một khung hình mờ khi camera lấy nét.
          const now = performance.now();
          if (result.code === previous && now - lastRead <= 500) {
            stop();
            setCamera(null);
            setScanned(result.code);
            callbacks.current.onRead(result.code, result.upcA);
          }
          previous = result.code;
          lastRead = now;
        } catch (cause) {
          fail(cameraError(cause));
        }
      }, 200);
    }
    pending.current = pending.current.then(configure).catch(cause => {
      if (!cancelled) fail(cameraError(cause));
    });
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [camera, lens]);

  function retry() {
    clearFeedback();
    setScanned("");
    setNotice("");
    setDigitalZoom(1);
    setError("");
    setAttempt(n => n+1);
  }

  const manual = typeof lens.focus === "number";
  const tap = camera?.canTap && !manual;
  const range = camera?.manual;
  return <div className="invoice-camera">
    <div className="invoice-viewfinder" hidden={!!error || !!scanned}>
      <video ref={video} muted playsInline aria-label="Camera quét mã vạch"
        style={{transform:"scale(" + digitalZoom + ")"}}/>
      {camera ? <div aria-hidden="true"/> : <span role="status">Đang mở camera…</span>}
      {tap && <button type="button" className="invoice-focus-target" aria-label="Chạm để lấy nét"
        onClick={event => {
          const focus = event.detail ? camera.focusPoint(video.current!, event.clientX, event.clientY) : {x:.5,y:.5};
          const target = event.currentTarget;
          target.style.setProperty("--focus-x", event.detail ? event.nativeEvent.offsetX + "px" : "50%");
          target.style.setProperty("--focus-y", event.detail ? event.nativeEvent.offsetY + "px" : "50%");
          target.firstElementChild?.animate?.([{opacity:1}, {opacity:0}], {duration:850});
          setLens({...lens, focus});
        }}><i aria-hidden="true"/></button>}
    </div>
    {camera && <div className="invoice-camera-tools">
      <div className="invoice-lens-options">
        <div role="group" aria-label="Độ phóng đại">
          <ZoomIn size={17} aria-hidden="true"/>
          {[1,2].map(zoom => <button key={zoom} type="button" aria-pressed={lens.zoom === zoom}
            onClick={() => setLens({zoom, focus:manual ? lens.focus : null})}>{zoom}×</button>)}
        </div>
        {range && <div role="group" aria-label="Lấy nét">
          <Focus size={17} aria-hidden="true"/>
          {camera.auto && <button type="button" aria-pressed={!manual}
            onClick={() => setLens({...lens, focus:null})}>Tự động</button>}
          <button type="button" aria-pressed={manual}
            onClick={() => setLens({...lens, focus:range.current()})}>Thủ công</button>
        </div>}
        {!range && !tap && <small>Không hỗ trợ lấy nét tay</small>}
      </div>
      {range && typeof lens.focus === "number" && <label className="invoice-focus-slider">
        Lấy nét
        <input type="range" min={range.min} max={range.max} step={range.step}
          value={lens.focus} onChange={event => setLens({...lens, focus:event.currentTarget.valueAsNumber})}/>
      </label>}
      {notice && <p role="status">{notice}</p>}
    </div>}
    {error && <div className="invoice-scan-feedback failed" role="alert"><CameraOff size={16}/>{error}</div>}
    <div className="invoice-camera-actions">
      {error || scanned ? <button className="primary-button" type="button" disabled={waiting} onClick={retry}>
        <ScanBarcode size={16}/>{error ? "Thử lại" : "Quét tiếp"}
      </button> : <span>{tap ? "Chạm vào mã vạch để lấy nét." : manual ?
        "Kéo đến khi thấy rõ từng vạch." : "Đặt mã vạch nằm ngang, trọn trong khung."}</span>}
      <button type="button" className="secondary-button" onClick={close}>{scanned || error ? backLabel : "Đóng camera"}</button>
    </div>
  </div>;
}
