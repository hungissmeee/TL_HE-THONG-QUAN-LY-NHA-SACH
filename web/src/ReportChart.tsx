import { Fragment, type ReactNode, useId, useMemo, useState } from "react";
import { ArrowDownWideNarrow, ArrowUpNarrowWide, ChartBar, ChartColumn, ChartLine, ChartPie } from "lucide-react";
import type { ReportData } from "./ReportsPage";
import { ReportMetricPicker } from "./ReportMetricPicker";
import { chartInterval, periodNames } from "./reportPeriods";
import { chartTemplate, columnTitle, countRows, includedRows, makeSeries, metricExplanation, metricUnit, type Point } from "./reportSeries";
import "./reportCharts.css";

type Format = (value:unknown, column:number, report:ReportData)=>string;
type Plot = {points:Point[]; pretty:(n:number)=>string};
type Mode = "bars" | "line" | "columns" | "ring";
export type ChartSelection = { metric?:number; group?:number; mode?:Mode; limit?:number; bottom?:boolean };
const colors=["#147b72","#d5942f","#456aaa","#a65684","#648947","#8a93a2"];
const percent=(v:number)=>v.toLocaleString("vi-VN",{maximumFractionDigits:1})+"%";
const compact=new Intl.NumberFormat("vi-VN",{notation:"compact",maximumFractionDigits:1});

export function ChartAxes({x,y,children}:{x:string;y:string;children:ReactNode}) {
  return <div className="chart-axes">
    <span className="chart-axis-y">{y}</span>
    {children}
    <span className="chart-axis-x">{x}</span>
  </div>;
}

function ChartReadout({points,pretty,selected}:Plot & {selected?:Point}) {
  const value=selected?.value ?? points.reduce((sum,p)=>p.missing ? sum : sum+p.value,0);
  return <div className="chart-readout" aria-live="polite">
    <span>{selected?.label ?? "Tổng"}</span>
    <b className={value<0?"loss":""}>{selected?.missing?"Không có dữ liệu":pretty(value)}</b>
  </div>;
}

function Ranking({points,pretty}:Plot) {
  const low=points.reduce((min,p)=>Math.min(p.value,min),0);
  const span=points.reduce((max,p)=>Math.max(p.value,max),0)-low||1;
  return <ul className="chart-ranking">
    {points.map(({label,value},i)=><li key={i}>
      <span title={label}>{label}</span>
      <div aria-hidden="true">
        <i className={value<0?"negative":""} style={{left:(Math.min(0,value)-low)/span*100+"%",width:Math.abs(value)/span*100+"%"}}/>
        {low<0&&<em style={{left:-low/span*100+"%"}}/>}
      </div>
      <b className={value<0?"loss":""}>{pretty(value)}</b>
    </li>)}
  </ul>;
}

// Keep the total denominator when the legend is shortened.
function Breakdown({points,pretty}:Plot) {
  const total=points.reduce((sum,p)=>sum+p.value,0);
  const slices=points.length<=6?points:[...points.slice(0,5),{
    label:"Còn lại ("+(points.length-5)+")",value:points.slice(5).reduce((sum,p)=>sum+p.value,0),
  }];
  const [active,setActive]=useState<number | null>(null);
  const selected=active==null ? undefined : slices[active];
  const share=(value:number)=>percent(value/total*100);
  const position=(angle:number)=>[50+41*Math.sin(angle),50-41*Math.cos(angle)].join(" ");
  let end=0;
  return <div className="chart-breakdown">
    <div className="chart-ring">
      <svg viewBox="0 0 100 100" fill="none" strokeWidth="16">
        {slices.map(({label,value},i)=>{
          if(!value) return null;
          const start=end;
          end+=value/total*2*Math.PI;
          // Two arcs also cover a single slice that fills the entire ring.
          const path="M "+position(start)+" A 41 41 0 0 1 "+position((start+end)/2)+" A 41 41 0 0 1 "+position(end);
          return <path key={i} d={path} stroke={colors[i]} tabIndex={0} role="img"
            aria-label={label+" · "+pretty(value)+" · "+share(value)}
            onPointerEnter={()=>setActive(i)} onPointerLeave={()=>setActive(null)}
            onFocus={()=>setActive(i)} onBlur={()=>setActive(null)} onClick={()=>setActive(i)}
            className={active===i?"picked":undefined}/>;
        })}
      </svg>
      <div className="ring-center" aria-hidden="true">
        <b>{selected ? share(selected.value) : "100%"}</b>
        <span>{selected?.label ?? "Tổng"}</span>
      </div>
      {selected && <div className="ring-tooltip" role="tooltip">
        <strong>{selected.label}</strong>
        {pretty(selected.value)} · {share(selected.value)}
      </div>}
    </div>
    <div className="chart-key">
      {slices.map(({label,value},i)=><div key={i} className={active===i?"picked":undefined}>
        <i style={{background:colors[i]}}/><span>{label}</span><b>{share(value)}</b>
        <small>{pretty(value)}</small>
      </div>)}
    </div>
  </div>;
}

