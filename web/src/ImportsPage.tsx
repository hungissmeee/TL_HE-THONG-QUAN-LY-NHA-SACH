import { ImportRecovery, startReceipt, useReceiptDraft, type Receipt } from "./ImportRecovery";
import { ProductPicker, productImage, productImageFallback, productAttributes, type Product } from "./ProductPicker";
import { JoinScanner } from "./ScanLink";
import { QuantityInput } from "./QuantityInput";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { AlertCircle, ArrowLeft, FileClock, FilePlus2, LoaderCircle, Pencil, Printer, RefreshCw, Search, Trash2, X } from "lucide-react";
import { apiRequest } from "./api";
import { usePersistentState } from "./usePersistentState";

type ImportRow={mapn:string;ngaynhap:string;manv:string|null;tennv:string|null;mancc:string;tenncc:string;loai:string;shdncc:string|null;total:number|string;status:number};
type Supplier={code:string;name:string};
export type Line={product_code:string;quantity:number;price:string;vat:string};
type Header={mapn:string;ngaynhap:string;loai:string;shdncc:string|null;total:number|string;manv:string|null;tennv:string|null;mancc:string;tenncc:string;status:number;has_later_stock_movement?:boolean;history_check_incomplete?:boolean};
type DetailLine={masp:string;tensp:string;dvt:string;quantity:number;price:number|string;vat:number|string;has_later_movement?:boolean;isbn?:string|null;publication_year?:number|null;publisher?:string|null;manufactured_at?:string|null;brand?:string|null;brand_origin?:string|null;authors?:string|null;genres?:string|null;image_url?:string|null};
type Permissions={can_edit_header:boolean;can_edit_details:boolean;can_cancel:boolean;has_later_stock_movement:boolean;history_check_incomplete:boolean};
export type Lookups={employee:{manv:string|null;tennv:string;vaitro:string};suppliers:Supplier[];products:Product[];import_types:string[]};
type SortKey=keyof ImportRow;type Direction="asc"|"desc";
function detailAttributes(item:Pick<DetailLine,"isbn"|"publication_year"|"publisher"|"manufactured_at"|"brand"|"brand_origin"|"authors"|"genres">){
 return (item.isbn?["ISBN "+item.isbn]:[]).concat(item.publication_year?["Năm XB "+item.publication_year]:[]).concat(item.publisher?[item.publisher]:[]).concat(item.authors?[item.authors]:[]).concat(item.genres?[item.genres]:[]).concat(item.brand?[item.brand]:[]).concat(item.brand_origin?[item.brand_origin]:[]).concat(item.manufactured_at?["Ngày SX "+String(item.manufactured_at).slice(0,10)]:[]).join(" · ");
}



