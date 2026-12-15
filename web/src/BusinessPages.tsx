import { FormEvent, useCallback, useEffect, useMemo, useState, type ReactNode, type SyntheticEvent } from "react";
import { AlertCircle, LoaderCircle, Pencil, Plus, RefreshCw, Search, Trash2, X } from "lucide-react";
import { apiRequest } from "./api";
import { usePersistentState } from "./usePersistentState";

type CatalogKey = "authors" | "genres" | "publishers" | "brands" | "book_categories";
type CatalogItem = { code: string; name: string; extra: string | null };
type CatalogResponse = { items: CatalogItem[]; permissions: { can_add: boolean; can_edit: boolean; can_delete: boolean } };
type LookupItem = { code: string; name: string; is_deleted: boolean };
type Product = {
  masp: string; tensp: string; loai: string; dvt: string;
  gianhap: number | string | null; giaban: number | string | null; slton: number;
  vat: number | string | null; barcode: string | null; image_url?: string | null;
  isbn?: string | null; namxb?: number | null; manxb?: string | null; madms?: string | null; ten_danh_muc?: string | null;
  ngaysx?: string | null; math?: string | null;
  authors?: string[]; genres?: string[];
  selected_author_codes?: string[]; selected_genre_codes?: string[];
  ten_nxb?: string; brand_name?: string; brand_origin?: string;
  slug?: string | null;
  short_description?: string | null; description?: string | null;
  show_online?: boolean; web_updated_at?: string | null;
};
type ProductPermissions = { can_add: boolean; can_edit: boolean; can_delete: boolean; can_edit_sale_price: boolean };
type ProductWrite = {
  tensp: string; dvt: string; giaban: string; vat: string; barcode: string | null;
  product_type: "book" | "other"; isbn: string | null; namxb: number | null;
  manxb: string | null; madms: string | null; authors: string[]; genres: string[];
  ngaysx: string | null; math: string | null;
  short_description: string | null; description: string | null;
  slug: string | null; show_online: boolean;
};
const labels: Record<CatalogKey,string> = {authors:"Tác giả",genres:"Thể loại",publishers:"Nhà xuất bản",brands:"Thương hiệu",book_categories:"Danh mục sách"};
const extraLabels: Record<CatalogKey,string> = {authors:"",genres:"",publishers:"Địa chỉ",brands:"Xuất xứ",book_categories:""};
const codeLabels: Record<CatalogKey,string> = {authors:"Mã tác giả",genres:"Mã thể loại",publishers:"Mã NXB",brands:"Mã thương hiệu",book_categories:"Mã danh mục sách"};
const nameLabels: Record<CatalogKey,string> = {authors:"Tên tác giả",genres:"Tên thể loại",publishers:"Tên nhà xuất bản",brands:"Tên thương hiệu",book_categories:"Tên danh mục sách"};
const descriptions: Record<CatalogKey,string> = {
  authors:"Quản lý thông tin tác giả được sử dụng khi khai báo sách.",
  genres:"Quản lý thể loại và liên kết thể loại với sách.",
  publishers:"Quản lý nhà xuất bản và thông tin địa chỉ.",
  brands:"Quản lý thương hiệu và xuất xứ sản phẩm khác.",
  book_categories:"Phân nhóm sách theo danh mục riêng, độc lập với thể loại."
};
function ErrorMessage({message,onClose}:{message:string;onClose?:()=>void}) {
  return message ? <div className="business-error"><AlertCircle size={16}/><span>{message}</span>{onClose && <button onClick={onClose} aria-label="Đóng"><X size={15}/></button>}</div> : null;
}
function Loading({label="Đang tải dữ liệu..."}:{label?:string}) { return <div className="business-loading"><LoaderCircle size={19} className="spin"/>{label}</div>; }
function Modal({title,children,onClose,wide=false}:{title:string;children:ReactNode;onClose:()=>void;wide?:boolean}) {
  return <div className="modal-backdrop" onMouseDown={e=>{if(e.target===e.currentTarget)onClose();}}><section className={"business-modal "+(wide?"business-modal-wide":"")} role="dialog" aria-modal="true" aria-label={title}><header className="modal-header"><h2>{title}</h2><button className="icon-button" onClick={onClose} aria-label="Đóng"><X size={19}/></button></header>{children}</section></div>;
}
function localToday():string { const now=new Date();const month=String(now.getMonth()+1).padStart(2,"0");const day=String(now.getDate()).padStart(2,"0");return now.getFullYear()+"-"+month+"-"+day; }
function money(value:Product["giaban"]):string {
  if(value===null||value===undefined||value==="")return "—";
  const n=Number(value);return Number.isFinite(n)?new Intl.NumberFormat("vi-VN",{maximumFractionDigits:2}).format(n):String(value);
}
function productImageUrl(product:Pick<Product,"masp"|"image_url">):string {
  return product.image_url?.trim()||"/assets/products/"+encodeURIComponent(product.masp)+".webp";
}
function handleProductImageError(event:SyntheticEvent<HTMLImageElement>):void {
  event.currentTarget.onerror=null;
  event.currentTarget.src="/assets/products/placeholder.svg";
}
type SortDirection = "asc" | "desc";
function compareSortValues(left:unknown,right:unknown):number {
  if(left===null||left===undefined||left==="")return right===null||right===undefined||right===""?0:1;
  if(right===null||right===undefined||right==="")return -1;
  const a=String(left),b=String(right);
  if(/^-?\d+(?:\.\d+)?$/.test(a)&&/^-?\d+(?:\.\d+)?$/.test(b))return Number(a)-Number(b);
  return new Intl.Collator("vi",{numeric:true,sensitivity:"base"}).compare(a,b);
}
function SortHeader({label,active,direction,onClick}:{label:string;active:boolean;direction:SortDirection;onClick:()=>void}) {
  return <button type="button" className="table-sort-button" onClick={onClick}>{label}<span aria-hidden="true">{active?(direction==="asc"?"↑":"↓"):"↕"}</span></button>;
}
type ProductSortKey = "masp"|"tensp"|"loai"|"dvt"|"gianhap"|"giaban"|"slton"|"vat"|"barcode";

