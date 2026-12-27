import { returnStatuses } from "./returnStatus";

export const statusNames: Record<string, string> = {
  CHO_XAC_NHAN: "Chờ xác nhận",
  DA_XAC_NHAN: "Đã xác nhận",
  DANG_CHUAN_BI: "Đang chuẩn bị",
  DANG_GIAO: "Đang giao",
  DA_GIAO: "Đã giao",
  DA_HUY: "Đã hủy",
  YEU_CAU_HOAN_TRA: "Chờ kiểm nhận hàng hoàn",
  DA_HOAN_TAT: "Hoàn tất",
  ...returnStatuses,
};

export const paymentNames: Record<string, string> = {
  CHUA_THANH_TOAN: "Chưa thanh toán",
  CHO_THANH_TOAN: "Chờ thanh toán",
  THANH_CONG: "Đã thanh toán",
  THAT_BAI: "Thất bại",
  HET_HAN: "Đã hết hạn",
  COD_CHO_THU: "Chờ thu COD",
  COD_DA_THU: "Đã thu COD",
  CHO_HOAN_TIEN: "Chờ hoàn tiền",
  DA_HOAN_TIEN: "Đã hoàn tiền",
};
