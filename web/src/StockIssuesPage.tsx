import { VoucherPrint } from "./VoucherPrint";
import { Pagination, usePagedRows } from "./Pagination";
import { formatVietnamDateTime } from "./vietnamDates";
import { useEffect, useMemo, useState } from "react";
import { FileClock, Link2, Pencil, Plus, RefreshCw, Search, Trash2, X } from "lucide-react";
import { apiRequest } from "./api";
import { compare, DocumentDateFields, SortHead, useDocumentList } from "./DocumentFilters";
import { issueUrl, IssueRecovery, joinIssue, kinds, localIssue, startIssue, type Session } from "./IssueDraft";
import { amount, IssueEditor, ProductInfo, productFromLine, type Detail, type Issue } from "./IssueEditor";
import { ModalDialog } from "./ModalDialog";
import { ChooseDraft, type Choice } from "./PairedDraft";
import { JoinScanner } from "./ScanLink";
import { usePersistentState } from "./usePersistentState";
import "./stock-issues.css";

type Result = {items:Issue[];permissions:{can_create:boolean;can_cancel:boolean}};
const dateTime=(value:string)=>formatVietnamDateTime(value, false);
const supplier=(data:Issue)=>data.supplier_name?data.supplier_name+" ("+data.supplier_code+")":"—";
const status=(data:Issue)=>data.cancelled_at?"Đã hủy":"Đã xuất";

function IssueDetails({code,canCancel,close,cancelled,edit}:{
  code:string;canCancel:boolean;close:()=>void;cancelled:()=>void;edit:(session:Session,initial:Detail)=>void;
}){
  const [data,setData]=useState<Detail>();
  const [error,setError]=useState("");
  const [reason,setReason]=useState<string|null>(null);
  const [busy,setBusy]=useState(false);
  const path=issueUrl+"/"+encodeURIComponent(code);
  useEffect(()=>{
    const controller=new AbortController();
    apiRequest<Detail>(path,{signal:controller.signal}).then(setData)
      .catch(e=>{if(!controller.signal.aborted)setError(e.message);});
    return ()=>controller.abort();
  },[path]);
  async function openEdit(){
    if(!data||busy)return;
    setBusy(true);setError("");
    try{
      const session=await localIssue({
        kind:data.kind,reason:data.reason??"",supplier_code:data.supplier_code??"",supplier_search:data.supplier_name??"",
      },data.items.map(({product_code,quantity})=>({product_code,quantity})));
      edit(session,data);
    }catch(e){setError((e as Error).message);setBusy(false);}
  }
  async function cancel(){
    if(!reason?.trim()||busy)return;
    setBusy(true);setError("");
    try{
      await apiRequest(path+"/cancel",{method:"POST",body:JSON.stringify({reason:reason.trim(),version:data?.version})});
      cancelled();
    }catch(e){setError((e as Error).message);setBusy(false);}
  }
  return <ModalDialog label={"Chi tiết phiếu xuất "+code} className="issue-dialog issue-details" onDismiss={()=>{if(!busy)close();}}>
    <div className="modal-header"><h2>Phiếu xuất {code}</h2>
      <button className="icon-button" aria-label="Đóng" disabled={busy} onClick={close}><X size={18}/></button></div>
    {data?<div className="detail-content">
      <div className="detail-grid">
        {[["Ngày xuất",dateTime(data.issued_at)],["Loại xuất",kinds[data.kind]],["Nhà cung cấp",supplier(data)],
          ["Nhân viên lập",data.employee_name+(data.employee_code?" ("+data.employee_code+")":"")],
          ["Trạng thái",status(data)],["Lý do xuất",data.reason||"—"]].map(([title,value])=>
          <div className="detail-field" key={title}><span>{title}</span><strong>{value}</strong></div>)}
      </div>
      {data.cancelled_at&&<p className="business-error">Đã hủy và hoàn kho · {dateTime(data.cancelled_at)} · {data.cancelled_by} · {data.cancel_reason}</p>}
      {data.permissions?.can_edit_header&&data.permissions.has_later_stock_movement&&<p className="inline-notice">
        Sản phẩm đã có giao dịch kho tiếp theo. Bạn chỉ có thể sửa thông tin chung.
      </p>}
      <div className="table-scroll"><table className="data-table issue-detail-table">
        <thead><tr>{["Mã SP","Tên sản phẩm","ĐVT","Số lượng","Giá vốn","Thành tiền"].map(label=><th key={label}>{label}</th>)}</tr></thead>
        <tbody>{data.items.map(l=><tr key={l.product_code}>
          <td>{l.product_code}</td><td><ProductInfo product={productFromLine(l)}/></td><td>{l.unit}</td>
          <td data-label="Số lượng">{l.quantity}<span className="issue-mobile-unit"> {l.unit}</span></td>
          <td data-label="Giá vốn">{amount(l.cost)}</td><td data-label="Thành tiền">{amount(l.quantity*Number(l.cost))}</td>
        </tr>)}</tbody>
      </table></div>
      <div className="issue-total"><span>Tổng cộng · {data.quantity} sản phẩm</span><b>{amount(data.value)}</b></div>
      {reason===null?<div className="modal-actions">
        {data.permissions?.can_edit_header&&<button className="secondary-button" disabled={busy} onClick={openEdit}><Pencil size={15}/>Chỉnh sửa</button>}
        {(data.permissions?.can_cancel??canCancel)&&!data.cancelled_at&&<button disabled={busy} onClick={()=>setReason("")} className="danger-button"><Trash2 size={15}/>Hủy phiếu xuất</button>}
        <VoucherPrint kind="issue" data={data} operation={kinds[data.kind]} disabled={busy}/>
        <button className="secondary-button" disabled={busy} onClick={close}>Đóng</button>
      </div>:<div className="issue-cancel">
        <label>Lý do hủy phiếu<textarea autoFocus required rows={2} disabled={busy} maxLength={255} value={reason} onChange={e=>setReason(e.target.value)}/></label>
        <p>Chỉ xác nhận nếu {data.quantity} sản phẩm vẫn còn hoặc đã về lại kho.</p>
        <div className="modal-actions"><button className="secondary-button" disabled={busy} onClick={()=>setReason(null)}>Quay lại</button>
          <button className="danger-button" disabled={busy||!reason.trim()} onClick={cancel}>Hủy và hoàn kho</button></div>
      </div>}
    </div>:!error&&<p>Đang tải phiếu…</p>}
    {error&&<div role="alert" className="business-error">{error}</div>}
  </ModalDialog>;
}

