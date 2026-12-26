import { useId, useMemo, useState } from "react";
import { ArrowDownWideNarrow, ArrowUpNarrowWide, ChartColumn, ChartLine, ChartPie, Info } from "lucide-react";
import type { ReportData } from "./ReportsPage";
import { chartTemplate, columnTitle, countRows, includedRows, isTime, makeSeries, type Point } from "./reportSeries";
import "./reportCharts.css";

type Format = (value:unknown, column:number, report:ReportData)=>string;
type Plot = {points:Point[]; pretty:(n:number)=>string};
type Mode = "bars" | "line" | "ring";
const colors=["#147b72","#d5942f","#456aaa","#a65684","#648947","#8a93a2"];
const percent=(v:number)=>v.toLocaleString("vi-VN",{maximumFractionDigits:1})+"%";
const compact=new Intl.NumberFormat("vi-VN",{notation:"compact",maximumFractionDigits:1});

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
  let start=0;
  const stops=slices.map(({value},i)=>{
    const from=start;
    start+=value/total*100;
    return colors[i]+" "+from+"% "+start+"%";
  });
  return <div className="chart-breakdown">
    <div className="chart-ring" aria-hidden="true" style={{background:"conic-gradient("+stops.join(",")+")"}}>
      <div><b>{percent(slices[0].value/total*100)}</b><span>{slices[0].label}</span></div>
    </div>
    <div className="chart-key">
      {slices.map(({label,value},i)=><div key={i}>
        <i style={{background:colors[i]}}/><span>{label}</span><b>{percent(value/total*100)}</b>
        <small>{pretty(value)}</small>
      </div>)}
    </div>
  </div>;
}

// Plot successive reported periods. Missing periods are neither fabricated nor counted as zero.
function Timeline({points,pretty,line}:Plot & {line:boolean}) {
  const [active,setActive]=useState(points.length-1);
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
  const selected=points[active] || points[points.length-1];
  const path=points.map((p,i)=>x(i)+","+y(p.value)).join(" ");
  const labels=new Set([0,points.length-1]);
  if(points.length>=3) labels.add(Math.floor((points.length-1)/2));
  if(points.length>=8) {labels.add(Math.floor(points.length/4));labels.add(Math.floor(points.length*3/4));}
  return <div className="chart-time">
    <div className="chart-readout" aria-live="polite">
      <span>{selected.label}</span><b className={selected.value<0?"loss":""}>{pretty(selected.value)}</b>
    </div>
    <div className="chart-plot">
      {ticks.map(tick=><div key={tick} className={tick===0?"grid-line zero":"grid-line"} style={{top:y(tick)+"%"}}>
        <span>{compact.format(tick)}</span>
      </div>)}
      {line&&<svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">
        <defs><linearGradient id={id} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor={colors[0]} stopOpacity=".2"/>
          <stop offset="1" stopColor={colors[0]} stopOpacity=".02"/>
        </linearGradient></defs>
        <polygon points={x(0)+","+y(0)+" "+path+" "+x(points.length-1)+","+y(0)} fill={"url(#"+id+")"}/>
        <polyline points={path} stroke={colors[0]} strokeWidth="2.5" strokeLinejoin="round" vectorEffect="non-scaling-stroke" fill="none"/>
      </svg>}
      {points.map(({label,value},i)=><button key={i} type="button" aria-label={label+" · "+pretty(value)}
        className={i===active?"time-hit picked":"time-hit"} onMouseEnter={()=>setActive(i)} onFocus={()=>setActive(i)}
        onClick={()=>setActive(i)} style={{left:i*100/points.length+"%",width:100/points.length+"%"}}>
        {line?<i className={"time-dot"+(value<0?" negative":"")} style={{top:y(value)+"%"}}/>:
          <i className={"time-bar"+(value<0?" negative":"")} style={{top:Math.min(y(0),y(value))+"%",height:Math.abs(y(value)-y(0))+"%"}}/>}
      </button>)}
      {[...labels].map(i=><span key={i} className={i===0||i===points.length-1||i===Math.floor((points.length-1)/2)?"chart-x":"chart-x extra-tick"} style={{left:x(i)+"%"}}>
        {points[i].label.replace(/^(\d\d\/\d\d)\/\d{4}$/,"$1")}
      </span>)}
    </div>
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
  const attention=report.key==="current_inventory"?report.rows.filter(row=>Number(row[10])<=0).length:0;
  return <aside className="chart-findings" aria-label="Điểm đáng chú ý">
    <h3>Điểm đáng chú ý</h3>
    {attention>0&&<p className="chart-alert">{attention} mặt hàng không còn hàng để bán.</p>}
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
      <h3>Hình thức thu tiền</h3>
      <Breakdown points={mix} pretty={n=>n.toLocaleString("vi-VN",{maximumFractionDigits:0})+" đ"}/>
    </>}
  </aside>;
}

