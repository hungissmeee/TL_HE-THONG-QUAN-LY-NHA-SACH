// Các thuộc tính Image Capture chưa có trong kiểu MediaTrack của TypeScript 5.6.
type Range = { min: number; max: number; step?: number };
type CameraCapabilities = MediaTrackCapabilities & {
  zoom?: Range;
  focusMode?: string[];
  focusDistance?: Range;
};
type Point = { x: number; y: number };
type CameraSettings = MediaTrackSettings & { zoom?: number; focusMode?: string; focusDistance?: number };
type CameraConstraints = MediaTrackConstraintSet & {
  zoom?: number; focusMode?: string; focusDistance?: number; pointsOfInterest?: Point[];
};

export type Lens = { zoom: number; focus: number | Point | null };

function inRange(value: number, range: Range) {
  const {min, max, step} = range;
  const rounded = step && step > 0 ? min + Math.round((value - min) / step) * step : value;
  return Math.min(max, Math.max(min, rounded));
}

// Quy đổi điểm chạm về tọa độ của luồng hình gốc, kể cả khi video bị
// cắt bởi object-fit: cover và phóng to bằng CSS.
function focusPoint(video: HTMLVideoElement, clientX: number, clientY: number): Point {
  const rect = video.getBoundingClientRect();
  const scale = Math.max(rect.width / video.videoWidth, rect.height / video.videoHeight);
  return {
    x: .5 + (clientX - rect.left - rect.width / 2) / (scale * video.videoWidth),
    y: .5 + (clientY - rect.top - rect.height / 2) / (scale * video.videoHeight),
  };
}

export function cameraControls(track: MediaStreamTrack) {
  const caps: CameraCapabilities = track.getCapabilities?.() ?? {};
  const settings = (): CameraSettings => track.getSettings?.() ?? {};
  const modes = caps.focusMode ?? [];
  const auto = modes.includes("continuous") ? "continuous" :
    modes.includes("single-shot") ? "single-shot" : undefined;
  const supported = navigator.mediaDevices.getSupportedConstraints?.() ?? {};
  const canTap = !!auto && "pointsOfInterest" in supported && !!supported.pointsOfInterest;
  const range = caps.focusDistance;
  const manual = (modes.includes("manual") || !modes.length) && range && range.max > range.min ? {
    min: range.min, max: range.max,
    step: range.step && range.step > 0 ? range.step : (range.max - range.min) / 100,
    current: () => inRange(settings().focusDistance ?? (range.min + range.max) / 2, range),
  } : null;

  async function apply({zoom, focus}: Lens) {
    const hardware = caps.zoom;
    const request: CameraConstraints = {};
    if (hardware && hardware.max > hardware.min) {
      const target = inRange(zoom, hardware);
      // Nếu camera chỉ có nấc 1× và 3×, dùng 1× rồi phóng bằng phần mềm.
      request.zoom = target > zoom + .01 ? hardware.min : target;
    }
    if (typeof focus === "number" && manual) {
      request.focusMode = "manual";
      request.focusDistance = inRange(focus, manual);
    } else if (focus && typeof focus === "object" && canTap) {
      request.focusMode = modes.includes("single-shot") ? "single-shot" : auto;
      request.pointsOfInterest = [focus];
    } else if (auto && settings().focusMode !== auto) {
      request.focusMode = auto;
    }

    let focusFailed = false;
    if (Object.keys(request).length) {
      try {
        await track.applyConstraints({advanced:[request]});
      } catch {
        // Một số trình duyệt liệt kê zoom nhưng không cấp quyền chỉnh zoom.
        if (request.focusMode && request.zoom !== undefined && track.readyState === "live") {
          delete request.zoom;
          try {
            await track.applyConstraints({advanced:[request]});
          } catch { focusFailed = true; }
        } else {
          focusFailed = !!request.focusMode;
        }
      }
    }
    // Trình duyệt có thể âm thầm bỏ qua một ràng buộc nâng cao.
    const actual = settings();
    const nativeZoom = actual.zoom && actual.zoom > 0 ? actual.zoom : 1;
    if (request.focusMode && actual.focusMode && actual.focusMode !== request.focusMode) focusFailed = true;
    if (request.focusDistance !== undefined && actual.focusDistance !== undefined && manual &&
      Math.abs(actual.focusDistance - request.focusDistance) > manual.step / 2) focusFailed = true;
    return { digitalZoom: Math.max(1, zoom / nativeZoom), focusFailed, nativeZoom };
  }

  return {manual, auto, canTap, apply, focusPoint};
}
