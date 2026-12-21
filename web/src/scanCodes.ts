export type ScanResult = {error:boolean; text:string; aliases?:string[]};

export const scanKey = (value:string) => value.trim().toLocaleLowerCase("vi");

// Tra cứu và chống quét lặp phải dùng cùng danh sách mã, kể cả ISBN có gạch nối.
export function productCodes(product:{masp:string; barcode?:string|null; isbn?:string|null}) {
  const {masp,barcode,isbn}=product;
  const codes=[masp,barcode,isbn,isbn?.replace(/[\s-]/g,"")];
  return [...new Set(codes.filter((code):code is string=>!!code?.trim()).map(scanKey))];
}
