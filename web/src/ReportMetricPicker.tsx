import { useId, useRef } from "react";
import { Check, ChevronDown, X } from "lucide-react";
import type { ReportData } from "./ReportsPage";
import { chartTemplate, columnTitle, countRows, metricExplanation } from "./reportSeries";

type Props = {
  report: ReportData;
  measures: number[];
  metric: number;
  table: boolean;
  total: (column:number) => string;
  onChoose: (column:number) => void;
};

export function ReportMetricPicker({report, measures, metric, table, total, onChoose}: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const cards = chartTemplate(report).cards.filter(i => i === countRows || report.sum_cols.includes(i));
  const hasMore = measures.some(i => !cards.includes(i));
  // Keep a choice from the full list visible after closing the dialog.
  if (hasMore && !cards.includes(metric)) cards.splice(3, 1, metric);
  const money = measures.filter(i => report.money_cols.includes(i));
  const quantities = measures.filter(i => !report.money_cols.includes(i));

  return <section className="metric-picker" aria-label="Số liệu báo cáo">
    <div className="metric-heading">
      <h3>Chọn số liệu để xem biểu đồ</h3>
      {hasMore && <button type="button" aria-haspopup="dialog" onClick={() => dialog.current?.showModal()}>
        Tất cả số liệu ({measures.length}) <ChevronDown size={16} aria-hidden="true"/>
      </button>}
    </div>
    <dl className="report-summary" aria-label="Tổng theo bộ lọc">
      {cards.map(column => {
        const available = measures.includes(column);
        const current = !table && metric === column;
        const label = columnTitle(report,column);
        return <div key={column} className={current ? "chosen" : ""}>
          <dt><button type="button" disabled={!available} aria-pressed={current}
            aria-describedby={titleId + column} onClick={() => onChoose(column)}>
            {label}
            {available && <span className="metric-check" aria-hidden="true">{current && <Check size={12}/>}</span>}
          </button></dt>
          <dd id={titleId + column} className={Number(report.totals[column]) < 0 ? "loss" : ""}>
            {available ? total(column) : "—"}
          </dd>
        </div>;
      })}
    </dl>
    {hasMore && <dialog className="metric-dialog" ref={dialog} aria-labelledby={titleId}
      onClick={event => { if (event.target === event.currentTarget) dialog.current?.close(); }}>
      <div>
        <header>
          <h3 id={titleId}>Chọn số liệu</h3>
          <button type="button" aria-label="Đóng" onClick={() => dialog.current?.close()}><X size={20}/></button>
        </header>
        {[money, quantities].map((columns,index) => columns.length > 0 && <section key={index}>
          <h4>{index === 0 ? "Số tiền" : "Số lượng"}</h4>
          {columns.map(column => {
            const hint = metricExplanation(report,column);
            return <button key={column} type="button" aria-pressed={metric === column}
              onClick={() => { dialog.current?.close(); onChoose(column); }}>
              <span>{columnTitle(report,column)}{hint && <small>{hint}</small>}</span>
              <b>{total(column)}</b>
              {metric === column && <Check size={17} aria-hidden="true"/>}
            </button>;
          })}
        </section>)}
      </div>
    </dialog>}
  </section>;
}