export function AxisChart({points,pretty,line,byTime,dimension,measure,heading}:Plot & {
  line:boolean; byTime:boolean; dimension:string; measure:string; heading:ReactNode;
}) {
  const [active,setActive]=useState<number | null>(null);
  const read=(p:Point)=>p.missing?"Không có dữ liệu":pretty(p.value);
  const id=useId().replace(/:/g,"");
  const low=points.reduce((min,p)=>Math.min(p.value,min),0);
  const high=points.reduce((max,p)=>Math.max(p.value,max),0);
  const raw=(high-low||1)/4;
  const scale=10**Math.floor(Math.log10(raw));
  const step=Math.max(1,([1,2,2.5,5,10].find(n=>n*scale>=raw)??10)*scale);
  const min=Math.floor(low/step)*step;
  const max=Math.ceil(high/step)*step || (min<0?0:step);
  const ticks=Array.from({length:Math.round((max-min)/step)+1},(_,i)=>min+i*step);
  const x=(i:number)=>100*(i+.5)/points.length;
  const y=(value:number)=>(max-value)*100/(max-min);
  const selected=active==null ? undefined : points[active];
  // Missing observations reserve their own space, without a false drop to zero.
  const segments:{start:number; coords:string[]}[]=[];
  if(line) points.forEach((point,i)=>{
    if(point.missing)return;
    if(!i || points[i-1].missing) segments.push({start:i,coords:[]});
    segments[segments.length-1].coords.push(x(i)+","+y(point.value));
  });
  const labels=new Set(byTime ? [0,points.length-1] : points.map((_,i)=>i));
  if(points.length>=3) labels.add(Math.floor((points.length-1)/2));
  if(points.length>=8) {labels.add(Math.floor(points.length/4));labels.add(Math.floor(points.length*3/4));}
  return <div className={byTime?"chart-time":"chart-columns"}>
    <ChartReadout points={points} pretty={pretty} selected={selected}/>
    {heading}
    <ChartAxes x={dimension} y={measure}>
    <div className="chart-plot" onMouseLeave={()=>setActive(null)} onBlur={()=>setActive(null)}>
      {ticks.map(tick=><div key={tick} className={tick===0?"grid-line zero":"grid-line"} style={{top:y(tick)+"%"}}>
        <span>{compact.format(tick)}</span>
      </div>)}
      {line&&<svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">
        <defs><linearGradient id={id} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor={colors[0]} stopOpacity=".2"/>
          <stop offset="1" stopColor={colors[0]} stopOpacity=".02"/>
        </linearGradient></defs>
        {segments.map(({start,coords})=><Fragment key={start}>
          <polygon points={x(start)+","+y(0)+" "+coords.join(" ")+" "+x(start+coords.length-1)+","+y(0)} fill={"url(#"+id+")"}/>
          <polyline points={coords.join(" ")} stroke={colors[0]} strokeWidth="2.5" strokeLinejoin="round" vectorEffect="non-scaling-stroke" fill="none"/>
        </Fragment>)}
      </svg>}
      {points.map(({label,value,missing},i)=><button key={i} type="button" aria-label={label+" · "+read(points[i])}
        className={i===active?"time-hit picked":"time-hit"} onMouseMove={()=>setActive(i)} onFocus={()=>setActive(i)}
        onClick={()=>setActive(i)} style={{left:i*100/points.length+"%",width:100/points.length+"%"}}>
        {missing?<i className="time-gap" style={{top:y(0)+"%"}}/>:
          line?<i className={"time-dot"+(value<0?" negative":"")} style={{top:y(value)+"%"}}/>:
          <i className={"time-bar"+(value<0?" negative":"")} style={{top:Math.min(y(0),y(value))+"%",height:Math.abs(y(value)-y(0))+"%"}}/>}
      </button>)}
      {[...labels].map(i=><span key={i} className={!byTime||i===0||i===points.length-1||i===Math.floor((points.length-1)/2)?"chart-x":"chart-x extra-tick"}
        title={points[i].label} style={{left:x(i)+"%",maxWidth:byTime?undefined:100/points.length+"%"}}>
        {byTime ? points[i].label.replace(/^Quý /,"Q").replace(/^(\d\d\/\d\d)\/\d{4}$/,"$1") : points[i].label}
      </span>)}
    </div>
    </ChartAxes>
  </div>;
}