export function CatalogPage({catalogType}:{catalogType:CatalogKey}) {
  const [items,setItems]=useState<CatalogItem[]>([]);
  const [permissions,setPermissions]=useState<CatalogResponse["permissions"]>({can_add:false,can_edit:false,can_delete:false});
  const [keyword,setKeyword]=usePersistentState("bookhub.pageState.catalogs."+catalogType+".keyword","");const [query,setQuery]=usePersistentState("bookhub.pageState.catalogs."+catalogType+".query","");
  const [loading,setLoading]=useState(true);const [error,setError]=useState("");
  const [editing,setEditing]=useState<CatalogItem|null>(null);const [adding,setAdding]=useState(false);const [codePreview,setCodePreview]=useState("");
  const [saving,setSaving]=useState(false);const [confirmDelete,setConfirmDelete]=useState<CatalogItem|null>(null);const [viewing,setViewing]=useState<CatalogItem|null>(null);
  const [sortKey,setSortKey]=usePersistentState<keyof CatalogItem>("bookhub.pageState.catalogs."+catalogType+".sortKey","code");const [sortDirection,setSortDirection]=usePersistentState<SortDirection>("bookhub.pageState.catalogs."+catalogType+".sortDirection","asc");
  const sortedItems=useMemo(()=>[...items].sort((a,b)=>compareSortValues(a[sortKey],b[sortKey])*(sortDirection==="asc"?1:-1)),[items,sortKey,sortDirection]);
  function toggleSort(key:keyof CatalogItem){if(sortKey===key)setSortDirection(value=>value==="asc"?"desc":"asc");else{setSortKey(key);setSortDirection("asc");}}
  const load=useCallback(async(term:string)=>{
    setLoading(true);setError("");
    try{const result=await apiRequest<CatalogResponse>("/api/v1/catalogs/"+catalogType+"?keyword="+encodeURIComponent(term));setItems(result.items);setPermissions(result.permissions);}
    catch(reason){setError(reason instanceof Error?reason.message:"Không thể tải danh mục.");}
    finally{setLoading(false);}
  },[catalogType]);
  useEffect(()=>{void load(query);},[load]);
  function search(e:FormEvent){e.preventDefault();const term=keyword.trim();setQuery(term);void load(term);}
  async function openAdd(){setError("");try{const result=await apiRequest<{code:string}>("/api/v1/catalogs/"+catalogType+"/next-code");setCodePreview(result.code);}catch(reason){setCodePreview("");setError(reason instanceof Error?reason.message:"Không thể tạo mã danh mục dự kiến.");}setAdding(true);}
  async function save(e:FormEvent<HTMLFormElement>){
    e.preventDefault();const form=new FormData(e.currentTarget);const name=String(form.get("name")||"").trim();const extra=String(form.get("extra")||"").trim()||null;
    if(!name){setError("Vui lòng nhập tên danh mục.");return;}
    setSaving(true);setError("");
    try{
      if(editing)await apiRequest("/api/v1/catalogs/"+catalogType+"/"+encodeURIComponent(editing.code),{method:"PUT",body:JSON.stringify({name,extra})});
      else await apiRequest("/api/v1/catalogs/"+catalogType,{method:"POST",body:JSON.stringify({name,extra})});
      setAdding(false);setEditing(null);await load(query);
    }catch(reason){setError(reason instanceof Error?reason.message:"Không thể lưu danh mục.");}
    finally{setSaving(false);}
  }
  async function remove(){
    if(!confirmDelete)return;setSaving(true);setError("");
    try{await apiRequest("/api/v1/catalogs/"+catalogType+"/"+encodeURIComponent(confirmDelete.code),{method:"DELETE"});setConfirmDelete(null);await load(query);}
    catch(reason){setError(reason instanceof Error?reason.message:"Không thể xóa danh mục.");}
    finally{setSaving(false);}
  }
  return <section className="business-page">
    <div className="business-toolbar"><p className="business-description">{descriptions[catalogType]}</p><div className="toolbar-actions">
      {permissions.can_add&&<button className="primary-button action-button" onClick={()=>void openAdd()}><Plus size={16}/>Thêm {labels[catalogType].toLowerCase()}</button>}
      <button className="secondary-button action-button" onClick={()=>void load(query)}><RefreshCw size={15}/>Làm mới</button>
    </div></div>
    <form className="search-bar" onSubmit={search}><div className="search-input-wrap"><Search size={17}/><input value={keyword} onChange={e=>setKeyword(e.target.value)} placeholder="Tìm theo mã, tên hoặc thông tin liên quan..."/></div><button className="secondary-button">Tìm kiếm</button><button className="text-button" type="button" onClick={()=>{setKeyword("");setQuery("");void load("");}}>Xóa tìm kiếm</button></form>
    <ErrorMessage message={error} onClose={()=>setError("")}/>
    <div className="table-card">{loading?<Loading/>:<div className="table-scroll"><table className="data-table catalog-list-table"><thead><tr><th><SortHeader label={codeLabels[catalogType]} active={sortKey==="code"} direction={sortDirection} onClick={()=>toggleSort("code")}/></th><th><SortHeader label={nameLabels[catalogType]} active={sortKey==="name"} direction={sortDirection} onClick={()=>toggleSort("name")}/></th>{extraLabels[catalogType]&&<th><SortHeader label={extraLabels[catalogType]} active={sortKey==="extra"} direction={sortDirection} onClick={()=>toggleSort("extra")}/></th>}</tr></thead><tbody>
      {sortedItems.map(item=><tr key={item.code} onClick={()=>setViewing(item)} className="interactive-row"><td className="code-cell">{item.code}</td><td><button className="table-link" onClick={event=>{event.stopPropagation();setViewing(item);}}>{item.name}</button></td>{extraLabels[catalogType]&&<td>{item.extra||"—"}</td>}</tr>)}
      {!items.length&&<tr><td colSpan={extraLabels[catalogType]?3:2} className="empty-cell">Không có dữ liệu phù hợp.</td></tr>}
    </tbody></table></div>}<footer className="table-footer">Tổng số: {items.length}</footer></div>
    {(adding||editing)&&<Modal title={adding?"Thêm "+labels[catalogType].toLowerCase():"Chỉnh sửa "+labels[catalogType].toLowerCase()} onClose={()=>{setAdding(false);setEditing(null);}}>
      <form className="business-form" onSubmit={save}>
        {(editing||adding)&&<label>{codeLabels[catalogType]}<input value={editing?.code||codePreview} readOnly placeholder="Mã do hệ thống tự tạo"/></label>}
        <label>{nameLabels[catalogType]}<input name="name" defaultValue={editing?.name||""} maxLength={100} required autoFocus/></label>
        {extraLabels[catalogType]&&<label>{extraLabels[catalogType]}<input name="extra" defaultValue={editing?.extra||""} maxLength={catalogType==="publishers"?255:100}/></label>}
        <div className="modal-actions"><button type="button" className="secondary-button" onClick={()=>{setAdding(false);setEditing(null);}}>Hủy</button><button className="primary-button" disabled={saving}>{saving?"Đang lưu...":"Lưu"}</button></div>
      </form>
    </Modal>}
    {viewing&&<Modal title={"Chi tiết "+labels[catalogType].toLowerCase()} onClose={()=>setViewing(null)}>
      <div className="detail-content"><div className="detail-grid">
        <div className="detail-field"><span>{codeLabels[catalogType]}</span><strong>{viewing.code}</strong></div>
        <div className="detail-field"><span>{nameLabels[catalogType]}</span><strong>{viewing.name}</strong></div>
        {extraLabels[catalogType]&&<div className="detail-field"><span>{extraLabels[catalogType]}</span><strong>{viewing.extra||"—"}</strong></div>}
      </div><div className="modal-actions">
        {permissions.can_edit&&<button className="secondary-button" onClick={()=>{setEditing(viewing);setViewing(null);}}><Pencil size={15}/>Chỉnh sửa</button>}
        {permissions.can_delete&&<button className="danger-button" onClick={()=>{setConfirmDelete(viewing);setViewing(null);}}><Trash2 size={15}/>Xóa mềm</button>}
        <button className="secondary-button" onClick={()=>setViewing(null)}>Đóng</button>
      </div></div>
    </Modal>}
    {confirmDelete&&<Modal title="Xác nhận xóa mềm" onClose={()=>setConfirmDelete(null)}><div className="confirm-content"><p>Bạn có chắc muốn xóa <strong>{confirmDelete.code} – {confirmDelete.name}</strong>?</p><p>Bản ghi sẽ được đánh dấu xóa mềm, không bị xóa vật lý khỏi cơ sở dữ liệu.</p><div className="modal-actions"><button className="secondary-button" onClick={()=>setConfirmDelete(null)}>Hủy</button><button className="danger-button" disabled={saving} onClick={()=>void remove()}>{saving?"Đang xử lý...":"Xóa mềm"}</button></div></div></Modal>}
  </section>;
}