const columns = [
  ["code","Mã phiếu"],["issued_at","Ngày xuất"],["kind","Loại xuất"],["supplier_name","Nhà cung cấp"],
  ["employee_name","Nhân viên lập"],["quantity","Số lượng"],["value","Giá vốn"],["cancelled_at","Trạng thái"],
] as const;
type SortKey = typeof columns[number][0];
function sortValue(row:Issue,key:SortKey){
  if(key==="kind")return kinds[row.kind];
  if(key==="cancelled_at")return status(row);
  return row[key];
}
const prefix="bookhub.pageState.stock-issues.";

export function StockIssuesPage({username}:{username:string}){
  const [editor,setEditor]=useState<{session:Session;initial?:Detail}>();
  const [selected,setSelected]=useState("");
  const [notice,setNotice]=useState("");
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const [recovering,setRecovering]=useState(false);
  const [scanOnly,setScanOnly]=useState(false);
  const [choices,setChoices]=useState<Choice[]>([]);
  const {data,loading,keyword,setKeyword,dates,appliedFilters,search,clear,refresh,reset}=useDocumentList<Result>("stock-issues",setError);
  const [kind,setKind]=usePersistentState(prefix+"kind","");
  const [sortKey,setSortKey]=usePersistentState<SortKey>(prefix+"sortKey","issued_at");
  const [direction,setDirection]=usePersistentState<"asc"|"desc">(prefix+"direction","desc");
  const rows=useMemo(()=>(data?.items??[]).filter(row=>!kind||kind===row.kind)
    .sort((a,b)=>compare(sortValue(a,sortKey),sortValue(b,sortKey))*(direction==="asc"?1:-1)),
    [data,kind,direction,sortKey]);
  const pages = usePagedRows(rows, [appliedFilters,sortKey,direction,kind]);
  function sort(key:SortKey){
    if(key===sortKey)setDirection(current=>current==="asc"?"desc":"asc");
    else{setSortKey(key);setDirection("asc");}
  }
  async function open(join=false,selection?:string){
    if(busy)return;
    setBusy(true);setError("");setNotice("");setScanOnly(false);
    try{
      const result=join?await joinIssue(selection):await startIssue();
      if("choices" in result){setChoices(result.choices);return;}
      setChoices([]);setEditor({session:result});
    }catch(e){
      setChoices([]);setError((e as Error).message);
      setScanOnly(join&&!selection&&(e as {status?:number}).status===404);
    }finally{setBusy(false);}
  }
  function saved(code:string){
    setNotice((editor?.initial?"Đã cập nhật phiếu xuất ":"Đã xuất kho theo phiếu ")+code+".");
    setEditor(undefined);setSelected(code);
    if(editor?.initial)refresh();
    else{setKind("");reset("this_month");}
  }
  if(editor)return <IssueEditor username={username} {...editor} saved={saved} close={parked=>{
    setEditor(undefined);setNotice(parked?"Đã lưu bản nháp. Chọn Bản nháp để mở lại.":"");
  }}/>;
  return <section className="business-page">
    <div className="business-toolbar">
      <p className="business-description">Theo dõi hàng xuất ngoài bán hàng và các phiếu đã hoàn kho.</p>
      <div className="toolbar-actions">
        {data?.permissions.can_create&&<>
          <button className="primary-button action-button" disabled={busy} onClick={()=>void open()}><Plus size={16}/>Tạo phiếu xuất</button>
          <button className="secondary-button action-button" disabled={busy} onClick={()=>void open(true)}><Link2 size={16}/>Ghép thiết bị</button>
          <button className="secondary-button action-button" disabled={busy} onClick={()=>setRecovering(true)}><FileClock size={16}/>Bản nháp</button>
        </>}
        <button className="secondary-button action-button" onClick={refresh}><RefreshCw size={16}/>Làm mới</button>
      </div>
    </div>
    {!!choices.length&&<ChooseDraft documentName="Phiếu xuất" choices={choices} busy={busy} close={()=>setChoices([])}
      join={id=>void open(true,id)}/>}
    {error&&data?.permissions.can_create&&scanOnly&&<JoinScanner scope="stock_issues" label="Chỉ quét mã"/>}
    {recovering&&<IssueRecovery username={username} close={()=>setRecovering(false)} resume={session=>{
      setRecovering(false);setNotice("");setError("");setEditor({session});
    }}/>}
    <form className="search-bar issue-search" onSubmit={search}>
      <div className="search-input-wrap"><Search size={17}/><input aria-label="Tìm phiếu, sản phẩm, nhà cung cấp, nhân viên, lý do" placeholder="Tìm phiếu, hàng…" maxLength={100}
        value={keyword} onChange={e=>setKeyword(e.target.value)}/></div>
      <label>Loại xuất<select value={kind} onChange={e=>setKind(e.target.value)}><option value="">Tất cả</option>
        {Object.entries(kinds).map(([key,v])=><option key={key} value={key}>{v}</option>)}</select></label>
      <DocumentDateFields dates={dates}/>
      <button className="secondary-button">Tìm kiếm</button>
      <button type="button" className="text-button" onClick={()=>{setKind("");clear();}}>Xóa lọc</button>
    </form>
    {notice&&<div role="status" className="inline-notice">{notice}<button aria-label="Đóng thông báo" onClick={()=>setNotice("")}><X size={16}/></button></div>}
    {error&&<div role="alert" className="business-error">{error}</div>}
    {loading?<div className="business-loading">Đang tải phiếu xuất…</div>:
      <div className="table-card"><Pagination {...pages.pagination}><div className="table-scroll"><table className="data-table issue-list">
        <thead><tr>{columns.map(([key,label])=><th key={key} aria-sort={sortKey!==key?"none":direction==="asc"?"ascending":"descending"}>
          <SortHead label={label} active={key===sortKey} direction={direction} onClick={()=>sort(key)}/>
        </th>)}</tr></thead>
        <tbody>{pages.visible.map(row=><tr key={row.code} className="interactive-row" onClick={()=>setSelected(row.code)}>
          <td><button className="table-link" onClick={e=>{e.stopPropagation();setSelected(row.code);}}>{row.code}</button></td>
          <td>{dateTime(row.issued_at)}</td><td>{kinds[row.kind]}</td><td>{supplier(row)}</td><td>{row.employee_name}</td>
          <td>{row.quantity}</td><td className="number-cell">{amount(row.value)}</td>
          <td><span className={"supplier-status supplier-status-"+(row.cancelled_at?"inactive":"active")}>{status(row)}</span></td>
        </tr>)}
        {!rows.length&&<tr><td colSpan={columns.length} className="empty-cell">Chưa có phiếu xuất phù hợp.</td></tr>}</tbody>
      </table></div></Pagination><footer className="table-footer">Tổng số phiếu xuất: {rows.length}</footer></div>}
    {selected&&<IssueDetails key={selected} code={selected} canCancel={!!data?.permissions.can_cancel}
      edit={(session,initial)=>{setEditor({session,initial});setSelected("");setNotice("");}}
      close={()=>setSelected("")} cancelled={()=>{setSelected("");setNotice("Đã hủy phiếu "+selected+" và hoàn kho.");refresh();}}/>}
  </section>;
}