export function ReportChart({report,format,table,onChart}:{
  report:ReportData;format:Format;table:boolean;onChart:()=>void;
}) {
  const spec=chartTemplate(report);
  const groups=spec.groups.filter(i=>i<report.headers.length);
  const measures=report.sum_cols.filter(i=>report.totals[i]!=null);
  if(spec.count) measures.push(countRows);
  const [group,setGroup]=useState(groups[0]);
  const [metric,setMetric]=useState([spec.primary,...spec.cards,...measures].find(i=>measures.includes(i))??0);
  const [mode,setMode]=useState<Mode|null>(null);
  const [limit,setLimit]=useState(10);
  const [bottom,setBottom]=useState(false);
  const byTime=isTime(report,group);
  const rows=useMemo(()=>includedRows(report),[report]);
  const data=useMemo(()=>makeSeries(report,rows,group,metric,format),[report,rows,group,metric,format]);
  const title=(i:number)=>columnTitle(report,i);
  const money=report.money_cols.includes(metric);
  const pretty=(n:number)=>metric===countRows?n.toLocaleString("vi-VN"):format(n,metric,report);
  const cards=spec.cards.filter(i=>i===countRows||report.sum_cols.includes(i));
  const canRing=!byTime&&data.length>1&&data[0].value>0&&data[data.length-1].value>=0;
  const canLine=byTime&&data.length>1;
  const style=mode==="bars"?"bars":canLine&&mode!=="ring"?"line":
    canRing&&(mode==="ring"||(!mode&&data.length<=5&&["members","current_inventory","channel_sales","online_returns"].includes(report.key)))?"ring":"bars";
  const length=byTime?Math.max(limit,30):limit;
  const points=byTime?data.slice(-length):bottom?data.slice(-length).reverse():data.slice(0,length);
  const choose=(column:number)=>{setMetric(column);onChart();};
  return <>
    <dl className="report-summary" aria-label="Tổng theo bộ lọc">
      {cards.map(column=>{
        const value=column===countRows?rows.length:report.totals[column];
        return <div key={column} className={metric===column&&!table?"chosen":""}>
          <dt><button type="button" disabled={value==null}
            aria-pressed={metric===column&&!table} onClick={()=>choose(column)}>{title(column)}</button></dt>
          <dd className={Number(value)<0?"loss":""}>{column===countRows?rows.length.toLocaleString("vi-VN"):format(value,column,report)||"—"}</dd>
        </div>;
      })}
    </dl>
    {!table&&<section className="report-chart" aria-label="Biểu đồ báo cáo">
      <div className="chart-main">
        {points.length?<><div className="chart-caption">
          <h3>{title(metric)} theo {title(group).toLocaleLowerCase("vi")}{money?" (đ)":""}</h3>
          <div role="group" aria-label="Kiểu biểu đồ">
            {!byTime&&style==="bars"&&data.length>1&&<button type="button" aria-label="Ưu tiên thấp nhất"
              title={bottom?"Đang xếp từ thấp đến cao":"Đang xếp từ cao đến thấp"} aria-pressed={bottom} onClick={()=>setBottom(!bottom)}>
              {bottom?<ArrowUpNarrowWide size={17}/>:<ArrowDownWideNarrow size={17}/>}
            </button>}
            {canLine&&<button type="button" aria-label="Biểu đồ đường" title="Biểu đồ đường" aria-pressed={style==="line"} onClick={()=>setMode("line")}><ChartLine size={17}/></button>}
            {(canRing||canLine)&&<button type="button" aria-label="Biểu đồ cột" title="Biểu đồ cột" aria-pressed={style==="bars"} onClick={()=>setMode("bars")}><ChartColumn size={17}/></button>}
            {canRing&&<button type="button" aria-label="Biểu đồ tỷ trọng" title="Biểu đồ tỷ trọng" aria-pressed={style==="ring"} onClick={()=>setMode("ring")}><ChartPie size={17}/></button>}
          </div>
        </div>
        {style==="ring"?<Breakdown points={data} pretty={pretty}/>:
          byTime?<Timeline key={[metric,group,length].join("-")} points={points} line={style==="line"} pretty={pretty}/>:
            <Ranking points={points} pretty={pretty}/>}
        <div className="chart-note"><Info size={14}/><span>
          {style==="ring"?"Tỷ trọng trên toàn bộ "+data.length+" nhóm.":
            byTime?"Hiển thị "+points.length+"/"+data.length+" kỳ có dữ liệu, theo thứ tự thời gian.":
            "Hiển thị "+points.length+"/"+data.length+" nhóm, từ "+(bottom?"thấp đến cao.":"cao đến thấp.")}
          {" "}Tổng và nhận xét tính trên toàn bộ kết quả đã lọc.
        </span></div></>:<p className="report-empty" role="status">{!rows.length?
          (report.key==="stock_card"?"Chỉ có số dư đầu kỳ, chưa có giao dịch.":"Không có chứng từ hợp lệ để vẽ biểu đồ."):"Chỉ tiêu này chưa có dữ liệu."}</p>}
        <div className="chart-options">
          <label>Chỉ tiêu<select value={metric} onChange={e=>choose(Number(e.target.value))}>
            {measures.map(i=><option key={i} value={i}>{title(i)}</option>)}
          </select></label>
          <label>Nhóm theo<select value={group} onChange={e=>{
            setGroup(Number(e.target.value));setMode(null);setBottom(false);setLimit(10);
          }}>
            {groups.map(i=><option key={i} value={i}>{title(i)}</option>)}
          </select></label>
          {style!=="ring"&&data.length>(byTime?30:5)&&
            <label>Hiển thị<select value={length} onChange={e=>setLimit(Number(e.target.value))}>
              {(byTime?[30,60,90]:[5,10,20,50]).map(n=><option key={n} value={n}>{n} {byTime?"kỳ gần nhất":"nhóm"}</option>)}
            </select></label>}
        </div>
      </div>
      {!!data.length&&<Findings points={data} pretty={pretty} group={group} report={report} byTime={byTime}
        metric={metric} skipped={report.rows.length-rows.length}/>}
    </section>}
  </>;
}