function LookupChecks({label,items,selected,onChange}:{label:string;items:LookupItem[];selected:string[];onChange:(next:string[])=>void}) {
  const [filter,setFilter]=useState("");
  const filtered=items
    .filter(x=>(x.code+" "+x.name).toLocaleLowerCase().includes(filter.toLocaleLowerCase()))
    .sort((a,b)=>{
      const selectedOrder=Number(selected.includes(b.code))-Number(selected.includes(a.code));
      return selectedOrder||compareSortValues(a.code,b.code);
    });
  function toggle(code:string){
    onChange(selected.includes(code)?selected.filter(x=>x!==code):[...selected,code]);
    setFilter("");
  }
  return <div className="lookup-field"><div className="lookup-label">{label}</div><input className="lookup-search" value={filter} onChange={e=>setFilter(e.target.value)} placeholder={"Tìm "+label.toLowerCase()+"..."}/><div className="lookup-options">
    {filtered.map(item=><label className="lookup-option" key={item.code}><input type="checkbox" checked={selected.includes(item.code)} disabled={item.is_deleted&&!selected.includes(item.code)} onChange={()=>toggle(item.code)}/><span>{item.name}</span><small>{item.code}{item.is_deleted?" · Ngừng sử dụng (liên kết cũ)":""}</small></label>)}
    {!filtered.length&&<span className="muted-small">Không tìm thấy.</span>}
  </div></div>;
}

