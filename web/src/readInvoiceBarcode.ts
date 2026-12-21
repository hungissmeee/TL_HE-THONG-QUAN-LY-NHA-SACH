import {
  BarcodeFormat, BinaryBitmap, BitArray, DecodeHintType, HTMLCanvasElementLuminanceSource,
  HybridBinarizer, MultiFormatOneDReader, NotFoundException, type Result,
} from "@zxing/library";

// Lấy trung bình theo chiều dọc để giảm nhiễu mà vẫn giữ các vạch mảnh.
function contrastRow(source: HTMLCanvasElementLuminanceSource, y: number) {
  const width = source.getWidth();
  const pixels = source.getMatrix();
  const line = new Float32Array(width);
  const start = Math.max(0, y - 3);
  const end = Math.min(source.getHeight(), y + 4);
  for (let j = start; j < end; j++) {
    for (let x = 0; x < width; x++) line[x] += pixels[j * width + x];
  }
  let darkest = 255, lightest = 0;
  for (let x = 0; x < width; x++) {
    line[x] /= end - start;
    darkest = Math.min(darkest, line[x]);
    lightest = Math.max(lightest, line[x]);
  }

  // So với độ sáng lân cận để đọc được cả phần bị bóng che.
  // Giảm ngưỡng chênh lệch cho tem nhạt màu.
  const radius = Math.max(8, Math.round(width / 24));
  const row = new BitArray(width);
  const bias = lightest - darkest < 30 ? 3 : 8;
  let sum = 0, left = 0, right = 0;
  for (let x = 0; x < width; x++) {
    while (left < x - radius) sum -= line[left++];
    while (right < width && right <= x + radius) sum += line[right++];
    if (line[x] + bias < sum / (right - left)) row.set(x);
  }
  return row;
}

// Nếu có hai nhãn sát nhau, bỏ phần bên kia khoảng trắng để ZXing
// không dừng ở ISBN sát mép hoặc ở một nhãn chỉ lọt vào ảnh một phần.
function centerLabel(row: BitArray) {
  const width = row.getSize();
  let widest = 0, cut = 0, narrowestBar = width;
  for (let black = row.getNextSet(0); black < width;) {
    const gapStart = row.getNextUnset(black);
    narrowestBar = Math.min(narrowestBar, gapStart - black);
    black = row.getNextSet(gapStart);
    if (black < width && black - gapStart > widest) {
      widest = black - gapStart;
      cut = Math.floor((gapStart + black) / 2);
    }
  }
  // Khoảng trắng trong một mã EAN có thể rộng tới 4 mô-đun.
  if (widest <= Math.max(5, 4 * narrowestBar)) return null;
  const center = new BitArray(width);
  const from = cut <= width / 2 ? cut : 0;
  const to = cut <= width / 2 ? width : cut;
  for (let x = from; x < to; x++) if (row.get(x)) center.set(x);
  return center;
}

function crossesCenter(result: Result, width: number) {
  const [a, b] = result.getResultPoints();
  if (!a || !b) return false;
  return Math.min(a.getX(), b.getX()) <= width / 2 && Math.max(a.getX(), b.getX()) >= width / 2;
}

export function createBarcodeReader() {
  const hints = new Map([[DecodeHintType.POSSIBLE_FORMATS, [
    BarcodeFormat.EAN_13, BarcodeFormat.EAN_8, BarcodeFormat.UPC_A, BarcodeFormat.UPC_E,
    BarcodeFormat.CODE_128, BarcodeFormat.CODE_39, BarcodeFormat.CODE_93, BarcodeFormat.ITF,
  ]]]);
  const reader = new MultiFormatOneDReader(hints);
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d", {willReadFrequently:true});
  if (!context) throw new Error("Canvas unavailable");

  function readLine(row: BitArray, y: number) {
    for (let turn = 0; turn < 2; turn++) {
      if (turn) row.reverse();
      try {
        return reader.decodeRow(y, row, hints);
      } catch (error) {
        if (!(error instanceof NotFoundException)) throw error;
      }
    }
    return null;
  }

  function decode(source: HTMLCanvasElementLuminanceSource) {
    const width = source.getWidth();
    let fallback: Result | null = null;
    try {
      fallback = reader.decode(new BinaryBitmap(new HybridBinarizer(source)), hints);
      if (crossesCenter(fallback, width)) return fallback;
    } catch (error) {
      if (!(error instanceof NotFoundException)) throw error;
    }
    // Chỉ thử tăng tương phản nếu chưa đọc được mã ở giữa khung.
    for (const fraction of [.5, .35, .65, .2, .8, .1, .9]) {
      const y = Math.floor(source.getHeight() * fraction);
      const row = contrastRow(source, y);
      const center = centerLabel(row);
      const result = center && readLine(center, y);
      if (result) return result;
      fallback ??= readLine(row, y);
      if (fallback && crossesCenter(fallback, width)) return fallback;
    }
    return fallback;
  }

  return (video: HTMLVideoElement, digitalZoom = 1) => {
    const {videoWidth, videoHeight, clientWidth, clientHeight} = video;
    if (!videoWidth || !videoHeight || !clientWidth || !clientHeight || video.readyState < 2) return null;
    // Chỉ cắt phần phóng bằng CSS. Zoom của camera đã nằm trong luồng video.
    const scale = Math.max(clientWidth / videoWidth, clientHeight / videoHeight) * digitalZoom;
    const width = Math.max(1, Math.round(clientWidth / scale));
    const band = Math.max(1, Math.round(clientHeight * .45 / scale));
    if (canvas.width !== width) canvas.width = width;
    if (canvas.height !== band) canvas.height = band;
    context.drawImage(video, (videoWidth - width) / 2, (videoHeight - band) / 2, width, band, 0, 0, width, band);
    const result = decode(new HTMLCanvasElementLuminanceSource(canvas));
    const code = result?.getText().trim();
    return result && code ? {code, upcA:result.getBarcodeFormat() === BarcodeFormat.UPC_A} : null;
  };
}
