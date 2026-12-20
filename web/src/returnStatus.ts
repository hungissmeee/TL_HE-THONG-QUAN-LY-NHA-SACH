export const returnStatuses = {
  CHO_DUYET_TRA: "Chờ duyệt trả hàng",
  CHO_GUI_TRA: "Chờ gửi trả hàng",
  DANG_TRA_HANG: "Đang trả hàng",
  CHO_KIEM_NHAN: "Chờ kiểm nhận hàng trả",
  CHO_DOI_SOAT_COD: "Chờ đối soát COD để hoàn tiền",
  CHO_HOAN_TIEN: "Chờ hoàn tiền",
  DA_HOAN_TIEN: "Đã hoàn tiền",
};
export const returnEvents: Record<string, string> = {
  TU_CHOI_TRA: "Đã từ chối yêu cầu trả hàng",
};
export const isReturning = (status: string) => Object.prototype.hasOwnProperty.call(returnStatuses, status);
export const refundMethods = {
  CHUYEN_KHOAN: "Chuyển khoản",
  TIEN_MAT: "Tiền mặt",
  VNPAY: "VNPay",
  NOI_BO: "Mô phỏng nội bộ",
};