function LookupSelect({label,items,selected,onChange}:{label:string;items:LookupItem[];selected:string;onChange:(next:string)=>void}) {
  const [filter,setFilter]=useState("");
  const [open,setOpen]=useState(false);
  const optionsId=label==="Nhà xuất bản"?"publisher-options":"brand-options";
  const inputId=optionsId+"-input";
  const selectedItem=items.find(item=>item.code===selected);
  const filtered=items
    .filter(item=>(item.code+" "+item.name).toLocaleLowerCase().includes(filter.toLocaleLowerCase()))
    .sort((a,b)=>compareSortValues(a.code,b.code));

  function choose(code:string){
    onChange(code);
    setFilter("");
    setOpen(false);
  }

  return <div className={"lookup-combobox"+(open?" is-open":"")}>
    <label className="lookup-label" htmlFor={inputId}>{label}</label>
    <div className="lookup-combobox-control">
      <input
        id={inputId}
        className="lookup-search"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={open}
        aria-controls={optionsId}
        value={open?filter:(selectedItem?.name||"")}
        placeholder={"Tìm hoặc chọn "+label.toLowerCase()+"..."}
        onFocus={()=>{if(!open){setFilter("");setOpen(true);}}}
        onChange={event=>{setFilter(event.target.value);setOpen(true);}}
        onBlur={event=>{
          const nextFocus=event.relatedTarget as Node|null;
          if(!nextFocus||!event.currentTarget.parentElement?.contains(nextFocus))setOpen(false);
        }}
        onKeyDown={event=>{
          if(event.key==="Escape"){setOpen(false);event.currentTarget.blur();}
          else if(event.key==="Enter"&&open&&filtered.length){event.preventDefault();choose(filtered[0].code);}
        }}
      />
      {open&&<div className="lookup-options lookup-combobox-options" id={optionsId} role="listbox">
        {filtered.map(item=><button
          type="button"
          className="lookup-combobox-option"
          key={item.code}
          role="option"
          aria-selected={selected===item.code}
          onMouseDown={event=>event.preventDefault()}
          onClick={()=>choose(item.code)}
        >
          <span className="lookup-combobox-option-copy"><strong>{item.name}</strong><small>{item.code}{item.is_deleted?" · Ngừng sử dụng (liên kết cũ)":""}</small></span>
          {selected===item.code&&<span className="lookup-combobox-selected">Đang chọn</span>}
        </button>)}
        {!filtered.length&&<span className="muted-small">Không tìm thấy {label.toLowerCase()}.</span>}
      </div>}
    </div>
  </div>;
}

