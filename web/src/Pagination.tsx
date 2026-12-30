import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight } from "lucide-react";
import "./pagination.css";

export const defaultPageSize = 30;
export type PageSize = number | "all";

function PageSizeSelect({size, change}: {size:PageSize; change:(value:PageSize)=>void}) {
  return <select className="page-size" aria-label="Số dòng mỗi trang" value={size}
    onChange={e=>change(e.target.value==="all" ? "all" : Number(e.target.value))}>
    {[defaultPageSize,50,100].map(n=><option key={n} value={n}>{n} dòng</option>)}
    <option value="all">Toàn bộ</option>
  </select>;
}

export function Pagination({total, size, page, onPage, onSize}:{
  total:number; size:PageSize; page:number; onPage:(page:number)=>void; onSize:(size:PageSize)=>void;
}) {
  if (total<=defaultPageSize && size===defaultPageSize && !page) return null;
  const count=size==="all"?1:Math.max(1,Math.ceil(total/size));
  const start=size==="all"?0:page*size;
  const end=size==="all"?total:Math.min(start+size,total);
  return <nav className="list-pagination" aria-label="Phân trang">
    <PageSizeSelect size={size} change={onSize}/>
    <span aria-live="polite">{total && page<count ? (start+1)+"–"+end+" / "+total.toLocaleString("vi-VN") : "0"} dòng</span>
    {page>=count ? <button type="button" onClick={()=>onPage(0)}>Về trang đầu</button> : count>1 && <div>
      {count>3 && <button type="button" aria-label="Trang đầu" disabled={!page} onClick={()=>onPage(0)}><ChevronsLeft size={17}/></button>}
      <button type="button" aria-label="Trang trước" disabled={!page} onClick={()=>onPage(page-1)}><ChevronLeft size={17}/></button>
      <span>Trang {page+1}/{count}</span>
      <button type="button" aria-label="Trang sau" disabled={page+1>=count} onClick={()=>onPage(page+1)}><ChevronRight size={17}/></button>
      {count>3 && <button type="button" aria-label="Trang cuối" disabled={page+1>=count} onClick={()=>onPage(count-1)}><ChevronsRight size={17}/></button>}
    </div>}
  </nav>;
}

// Offset-based APIs use the same controls as tables that already have all rows.
export function OffsetPagination({total,offset,size,onOffset,onSize}:{
  total:number; offset:number; size:PageSize; onOffset:(offset:number)=>void; onSize:(size:PageSize)=>void;
}) {
  const step=size==="all"?1:size;
  return <Pagination total={total} size={size} page={offset/step}
    onPage={n=>onOffset(n*step)} onSize={next=>{onSize(next);onOffset(0)}}/>;
}

// Paginate after filtering and sorting. Background refreshes keep the current page.
export function usePagedRows<T>(rows:T[], filters:unknown[]) {
  const [size,setSize]=useState<PageSize>(defaultPageSize);
  const [page,setPage]=useState(0);
  const key=JSON.stringify(filters);
  const last=size==="all"?0:Math.max(0,Math.ceil(rows.length/size)-1);
  const current=Math.min(page,last);
  useEffect(()=>setPage(0),[key]);
  useEffect(()=>setPage(p=>Math.min(p,last)),[last]);
  const visible=size==="all"?rows:rows.slice(current*size,(current+1)*size);
  const controls=<Pagination total={rows.length} size={size} page={current}
    onSize={next=>{setSize(next);setPage(0)}} onPage={setPage}/>;
  return {visible,controls,page:current,size,last};
}

// Respect each endpoint's request limit, even for an explicit "Toàn bộ".
export async function fetchPage<T extends {items:unknown[];total:number}>(
  offset:number, size:PageSize, maxBatch:number, load:(offset:number,limit:number)=>Promise<T>,
):Promise<T> {
  const limit=size==="all"?maxBatch:Math.min(size,maxBatch);
  const result=await load(offset,limit);
  const target=Math.min(result.total-offset,size==="all"?Infinity:size);
  if (result.items.length<limit) return result;
  while (result.items.length<target) {
    const next=await load(offset+result.items.length,Math.min(maxBatch,target-result.items.length));
    if (!next.items.length) break;
    result.items.push(...next.items);
  }
  return result;
}
