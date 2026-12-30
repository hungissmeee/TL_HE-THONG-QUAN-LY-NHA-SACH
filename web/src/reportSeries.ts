import type { ReportData } from "./ReportsPage";
import { axisKeys, chartInterval, periodKey, periodLabel, periodNames } from "./reportPeriods";

export type Point = {label: string; value: number; missing?:boolean};
export const countRows = -1;
// Column numbers follow backend/routes/reports.py. Only sum_cols are additive.
// For inventory, counting rows also exposes products with zero units left.
type Template = {
  groups: number[]; primary: number; cards: number[]; count?: string; mix?: [number,number];
  byCode?: [nameColumn: number, codeColumn: number];
};
const daily: Template = {groups:[1,12,8,9,11,0], primary:7, cards:[14,15,6,7], mix:[14,15], count:"Chứng từ hợp lệ"};
const shifts: Template = {groups:[2,1,0,13], primary:8, cards:[14,15,10,8], mix:[14,15]};
const templates: Record<string,Template> = {
  daily_sales:daily, sales_detail:daily, shift:shifts, shift_history:shifts,
  sales_time:{groups:[0], primary:6, cards:[6,1,4,5], mix:[7,8]},
  sales_employee:{byCode:[1,0], groups:[1,0], primary:5, cards:[5,2,6,4], mix:[7,8]},
  sales_product:{byCode:[1,0], groups:[1,0,2], primary:5, cards:[5,3,9,10]},
  promotion:{byCode:[1,0], groups:[1,0], primary:8, cards:[8,3,5,7]},
  channel_sales:{groups:[1,0], primary:7, cards:[7,2,6,9]},
  online_sales:{groups:[1,9,0], primary:countRows, cards:[countRows,5,2,6], count:"Số đơn giao thành công"},
  best_sellers:{byCode:[1,0], groups:[1,0,2,10], primary:5, cards:[5,3,4,8]},
  members:{groups:[2,0], primary:4, cards:[countRows,3,4], count:"Số hội viên"},
  flash:{byCode:[2,1], groups:[0,8,2,1], primary:7, cards:[7,3,5,6]},
  voucher:{groups:[0,2], primary:9, cards:[4,8,9,14]},
  online_cancellations:{groups:[1,0], primary:2, cards:[2,5,6,countRows], count:"Đơn đã hủy"},
  online_returns:{groups:[6,3,2], primary:countRows, cards:[countRows,4,5], count:"Phiếu trả hàng"},
  revenue:{groups:[0], primary:2, cards:[2,6,3,5], mix:[7,8]},
  revenue_by_shift:{groups:[1,0], primary:3, cards:[3,7,4,6], mix:[8,9]},
  actual_profit:{groups:[0,1], primary:8, cards:[5,6,7,8]},
  cash_flow:{groups:[0], primary:5, cards:[5,1,4,3], mix:[6,7]},
  counter_vnpay:{groups:[3,4,5,0], primary:12, cards:[9,10,11,12]},
  current_inventory:{byCode:[2,1], groups:[11,2,3], primary:countRows, cards:[countRows,4,10,5], count:"Số mặt hàng"},
  aging:{byCode:[1,0], groups:[1,10,9], primary:7, cards:[7,8,6,2]},
  restock:{byCode:[1,0], groups:[1,2,11], primary:3, cards:[3,4,7,8]},
  stock_movement:{byCode:[1,0], groups:[1,0,2], primary:9, cards:[3,5,7,9]},
  stock_card:{byCode:[1,0], groups:[2,1,4,0], primary:10, cards:[8,9,10,11]},
  import_detail:{byCode:[5,4], groups:[1,3,5,2,11], primary:9, cards:[9,7]},
  import_product:{byCode:[1,0], groups:[1,0,2], primary:4, cards:[4,3]},
  import_supplier:{byCode:[1,0], groups:[1,0], primary:5, cards:[5,3,4]},
  return_detail:{groups:[4,3,1], primary:10, cards:[10,6,7,9]},
};