function ProductForm({product,permissions,onClose,onSaved}:{product:Product|null;permissions:ProductPermissions;onClose:()=>void;onSaved:()=>void}) {
  const isEdit=product!==null;
  const [lookups,setLookups]=useState<Record<string,LookupItem[]>>({publishers:[],authors:[],genres:[],brands:[],book_categories:[]});
  const [type,setType]=useState<"book"|"other">(product?.loai==="Sản phẩm khác"?"other":"book");
  const [publisher,setPublisher]=useState(product?.manxb||"");const [brand,setBrand]=useState(product?.math||"");
  const [authors,setAuthors]=useState(product?.selected_author_codes||[]);const [genres,setGenres]=useState(product?.selected_genre_codes||[]);
  const [bookCategory,setBookCategory]=useState(product?.madms||"");
  const [nextCode,setNextCode]=useState("");const [loading,setLoading]=useState(true);const [saving,setSaving]=useState(false);const [error,setError]=useState("");
  const [imageFile,setImageFile]=useState<File|null>(null);
  const [imageAssetPath,setImageAssetPath]=useState(
    product?.image_url?.startsWith("/assets/products/")?(product.image_url||""):""
  );
  const [imageAlt,setImageAlt]=useState(product?.tensp||"");
  const [imagePreview,setImagePreview]=useState<string|null>(product?productImageUrl(product):null);
  const [createdProductCode,setCreatedProductCode]=useState<string|null>(null);
  useEffect(()=>{
    if(!imageFile){
      setImagePreview(imageAssetPath.trim()||(product?productImageUrl(product):null));
      return;
    }
    const previewUrl=URL.createObjectURL(imageFile);
    setImagePreview(previewUrl);
    return()=>URL.revokeObjectURL(previewUrl);
  },[imageFile,imageAssetPath,product]);
  useEffect(()=>{
    let alive=true;
    async function init(){
      setLoading(true);
      try{
        const params=new URLSearchParams();
        if(product?.manxb)params.set("selected_publisher",product.manxb);
        if(product?.math)params.set("selected_brand",product.math);
        if(product?.madms)params.set("selected_book_category",product.madms);
        (product?.selected_author_codes||[]).forEach(x=>params.append("selected_author_codes",x));
        (product?.selected_genre_codes||[]).forEach(x=>params.append("selected_genre_codes",x));
        const [data,code]=await Promise.all([
          apiRequest<Record<string,LookupItem[]>>("/api/v1/products/lookups?"+params.toString()),
          product?Promise.resolve({code:product.masp}):apiRequest<{code:string}>("/api/v1/products/next-code")
        ]);
        if(alive){setLookups(data);setNextCode(code.code);}
      }catch(reason){if(alive)setError(reason instanceof Error?reason.message:"Không thể tải dữ liệu biểu mẫu.");}
      finally{if(alive)setLoading(false);}
    }
    void init();return()=>{alive=false;};
  },[product,isEdit]);
  async function submit(e:FormEvent<HTMLFormElement>){
    e.preventDefault();const form=new FormData(e.currentTarget);const val=(key:string)=>String(form.get(key)||"").trim();
    const name=val("tensp"),unit=val("dvt"),sale=val("giaban"),vat=val("vat");
    if(!name||!unit||!sale){setError("Vui lòng nhập tên sản phẩm, đơn vị tính và giá bán.");return;}
    if(type==="book"&&!publisher){setError("Vui lòng chọn nhà xuất bản.");return;}
    if(type==="other"&&!brand){setError("Vui lòng chọn thương hiệu.");return;}
    const year=val("namxb");
    const payload:ProductWrite={tensp:name,dvt:unit,giaban:sale,vat:vat||"0",barcode:val("barcode")||null,product_type:type,isbn:val("isbn")||null,namxb:year?Number(year):null,manxb:type==="book"?publisher:null,madms:type==="book"?bookCategory||null:null,authors:type==="book"?authors:[],genres:type==="book"?genres:[],ngaysx:type==="other"?(val("ngaysx")||null):null,math:type==="other"?brand:null,short_description:val("short_description")||null,description:val("description")||null,slug:val("slug")||null,show_online:form.get("show_online")==="on"};
    if(imageFile&&imageFile.size>5*1024*1024){setError("Ảnh sản phẩm không được vượt quá 5 MB.");return;}
    setSaving(true);setError("");
    try{
      let savedCode=createdProductCode||product?.masp||"";
      if(savedCode){
        await apiRequest("/api/v1/products/"+encodeURIComponent(savedCode),{method:"PUT",body:JSON.stringify(payload)});
      }else{
        const created=await apiRequest<{product_code:string}>("/api/v1/products",{method:"POST",body:JSON.stringify(payload)});
        savedCode=created.product_code;
        setCreatedProductCode(savedCode);
        setNextCode(savedCode);
      }
      if(imageFile){
        const imageData=new FormData();
        imageData.append("file",imageFile);
        imageData.append("alt",imageAlt.trim()||name);
        await apiRequest("/api/v1/products/"+encodeURIComponent(savedCode)+"/images",{method:"POST",body:imageData});
      }else if(imageAssetPath.trim()&&imageAssetPath.trim()!==product?.image_url){
        await apiRequest("/api/v1/products/"+encodeURIComponent(savedCode)+"/images/primary",{
          method:"PUT",
          body:JSON.stringify({image_url:imageAssetPath.trim(),alt:imageAlt.trim()||name})
        });
      }
      onSaved();
    }catch(reason){setError(reason instanceof Error?reason.message:"Không thể lưu sản phẩm hoặc ảnh.");}
    finally{setSaving(false);}
  }
  return <Modal title={isEdit?"Chỉnh sửa sản phẩm "+product.masp:"Thêm sản phẩm mới"} onClose={onClose} wide>
    {loading?<Loading label="Đang tải mã và dữ liệu tra cứu..."/>:<form className="business-form product-form" onSubmit={submit}>
      <ErrorMessage message={error}/>
      <div className="form-grid">
        <label>Mã sản phẩm<input value={createdProductCode||product?.masp||nextCode} readOnly/></label>
        <label>Loại sản phẩm<select value={type} disabled={isEdit} onChange={e=>setType(e.target.value as "book"|"other")}><option value="book">Sách</option><option value="other">Sản phẩm khác</option></select></label>
        <label className="span-2">Tên sản phẩm<input name="tensp" defaultValue={product?.tensp||""} maxLength={150} required/></label>
        <label>Mã vạch<input name="barcode" defaultValue={product?.barcode||""} maxLength={50}/></label>
        <label>Đơn vị tính<input name="dvt" defaultValue={product?.dvt||""} maxLength={30} required/></label>
        <label>Giá nhập (tự động)<input value={product?money(product.gianhap):"Được tính từ phiếu nhập"} readOnly/></label>
        <label>Giá bán<input name="giaban" type="number" min="0" step="0.01" defaultValue={product?.giaban??"0"} readOnly={!permissions.can_edit_sale_price} required/></label>
        <label>Số lượng tồn (tự động)<input value={product?.slton??"0"} readOnly/></label>
        <label>VAT (%)<input name="vat" type="number" min="0" max="100" step="0.01" defaultValue={product?.vat??"0"}/></label>
      </div>
      {type==="book"?<div className="subform-section"><h3>Thông tin sách</h3><div className="form-grid">
        <label>ISBN<input name="isbn" maxLength={20} defaultValue={product?.isbn||""}/></label>
        <label>Năm xuất bản<input name="namxb" type="number" min="0" max="9999" step="1" defaultValue={product?.namxb??""}/></label>
        <div className="span-2"><LookupSelect label="Nhà xuất bản" items={lookups.publishers||[]} selected={publisher} onChange={setPublisher}/></div>
        <div className="span-2"><LookupSelect label="Danh mục sách" items={lookups.book_categories||[]} selected={bookCategory} onChange={setBookCategory}/></div>
      </div><div className="lookup-grid"><LookupChecks label="Tác giả (có thể chọn nhiều)" items={lookups.authors||[]} selected={authors} onChange={setAuthors}/><LookupChecks label="Thể loại (có thể chọn nhiều)" items={lookups.genres||[]} selected={genres} onChange={setGenres}/></div></div>
      :<div className="subform-section"><h3>Thông tin sản phẩm khác</h3><div className="form-grid"><label>Ngày sản xuất<input name="ngaysx" type="date" defaultValue={product?.ngaysx?String(product.ngaysx).slice(0,10):localToday()}/></label><LookupSelect label="Thương hiệu" items={lookups.brands||[]} selected={brand} onChange={setBrand}/></div></div>}
      <div className="subform-section">
        <h3>Thông tin cửa hàng online</h3>
        <div className="form-grid">
          <label className="span-2">Đường dẫn thân thiện (Slug)<input name="slug" maxLength={180} defaultValue={product?.slug||""} placeholder="Ví dụ: one-piece-tap-1"/></label>
          <label className="span-2">Mô tả ngắn<textarea name="short_description" rows={3} maxLength={500} defaultValue={product?.short_description||""} placeholder="Mô tả ngắn hiển thị trên danh sách sản phẩm"/></label>
          <label className="span-2">Mô tả chi tiết<textarea name="description" rows={6} maxLength={50000} defaultValue={product?.description||""} placeholder="Nội dung giới thiệu chi tiết trên trang sản phẩm"/></label>
          <label className="product-online-toggle"><input type="checkbox" name="show_online" defaultChecked={product?.show_online??false}/> Hiển thị sản phẩm trên cửa hàng online</label>
        </div>
      </div>
      <div className="subform-section">
        <h3>Hình ảnh sản phẩm</h3>
        <div className="product-image-editor">
          <div className="product-image-preview">
            {imagePreview?<img src={imagePreview} alt={imageAlt||product?.tensp||"Ảnh sản phẩm"} onError={handleProductImageError}/>:<span>Chưa có ảnh sản phẩm</span>}
          </div>
          <div className="product-image-fields">
            <label>Đường dẫn ảnh trong assets<input value={imageAssetPath} maxLength={1000} onChange={event=>{setImageFile(null);setImageAssetPath(event.target.value);}} placeholder="/assets/products/SP001.webp"/></label>
            <small>Chép ảnh vào web/public/assets/products/, sau đó nhập đường dẫn bắt đầu bằng /assets/products/. Tệp phải có sẵn trong repository.</small>
            <label>Tải ảnh lên trực tiếp (tuỳ chọn)<input type="file" accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp" onChange={event=>{const file=event.currentTarget.files?.[0]||null;setImageFile(file);if(file)setImageAssetPath("");}}/></label>
            <label>Mô tả ảnh (ALT)<input value={imageAlt} maxLength={255} onChange={event=>setImageAlt(event.target.value)} placeholder="Mô tả ngắn về ảnh sản phẩm"/></label>
            <small>Ảnh tải lên hỗ trợ JPEG, PNG hoặc WebP, tối đa 5 MB. Ảnh tải lên hoặc đường dẫn assets đều được đặt làm ảnh đại diện.</small>
            {imageFile&&<button type="button" className="text-button" onClick={()=>{setImageFile(null);setImageAlt(product?.tensp||"");}}>Bỏ ảnh vừa chọn</button>}
          </div>
        </div>
      </div>
      <div className="modal-actions"><button type="button" className="secondary-button" onClick={onClose}>Hủy</button><button className="primary-button" disabled={saving}>{saving?"Đang lưu...":(isEdit||createdProductCode)?"Lưu thay đổi":"Thêm sản phẩm"}</button></div>
    </form>}
  </Modal>;
}

