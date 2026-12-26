import type { ReportData } from "./ReportsPage";

export type Point = {label: string; value: number};
export const countRows = -1;
// Column numbers follow backend/routes/reports.py. Only sum_cols are additive.
// For inventory, counting rows also exposes products with zero units left.
type Template = {groups: number[]; primary: number; cards: number[]; count?: string; mix?: [number,number]};
const daily: Template = {groups:[1,12,8,9,11,0], primary:7, cards:[14,15,6,7], mix:[14,15], count:"Chứng từ hợp lệ"};
const shifts: Template = {groups:[2,1,0,13], primary:8, cards:[14,15,10,8], mix:[14,15]};
const templates: Record<string,Template> = {
  daily_sales:daily, sales_detail:daily, shift:shifts, shift_history:shifts,
  sales_time:{groups:[0], primary:6, cards:[6,1,4,5], mix:[7,8]},
  sales_employee:{groups:[1,0], primary:5, cards:[5,2,6,4], mix:[7,8]},
  sales_product:{groups:[1,0,2], primary:5, cards:[5,3,9,10]},
  promotion:{groups:[1,0], primary:8, cards:[8,3,5,7]},
  channel_sales:{groups:[1,0], primary:7, cards:[7,2,6,9]},
  online_sales:{groups:[1,9,0], primary:5, cards:[5,2,6,7]},
  best_sellers:{groups:[1,0,2], primary:5, cards:[5,3,4,8]},
  members:{groups:[2,0], primary:4, cards:[3,4,5,countRows], count:"Hội viên"},
  flash:{groups:[0,8,2,1], primary:7, cards:[7,3,5,6]},
  voucher:{groups:[0,2], primary:9, cards:[4,8,9,14]},
  online_cancellations:{groups:[1,0], primary:2, cards:[2,5,6,countRows], count:"Đơn đã hủy"},
  online_returns:{groups:[6,3,2], primary:countRows, cards:[countRows,4,5], count:"Phiếu trả hàng"},
  revenue:{groups:[0], primary:2, cards:[2,6,3,5], mix:[7,8]},
  revenue_by_shift:{groups:[1,0], primary:3, cards:[3,7,4,6], mix:[8,9]},
  actual_profit:{groups:[0,1], primary:8, cards:[5,6,7,8]},
  cash_flow:{groups:[0], primary:5, cards:[5,1,4,3], mix:[6,7]},
  counter_vnpay:{groups:[3,4,5,0], primary:12, cards:[9,10,11,12]},
  current_inventory:{groups:[11,2,3], primary:countRows, cards:[countRows,4,10,5], count:"Số mặt hàng"},
  aging:{groups:[1,10,9], primary:7, cards:[7,8,6,2]},
  restock:{groups:[1,2,11], primary:3, cards:[3,4,7,8]},
  stock_movement:{groups:[1,0,2], primary:9, cards:[3,5,7,9]},
  stock_card:{groups:[2,1,4,0], primary:10, cards:[8,9,10,11]},
  import_detail:{groups:[1,3,5,2,11], primary:9, cards:[9,7]},
  import_product:{groups:[1,0,2], primary:4, cards:[4,3]},
  import_supplier:{groups:[1,0], primary:5, cards:[5,3,4]},
  return_detail:{groups:[4,3,1], primary:10, cards:[10,6,7,9]},
};

export function chartTemplate(report: ReportData): Template {
  return templates[report.key] ?? {groups:[0], primary:report.sum_cols[0], cards:report.sum_cols.slice(0,4)};
}

export function columnTitle(report:ReportData, column:number) {
  if (column===countRows) return chartTemplate(report).count || "Số dòng";
  if (report.key==="daily_sales" && column===1) return "Giờ trong ngày";
  const parent = report.group_headers?.find(h=>h.start<=column && h.end>=column);
  const name = report.headers[column];
  return parent && report.headers.indexOf(name)!==report.headers.lastIndexOf(name)
    ? parent.label+" · "+name : name;
}

export const isTime = (report:ReportData, column:number) =>
  report.date_cols.includes(column) || (report.period && column===0);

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
  const byTime=isTime(report,group);
  const hourly=report.key==="daily_sales" && group===1;
  for(const row of rows) {
    const value=metric===countRows?1:row[metric];
    if(value==null || value==="" || !Number.isFinite(Number(value))) continue;
    let key=String(row[group]??"").trim();
    if(hourly) key=key.match(/[T ](\d\d):/)?.[1]??key;
    else if(byTime) key=key.slice(0,10);
    totals.set(key,(totals.get(key)??0)+Number(value));
  }
  return [...totals].sort(([a,x],[b,y])=>byTime?collator.compare(a,b):y-x||collator.compare(a,b))
    .map(([key,value])=>({
      label:!key?"Chưa phân loại":hourly?key+":00":format(key,group,report),value,
    }));
}