function Findings({points,pretty,byTime,report,group,skipped,metric}:Plot & {
  byTime:boolean;report:ReportData;group:number;skipped:number;metric:number;
}) {
  const high=points.reduce((a,b)=>b.value>a.value?b:a);
  const low=points.reduce((a,b)=>b.value<a.value?b:a);
  const last=points[points.length-1], before=points[points.length-2];
  const negative=points.filter(p=>p.value<0).length;
  const mix=chartTemplate(report).mix?.map(i=>({label:report.headers[i],value:Number(report.totals[i])}))
    .sort((a,b)=>b.value-a.value);
  const stock=report.stock_filter ? report.rows.map(row=>row[row.length-1]) : [];
  const out=stock.filter(value=>value==="Hết hàng").length;
  const lowStock=stock.filter(value=>value==="Sắp hết").length;
  return <aside className="chart-findings" aria-label="Điểm đáng chú ý">
    <h3>Điểm đáng chú ý</h3>
    {out>0&&<p className="chart-alert">{out} sản phẩm hết hàng.</p>}
    {lowStock>0&&<p className="chart-alert">{lowStock} sản phẩm sắp hết hàng. Xem cột cảnh báo trong Bảng chi tiết.</p>}
    {skipped>0&&<p>{report.key==="stock_card"?"Đã loại "+skipped+" dòng số dư đầu kỳ.":"Đã loại "+skipped+" chứng từ không hợp lệ."}</p>}
    {byTime&&before&&<div className="chart-change">
      <span>{last.label} so với {before.label}</span>
      <b>{last.value===before.value?"Không đổi":(last.value>before.value?"Tăng ":"Giảm ")+
        (before.value>0?percent(Math.abs(last.value-before.value)/before.value*100):pretty(Math.abs(last.value-before.value)))}</b>
    </div>}
    {!byTime&&points.length>1&&low.value>=0&&high.value>0&&<p><strong>{high.label}</strong> chiếm <b>
      {percent(high.value/points.reduce((sum,p)=>sum+p.value,0)*100)}</b> tổng {columnTitle(report,metric).toLocaleLowerCase("vi")}.</p>}
    {[high,...(low.value!==high.value?[low]:[])].map((p,i)=><div className="chart-extreme" key={i}>
      <span>{points.length===1?columnTitle(report,group):low.value===high.value?"Các nhóm bằng nhau":i?"Thấp nhất":"Cao nhất"}</span>
      {(points.length===1||low.value!==high.value)&&<strong>{p.label}</strong>}
      <b className={p.value<0?"loss":""}>{pretty(p.value)}</b>
    </div>)}
    {negative>0&&<p className="chart-alert">{negative}/{points.length} {byTime?"kỳ":"nhóm"} có giá trị âm.</p>}
    {mix&&mix[0].value>0&&mix[1].value>=0&&<>
      <h3>Hình thức thu tiền tại quầy</h3>
      <Breakdown points={mix} pretty={n=>n.toLocaleString("vi-VN",{maximumFractionDigits:0})+" đ"}/>
    </>}
  </aside>;
}