export function chartTemplate(report: ReportData): Template {
  return templates[report.key] ?? {groups:[0], primary:report.sum_cols[0], cards:report.sum_cols.slice(0,4)};
}

// Short spreadsheet headings need context when shown on their own as buttons.
const labels: Record<string, string> = {
  "SL đơn bán":"Số đơn bán", "SL hóa đơn":"Số hóa đơn", "SL bán":"Số lượng bán",
  "Tổng SL bán":"Số lượng bán hai kênh", "SL tại quầy":"Số lượng bán tại quầy", "SL Shop":"Số lượng bán trên Shop",
  "SL hoàn tiền":"Số sản phẩm hoàn tiền", "SL đổi hàng":"Số sản phẩm đổi",
  "SL hàng nguyên vẹn":"Số sản phẩm nguyên vẹn", "SL hàng hỏng":"Số sản phẩm hỏng",
  "SL yêu cầu":"Số sản phẩm yêu cầu trả", "SL cần xử lý":"Số lượng cần xử lý", "SL bán ròng":"Số lượng bán ròng",
  "Giảm giá HĐ":"Giảm giá hóa đơn", "Sau hoàn":"Doanh số sau hoàn", "Doanh số sau hoàn theo kỳ":"Doanh số sau hoàn",
  "Sau giảm giá":"Doanh số sau giảm", "Đã giao":"Số đơn đã giao", "Đã hủy":"Số đơn đã hủy",
  "Đơn trong năm":"Số đơn trong năm", "Lượt đặt":"Số đơn đã đặt", "Đề xuất nhập":"Số lượng cần nhập",
  "Khả dụng":"Có thể bán", "ĐVT":"Đơn vị tính", "Mã NV":"Mã nhân viên",
  "Mã NCC":"Mã nhà cung cấp", "MAKM sản phẩm":"Mã khuyến mãi sản phẩm", "Mã KM":"Mã khuyến mãi",
  "MAKM gắn với hàng":"Mã khuyến mãi", "Hạng":"Hạng hội viên", "Kênh":"Kênh bán",
  "Tên hàng":"Tên sản phẩm", "Tên hàng hóa":"Tên sản phẩm", "Giao thành công":"Ngày giao hàng",
  "Tạo yêu cầu":"Ngày tạo yêu cầu", "Thu trừ chi":"Chênh lệch thu chi",
};

const reportLabels: Record<string,Record<number,string>> = {
  daily_sales:{1:"Giờ trong ngày"}, sales_detail:{1:"Ngày chứng từ"},
  revenue:{1:"Số lượng bán"}, revenue_by_shift:{2:"Số lượng bán"},
  counter_vnpay:{9:"Tiền chờ thanh toán",11:"Tiền có hóa đơn hợp lệ",12:"Tiền cần đối soát"},
  actual_profit:{7:"Giá trị hàng hỏng"},
  aging:{4:"Tồn từ 1 đến dưới 2 năm",5:"Tồn từ 2 năm",6:"Tồn chưa rõ tuổi"},
  import_detail:{7:"Số lượng nhập",9:"Trị giá nhập"},
  stock_card:{8:"Số lượng nhập",9:"Giá trị nhập",10:"Số lượng xuất",11:"Giá trị xuất"},
  stock_movement:{
    3:"Số lượng đầu kỳ",4:"Giá trị đầu kỳ",5:"Số lượng nhập",6:"Giá trị nhập",
    7:"Số lượng xuất",8:"Giá trị xuất",9:"Số lượng cuối kỳ",10:"Giá trị cuối kỳ",
  },
};

export function columnTitle(report:ReportData, column:number) {
  if (column===countRows) return chartTemplate(report).count || "Số dòng";
  const interval=chartInterval(report,column);
  if (interval==="hour") return "Giờ trong ngày";
  if (interval && (interval!=="day" || report.period)) return periodNames[interval];
  const custom=reportLabels[report.key]?.[column];
  if (custom) return custom;
  const parent = report.group_headers?.find(h=>h.start<=column && h.end>=column);
  const name = report.headers[column];
  return parent && report.headers.indexOf(name)!==report.headers.lastIndexOf(name)
    ? parent.label+" · "+name : labels[name] ?? name;
}