function money(value:number|string|null|undefined){return Number(value||0).toLocaleString("vi-VN",{minimumFractionDigits:2,maximumFractionDigits:2});}
function dateOnly(value:string){const d=new Date(value);return Number.isNaN(d.getTime())?String(value):d.toLocaleDateString("vi-VN");}
function localDate(d:Date){return d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0");}
function dateRange(preset:string){
 const today=new Date(),end=new Date(today);let start=new Date(today);
 if(preset==="yesterday"){start.setDate(today.getDate()-1);end.setDate(today.getDate()-1);}
 else if(preset==="last_7_days")start.setDate(today.getDate()-6);
 else if(preset==="last_30_days")start.setDate(today.getDate()-29);
 else if(preset==="this_week")start.setDate(today.getDate()-((today.getDay()+6)%7));
 else if(preset==="this_month")start=new Date(today.getFullYear(),today.getMonth(),1);
 else if(preset==="last_month"){const last=new Date(today.getFullYear(),today.getMonth(),0);start=new Date(last.getFullYear(),last.getMonth(),1);end.setTime(last.getTime());}
 else if(preset==="this_year")start=new Date(today.getFullYear(),0,1);
 else if(preset==="all")start=new Date(1753,0,1);
 return [localDate(start),localDate(end)] as const;
}
function compare(a:unknown,b:unknown){if(a==null||a==="")return b==null||b===""?0:1;if(b==null||b==="")return -1;const x=String(a),y=String(b);if(/^-?\d+(?:\.\d+)?$/.test(x)&&/^-?\d+(?:\.\d+)?$/.test(y))return Number(x)-Number(y);return new Intl.Collator("vi",{numeric:true,sensitivity:"base"}).compare(x,y);}
function SortHead({label,active,direction,onClick}:{label:string;active:boolean;direction:Direction;onClick:()=>void}){return <button type="button" className="table-sort-button" onClick={onClick}>{label}<span>{active?(direction==="asc"?"↑":"↓"):"↕"}</span></button>;}
function Modal({title,children,onClose,wide=false,pos=false}:{title:string;children:React.ReactNode;onClose:()=>void;wide?:boolean;pos?:boolean}){if(pos)return <section className="pos-page-shell import-pos-page" aria-label={title}><div className="pos-page-header"><div><h2>{title}</h2><p>Chọn hàng nhập kho và kiểm tra thông tin chứng từ</p></div><button type="button" className="secondary-button" onClick={onClose}><ArrowLeft size={16}/> Quay lại</button></div><div className="pos-page-content">{children}</div></section>;return <div className="modal-backdrop" onMouseDown={e=>{if(e.target===e.currentTarget)onClose();}}><section className={"business-modal "+(wide?"business-modal-wide ":"")} role="dialog" aria-modal="true" aria-label={title}><header className="modal-header"><h2>{title}</h2><button className="icon-button" onClick={onClose} aria-label="Đóng"><X size={18}/></button></header>{children}</section></div>;}
function ErrorText({message}:{message:string}){return message?<div className="business-error" role="alert"><AlertCircle size={15}/>{message}</div>:null;}

function QuickSupplierForm({onClose,onSaved}:{onClose:()=>void;onSaved:(supplier:Supplier)=>void}){
 const [code,setCode]=useState("");
 const [name,setName]=useState("");
 const [phone,setPhone]=useState("");
 const [address,setAddress]=useState("");
 const [tax,setTax]=useState("");
 const [error,setError]=useState("");
 const [saving,setSaving]=useState(false);
 useEffect(()=>{let alive=true;apiRequest<{code:string}>("/api/v1/suppliers/next-code").then(result=>{if(alive)setCode(result.code)}).catch(reason=>{if(alive)setError(reason instanceof Error?reason.message:"Mã sẽ được tạo tự động khi lưu.")});return()=>{alive=false}},[]);
 async function submit(event:FormEvent<HTMLFormElement>){
  event.preventDefault();
  if(!name.trim()){setError("Vui lòng nhập tên nhà cung cấp.");return;}
  setSaving(true);setError("");
  try{
   const result=await apiRequest<{supplier_code:string}>("/api/v1/suppliers",{method:"POST",body:JSON.stringify({name:name.trim(),phone:phone.trim()||null,address:address.trim()||null,tax:tax.trim()||null})});
   onSaved({code:result.supplier_code,name:name.trim()});
  }catch(reason){setError(reason instanceof Error?reason.message:"Không thể thêm nhà cung cấp.");}
  finally{setSaving(false);}
 }
 return <Modal title="Thêm nhà cung cấp" onClose={onClose}>
  <form className="business-form" onSubmit={submit}>
   <label>Mã nhà cung cấp<input value={code||"Tự động khi lưu"} readOnly/></label>
   <label>Tên nhà cung cấp *<input value={name} onChange={e=>setName(e.target.value)} maxLength={100} required autoFocus/></label>
   <label>Số điện thoại<input value={phone} onChange={e=>setPhone(e.target.value)} maxLength={15}/></label>
   <label>Địa chỉ<input value={address} onChange={e=>setAddress(e.target.value)} maxLength={255}/></label>
   <label>Mã số thuế<input value={tax} onChange={e=>setTax(e.target.value)} maxLength={20}/></label>
   <ErrorText message={error}/>
   <div className="modal-actions"><button type="button" className="secondary-button" onClick={onClose}>Hủy</button><button type="submit" className="primary-button" disabled={saving}>{saving?"Đang lưu...":"Thêm nhà cung cấp"}</button></div>
  </form>
 </Modal>;
}

function ImportEditor({lookups,initial,onClose,onSaved,canEditDetails,receipt,username}:{
 lookups:Lookups;initial?:{header:Header;items:DetailLine[];permissions:Permissions};
 onClose:(parked:boolean)=>void;onSaved:()=>void;canEditDetails:boolean;receipt:Receipt|null;username:string
}){
 const restored=receipt?.contents;
 const initialSupplierOptions=initial&&!lookups.suppliers.some(x=>x.code===initial.header.mancc)?[...lookups.suppliers,{code:initial.header.mancc,name:initial.header.tenncc}]:lookups.suppliers;
 const defaultSupplier=restored?.supplier_code??initial?.header.mancc??lookups.suppliers[0]?.code??"";
 const selectedSupplier=initialSupplierOptions.find(x=>x.code===defaultSupplier);
 const [supplierOptions,setSupplierOptions]=useState<Supplier[]>(initialSupplierOptions);
 const [supplier,setSupplier]=useState(selectedSupplier?.code??"");
 const [supplierSearch,setSupplierSearch]=useState(selectedSupplier?selectedSupplier.name+" ("+selectedSupplier.code+")":restored?.supplier_search??"");
 const [addingSupplier,setAddingSupplier]=useState(false);
 const canManageSuppliers=["quản lý","quản trị hệ thống"].includes(lookups.employee.vaitro.trim().toLocaleLowerCase("vi"));
 const filteredSuppliers=supplierOptions.filter(x=>(x.code+" "+x.name).toLocaleLowerCase("vi").includes(supplierSearch.trim().toLocaleLowerCase("vi"))).sort((a,b)=>compare(a.code,b.code));
 const [invoice,setInvoice]=useState(restored?.supplier_invoice??initial?.header.shdncc??"");
 const [savedSupplier,setSavedSupplier]=useState(initial?.header.mancc||"");
 const [savedInvoice,setSavedInvoice]=useState(initial?.header.shdncc||"");
 const [notice,setNotice]=useState("");
 const [type,setType]=useState(restored?.import_type??initial?.header.loai??lookups.import_types[0]);
 const [lines,setLines]=useState<Line[]>(restored?.items||initial?.items.map(x=>({product_code:x.masp,quantity:x.quantity,price:String(x.price),vat:String(x.vat)}))||[]);
 const [error,setError]=useState("");
 const [submitting,setSubmitting]=useState(false), [leaving,setLeaving]=useState(false);
 const saving=submitting||leaving;

 const contents=useMemo(()=>({
  items:lines,supplier_code:supplier,supplier_search:supplierSearch,supplier_invoice:invoice,import_type:type,
  product:lookups.products.find(p=>p.masp===lines[0]?.product_code)?.tensp??lines[0]?.product_code??"",
 }),[lines,supplier,supplierSearch,invoice,type,lookups.products]);
 const draft=useReceiptDraft(username,receipt,contents,saving);
 async function leave(){
  if(saving)return;
  setLeaving(true);
  try{onClose(await draft.leave());}
  catch{
   if(window.confirm("Chưa thể xác nhận lưu bản nháp. Bạn vẫn muốn thoát?"))onClose(false);
   else setLeaving(false);
  }
 }
 function chooseSupplier(item:Supplier){setSupplier(item.code);setSupplierSearch(item.name+" ("+item.code+")");setNotice("");}
 function resolveSupplier(){
  const term=supplierSearch.trim().toLocaleLowerCase("vi");
  const match=supplierOptions.find(x=>x.code.toLocaleLowerCase("vi")===term||x.name.toLocaleLowerCase("vi")===term||(x.name+" ("+x.code+")").toLocaleLowerCase("vi")===term);
  if(match)chooseSupplier(match);
 }
 const cart=useMemo(()=>Object.fromEntries(lines.map(line=>[line.product_code,line])),[lines]);
 const total=lines.reduce((sum,x)=>sum+Number(x.price||0)*Number(x.quantity||0),0);
 function addProduct(product:Product){
  const code=product.masp;
  const quantity=(cart[code]?.quantity??0)+1;
  if(saving||addingSupplier||quantity>999999||(!cart[code]&&lines.length>=500))return 0;
  setError("");
  setLines(old=>{
   if(old.some(x=>x.product_code===code)){
    return old.map(x=>x.product_code===code?{...x,quantity:Math.min(999999,x.quantity+1)}:x);
   }
   if(old.length>=500)return old;
   return [...old,{product_code:code,quantity:1,price:String(product.price??0),vat:String(product.vat??0)}];
  });
  return quantity;
 }
 function updateLine(code:string,field:"quantity"|"price"|"vat",value:string){setLines(old=>old.map(x=>{if(x.product_code!==code)return x;if(field==="quantity")return {...x,quantity:Number(value)};if(field==="price")return {...x,price:value};return {...x,vat:value};}));}
 async function saveHeader(){
  if(!initial||!supplier){setError("Vui lòng chọn nhà cung cấp.");return;}
  const nextInvoice=invoice.trim();
  if(supplier===savedSupplier&&nextInvoice===savedInvoice){setNotice("Thông tin chung chưa thay đổi.");return;}
  setSubmitting(true);setError("");setNotice("");
  try{
   await apiRequest("/api/v1/imports/"+encodeURIComponent(initial.header.mapn)+"/header",{method:"PUT",body:JSON.stringify({supplier_code:supplier,supplier_invoice:nextInvoice||null})});
   setSavedSupplier(supplier);setSavedInvoice(nextInvoice);setNotice("Đã lưu thông tin chung. Bạn có thể tiếp tục lưu chi tiết hàng hóa.");
  }catch(reason){setError(reason instanceof Error?reason.message:"Không thể lưu thông tin chung.");}
  finally{setSubmitting(false);}
 }
 async function save(){
  if(saving)return;
  if(!initial&&lines.some(line=>!lookups.products.some(p=>p.masp===line.product_code))){
   setError("Có sản phẩm đã ngừng sử dụng. Hãy xóa dòng không còn trong danh mục.");return;
  }
  if(!supplier){setError("Vui lòng chọn nhà cung cấp đang hoạt động.");return;}
  if(initial&&(supplier!==savedSupplier||invoice.trim()!==savedInvoice)){setError("Thông tin chung đã thay đổi. Hãy bấm 'Lưu thông tin chung' trước khi lưu chi tiết.");return;}
  if((!initial||canEditDetails)&&!lines.length){setError("Phiếu nhập phải có ít nhất một sản phẩm.");return;}
  if(lines.some(x=>!Number.isInteger(Number(x.quantity))||Number(x.quantity)<=0||!Number.isFinite(Number(x.price))||Number(x.price)<=0||!Number.isFinite(Number(x.vat))||Number(x.vat)<0||Number(x.vat)>100)){setError("Số lượng, đơn giá hoặc VAT có giá trị không hợp lệ.");return;}
  setSubmitting(true);setError("");
  try{
   if(initial){
    if(canEditDetails)await apiRequest("/api/v1/imports/"+encodeURIComponent(initial.header.mapn)+"/details",{method:"PUT",body:JSON.stringify({items:lines.map(x=>({...x,quantity:Number(x.quantity)}))})});
    else {setError("Phiếu này chỉ cho phép sửa thông tin chung.");return;}
   }else{
    await draft.save();
   }
   onSaved();
  }catch(reason){setError(reason instanceof Error?reason.message:"Không thể lưu phiếu nhập.");}
  finally{setSubmitting(false);}
 }
 return <>
  <Modal title={initial?"Chỉnh sửa phiếu nhập "+initial.header.mapn:"Lập phiếu nhập"} onClose={leave} wide pos>
  {receipt&&!receipt.handle&&<div className="inline-notice">Bản nháp sẽ được lưu trên trình duyệt này khi đóng phiếu.</div>}
  {draft.warning&&<ErrorText message={draft.warning}/>}
  <form className="business-form import-editor pos-layout"
    onKeyDown={event=>{if(event.key==="Enter"&&event.target instanceof HTMLInputElement)event.preventDefault();}}
    onSubmit={e=>{e.preventDefault();void save();}}>
   <section className="pos-main">
    {(!initial||canEditDetails)?<>
    <ProductPicker purpose="import" products={lookups.products} cart={cart} saving={saving||addingSupplier} add={addProduct}/>
    <section className="pos-panel pos-cart-panel import-lines">
     <div className="pos-panel-heading"><div><h3>Sản phẩm nhập kho</h3><p>Thêm sản phẩm, cập nhật số lượng, đơn giá nhập và VAT</p></div><span className="pos-count">{lines.length} mặt hàng</span></div>
     <div className="table-card pos-cart-card"><div className="table-scroll"><table className="data-table import-cart-table"><thead><tr><th>Mã SP</th><th>Sản phẩm</th><th>ĐVT</th><th>Số lượng</th><th>Đơn giá nhập (đã gồm VAT)</th><th>VAT (%)</th><th>Thành tiền</th><th/></tr></thead><tbody>
      {lines.map(line=>{const p=lookups.products.find(x=>x.masp===line.product_code);return <tr key={line.product_code}><td>{line.product_code}</td><td><div className="catalog-cart-product">{p&&<img src={productImage(p)} alt="" loading="lazy" onError={productImageFallback}/>}<span>{p?.tensp||line.product_code}{p&&productAttributes(p)&&<small>{productAttributes(p)}</small>}</span></div></td><td data-label="Đơn vị tính">{p?.dvt||"—"}</td>
       <td data-label="Số lượng"><QuantityInput label={"Số lượng "+line.product_code} value={line.quantity}
         max={999999} disabled={saving} onChange={n=>updateLine(line.product_code,"quantity",String(n))}/></td>
       <td data-label="Đơn giá nhập (đã gồm VAT)"><input aria-label={"Đơn giá "+line.product_code} type="number" min="0.01" step="0.01" value={line.price} onChange={e=>updateLine(line.product_code,"price",e.target.value)}/></td>
       <td data-label="VAT (%)"><input aria-label={"VAT "+line.product_code} type="number" min="0" max="100" step="0.01" value={line.vat} onChange={e=>updateLine(line.product_code,"vat",e.target.value)}/></td>
       <td data-label="Thành tiền">{money(Number(line.price||0)*Number(line.quantity||0))}</td>
       <td className="line-remove"><button type="button" className="small-icon-button danger-icon" aria-label={"Xóa "+line.product_code} onClick={()=>setLines(old=>old.filter(x=>x.product_code!==line.product_code))}><Trash2 size={14}/></button></td></tr>;})}
      {!lines.length&&<tr><td colSpan={8} className="empty-cell">Chưa có sản phẩm trong phiếu.</td></tr>}
     </tbody></table></div></div>
    </section></>:<div className="inline-notice" role="status">Không thể sửa chi tiết vì sản phẩm đã phát sinh giao dịch kho sau phiếu nhập. Bạn vẫn có thể sửa thông tin chung.</div>}
   </section>
   <aside className="pos-side">
    <section className="pos-panel pos-info-panel">
     <div className="pos-panel-heading"><div><h3>Thông tin phiếu nhập</h3><p>Thông tin nhân viên và chứng từ nhà cung cấp</p></div></div>
     <div className="pos-fields">
      <label>Nhân viên lập<input value={initial?(initial.header.tennv||initial.header.manv||"Admin")+(initial.header.manv?" ("+initial.header.manv+")":""):lookups.employee.tennv+(lookups.employee.manv?" ("+lookups.employee.manv+")":"")} readOnly/></label>
      <div className="import-supplier-field">
       <div className="import-supplier-entry">
        <label>Nhà cung cấp<input aria-label="Nhà cung cấp" maxLength={250} value={supplierSearch} onChange={e=>{setSupplierSearch(e.target.value);setSupplier("");setNotice("");}} onBlur={resolveSupplier} onKeyDown={e=>{if(e.key==="Enter"){e.preventDefault();if(filteredSuppliers.length===1)chooseSupplier(filteredSuppliers[0]);else resolveSupplier();}}} placeholder="Nhập mã hoặc tên nhà cung cấp..."/></label>
        {canManageSuppliers&&<button type="button" className="text-button import-add-supplier" onClick={()=>setAddingSupplier(true)}>+ Thêm</button>}
       </div>
       {supplierSearch.trim()&&!supplierOptions.some(x=>x.code===supplier&&supplierSearch===x.name+" ("+x.code+")")&&<div className="import-supplier-results">{filteredSuppliers.map(x=><button type="button" key={x.code} onMouseDown={e=>e.preventDefault()} onClick={()=>chooseSupplier(x)}><strong>{x.code}</strong> · {x.name}</button>)}</div>}
      </div>
      {!initial&&<label>Loại phiếu nhập<select value={type} onChange={e=>setType(e.target.value)}>{lookups.import_types.map(x=><option key={x}>{x}</option>)}</select></label>}
      <label>Số hóa đơn nhà cung cấp<input value={invoice} onChange={e=>{setInvoice(e.target.value);setNotice("");}} maxLength={50} placeholder="Nhập số hóa đơn (nếu có)"/></label>
     </div>
    </section>
    <section className="pos-panel pos-checkout-panel">
     <div className="pos-panel-heading"><div><h3>Tổng kết phiếu nhập</h3><p>Giá trị hàng hóa trước khi ghi nhận</p></div></div>
     <div className="pos-summary-stat"><span>Tổng mặt hàng</span><strong>{lines.length}</strong></div>
     <div className="pos-import-total"><span>Tổng giá trị nhập</span><strong>{money(total)}</strong></div>
     {notice&&<div className="inline-notice" role="status">{notice}</div>}
     {error&&<div className="business-error pos-error" role="alert"><AlertCircle size={15}/>{error}</div>}
     <div className="pos-actions pos-actions-stack">
      <button type="button" className="secondary-button" onClick={leave} disabled={saving}>Đóng</button>
      {initial&&<button type="button" className="secondary-button" disabled={saving} onClick={()=>void saveHeader()}>{saving?"Đang lưu...":"Lưu thông tin chung"}</button>}
      {(!initial||canEditDetails)&&<button type="submit" className="primary-button" disabled={saving||(!initial&&!lines.length)}>{saving?"Đang lưu...":initial?"Lưu chi tiết hàng hóa":"Lập phiếu nhập"}</button>}
     </div>
    </section>
   </aside>
  </form>
 </Modal>
 {addingSupplier&&<QuickSupplierForm onClose={()=>setAddingSupplier(false)} onSaved={item=>{setSupplierOptions(old=>[...old,item]);chooseSupplier(item);setAddingSupplier(false);}}/>}
</>;
}

export function ImportsPage({username}:{username:string}){
 const [recovering,setRecovering]=useState(false);
 const [receipt,setReceipt]=useState<Receipt|null>(null);
 const [notice,setNotice]=useState("");
 const today=new Date();const [startDate,setStartDate]=usePersistentState("bookhub.pageState.imports.startDate",()=>localDate(new Date(today.getFullYear(),today.getMonth(),1)));const [endDate,setEndDate]=usePersistentState("bookhub.pageState.imports.endDate",()=>localDate(today));const [quick,setQuick]=usePersistentState("bookhub.pageState.imports.quick","this_month");
 const [keyword,setKeyword]=usePersistentState("bookhub.pageState.imports.keyword","");const [query,setQuery]=usePersistentState("bookhub.pageState.imports.query","");const [items,setItems]=useState<ImportRow[]>([]);const [loading,setLoading]=useState(true);const [error,setError]=useState("");
 const [sortKey,setSortKey]=usePersistentState<SortKey>("bookhub.pageState.imports.sortKey","ngaynhap");const [direction,setDirection]=usePersistentState<Direction>("bookhub.pageState.imports.direction","desc");
 const [lookups,setLookups]=useState<Lookups|null>(null);const [canCreate,setCanCreate]=useState(false);
 const [detail,setDetail]=useState<{header:Header;items:DetailLine[];permissions:Permissions}|null>(null);
 const [editor,setEditor]=useState<{header:Header;items:DetailLine[];permissions:Permissions}|null>(null);
 const [confirmCancel,setConfirmCancel]=useState<string|null>(null);const [busy,setBusy]=useState(false);
 const sorted=useMemo(()=>[...items].sort((a,b)=>compare(a[sortKey],b[sortKey])*(direction==="asc"?1:-1)),[items,sortKey,direction]);
 const load=useCallback(async(term:string,from:string,to:string)=>{
  if(!from||!to||from>to){setError("Ngày bắt đầu không được lớn hơn ngày kết thúc.");return;}
  setLoading(true);setError("");
  try{const result=await apiRequest<{items:ImportRow[]}>("/api/v1/imports?start_date="+from+"&end_date="+to+"&keyword="+encodeURIComponent(term));setItems(result.items);}
  catch(reason){setError(reason instanceof Error?reason.message:"Không thể tải phiếu nhập.");}
  finally{setLoading(false);}
 },[]);
 useEffect(()=>{void load(query,startDate,endDate);},[load]);
 useEffect(()=>{void loadLookups().then(()=>setCanCreate(true)).catch(reason=>{setCanCreate(false);setError(reason instanceof Error?reason.message:"Không thể tải dữ liệu nhà cung cấp và sản phẩm. Vui lòng kiểm tra kết nối rồi thử lại.");});},[]);
 async function loadLookups(){if(lookups)return lookups;const result=await apiRequest<Lookups>("/api/v1/imports/lookups");setLookups(result);return result;}
 async function openCreate(){
  if(busy)return;
  setBusy(true);setError("");setNotice("");
  try{await loadLookups();setReceipt(await startReceipt());}
  catch(reason){setError(reason instanceof Error?reason.message:"Không thể tải dữ liệu lập phiếu.");}
  finally{setBusy(false);}
 }
 async function openDetail(code:string){setError("");try{const result=await apiRequest<{header:Header;items:DetailLine[];permissions:Permissions}>("/api/v1/imports/"+encodeURIComponent(code));setDetail(result);}catch(reason){setError(reason instanceof Error?reason.message:"Không thể tải chi tiết phiếu nhập.");}}
 async function openEdit(){if(!detail)return;try{const data=lookups||await loadLookups();setLookups(data);setEditor(detail);setDetail(null);}catch(reason){setError(reason instanceof Error?reason.message:"Không thể tải dữ liệu chỉnh sửa.");}}
 async function cancel(){if(!confirmCancel)return;setBusy(true);setError("");try{await apiRequest("/api/v1/imports/"+encodeURIComponent(confirmCancel)+"/cancel",{method:"POST"});setConfirmCancel(null);setDetail(null);await load(query,startDate,endDate);}catch(reason){setError(reason instanceof Error?reason.message:"Không thể hủy phiếu nhập.");}finally{setBusy(false);}}
 function sort(key:SortKey){if(sortKey===key)setDirection(v=>v==="asc"?"desc":"asc");else{setSortKey(key);setDirection("asc");}}
  function applyQuick(preset:string){
    setQuick(preset);
    if(preset==="custom")return;
    const [from,to]=dateRange(preset);
    setStartDate(from);setEndDate(to);void load(query,from,to);
  }
 if((receipt||editor)&&lookups)return <ImportEditor username={username} receipt={receipt} lookups={lookups}
  initial={editor||undefined} canEditDetails={editor?editor.permissions.can_edit_details:true}
  onClose={parked=>{setReceipt(null);setEditor(null);setNotice(parked?"Đã lưu bản nháp. Chọn Bản nháp để mở lại.":"");}}
  onSaved={()=>{setReceipt(null);setEditor(null);setNotice("");void load(query,startDate,endDate);}}/>;
 return <section className="business-page">
  <div className="business-toolbar"><p className="business-description">Theo dõi chứng từ nhập kho, tồn kho và giá nhập bình quân. Việc sửa/hủy phụ thuộc lịch sử giao dịch sau thời điểm nhập.</p><div className="toolbar-actions">{canCreate&&<button className="primary-button action-button" disabled={busy} onClick={()=>void openCreate()}><FilePlus2 size={16}/>Lập phiếu nhập</button>}{canCreate&&<>
    <JoinScanner scope="imports"/>
    <button className="secondary-button action-button" disabled={busy} onClick={()=>setRecovering(true)}><FileClock size={16}/>Bản nháp</button>
  </>}<button className="secondary-button action-button" onClick={()=>void load(query,startDate,endDate)}><RefreshCw size={15}/>Làm mới</button></div></div>
  {recovering&&<ImportRecovery username={username} close={()=>setRecovering(false)} resume={result=>{
    setRecovering(false);setNotice("");setError("");setLookups(result.lookups);setReceipt(result);
  }}/>}
  {notice&&<div className="inline-notice" role="status">{notice}<button type="button" onClick={()=>setNotice("")} aria-label="Đóng thông báo"><X size={14}/></button></div>}
  <form className="search-bar import-filter" onSubmit={e=>{e.preventDefault();const term=keyword.trim();setQuery(term);void load(term,startDate,endDate);}}>
   <div className="search-input-wrap"><Search size={16}/><input value={keyword} onChange={e=>setKeyword(e.target.value)} placeholder="Tìm mã phiếu, số HĐ NCC, nhà cung cấp hoặc nhân viên..."/></div>
   <label>Lọc nhanh<select value={quick} onChange={e=>applyQuick(e.target.value)}><option value="custom">Tùy chỉnh</option><option value="today">Hôm nay</option><option value="yesterday">Hôm qua</option><option value="last_7_days">7 ngày qua</option><option value="last_30_days">30 ngày qua</option><option value="this_week">Tuần này</option><option value="this_month">Tháng này</option><option value="last_month">Tháng trước</option><option value="this_year">Năm nay</option><option value="all">Toàn bộ</option></select></label><label>Từ ngày<input type="date" value={startDate} onChange={e=>{setStartDate(e.target.value);setQuick("custom");}}/></label><label>Đến ngày<input type="date" value={endDate} onChange={e=>{setEndDate(e.target.value);setQuick("custom");}}/></label>
   <button className="secondary-button">Tìm kiếm</button><button type="button" className="text-button" onClick={()=>{setKeyword("");setQuery("");setQuick("all");const [from,to]=dateRange("all");setStartDate(from);setEndDate(to);void load("",from,to);}}>Xóa lọc</button>
  </form><ErrorText message={error}/>
  <div className="table-card">{loading?<div className="business-loading"><LoaderCircle size={19} className="spin"/>Đang tải phiếu nhập...</div>:<div className="table-scroll"><table className="data-table import-list-table"><thead><tr>
   <th><SortHead label="Mã phiếu" active={sortKey==="mapn"} direction={direction} onClick={()=>sort("mapn")}/></th><th><SortHead label="Ngày nhập" active={sortKey==="ngaynhap"} direction={direction} onClick={()=>sort("ngaynhap")}/></th>
   <th><SortHead label="Nhà cung cấp" active={sortKey==="tenncc"} direction={direction} onClick={()=>sort("tenncc")}/></th><th><SortHead label="Nhân viên lập" active={sortKey==="tennv"} direction={direction} onClick={()=>sort("tennv")}/></th>
   <th><SortHead label="Loại phiếu" active={sortKey==="loai"} direction={direction} onClick={()=>sort("loai")}/></th><th><SortHead label="Số HĐ NCC" active={sortKey==="shdncc"} direction={direction} onClick={()=>sort("shdncc")}/></th>
   <th><SortHead label="Tổng giá trị" active={sortKey==="total"} direction={direction} onClick={()=>sort("total")}/></th><th><SortHead label="Trạng thái" active={sortKey==="status"} direction={direction} onClick={()=>sort("status")}/></th>
  </tr></thead><tbody>{sorted.map(x=><tr key={x.mapn} onClick={()=>void openDetail(x.mapn)} className="interactive-row"><td className="code-cell"><button className="table-link" onClick={event=>{event.stopPropagation();void openDetail(x.mapn);}}>{x.mapn}</button></td><td>{dateOnly(x.ngaynhap)}</td><td>{x.tenncc} ({x.mancc})</td><td>{x.tennv||x.manv||"Admin"}</td><td>{x.loai}</td><td>{x.shdncc||"—"}</td><td className="number-cell">{money(x.total)}</td><td><span className={"supplier-status "+(x.status===1?"supplier-status-active":"supplier-status-inactive")}>{x.status===1?"Có hiệu lực":"Đã hủy"}</span></td></tr>)}{!items.length&&<tr><td colSpan={8} className="empty-cell">Không có phiếu nhập phù hợp.</td></tr>}</tbody></table></div>}<footer className="table-footer">Tổng số phiếu nhập: {items.length}</footer></div>
  {detail&&<Modal title={"Chi tiết phiếu nhập "+detail.header.mapn} onClose={()=>setDetail(null)} wide><div className="detail-content">
   <div className="detail-grid">{[["Ngày nhập",dateOnly(detail.header.ngaynhap)],["Loại phiếu",detail.header.loai],["Nhà cung cấp",detail.header.tenncc+" ("+detail.header.mancc+")"],["Số HĐ NCC",detail.header.shdncc||"—"],["Nhân viên lập",detail.header.tennv||detail.header.manv||"Admin"],["Trạng thái",detail.header.status===1?"Có hiệu lực":"Đã hủy"],["Tổng giá trị",money(detail.header.total)+" đ"]].map(([k,v])=><div className="detail-field" key={k}><span>{k}</span><strong>{v}</strong></div>)}</div>
   {detail.permissions.history_check_incomplete&&<div className="inline-notice" role="status">Không đủ quyền đọc lịch sử đổi trả để xác minh việc sửa/hủy chi tiết; hệ thống đã khóa an toàn các thao tác này.</div>}
   {detail.permissions.has_later_stock_movement&&<div className="inline-notice" role="status">Sản phẩm trong phiếu đã phát sinh giao dịch kho tiếp theo. Không thể sửa chi tiết hoặc hủy phiếu này.</div>}
   <div className="table-scroll"><table className="data-table import-detail-table"><thead><tr><th>Mã SP</th><th>Tên sản phẩm</th><th>ĐVT</th><th>Số lượng</th><th>Đơn giá đã gồm VAT</th><th>VAT (%)</th><th>Thành tiền</th></tr></thead><tbody>{detail.items.map(x=><tr key={x.masp}><td>{x.masp}</td><td><div className="catalog-cart-product"><img src={x.image_url||("/assets/products/"+encodeURIComponent(x.masp)+".webp")} alt="" loading="lazy" onError={productImageFallback}/><span>{x.tensp}{detailAttributes(x)&&<small>{detailAttributes(x)}</small>}</span></div></td><td>{x.dvt}</td><td>{x.quantity}</td><td>{money(x.price)}</td><td>{money(x.vat)}</td><td>{money(Number(x.price)*x.quantity)}</td></tr>)}</tbody></table></div>
   <div className="modal-actions">{detail.permissions.can_edit_header&&<button className="secondary-button" onClick={()=>void openEdit()}><Pencil size={15}/>Chỉnh sửa</button>}{detail.permissions.can_cancel&&<button className="danger-button" onClick={()=>setConfirmCancel(detail.header.mapn)}><Trash2 size={15}/>Hủy phiếu nhập</button>}<button className="secondary-button" onClick={()=>window.print()}><Printer size={15}/>In</button><button className="secondary-button" onClick={()=>setDetail(null)}>Đóng</button></div>
  </div></Modal>}
  
  {confirmCancel&&<Modal title="Xác nhận hủy phiếu nhập" onClose={()=>setConfirmCancel(null)}><div className="confirm-content"><p>Bạn có chắc muốn hủy phiếu nhập <strong>{confirmCancel}</strong>?</p><p>SQL Server sẽ kiểm tra lịch sử giao dịch và hoàn tác tồn kho/giá nhập trong một giao dịch. Nếu không đủ điều kiện, toàn bộ thao tác sẽ bị từ chối.</p><div className="modal-actions"><button className="secondary-button" onClick={()=>setConfirmCancel(null)}>Không hủy</button><button className="danger-button" disabled={busy} onClick={()=>void cancel()}>{busy?"Đang xử lý...":"Xác nhận hủy"}</button></div></div></Modal>}
 </section>;
}
