import {
  BarcodeFormat, BinaryBitmap, DecodeHintType, HTMLCanvasElementLuminanceSource,
  HybridBinarizer, MultiFormatOneDReader, NotFoundException,
} from "@zxing/library";

// Chỉ đọc mã một chiều trên nhãn hàng, bỏ qua QR và phần còn lại của khung hình.
export function createBarcodeReader() {
  const hints = new Map([[DecodeHintType.POSSIBLE_FORMATS, [
    BarcodeFormat.EAN_13, BarcodeFormat.EAN_8, BarcodeFormat.UPC_A, BarcodeFormat.UPC_E,
    BarcodeFormat.CODE_128, BarcodeFormat.CODE_39, BarcodeFormat.CODE_93, BarcodeFormat.ITF,
  ]]]);
  const reader = new MultiFormatOneDReader(hints);
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d", {willReadFrequently:true});
  if (!context) throw new Error("Canvas unavailable");

  return (video: HTMLVideoElement) => {
    const width = video.videoWidth, height = video.videoHeight;
    if (!width || !height || video.readyState < 2) return null;
    const band = Math.min(height, Math.round(width / 5));
    if (canvas.width !== width) canvas.width = width;
    if (canvas.height !== band) canvas.height = band;
    context.drawImage(video, 0, (height-band)/2, width, band, 0, 0, width, band);
    const image = new BinaryBitmap(new HybridBinarizer(new HTMLCanvasElementLuminanceSource(canvas)));
    try {
      const result = reader.decode(image, hints);
      const code = result.getText().trim();
      return code ? {code, upcA:result.getBarcodeFormat() === BarcodeFormat.UPC_A} : null;
    } catch (error) {
      if (error instanceof NotFoundException) return null;
      throw error;
    }
  };
}