export function ProductsPage() {
  const [items,setItems]=useState<Product[]>([]);const [permissions,setPermissions]=useState<ProductPermissions>({can_add:false,can_edit:false,can_delete:false,can_edit_sale_price:false});
  const [keyword,setKeyword]=usePersistentState("bookhub.pageState.products.keyword","");const [query,setQuery]=usePersistentState("bookhub.pageState.products.query","");const [loading,setLoading]=useState(true);const [error,setError]=useState("");
  const [formOpen,setFormOpen]=useState(false);const [editing,setEditing]=useState<Product|null>(null);const [detail,setDetail]=useState<Product|null>(null);
  const [confirmDelete,setConfirmDelete]=useState<Product|null>(null);const [busy,setBusy]=useState(false);
  const [sortKey,setSortKey]=usePersistentState<ProductSortKey>("bookhub.pageState.products.sortKey","masp");const [sortDirection,setSortDirection]=usePersistentState<SortDirection>("bookhub.pageState.products.sortDirection","asc");
  const sortedProducts=useMemo(()=>[...items].sort((a,b)=>compareSortValues(a[sortKey],b[sortKey])*(sortDirection==="asc"?1:-1)),[items,sortKey,sortDirection]);
  function toggleSort(key:ProductSortKey){if(sortKey===key)setSortDirection(value=>value==="asc"?"desc":"asc");else{setSortKey(key);setSortDirection("asc");}}
  const load=useCallback(async(term:string)=>{
    setLoading(true);setError("");
    try{const [list,rights]=await Promise.all([apiRequest<{items:Product[]}>("/api/v1/products?keyword="+encodeURIComponent(term)),apiRequest<ProductPermissions>("/api/v1/products/permissions")]);setItems(list.items);setPermissions(rights);}
    catch(reason){setError(reason instanceof Error?reason.message:"Không thể tải sản phẩm.");}
    finally{setLoading(false);}
  },[]);
  useEffect(()=>{void load(query);},[load]);
  function search(e:FormEvent){e.preventDefault();const term=keyword.trim();setQuery(term);void load(term);}
  async function openDetail(code:string){
    setError("");try{const result=await apiRequest<{item:Product;permissions:ProductPermissions}>("/api/v1/products/"+encodeURIComponent(code));setDetail(result.item);setPermissions(result.permissions);}
    catch(reason){setError(reason instanceof Error?reason.message:"Không thể tải chi tiết sản phẩm.");}
  }
  async function openEdit(code:string){
    setError("");try{const result=await apiRequest<{item:Product;permissions:ProductPermissions}>("/api/v1/products/"+encodeURIComponent(code)+"/edit");setEditing(result.item);setFormOpen(true);setDetail(null);setPermissions(result.permissions);}
    catch(reason){setError(reason instanceof Error?reason.message:"Không thể tải sản phẩm để sửa.");}
  }
  async function remove(){
    if(!confirmDelete)return;setBusy(true);setError("");
    try{await apiRequest("/api/v1/products/"+encodeURIComponent(confirmDelete.masp),{method:"DELETE"});setConfirmDelete(null);setDetail(null);await load(query);}
    catch(reason){setError(reason instanceof Error?reason.message:"Không thể xóa sản phẩm.");}
    finally{setBusy(false);}
  }
  return <section className="business-page">
    <div className="business-toolbar"><p className="business-description">Tra cứu, thêm mới, xem chi tiết và chỉnh sửa sách hoặc sản phẩm khác.</p><div className="toolbar-actions">
      {permissions.can_add&&<button className="primary-button action-button" onClick={()=>{setEditing(null);setFormOpen(true);}}><Plus size={16}/>Thêm sản phẩm</button>}
      <button className="secondary-button action-button" onClick={()=>void load(query)}><RefreshCw size={15}/>Làm mới</button>
    </div></div>
    <form className="search-bar" onSubmit={search}><div className="search-input-wrap"><Search size={17}/><input value={keyword} onChange={e=>setKeyword(e.target.value)} placeholder="Tìm theo mã, mã vạch, tên, ISBN, tác giả, thể loại, NXB hoặc thương hiệu..."/></div><button className="secondary-button">Tìm kiếm</button><button className="text-button" type="button" onClick={()=>{setKeyword("");setQuery("");void load("");}}>Xóa tìm kiếm</button></form>
    <ErrorMessage message={error} onClose={()=>setError("")}/>
    <div className="table-card">{loading?<Loading/>:<div className="table-scroll"><table className="data-table product-table"><thead><tr><th>Ảnh</th><th><SortHeader label="Mã sản phẩm" active={sortKey==="masp"} direction={sortDirection} onClick={()=>toggleSort("masp")}/></th><th><SortHeader label="Tên sản phẩm" active={sortKey==="tensp"} direction={sortDirection} onClick={()=>toggleSort("tensp")}/></th><th><SortHeader label="Loại sản phẩm" active={sortKey==="loai"} direction={sortDirection} onClick={()=>toggleSort("loai")}/></th><th><SortHeader label="Đơn vị tính" active={sortKey==="dvt"} direction={sortDirection} onClick={()=>toggleSort("dvt")}/></th><th className="number-cell"><SortHeader label="Giá nhập" active={sortKey==="gianhap"} direction={sortDirection} onClick={()=>toggleSort("gianhap")}/></th><th className="number-cell"><SortHeader label="Giá bán" active={sortKey==="giaban"} direction={sortDirection} onClick={()=>toggleSort("giaban")}/></th><th className="number-cell"><SortHeader label="Số lượng tồn" active={sortKey==="slton"} direction={sortDirection} onClick={()=>toggleSort("slton")}/></th><th className="number-cell"><SortHeader label="VAT (%)" active={sortKey==="vat"} direction={sortDirection} onClick={()=>toggleSort("vat")}/></th><th><SortHeader label="Mã vạch" active={sortKey==="barcode"} direction={sortDirection} onClick={()=>toggleSort("barcode")}/></th></tr></thead><tbody>
      {sortedProducts.map(item=><tr key={item.masp} onClick={()=>void openDetail(item.masp)} className="interactive-row"><td><img className="product-list-image" src={productImageUrl(item)} alt={item.tensp} loading="lazy" onError={handleProductImageError}/></td><td className="code-cell">{item.masp}</td><td className="product-name-cell"><button className="table-link" onClick={event=>{event.stopPropagation();void openDetail(item.masp);}}>{item.tensp}</button>{item.short_description&&<small className="product-short-description">{item.short_description}</small>}<small className="product-visibility-status">{item.show_online?"Đang hiển thị online":"Đang ẩn khỏi cửa hàng"}</small></td><td>{item.loai}</td><td>{item.dvt}</td><td className="number-cell">{money(item.gianhap)}</td><td className="number-cell">{money(item.giaban)}</td><td className="number-cell">{item.slton}</td><td className="number-cell">{money(item.vat)}</td><td>{item.barcode||"—"}</td></tr>)}
      {!items.length&&<tr><td colSpan={10} className="empty-cell">Không có sản phẩm phù hợp.</td></tr>}
    </tbody></table></div>}<footer className="table-footer">Tổng số sản phẩm: {items.length}</footer></div>
    {formOpen&&<ProductForm product={editing} permissions={permissions} onClose={()=>{setFormOpen(false);setEditing(null);}} onSaved={()=>{setFormOpen(false);setEditing(null);void load(query);}}/>}
    {detail&&<Modal title="Chi tiết sản phẩm" onClose={()=>setDetail(null)} wide><div className="detail-content"><div className="product-detail-picture"><img src={productImageUrl(detail)} alt={detail.tensp} onError={handleProductImageError}/></div><div className="detail-grid">
      {([["Mã sản phẩm",detail.masp],["Tên sản phẩm",detail.tensp],["Loại sản phẩm",detail.loai],["Mã vạch",detail.barcode||"—"],["Đơn vị tính",detail.dvt],["Giá nhập",money(detail.gianhap)],["Giá bán",money(detail.giaban)],["Số lượng tồn",String(detail.slton)],["VAT (%)",money(detail.vat)]] as string[][]).concat(detail.loai==="Sách"?[["ISBN",detail.isbn||"—"],["Năm xuất bản",String(detail.namxb??"—")],["Nhà xuất bản",detail.ten_nxb||"—"],["Tác giả",(detail.authors||[]).join(", ")||"—"],["Thể loại",(detail.genres||[]).join(", ")||"—"]]:[["Ngày sản xuất",detail.ngaysx?String(detail.ngaysx).slice(0,10):"—"],["Thương hiệu",detail.brand_name||"—"],["Xuất xứ",detail.brand_origin||"—"]]).concat([["Slug",detail.slug||"—"],["Mô tả ngắn",detail.short_description||"—"],["Mô tả chi tiết",detail.description||"—"],["Hiển thị online",detail.show_online?"Có":"Không"],["Cập nhật web",detail.web_updated_at?String(detail.web_updated_at).slice(0,19):"—"]]).map(([label,value])=><div className="detail-field" key={label}><span>{label}</span><strong>{value}</strong></div>)}
    </div><div className="modal-actions">{permissions.can_edit&&<button className="secondary-button" onClick={()=>void openEdit(detail.masp)}><Pencil size={15}/>Chỉnh sửa</button>}{permissions.can_delete&&<button className="danger-button" onClick={()=>setConfirmDelete(detail)}><Trash2 size={15}/>Xóa sản phẩm</button>}<button className="secondary-button" onClick={()=>setDetail(null)}>Đóng</button></div></div></Modal>}
    {confirmDelete&&<Modal title="Xác nhận xóa sản phẩm" onClose={()=>setConfirmDelete(null)}><div className="confirm-content"><p>Bạn có chắc muốn xóa <strong>{confirmDelete.masp} – {confirmDelete.tensp}</strong>?</p><p>Sản phẩm sẽ được đánh dấu xóa mềm. Nếu sản phẩm còn tồn kho, SQL Server sẽ từ chối thao tác.</p><div className="modal-actions"><button className="secondary-button" onClick={()=>setConfirmDelete(null)}>Hủy</button><button className="danger-button" disabled={busy} onClick={()=>void remove()}>{busy?"Đang xử lý...":"Xóa sản phẩm"}</button></div></div></Modal>}
  </section>;
}