export function ReportChart({report,format,table,onChart,selection,onSelect}:{
  report:ReportData; format:Format; table:boolean; onChart:()=>void;
  selection:ChartSelection; onSelect:(selection:ChartSelection)=>void;
}) {
  const spec=chartTemplate(report);
  const groups=spec.groups.filter(i=>i<report.headers.length);
  const measures=report.sum_cols.filter(i=>report.totals[i]!=null);
  if(spec.count) measures.push(countRows);
  const {mode,limit,bottom=false}=selection;
  const group=selection.group!=null && groups.includes(selection.group) ? selection.group : groups[0];
  const metric=[selection.metric,spec.primary,...spec.cards,...measures]
    .find((i):i is number=>i!=null && measures.includes(i)) ?? 0;
  const rows=useMemo(()=>includedRows(report),[report]);
  const data=useMemo(()=>makeSeries(report,rows,group,metric,format),[report,rows,group,metric,format]);
  const total=(i:number)=>i===countRows?rows.length.toLocaleString("vi-VN"):format(report.totals[i],i,report);
  const pretty=(n:number)=>metric===countRows?n.toLocaleString("vi-VN"):format(n,metric,report);
  const title=(i:number)=>columnTitle(report,i);
  const hint=metricExplanation(report,metric);
  const interval=chartInterval(report,group);
  const byTime=!!interval;
  const observed=byTime ? data.filter(p=>!p.missing) : data;
  const canRing=!byTime && data.length>1 && data[0].value>0 && data[data.length-1].value>=0;
  const canColumns=byTime || (data.length>1 && data.length<=6 && data.every(p=>p.label.length<=16));
  const preferRing=canRing && data.length<=5 &&
    ["members","current_inventory","channel_sales","online_returns"].includes(report.key);
  const style = byTime ? (mode==="columns" || (!mode && (interval==="hour" || observed.length===1)) ? "columns" : "line")
    : canRing && (mode==="ring" || (!mode && preferRing)) ? "ring"
    : canColumns && mode==="columns" ? "columns" : "bars";
  const length=limit ?? 10;
  const points=byTime || style!=="bars" ? data : bottom ? data.slice(-length).reverse() : data.slice(0,length);
  const choose=(column:number)=>{
    onSelect({...selection,metric:column});
    onChart();
  };
  const unit=metricUnit(report,metric);
  const measure=title(metric)+" ("+unit+")";
  const dimension=title(group);
  const heading=<h3 className="chart-title">
    {style==="ring"?"Tỷ trọng "+title(metric).toLocaleLowerCase("vi"):title(metric)} theo {dimension.toLocaleLowerCase("vi")}
  </h3>;
  const showOrder=style==="bars" && data.length>1;
  const showLimit=style==="bars" && data.length>5;
  const changeMode=(mode:Mode)=>onSelect({...selection,mode});
  return <>
    {!!measures.length && <ReportMetricPicker report={report} metric={metric} measures={measures}
      table={table} total={total} onChoose={choose}/>}
    {!table&&<section className="report-chart" aria-label="Biểu đồ báo cáo">
      <div className="chart-main">
        {points.length?<><div className="chart-caption">
          <div className="chart-heading">
            {groups.length>1 && <label>Nhóm theo
              <select aria-label="Nhóm theo" value={group} onChange={event=>
                onSelect({metric,group:Number(event.target.value)})}>
                {groups.map(i=><option key={i} value={i}>{title(i)}</option>)}
              </select>
            </label>}
          </div>
          {data.length>1 && <div role="group" aria-label="Kiểu biểu đồ">
            {byTime && <button type="button" aria-label="Biểu đồ đường" aria-pressed={style==="line"}
              onClick={()=>changeMode("line")}><ChartLine size={16}/>Đường</button>}
            {!byTime && <button type="button" aria-label="Biểu đồ thanh ngang" aria-pressed={style==="bars"}
              onClick={()=>changeMode("bars")}><ChartBar size={16}/>Thanh ngang</button>}
            {canColumns && <button type="button" aria-label="Biểu đồ cột" aria-pressed={style==="columns"}
              onClick={()=>changeMode("columns")}><ChartColumn size={16}/>Cột</button>}
            {canRing && <button type="button" aria-label="Biểu đồ tỷ trọng" aria-pressed={style==="ring"}
              onClick={()=>changeMode("ring")}><ChartPie size={16}/>Tỷ trọng</button>}
          </div>}
        </div>
        {hint && <p className="metric-hint">{hint}</p>}
        {(showOrder || showLimit) && <div className="chart-options">
          {showLimit && <label>Hiển thị
            <select value={length} onChange={event=>onSelect({...selection,limit:Number(event.target.value)})}>
              {[5,10,20,50].map(n=><option key={n} value={n}>{n} nhóm</option>)}
            </select>
          </label>}
          {showOrder && <button type="button" aria-pressed={bottom} aria-label="Ưu tiên thấp nhất"
            onClick={()=>onSelect({...selection,bottom:!bottom})}>
            {bottom?<ArrowUpNarrowWide size={16}/>:<ArrowDownWideNarrow size={16}/>}
            {bottom?"Thấp đến cao":"Cao đến thấp"}
          </button>}
        </div>}
        {(style==="ring" || style==="bars") && <>
          <ChartReadout points={data} pretty={pretty}/>
          {heading}
        </>}
        {style==="ring"?<Breakdown points={data} pretty={n=>pretty(n)+(["đồng","%"].includes(unit)?"":" "+unit)}/>:
          style==="bars"?<ChartAxes x={measure} y={dimension}><Ranking points={points} pretty={pretty}/></ChartAxes>:
            <AxisChart key={[metric,group,length].join("-")} points={points} line={style==="line"} byTime={byTime}
              pretty={pretty} dimension={dimension} measure={measure} heading={heading}/>}
        {interval && observed.length<data.length && <p className="chart-note">
          {observed.length}/{data.length} {periodNames[interval].toLocaleLowerCase("vi")} có dữ liệu.
          {" "}Các mốc trống không tính vào nhận xét.
        </p>}
        {points.length<data.length && <p className="chart-note">
          Đang hiện {points.length}/{data.length} nhóm.
          {" "}Tổng và nhận xét tính trên toàn bộ kết quả.
        </p>}
        </>:<p className="report-empty" role="status">{!rows.length?
          (report.key==="stock_card"?"Chỉ có số dư đầu kỳ, chưa có giao dịch.":"Không có chứng từ hợp lệ để vẽ biểu đồ."):"Chưa có dữ liệu để vẽ biểu đồ."}</p>}
      </div>
      {!!observed.length&&<Findings points={observed} pretty={pretty} group={group} report={report} byTime={byTime}
        metric={metric} skipped={report.rows.length-rows.length}/>}
    </section>}
  </>;
}
