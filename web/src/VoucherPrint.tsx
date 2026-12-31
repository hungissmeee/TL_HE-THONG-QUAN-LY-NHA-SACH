import { memo } from "react";
import { createPortal } from "react-dom";
import { Printer } from "lucide-react";
import type { ImportDetail } from "./ImportsPage";
import type { Detail as IssueDetail } from "./IssueEditor";
import type { ReturnDetailData } from "./ReturnsPage";
import { formatVietnamDateTime } from "./vietnamDates";
import { dongInWords, hundredths, money, purchaseTaxes } from "./voucherMoney";
import "./voucher-print.css";

type Props = { disabled?: boolean } & (
  | { kind: "import"; data: ImportDetail }
  | { kind: "issue"; data: IssueDetail; operation: string }
  | { kind: "return"; data: ReturnDetailData }
);
type Field = [string, string | null | undefined];
type Voucher = {
  title: string; code: string; date: string; cancelled?: boolean;
  employeeName: string | null; employeeCode: string | null;
  left: Field[]; right: Field[];
  columns: string[]; rows: Array<Array<number | string>>;
  quantity: number; total: bigint; totalLabel: string;
  taxes?: ReturnType<typeof purchaseTaxes>;
};

const productColumns = ["STT", "Mã hàng hóa", "Tên hàng hóa"];
const signers = ["Người lập chứng từ", "Thủ kho", "Người giao", "Người nhận", "Thủ trưởng đơn vị"];

function dateOnly(value: string) {
  return formatVietnamDateTime(value.length === 10 ? value + "T00:00:00" : value).split(" ")[0];
}

function voucher(props: Props): Voucher {
  if (props.kind === "import") {
    const { header: h, items } = props.data;
    return {
      title: "PHIẾU NHẬP KHO", code: h.mapn, date: h.ngaynhap, cancelled: Number(h.status) === 0,
      // As in import details, a null MANV denotes an Admin without an employee record.
      employeeName: h.tennv?.trim() || (h.manv === null ? "Admin" : null), employeeCode: h.manv,
      left: [["Loại nghiệp vụ", h.loai], ["Nhà cung cấp", [h.mancc, h.tenncc].filter(Boolean).join(" – ")],
        ["Địa chỉ", h.diachi], ["Số hóa đơn", h.shdncc]],
      right: [["Số phiếu nhập", h.mapn], ["Mã số thuế NCC", h.mst], ["Điện thoại NCC", h.sdt]],
      columns: [...productColumns, "NCC", "ĐVT", "Số lượng", "% VAT", "Giá nhập gồm VAT", "CK (%)", "Thành tiền"],
      rows: items.map((item, i) => {
        const price = hundredths(item.price);
        return [i + 1, item.masp, item.tensp, h.mancc, item.dvt, item.quantity,
          item.vat == null ? "—" : Number(item.vat), money(price), "—", money(price * BigInt(item.quantity))];
      }),
      quantity: items.reduce((sum, item) => sum + item.quantity, 0),
      taxes: purchaseTaxes(items),
      total: h.total == null
        ? items.reduce((sum, item) => sum + hundredths(item.price) * BigInt(item.quantity), 0n)
        : hundredths(h.total),
      totalLabel: "Trị giá thanh toán",
    };
  }
  if (props.kind === "issue") {
    const d = props.data;
    return {
      title: "PHIẾU XUẤT KHO", code: d.code, date: d.issued_at, cancelled: !!d.cancelled_at,
      employeeName: d.employee_name, employeeCode: d.employee_code,
      left: [["Loại nghiệp vụ", props.operation], ["Nhà cung cấp", [d.supplier_code, d.supplier_name].filter(Boolean).join(" – ")],
        ["Lý do xuất", d.reason]],
      right: [["Số phiếu xuất", d.code],
        ...(d.cancelled_at ? [["Lý do hủy", d.cancel_reason] as Field] : [])],
      columns: [...productColumns, "ĐVT", "Số lượng", "Giá vốn", "Thành tiền"],
      rows: d.items.map((item, i) => {
        const price = hundredths(item.cost);
        return [i + 1, item.product_code, item.name, item.unit, item.quantity, money(price), money(price * BigInt(item.quantity))];
      }),
      quantity: d.quantity, total: hundredths(d.value), totalLabel: "Tổng giá vốn",
    };
  }
  const { header: h, items } = props.data;
  return {
    title: "PHIẾU ĐỔI TRẢ", code: h.mapdt, date: h.ngay,
    employeeName: h.tennv, employeeCode: h.manv,
    left: [["Hóa đơn gốc", h.mahd], ["Ngày hóa đơn", h.ngay_hd && dateOnly(h.ngay_hd)], ["Lý do", h.reason]],
    right: [["Số phiếu đổi trả", h.mapdt]],
    columns: [...productColumns, "Số lượng", "Tình trạng hàng", "Hình thức xử lý"],
    rows: items.map((item, i) => [i + 1, item.masp, item.tensp, item.quantity, item.condition, item.action]),
    quantity: items.reduce((sum, item) => sum + item.quantity, 0),
    total: hundredths(h.refund), totalLabel: "Tổng tiền hoàn",
  };
}

