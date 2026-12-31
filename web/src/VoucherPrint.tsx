import { memo, useLayoutEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ChevronLeft, ChevronRight, Printer, X } from "lucide-react";
import { ModalDialog } from "./ModalDialog";
import { measureVoucherPages, type VoucherPage } from "./voucherPages";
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

const labels = { import:"phiếu nhập", issue:"phiếu xuất", return:"phiếu đổi trả" };

type SheetProps = { doc: Voucher; page: VoucherPage; index: number; count: number };

function VoucherSheet({doc, page, index, count}: SheetProps) {
  const date = dateOnly(doc.date).replace(/^(\d{2})\/(\d{2})\/(\d{4})$/, "Ngày $1 tháng $2 năm $3");
  const creator = doc.employeeName?.trim() || doc.employeeCode?.trim();
  const taxes = doc.taxes ?? [];
  const tax = taxes.reduce((sum, group) => sum + group.tax, 0n);
  return <section className="voucher-sheet" data-first={index === 0 || undefined}>
    {count !== 1 && <div className="voucher-folio">
      {index > 0 && <b>{doc.title}{doc.cancelled && " · ĐÃ HỦY"}</b>}
      <span>{doc.code} · Trang {index + 1}/{count}</span>
    </div>}
    {index === 0 && <>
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
    </>}
    <table>
      <thead><tr>{doc.columns.map(label => <th scope="col" key={label}>{label}</th>)}</tr></thead>
      <tbody>{doc.rows.slice(page.start, page.end).map((row, i) => <tr key={page.start + i}>
        {row.map((value, j) => <td key={j}>{value}</td>)}
      </tr>)}</tbody>
    </table>
    {page.end === doc.rows.length && <footer>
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
    </footer>}
  </section>;
}

type PreviewProps = { doc: Voucher; kind: Props["kind"]; pages: VoucherPage[]; close: () => void };

function VoucherPreview({doc, kind, pages, close}: PreviewProps) {
  const [index, setIndex] = useState(0);
  const [zoom, setZoom] = useState("width");
  const [scale, setScale] = useState(1);
  const viewport = useRef<HTMLDivElement>(null);
  const paper = useRef<HTMLElement>(null);
  const title = "Xem trước " + labels[kind];

  // Scale only the preview, never the table used to calculate page breaks.
  useLayoutEffect(() => {
    const box = viewport.current!;
    const sheet = paper.current!;
    const resize = () => {
      if (!box.clientWidth) return;
      const padding = 2 * parseFloat(getComputedStyle(box).paddingLeft);
      const width = (box.clientWidth - padding) / sheet.offsetWidth;
      const height = (box.clientHeight - padding) / sheet.offsetHeight;
      setScale(zoom === "width" ? Math.min(width, 1) : zoom === "page" ? Math.min(width, height) : Number(zoom));
    };
    resize();
    const observer = new ResizeObserver(resize);
    observer.observe(box);
    return () => observer.disconnect();
  }, [zoom]);
  useLayoutEffect(() => { viewport.current?.scrollTo(0, 0); }, [index, zoom]);

  return <ModalDialog label={title} className="invoice-preview-dialog voucher-preview" onDismiss={close}>
    <header className="invoice-preview-header">
      <div><h2>{title}</h2><p>{doc.code} · {doc.rows.length} dòng · Nên in A4 dọc ở tỷ lệ 100%</p></div>
      <button type="button" className="icon-button" aria-label="Đóng xem trước" onClick={close}><X size={18}/></button>
    </header>
    <div className="voucher-tools">
      <nav aria-label="Chuyển trang bản in">
        <button type="button" className="icon-button" aria-label="Trang trước" disabled={!index}
          onClick={() => setIndex(index - 1)}><ChevronLeft size={18}/></button>
        <select aria-label="Trang xem trước" value={index} onChange={e => setIndex(Number(e.target.value))}>
          {pages.map((_, i) => <option key={i} value={i}>Trang {i + 1}/{pages.length}</option>)}
        </select>
        <button type="button" className="icon-button" aria-label="Trang sau" disabled={index === pages.length - 1}
          onClick={() => setIndex(index + 1)}><ChevronRight size={18}/></button>
      </nav>
      <select aria-label="Thu phóng" value={zoom} onChange={e => setZoom(e.target.value)}>
        <option value="width">Vừa chiều ngang</option>
        <option value="page">Vừa trang</option>
        <option value="1">100%</option>
        <option value="1.25">125%</option>
        <option value="1.5">150%</option>
      </select>
    </div>
    <div className="voucher-viewport" ref={viewport} tabIndex={0}>
      <div className="voucher-frame" style={{width:210 * scale + "mm", height:297 * scale + "mm"}}>
        <article className="voucher-print" ref={paper} data-kind={kind} style={{transform:"scale(" + scale + ")"}}
          aria-label={doc.code + " · Trang " + (index + 1) + "/" + pages.length}>
          <VoucherSheet doc={doc} page={pages[index]} index={index} count={pages.length}/>
        </article>
      </div>
    </div>
    <footer className="invoice-preview-actions">
      <button type="button" className="secondary-button" onClick={close}>Quay lại</button>
      <button type="button" className="primary-button" onClick={() => window.print()}>
        <Printer size={15}/>In {labels[kind]}
      </button>
    </footer>
  </ModalDialog>;
}

// Keep the entire print job outside the scrolling dialog, even when the user
// is previewing just one page. Ctrl+P on the detail view still prints all rows.
export const VoucherPrint = memo(function VoucherPrint(props: Props) {
  const doc = useMemo(() => voucher(props), [props]);
  const print = useRef<HTMLElement>(null);
  const [pages, setPages] = useState<VoucherPage[] | null>(null);
  const measuring = pages?.length === 0;
  useLayoutEffect(() => {
    if (measuring) setPages(measureVoucherPages(print.current!));
  }, [measuring]);
  const sheets = pages?.length ? pages : [{start:0, end:doc.rows.length}];
  return <>
    <button type="button" className="secondary-button" disabled={props.disabled} onClick={() => setPages([])}>
      <Printer size={15}/>Xem trước {labels[props.kind]}
    </button>
    {createPortal(<article ref={print} className="voucher-print" data-kind={props.kind}
      data-measuring={measuring || undefined} aria-label={"Bản in " + doc.code}>
      {sheets.map((page, index) => <VoucherSheet key={page.start} doc={doc} page={page}
        index={index} count={measuring ? 0 : sheets.length}/>)}
    </article>, document.body)}
    {pages && pages.length > 0 && <VoucherPreview doc={doc} kind={props.kind} pages={pages} close={() => setPages(null)}/>}
  </>;
});