export function metricUnit(report:ReportData, column:number) {
  if(report.money_cols.includes(column)) return "đồng";
  if(report.percent_cols.includes(column)) return "%";
  const label = columnTitle(report,column).toLocaleLowerCase("vi");
  if(label.includes("hóa đơn")) return "hóa đơn";
  if(label.includes("đơn")) return "đơn";
  if(label.includes("chứng từ")) return "chứng từ";
  if(label.includes("phiếu")) return "phiếu";
  if(label.includes("hội viên")) return "hội viên";
  if(label.includes("mặt hàng")) return "mặt hàng";
  if(label.includes("dòng")) return "dòng";
  if(label.includes("lượt")) return "lượt";
  return "sản phẩm";
}

const explanations: Record<string,string> = {
  "Số đơn giao thành công":"Đếm từng mã đơn Đã giao hoặc Đã hoàn tất một lần theo ngày giao thành công của vận đơn mới nhất, theo giờ Việt Nam.",
  "Số đơn đã giao":"Đếm một lần mỗi đơn đặt trong kỳ đã giao thành công theo vận đơn mới nhất, kể cả đơn đã hoàn tất.",
  "Số đơn":"Cộng hóa đơn hợp lệ tại quầy và đơn Shop giao thành công trong kỳ. Phiếu hoàn tiền không tạo thêm đơn.",
  "Doanh số":"Tiền hàng sau giảm giá, chưa trừ tiền hoàn.",
  "Số đơn bán":"Mỗi hóa đơn hợp lệ hoặc đơn Shop giao thành công tính một lần. Phiếu hoàn không tạo thêm đơn.",
  "Doanh thu":"Tiền hàng sau giảm giá, chưa trừ tiền hoàn.",
  "Doanh số sau hoàn":"Tiền hàng trừ giảm giá và tiền hoàn trong kỳ.",
  "Doanh thu sau hoàn":"Tiền hàng trừ giảm giá và tiền hoàn trong kỳ.",
  "Doanh số sau giảm":"Tiền hàng sau khi trừ giảm giá.",
  "Thu tiền mặt tại quầy":"Chỉ tính tiền mặt sau khi trả lại tiền thừa tại quầy, trước hoàn tiền.",
  "Thu chuyển khoản tại quầy":"Chuyển khoản tại quầy gồm VNPAY tại quầy, không gồm thanh toán Shop.",
  "Thu tiền mặt":"Tiền mặt nhận từ khách sau khi trả lại tiền thừa, chưa trừ tiền hoàn.",
  "Thu chuyển khoản":"Bao gồm cả VNPAY, chưa trừ tiền hoàn.",
  "Lợi nhuận":"Doanh thu trừ tiền hoàn, giá vốn đã điều chỉnh và giá trị hàng hỏng.",
  "Giá trị hàng hỏng":"Giá vốn của hàng trả bị hỏng.",
  "Chênh lệch thu chi":"Tiền hàng đã thu hai kênh trừ chi nhập hàng và tiền hoàn. Loại COD chờ đối soát.",
  "Số lượng bán hai kênh":"Cộng hàng bán tại quầy và hàng Shop đã giao, chưa trừ hàng trả.",
  "Số hội viên":"Mỗi mã hội viên được tính một lần, kể cả khi mua ở cả hai kênh.",
  "Chi tiêu trong năm":"Cộng tiền mua tại quầy và trên Shop từ đầu năm, trừ tiền hoàn và phí giao hàng.",
  "Số mặt hàng":"Đếm số mặt hàng, kể cả mặt hàng đã hết.",
  "Đang giữ":"Gồm đơn Shop và giao dịch VNPAY tại quầy còn trong thời hạn giữ hàng.",
  "Có thể bán":"Tồn thực tế trừ lượng đang giữ cho đơn Shop và giao dịch VNPAY tại quầy.",
  "Giá trị tồn":"Số lượng tồn thực tế nhân với giá nhập hiện tại.",
  "Số lượng cần nhập":"Phần còn thiếu để đạt mức tồn mục tiêu sau khi trừ lượng có thể bán.",
  "Chi phí dự kiến":"Số lượng cần nhập nhân với giá nhập hiện tại của từng mặt hàng.",
  "Giá trị đầu kỳ":"Ước tính theo giá nhập hiện tại.",
  "Giá trị cuối kỳ":"Ước tính theo giá nhập hiện tại.",
  "Chứng từ hợp lệ":"Gồm hóa đơn hợp lệ, đơn Shop giao thành công và chứng từ hoàn hai kênh.",
  "Tiền cần đối soát":"Tiền VNPAY đã thu nhưng chưa có hóa đơn hợp lệ.",
  "COD chờ đối soát":"Tiền thu hộ gồm cả phí giao hàng, chưa đối soát với đơn vị vận chuyển.",
  "COD đã đối soát":"Tiền thu hộ gồm cả phí giao hàng, đã đối soát với đơn vị vận chuyển.",
};