function Fields({items}: {items: Field[]}) {
  return <dl>{items.map(([label, value]) => <div key={label}>
    <dt>{label}</dt><dd>{value || "—"}</dd>
  </div>)}</dl>;
}

// Print in normal document flow, outside the scrolling modal and the Admin shell.
export const VoucherPrint = memo(function VoucherPrint(props: Props) {
  const doc = voucher(props);
  const date = dateOnly(doc.date).replace(/^(\d{2})\/(\d{2})\/(\d{4})$/, "Ngày $1 tháng $2 năm $3");
  const creator = doc.employeeName?.trim() || doc.employeeCode?.trim();
  const taxes = doc.taxes ?? [];
  const tax = taxes.reduce((sum, group) => sum + group.tax, 0n);
  return <>
    <button type="button" className="secondary-button" disabled={props.disabled} onClick={() => window.print()}>
      <Printer size={15}/>In
    </button>
    {createPortal(<article className="voucher-print" data-kind={props.kind} aria-label={"Bản in " + doc.code}>
      <header>
        <b>NHÀ SÁCH LẠC VIỆT</b>
        <div>82 Hùng Vương, Thành phố Huế</div>
        <h1>{doc.title}</h1>
        <div>{date}</div>
        {doc.cancelled && <strong>PHIẾU ĐÃ HỦY</strong>}
      </header>
      <div className="voucher-info">
        <Fields items={doc.left}/>
        <Fields items={[...doc.right, ["Mã nhân viên", doc.employeeCode]]}/>
      </div>
      <table>
        <thead><tr>{doc.columns.map(label => <th scope="col" key={label}>{label}</th>)}</tr></thead>
        <tbody>{doc.rows.map((row, i) => <tr key={i}>
          {row.map((value, j) => <td key={j}>{value}</td>)}
        </tr>)}</tbody>
      </table>
      <footer>
        <div className="voucher-totals">
          <div>
            <b>Tổng số lượng {doc.quantity.toLocaleString("vi-VN")}</b>
            {taxes.map(group => <div key={String(group.rate)}>
              Tiền hàng {Number(group.rate)/100}% <span>{money(group.net)}</span>
              Thuế {Number(group.rate)/100}% <span>{money(group.tax)}</span>
            </div>)}
          </div>
          <dl>
            {taxes.length > 0 && <>
              <div><dt>Trị giá hàng chưa thuế</dt><dd>{money(doc.total - tax)}</dd></div>
              <div><dt>Tiền thuế</dt><dd>{money(tax)}</dd></div>
            </>}
            <div><dt>{doc.totalLabel} (đ)</dt><dd>{money(doc.total)}</dd></div>
          </dl>
        </div>
        <p>Tổng tiền bằng chữ <em>{dongInWords(doc.total)}.</em></p>
        <div className="voucher-date">{date}</div>
        <div className="voucher-signatures">
          {signers.map((role, i) => <div key={role}>
            <b>{role}</b>
            <div>(Ký, ghi rõ họ tên)</div>
            {i === 0 && creator && <strong>{creator}</strong>}
          </div>)}
        </div>
      </footer>
    </article>, document.body)}
  </>;
});