export function metricExplanation(report:ReportData, column:number) {
  if(report.key==="revenue" && column===2)
    return "Quầy theo ngày bán và Shop theo ngày giao thành công tại Việt Nam. Sau giảm giá, trước hoàn, không gồm phí giao hàng.";
  if(report.key==="actual_profit" && column===8)
    return "Doanh thu sau hoàn trừ giá vốn và giá trị hàng hỏng, chưa trừ chi phí vận hành.";
  if(report.key==="voucher" && column===14)
    return "Doanh số sau giảm của đơn đã giao trừ giá vốn, chưa trừ hỗ trợ phí giao hàng.";
  return explanations[columnTitle(report,column)];
}

export function includedRows(report:ReportData) {
  if (["daily_sales","sales_detail"].includes(report.key))
    return report.rows.filter(row=>String(row[10]).trim().toLowerCase()==="hợp lệ");
  if (report.key==="stock_card") return report.rows.filter(row=>String(row[5]).trim()!=="Số dư đầu kỳ");
  return report.rows;
}

const collator = new Intl.Collator("vi",{numeric:true});
export function makeSeries(report:ReportData, rows:unknown[][], group:number, metric:number,
  format:(value:unknown, column:number, report:ReportData)=>string): Point[] {
  const totals=new Map<string,number>();
  const interval=chartInterval(report,group);
  const byCode=chartTemplate(report).byCode;
  const codeColumn=byCode?.[0]===group ? byCode[1] : undefined;
  const names=new Map<string,string>();
  const nameCounts=new Map<string,number>();
  const documentType=group===11 && (report.key==="daily_sales" || report.key==="sales_detail");
  for(const row of rows) {
    const value=metric===countRows?1:row[metric];
    if(value==null || value==="" || !Number.isFinite(Number(value))) continue;
    let key=String(row[group]??"").trim();
    if(interval) key=periodKey(key,interval);
    // Keep the original invoice reference in the table and exported workbook only.
    else if(documentType && key.startsWith("Đổi trả ·")) key="Đổi trả";
    else if(documentType && key.startsWith("Hoàn Shop ·")) key="Hoàn Shop";
    else if(codeColumn!==undefined) {
      const code=String(row[codeColumn]??"").trim();
      // A product can occur on many documents. Count distinct codes, not rows.
      if(code) {
        if(!names.has(code)) {
          const name=key || code;
          names.set(code,name);
          nameCounts.set(name,(nameCounts.get(name)??0)+1);
        }
        key=code;
      }
    }
    totals.set(key,(totals.get(key)??0)+Number(value));
  }
  if(interval) return axisKeys(report,interval,[...totals.keys()].sort()).map(key=>({
    label:periodLabel(key,interval), value:totals.get(key)??0, missing:!totals.has(key),
  }));
  return [...totals].map(([key,value])=>{
    const name=names.get(key);
    const label=name && (nameCounts.get(name)??0)>1 ? name+" · "+key : name || key;
    return {label:label?format(label,group,report):"Chưa phân loại",value};
  }).sort((a,b)=>b.value-a.value||collator.compare(a.label,b.label));
}
