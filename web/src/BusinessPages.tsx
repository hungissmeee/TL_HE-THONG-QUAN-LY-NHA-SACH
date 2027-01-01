import { MoneyInput } from "./MoneyInput";
import { vietnamIso } from "./vietnamDates";
import { Pagination, usePagedRows } from "./Pagination";
import { matchesTags, ProductTagFilters, type ProductTags } from "./ProductTagFilters";
import { Description, descriptionExcerpt } from "./Description";
import { ProductRecovery, productFileKey, startProduct, useProductDraft, type Parked, type ProductDraft } from "./ProductRecovery";
import { DescriptionEditor } from "./DescriptionEditor";
import { FormEvent, useCallback, useEffect, useMemo, useRef, useState, type ChangeEvent, type ReactNode, type SyntheticEvent } from "react";
import { AlertCircle, FileClock, LoaderCircle, Pencil, Plus, RefreshCw, Search, Trash2, Tags, X } from "lucide-react";
import { ModalBackdrop } from "./ModalDialog";
import { apiRequest } from "./api";
import { imageSource, refreshCovers, useProductImageRevision } from "./productImages";
import { useLatestRequest } from "./useLatestRequest";
import { usePersistentState } from "./usePersistentState";
import { ProductCodeField } from "./ProductCodeField";
import { ShopLabels } from "./ShopLabels";
import { JoinScanner } from "./ScanLink";

type CatalogKey = "authors" | "genres" | "publishers" | "brands" | "book_categories";
type CatalogItem = { code: string; name: string; extra: string | null };
type CatalogResponse = { items: CatalogItem[]; permissions: { can_add: boolean; can_edit: boolean; can_delete: boolean } };
type LookupItem = { code: string; name: string; is_deleted: boolean };
const measurementFields = [
  { name: "weight_g", label: "Khối lượng (g)", max: 19999 },
  { name: "length_mm", label: "Chiều dài (mm)", max: 2000 },
  { name: "width_mm", label: "Chiều rộng (mm)", max: 2000 },
  { name: "height_mm", label: "Chiều cao (mm)", max: 2000 },
] as const;
type Packing = Record<typeof measurementFields[number]["name"], number | null>;
export type Product = {
  categories?: string[]; publisher?: string | null; brand?: string | null;
  makm?: string | null; offer_price?: number | null; offer_scope?: "flash" | "direct" | null;
  offer_remaining_ms?: number;
  packing?: Packing | null;
  masp: string; tensp: string; loai: string; dvt: string;
  gianhap: number | string | null; giaban: number | string | null; slton: number;
  vat: number | string | null; barcode: string | null; image_url?: string | null;
  isbn?: string | null; namxb?: number | null; manxb?: string | null;
  ngaysx?: string | null; math?: string | null;
  authors?: string[]; genres?: string[];
  selected_author_codes?: string[]; selected_genre_codes?: string[]; selected_book_category_codes?: string[];
  ten_nxb?: string; brand_name?: string; brand_origin?: string;
  url?: string | null;
  description?: string | null;
  show_online?: boolean; web_updated_at?: string | null;
  images?: ProductImage[];
};

function productSize(packing: Product["packing"]) {
  const sides = [packing?.length_mm, packing?.width_mm, packing?.height_mm];
  return sides.every(side => side == null) ? "Mặc định" : sides.map(side => side ?? "—").join(" × ");
}

type ProductImage = {image_id:number;image_url:string;alt:string;sort_order:number;is_primary:boolean;created_at?:string};
export type PendingFileImage = {key:string;file:File;alt:string};
type PendingFilePreview = PendingFileImage & {preview:string};
export type PendingAssetImage = {key:string;image_url:string;alt:string};
export type ProductPermissions = { can_add: boolean; can_edit: boolean; can_delete: boolean; can_edit_sale_price: boolean };
export type ProductWrite = {
  packing?: Packing;
  tensp: string; dvt: string; giaban: string; vat: string; barcode: string | null;
  product_type: "book" | "other"; isbn: string | null; namxb: number | null;
  manxb: string | null; book_categories: string[]; authors: string[]; genres: string[];
  ngaysx: string | null; math: string | null;
  description: string | null;
  show_online: boolean;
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
  return message ? <div className="business-error" role="alert"><AlertCircle size={16}/><span>{message}</span>{onClose && <button type="button" onClick={onClose} aria-label="Đóng"><X size={15}/></button>}</div> : null;
}
function Loading({label="Đang tải dữ liệu..."}:{label?:string}) { return <div className="business-loading"><LoaderCircle size={19} className="spin"/>{label}</div>; }
function Modal({title,children,onClose,wide=false}:{title:string;children:ReactNode;onClose:()=>void;wide?:boolean}) {
  return <ModalBackdrop onDismiss={onClose}><section className={"business-modal "+(wide?"business-modal-wide":"")} role="dialog" aria-modal="true" aria-label={title}><header className="modal-header"><h2>{title}</h2><button className="icon-button" onClick={onClose} aria-label="Đóng"><X size={19}/></button></header>{children}</section></ModalBackdrop>;
}
function money(value:Product["giaban"]):string {
  if(value===null||value===undefined||value==="")return "—";
  const n=Number(value);return Number.isFinite(n)?new Intl.NumberFormat("vi-VN",{maximumFractionDigits:2}).format(n):String(value);
}
function productUrlPreview(name:string,code:string){
  code=code.trim();
  if(!code)return "";
  const slug=name.trim().toLocaleLowerCase("vi").replace(/đ/g,"d").normalize("NFKD").replace(/\p{M}/gu,"").replace(/[^a-z0-9]+/g,"-").replace(/^-+|-+$/g,"").slice(0,140).replace(/-+$/g,"")||"san-pham";
  const suffix=/^SP[0-9]{1,18}$/i.test(code)
    ?code.toLowerCase()
    :"~"+Array.from(new TextEncoder().encode(code),byte=>byte.toString(16).padStart(2,"0")).join("");
  return "/products/"+slug+"-"+suffix;
}
function productImageUrl(product:Pick<Product,"masp"|"image_url">):string {
  return product.image_url?.trim()||"/assets/products/"+encodeURIComponent(product.masp)+".webp";
}
function handleProductImageError(event:SyntheticEvent<HTMLImageElement>):void {
  const fallback=new URL("/assets/products/placeholder.svg",document.baseURI).href;
  if(event.currentTarget.src!==fallback)event.currentTarget.src=fallback;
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
const productColumns = [
  ["masp","Mã sản phẩm"], ["tensp","Tên sản phẩm"], ["loai","Loại sản phẩm"], ["dvt","Đơn vị tính"],
  ["gianhap","Giá nhập"], ["giaban","Giá bán"], ["slton","Số lượng tồn"], ["vat","VAT (%)"], ["barcode","Mã vạch"], ["makm","MAKM"],
] as const;
type ProductSortKey = typeof productColumns[number][0];

export function CatalogPage({catalogType}:{catalogType:CatalogKey}) {
  const [items,setItems]=useState<CatalogItem[]>([]);
  const [permissions,setPermissions]=useState<CatalogResponse["permissions"]>({can_add:false,can_edit:false,can_delete:false});
  const [keyword,setKeyword]=usePersistentState("bookhub.pageState.catalogs."+catalogType+".keyword","");const [query,setQuery]=usePersistentState("bookhub.pageState.catalogs."+catalogType+".query","");
  const [loading,setLoading]=useState(true);const [error,setError]=useState("");const [notice,setNotice]=useState("");
  const [editing,setEditing]=useState<CatalogItem|null>(null);const [adding,setAdding]=useState(false);const [codePreview,setCodePreview]=useState("");
  const [saving,setSaving]=useState(false);const [confirmDelete,setConfirmDelete]=useState<CatalogItem|null>(null);const [viewing,setViewing]=useState<CatalogItem|null>(null);
  const [sortKey,setSortKey]=usePersistentState<keyof CatalogItem>("bookhub.pageState.catalogs."+catalogType+".sortKey","code");const [sortDirection,setSortDirection]=usePersistentState<SortDirection>("bookhub.pageState.catalogs."+catalogType+".sortDirection","asc");
  const sortedItems=useMemo(()=>[...items].sort((a,b)=>compareSortValues(a[sortKey],b[sortKey])*(sortDirection==="asc"?1:-1)),[items,sortKey,sortDirection]);
  const pages = usePagedRows(sortedItems, [query,sortKey,sortDirection]);
  function toggleSort(key:keyof CatalogItem){if(sortKey===key)setSortDirection(value=>value==="asc"?"desc":"asc");else{setSortKey(key);setSortDirection("asc");}}
  const beginRequest=useLatestRequest();
  const load=useCallback(async(term:string)=>{
    const signal=beginRequest();
    setLoading(true);setError("");
    try{
      const result=await apiRequest<CatalogResponse>("/api/v1/catalogs/"+catalogType+"?keyword="+encodeURIComponent(term),{signal});
      if(signal.aborted)return;
      setItems(result.items);
      setPermissions(result.permissions);
    }catch(reason){
      if(!signal.aborted)setError(reason instanceof Error?reason.message:"Không thể tải danh mục.");
    }finally{
      if(!signal.aborted)setLoading(false);
    }
  },[catalogType,beginRequest]);
  useEffect(()=>{void load(query);},[load]);
  function search(e:FormEvent){e.preventDefault();const term=keyword.trim();setQuery(term);void load(term);}
  async function openAdd(){setError("");try{const result=await apiRequest<{code:string}>("/api/v1/catalogs/"+catalogType+"/next-code");setCodePreview(result.code);}catch(reason){setCodePreview("");setError(reason instanceof Error?reason.message:"Không thể tạo mã danh mục dự kiến.");}setAdding(true);}
  async function save(e:FormEvent<HTMLFormElement>){
    e.preventDefault();const form=new FormData(e.currentTarget);const name=String(form.get("name")||"").trim();const extra=String(form.get("extra")||"").trim()||null;
    if(!name){setError("Vui lòng nhập tên danh mục.");return;}
    setSaving(true);setError("");setNotice("");
    try{
      if(editing)await apiRequest("/api/v1/catalogs/"+catalogType+"/"+encodeURIComponent(editing.code),{method:"PUT",body:JSON.stringify({name,extra})});
      else await apiRequest("/api/v1/catalogs/"+catalogType,{method:"POST",body:JSON.stringify({name,extra})});
      setNotice((editing?"Đã cập nhật ":"Đã thêm ")+labels[catalogType].toLowerCase()+" "+name+".");
      setAdding(false);setEditing(null);await load(query);
    }catch(reason){setError(reason instanceof Error?reason.message:"Không thể lưu danh mục.");}
    finally{setSaving(false);}
  }
  async function remove(){
    if(!confirmDelete)return;setSaving(true);setError("");setNotice("");
    try{await apiRequest("/api/v1/catalogs/"+catalogType+"/"+encodeURIComponent(confirmDelete.code),{method:"DELETE"});setNotice("Đã xóa mềm "+labels[catalogType].toLowerCase()+" "+confirmDelete.code+" – "+confirmDelete.name+".");setConfirmDelete(null);await load(query);}
    catch(reason){setError(reason instanceof Error?reason.message:"Không thể xóa danh mục.");}
    finally{setSaving(false);}
  }
  return <section className="business-page">
    <div className="business-toolbar"><p className="business-description">{descriptions[catalogType]}</p><div className="toolbar-actions">
      {permissions.can_add&&<button className="primary-button action-button" onClick={()=>void openAdd()}><Plus size={16}/>Thêm {labels[catalogType].toLowerCase()}</button>}
      <button className="secondary-button action-button" onClick={()=>void load(query)}><RefreshCw size={15}/>Làm mới</button>
    </div></div>
    <form className="search-bar" onSubmit={search}><div className="search-input-wrap"><Search size={17}/><input maxLength={200} value={keyword} onChange={e=>setKeyword(e.target.value)} placeholder="Tìm theo mã, tên hoặc thông tin liên quan..."/></div><button className="secondary-button">Tìm kiếm</button><button className="text-button" type="button" onClick={()=>{setKeyword("");setQuery("");void load("");}}>Xóa tìm kiếm</button></form>
    <ErrorMessage message={error} onClose={()=>setError("")}/>
    {notice&&<div className="inline-notice" role="status">{notice}<button type="button" onClick={()=>setNotice("")} aria-label="Đóng thông báo"><X size={14}/></button></div>}
    <div className="table-card"><Pagination {...pages.pagination}>{loading?<Loading/>:<div className="table-scroll"><table className="data-table catalog-list-table"><thead><tr><th><SortHeader label={codeLabels[catalogType]} active={sortKey==="code"} direction={sortDirection} onClick={()=>toggleSort("code")}/></th><th><SortHeader label={nameLabels[catalogType]} active={sortKey==="name"} direction={sortDirection} onClick={()=>toggleSort("name")}/></th>{extraLabels[catalogType]&&<th><SortHeader label={extraLabels[catalogType]} active={sortKey==="extra"} direction={sortDirection} onClick={()=>toggleSort("extra")}/></th>}</tr></thead><tbody>
      {pages.visible.map(item=><tr key={item.code} onClick={()=>setViewing(item)} className="interactive-row"><td className="code-cell">{item.code}</td><td><button className="table-link" onClick={event=>{event.stopPropagation();setViewing(item);}}>{item.name}</button></td>{extraLabels[catalogType]&&<td>{item.extra||"—"}</td>}</tr>)}
      {!items.length&&<tr><td colSpan={extraLabels[catalogType]?3:2} className="empty-cell">Không có dữ liệu phù hợp.</td></tr>}
    </tbody></table></div>}</Pagination><footer className="table-footer">Tổng số: {items.length}</footer></div>
    {(adding||editing)&&<Modal title={adding?"Thêm "+labels[catalogType].toLowerCase():"Chỉnh sửa "+labels[catalogType].toLowerCase()} onClose={()=>{setAdding(false);setEditing(null);}}>
      <ErrorMessage message={error} onClose={()=>setError("")}/>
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
    {confirmDelete&&<Modal title="Xác nhận xóa mềm" onClose={()=>setConfirmDelete(null)}><div className="confirm-content"><ErrorMessage message={error} onClose={()=>setError("")}/><p>Bạn có chắc muốn xóa <strong>{confirmDelete.code} – {confirmDelete.name}</strong>?</p><p>Bản ghi sẽ được đánh dấu xóa mềm, không bị xóa vật lý khỏi cơ sở dữ liệu.</p><div className="modal-actions"><button className="secondary-button" onClick={()=>setConfirmDelete(null)}>Hủy</button><button className="danger-button" disabled={saving} onClick={()=>void remove()}>{saving?"Đang xử lý...":"Xóa mềm"}</button></div></div></Modal>}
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

function ProductForm({username,draft,permissions,onClose,onSaved,imageVersion}:{
  imageVersion:string;
  username:string; draft:ProductDraft; permissions:ProductPermissions;
  onClose:(parked:Parked)=>void; onSaved:(message:string)=>void;
}) {
  const {item:product,contents:restored}=draft;
  const fields=restored?.fields;
  const [salePrice,setSalePrice]=useState(String((permissions.can_edit_sale_price?fields?.giaban:undefined)??product?.giaban??"0"));
  const isEdit=product!==null;
  const savedPacking = useRef(product?.packing);
  const [lookups,setLookups]=useState<Record<string,LookupItem[]>>({publishers:[],authors:[],genres:[],brands:[],book_categories:[]});
  const [type,setType]=useState<"book"|"other">(restored?.type??(product?.loai==="Sản phẩm khác"?"other":"book"));
  const [publisher,setPublisher]=useState(restored?.publisher??product?.manxb??"");const [brand,setBrand]=useState(restored?.brand??product?.math??"");
  const [authors,setAuthors]=useState(restored?.authors??product?.selected_author_codes??[]);const [genres,setGenres]=useState(restored?.genres??product?.selected_genre_codes??[]);
  const [bookCategories,setBookCategories]=useState(restored?.bookCategories??product?.selected_book_category_codes??[]);
  const [nextCode,setNextCode]=useState("");const [productName,setProductName]=useState(fields?.tensp??product?.tensp??"");const [loading,setLoading]=useState(true);const [saving,setSaving]=useState(false);const [error,setError]=useState("");
  const [images,setImages]=useState<ProductImage[]>([]);
  const [maxImages,setMaxImages]=useState(20);
  const [removedImageIds,setRemovedImageIds]=useState<number[]>(restored?.removedImageIds??[]);
  const [pendingFiles,setPendingFiles]=useState<PendingFileImage[]>(draft.pendingFiles??[]);
  const [assetPathInput,setAssetPathInput]=useState(restored?.assetPathInput??"");
  const [pendingAssets,setPendingAssets]=useState<PendingAssetImage[]>(restored?.pendingAssets??[]);
  const [primaryImageId,setPrimaryImageId]=useState<number|null>(restored?.primaryImageId??null);
  const [primaryPendingKey,setPrimaryPendingKey]=useState<string|null>(pendingFiles.find(f=>f.key===restored?.primaryPendingKey)?.key??null);
  const [primaryAssetKey,setPrimaryAssetKey]=useState<string|null>(restored?.primaryAssetKey??null);
  const [createdProductCode,setCreatedProductCode]=useState<string|null>(null);
  const [closing,setClosing]=useState(false);
  const recovery=useProductDraft(username,draft,{
    type,publisher,brand,authors,genres,bookCategories,removedImageIds,assetPathInput,pendingAssets,
    primaryImageId,primaryPendingKey,primaryAssetKey
  },pendingFiles,saving||closing);
  const visibleImages=images.filter(image=>!removedImageIds.includes(image.image_id));
  const previewUrl=productName.trim()?productUrlPreview(productName,createdProductCode||product?.masp||nextCode):"";
  const [pendingFilePreviews,setPendingFilePreviews]=useState<PendingFilePreview[]>([]);
  useEffect(()=>{
    const previews=pendingFiles.map(item=>({...item,preview:URL.createObjectURL(item.file)}));
    setPendingFilePreviews(previews);
    return()=>previews.forEach(item=>URL.revokeObjectURL(item.preview));
  },[pendingFiles]);
  useEffect(()=>{
    let alive=true;
    async function init(){
      setLoading(true);
      try{
        const params=new URLSearchParams();
        if(publisher)params.set("selected_publisher",publisher);
        if(brand)params.set("selected_brand",brand);
        bookCategories.forEach(x=>params.append("selected_book_categories",x));
        authors.forEach(x=>params.append("selected_author_codes",x));
        genres.forEach(x=>params.append("selected_genre_codes",x));
        const [data,code,imageResult]=await Promise.all([
          apiRequest<Record<string,LookupItem[]>>("/api/v1/products/lookups?"+params.toString()),
          product?Promise.resolve({code:product.masp}):apiRequest<{code:string}>("/api/v1/products/next-code"),
          product?apiRequest<{items:ProductImage[];max_images:number}>("/api/v1/products/"+encodeURIComponent(product.masp)+"/images"):Promise.resolve({items:[],max_images:20}),
        ]);
        if(alive){
          setLookups(data);setNextCode(code.code);setImages(imageResult.items);setMaxImages(imageResult.max_images);
          const kept=imageResult.items.filter(image=>!removedImageIds.includes(image.image_id));
          if(!primaryPendingKey && !primaryAssetKey && !kept.some(image=>image.image_id===primaryImageId))
            setPrimaryImageId(kept.find(image=>image.is_primary)?.image_id??kept[0]?.image_id??null);
          setRemovedImageIds(ids=>ids.filter(id=>imageResult.items.some(image=>image.image_id===id)));
        }
      }catch(reason){if(alive)setError(reason instanceof Error?reason.message:"Không thể tải dữ liệu biểu mẫu.");}
      finally{if(alive)setLoading(false);}
    }
    void init();return()=>{alive=false;};
  },[product,isEdit]);

  function choosePendingPrimary(key:string){
    setPrimaryImageId(null);setPrimaryAssetKey(null);setPrimaryPendingKey(key);
  }
  function chooseAssetPrimary(key:string){
    setPrimaryImageId(null);setPrimaryPendingKey(null);setPrimaryAssetKey(key);
  }
  function chooseExistingPrimary(id:number){
    setPrimaryImageId(id);setPrimaryPendingKey(null);setPrimaryAssetKey(null);
  }
  function removeExistingImage(id:number){
    setRemovedImageIds(old=>old.includes(id)?old:[...old,id]);
    if(primaryImageId===id){
      const next=visibleImages.find(image=>image.image_id!==id);
      if(next)chooseExistingPrimary(next.image_id);
      else if(pendingFiles.length)choosePendingPrimary(pendingFiles[0].key);
      else if(pendingAssets.length)chooseAssetPrimary(pendingAssets[0].key);
      else setPrimaryImageId(null);
    }
  }
  function removePendingFile(key:string){
    const nextFiles=pendingFiles.filter(item=>item.key!==key);
    setPendingFiles(nextFiles);
    if(primaryPendingKey===key){
      if(nextFiles.length)choosePendingPrimary(nextFiles[0].key);
      else if(pendingAssets.length)chooseAssetPrimary(pendingAssets[0].key);
      else if(visibleImages.length)chooseExistingPrimary(visibleImages[0].image_id);
      else setPrimaryPendingKey(null);
    }
  }
  function removePendingAsset(key:string){
    const nextAssets=pendingAssets.filter(item=>item.key!==key);
    setPendingAssets(nextAssets);
    if(primaryAssetKey===key){
      if(pendingFiles.length)choosePendingPrimary(pendingFiles[0].key);
      else if(nextAssets.length)chooseAssetPrimary(nextAssets[0].key);
      else if(visibleImages.length)chooseExistingPrimary(visibleImages[0].image_id);
      else setPrimaryAssetKey(null);
    }
  }
  function addFiles(event:ChangeEvent<HTMLInputElement>){
    const chosen=Array.from(event.currentTarget.files||[]);
    event.currentTarget.value="";
    if(!chosen.length)return;
    const invalid=chosen.find(file=>file.size>5*1024*1024);
    if(invalid){setError("Mỗi ảnh sản phẩm không được vượt quá 5 MB.");return;}
    if(visibleImages.length+pendingFiles.length+pendingAssets.length+chosen.length>maxImages){
      setError("Mỗi sản phẩm được quản lý tối đa "+maxImages+" ảnh.");return;
    }
    setError("");
    const additions=chosen.map(file=>({
      key:productFileKey(),
      file,alt:product?.tensp||file.name.replace(/\.[^.]+$/,"").slice(0,255),
    }));
    setPendingFiles(old=>[...old,...additions]);
    if(primaryImageId===null&&primaryPendingKey===null&&primaryAssetKey===null&&visibleImages.length===0&&pendingFiles.length===0&&pendingAssets.length===0)
      choosePendingPrimary(additions[0].key);
  }
  function addAssetPath(){
    const imageUrl=assetPathInput.trim();
    if(!imageUrl)return;
    if(!/^\/assets\/products\/[A-Za-z0-9][A-Za-z0-9._-]*\.(?:jpe?g|png|webp)$/i.test(imageUrl)){
      setError("Đường dẫn phải thuộc /assets/products/ và dùng JPEG, PNG hoặc WebP.");return;
    }
    if(visibleImages.length+pendingFiles.length+pendingAssets.length+1>maxImages){
      setError("Mỗi sản phẩm được quản lý tối đa "+maxImages+" ảnh.");return;
    }
    const key=imageUrl+":"+Date.now();
    const addition={key,image_url:imageUrl,alt:product?.tensp||""};
    setPendingAssets(old=>[...old,addition]);
    setAssetPathInput("");setError("");
    if(primaryImageId===null&&primaryPendingKey===null&&primaryAssetKey===null&&visibleImages.length===0&&pendingFiles.length===0&&pendingAssets.length===0)
      chooseAssetPrimary(key);
  }

  async function refreshImages(productCode:string){
    const result=await apiRequest<{items:ProductImage[];max_images:number}>(
      "/api/v1/products/"+encodeURIComponent(productCode)+"/images"
    );
    setImages(result.items);setMaxImages(result.max_images);setRemovedImageIds([]);
    setPrimaryImageId(result.items.find(image=>image.is_primary)?.image_id??result.items[0]?.image_id??null);
  }

  async function submit(e:FormEvent<HTMLFormElement>){
    e.preventDefault();if(saving||closing)return;
    const form=new FormData(e.currentTarget);const val=(key:string)=>String(form.get(key)||"").trim();
    const name=val("tensp"),unit=val("dvt"),sale=val("giaban"),vat=val("vat");
    if(!name||!unit||!sale){setError("Vui lòng nhập tên sản phẩm, đơn vị tính và giá bán.");return;}
    if(type==="book"&&!publisher){setError("Vui lòng chọn nhà xuất bản.");return;}
    if(type==="other"&&!brand){setError("Vui lòng chọn thương hiệu.");return;}
    const year=val("namxb");
    const payload:ProductWrite={tensp:name,dvt:unit,giaban:sale,vat:vat||"0",barcode:val("barcode")||null,product_type:type,isbn:val("isbn")||null,namxb:year?Number(year):null,manxb:type==="book"?publisher:null,book_categories:type==="book"?bookCategories:[],authors:type==="book"?authors:[],genres:type==="book"?genres:[],ngaysx:type==="other"?(val("ngaysx")||null):null,math:type==="other"?brand:null,description:val("description")||null,show_online:form.get("show_online")==="on"};
    const packing: Packing = { weight_g: null, length_mm: null, width_mm: null, height_mm: null };
    for (const { name } of measurementFields) {
      const value = val(name);
      if (value) packing[name] = Number(value);
    }
    if (measurementFields.some(({ name }) => packing[name] !== (savedPacking.current?.[name] ?? null))) {
      payload.packing = packing;
    }
    if(visibleImages.length+pendingFiles.length+pendingAssets.length>maxImages){
      setError("Mỗi sản phẩm được quản lý tối đa "+maxImages+" ảnh.");return;
    }
    setSaving(true);setError("");
    let savedCode="";
    try{
      savedCode=await recovery.save(payload,createdProductCode||product?.masp||"");
      if(!product){setCreatedProductCode(savedCode);setNextCode(savedCode);}
      // The product is already saved even if an image upload has to be retried.
      savedPacking.current = packing;

      for(const imageId of [...removedImageIds]){
        await apiRequest("/api/v1/products/"+encodeURIComponent(savedCode)+"/images/"+imageId,{method:"DELETE"});
        setImages(old=>old.filter(image=>image.image_id!==imageId));
        setRemovedImageIds(old=>old.filter(id=>id!==imageId));
      }

      for(const item of pendingFiles){
        const imageData=new FormData();
        imageData.append("file",item.file);
        imageData.append("alt",item.alt.trim()||name);
        imageData.append("is_primary",String(primaryPendingKey===item.key));
        await apiRequest("/api/v1/products/"+encodeURIComponent(savedCode)+"/images",{method:"POST",body:imageData});
        setPendingFiles(old=>old.filter(file=>file.key!==item.key));
      }

      for(const item of pendingAssets){
        await apiRequest("/api/v1/products/"+encodeURIComponent(savedCode)+"/images/primary",{
          method:"PUT",
          body:JSON.stringify({image_url:item.image_url,alt:item.alt.trim()||name,is_primary:primaryAssetKey===item.key})
        });
        setPendingAssets(old=>old.filter(asset=>asset.key!==item.key));
      }

      if(primaryImageId!==null&&!removedImageIds.includes(primaryImageId)
          &&!images.some(image=>image.image_id===primaryImageId&&image.is_primary)){
        await apiRequest("/api/v1/products/"+encodeURIComponent(savedCode)+"/images/"+primaryImageId+"/primary",{method:"PATCH"});
      }
      await refreshImages(savedCode);
      onSaved(isEdit
        ?"Đã cập nhật sản phẩm "+savedCode+", bao gồm thông tin và danh sách hình ảnh."
        :"Đã tạo sản phẩm "+savedCode+", bao gồm thông tin và danh sách hình ảnh.");
    }catch(reason){
      if(savedCode){try{await refreshImages(savedCode);}catch{/* Keep the original save error visible. */}}
      const message=reason instanceof Error?reason.message:"Không thể lưu sản phẩm hoặc ảnh.";
      setError(savedCode?"Đã lưu sản phẩm "+savedCode+". Hãy kiểm tra và lưu lại ảnh. "+message:message);
    }finally{setSaving(false);}
  }

  async function close(discard=false){
    if(saving||closing)return;
    if(discard && recovery.dirty() && !window.confirm("Bỏ các thay đổi và xóa bản nháp sản phẩm này?"))return;
    setClosing(true);setError("");
    try {onClose(await recovery.leave(discard));}
    catch(reason){
      setClosing(false);
      setError("Chưa lưu được bản nháp. "+(reason as Error).message);
    }
  }
  return <Modal title={isEdit?"Chỉnh sửa sản phẩm "+product.masp:"Thêm sản phẩm mới"} onClose={()=>void close()} wide>
    {loading?<Loading label="Đang tải mã và dữ liệu tra cứu..."/>:<form className="business-form product-form" ref={recovery.form} onInput={recovery.changed} onSubmit={submit}>
      <ErrorMessage message={error}/>
      {!recovery.committed&&<ErrorMessage message={recovery.warning||draft.warning||""}/>}
      {!recovery.committed&&!draft.handle&&<small>Nháp chỉ lưu trên trình duyệt này. Khi mở lại, bạn cần chọn lại ảnh từ máy.</small>}
      <div className="form-grid">
        <label>Mã sản phẩm<input value={createdProductCode||product?.masp||nextCode} readOnly/></label>
        <label>Loại sản phẩm<select value={type} disabled={isEdit} onChange={e=>setType(e.target.value as "book"|"other")}><option value="book">Sách</option><option value="other">Sản phẩm khác</option></select></label>
        <label className="span-2">Tên sản phẩm<input name="tensp" value={productName} onChange={event=>setProductName(event.target.value)} maxLength={150} required/></label>
        <ProductCodeField name="barcode" initial={fields?.barcode??product?.barcode} disabled={saving} onScan={recovery.changed}/>
        <label>Đơn vị tính<input name="dvt" defaultValue={fields?.dvt??product?.dvt??""} maxLength={30} required/></label>
        <label>Giá nhập (tự động)<input value={product?money(product.gianhap):"Được tính từ phiếu nhập"} readOnly/></label>
        <label>Giá bán<MoneyInput value={salePrice} onChange={setSalePrice} readOnly={!permissions.can_edit_sale_price} required/>
          <input type="hidden" name="giaban" value={salePrice}/>
        </label>
        <label>Số lượng tồn (tự động)<input value={product?.slton??"0"} readOnly/></label>
        <label>VAT (%)<input name="vat" type="number" min="0" max="100" step="0.01" defaultValue={fields?.vat??product?.vat??"0"}/></label>
      </div>
      <section className="subform-section product-measurements" aria-labelledby="product-measurements-title">
        <h3 id="product-measurements-title">Khối lượng và kích thước</h3>
        <p id="product-measurements-hint">Nhập số đo của một sản phẩm, chưa tính bao bì. Khi tính phí vận chuyển, Shop dùng giá trị mặc định cho từng ô trống.</p>
        <div className="form-grid">
          {measurementFields.map(({ name, label, max }) => (
            <label key={name}>
              {name === "height_mm" && type === "book" ? "Độ dày (mm)" : label}
              <input name={name} type="number" inputMode="numeric" min={1} max={max} step={1}
                defaultValue={fields?.[name] ?? product?.packing?.[name] ?? ""} placeholder="Mặc định"
                aria-describedby="product-measurements-hint"
                onInvalid={event => event.currentTarget.setCustomValidity("Nhập số nguyên từ 1 đến " + max + " hoặc để trống.")}
                onInput={event => event.currentTarget.setCustomValidity("")}/>
            </label>
          ))}
        </div>
      </section>
      {type==="book"?<div className="subform-section"><h3>Thông tin sách</h3><div className="form-grid">
        <ProductCodeField name="isbn" initial={fields?.isbn??product?.isbn} disabled={saving} onScan={recovery.changed}/>
        <label>Năm xuất bản<input name="namxb" type="number" min="0" max="9999" step="1" defaultValue={fields?.namxb??product?.namxb??""}/></label>
        <div className="span-2"><LookupSelect label="Nhà xuất bản" items={lookups.publishers||[]} selected={publisher} onChange={setPublisher}/></div>
        <div className="span-2"><LookupChecks label="Danh mục sách (có thể chọn nhiều)" items={lookups.book_categories||[]} selected={bookCategories} onChange={setBookCategories}/></div>
      </div><div className="lookup-grid"><LookupChecks label="Tác giả (có thể chọn nhiều)" items={lookups.authors||[]} selected={authors} onChange={setAuthors}/><LookupChecks label="Thể loại (có thể chọn nhiều)" items={lookups.genres||[]} selected={genres} onChange={setGenres}/></div></div>
      :<div className="subform-section"><h3>Thông tin sản phẩm khác</h3><div className="form-grid"><label>Ngày sản xuất<input name="ngaysx" type="date" defaultValue={fields?.ngaysx??(product?.ngaysx?String(product.ngaysx).slice(0,10):vietnamIso().slice(0,10))}/></label><LookupSelect label="Thương hiệu" items={lookups.brands||[]} selected={brand} onChange={setBrand}/></div></div>}
      <div className="subform-section">
        <h3>Thông tin cửa hàng online</h3>
        <div className="form-grid">
          <label className="span-2">URL sản phẩm (tự động)<input value={previewUrl} readOnly placeholder="Nhập tên sản phẩm để xem URL tự sinh"/></label>
          <DescriptionEditor label="Mô tả" rows={12} maxLength={51000} initial={restored?.description??product?.description} onFormat={recovery.changed}
            disabled={saving} placeholder="Nội dung giới thiệu chi tiết trên trang sản phẩm"/>
          <label className="product-online-toggle"><input type="checkbox" name="show_online" defaultChecked={fields?fields.show_online==="on":product?.show_online??false}/> Hiển thị sản phẩm trên cửa hàng online</label>
        </div>
      </div>
      <div className="subform-section">
        <div className="product-image-heading">
          <div><h3>Hình ảnh sản phẩm</h3><p>{visibleImages.length+pendingFiles.length+pendingAssets.length}/{maxImages} ảnh · JPEG, PNG, WebP · tối đa 5 MB/ảnh</p></div>
          <span className="product-image-count">{visibleImages.length+pendingFiles.length+pendingAssets.length} ảnh</span>
        </div>
        <div className="product-image-fields">
          <label>Chọn nhiều ảnh từ máy tính<input type="file" accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp" multiple onChange={addFiles}/></label>
          <div className="product-asset-adder">
            <label>Hoặc thêm ảnh đã có trong assets<input value={assetPathInput} maxLength={1000} onChange={event=>setAssetPathInput(event.target.value)} placeholder="/assets/products/SP001.webp"/></label>
            <button type="button" className="secondary-button" onClick={addAssetPath}>Thêm đường dẫn ảnh</button>
          </div>
          <small>Ảnh được lưu thành danh sách riêng của sản phẩm. Chọn một ảnh làm ảnh đại diện; ảnh đại diện được dùng ở danh sách sản phẩm, hóa đơn và cửa hàng online.</small>
        </div>
        <div className="product-image-gallery">
          {visibleImages.map(image=><article className={"product-image-card"+(primaryImageId===image.image_id?" product-image-card-primary":"")} key={"saved-"+image.image_id}>
            <div className="product-image-card-picture"><img src={imageSource(image.image_url,imageVersion)} alt={image.alt||product?.tensp||"Ảnh sản phẩm"} onError={handleProductImageError}/></div>
            <div className="product-image-card-meta"><strong>{image.alt||"Ảnh sản phẩm"}</strong><small>{image.image_url}</small></div>
            <div className="product-image-card-actions">
              {primaryImageId===image.image_id?<span className="product-primary-label">Ảnh đại diện</span>:<button type="button" className="text-button" onClick={()=>chooseExistingPrimary(image.image_id)}>Đặt làm đại diện</button>}
              <button type="button" className="text-button product-image-remove" onClick={()=>removeExistingImage(image.image_id)}>Bỏ ảnh</button>
            </div>
          </article>)}
          {pendingFilePreviews.map(item=><article className={"product-image-card"+(primaryPendingKey===item.key?" product-image-card-primary":"")} key={"pending-"+item.key}>
            <div className="product-image-card-picture"><img src={item.preview} alt={item.alt||"Ảnh mới"}/></div>
            <label className="product-image-card-alt">Mô tả ảnh<input value={item.alt} maxLength={255} onChange={event=>setPendingFiles(old=>old.map(file=>file.key===item.key?{...file,alt:event.target.value}:file))}/></label>
            <div className="product-image-card-actions">
              {primaryPendingKey===item.key?<span className="product-primary-label">Ảnh đại diện</span>:<button type="button" className="text-button" onClick={()=>choosePendingPrimary(item.key)}>Đặt làm đại diện</button>}
              <button type="button" className="text-button product-image-remove" onClick={()=>removePendingFile(item.key)}>Bỏ ảnh</button>
            </div>
          </article>)}
          {pendingAssets.map(item=><article className={"product-image-card"+(primaryAssetKey===item.key?" product-image-card-primary":"")} key={"asset-"+item.key}>
            <div className="product-image-card-picture"><img src={imageSource(item.image_url,imageVersion)} alt={item.alt||"Ảnh assets"} onError={handleProductImageError}/></div>
            <label className="product-image-card-alt">Mô tả ảnh<input value={item.alt} maxLength={255} onChange={event=>setPendingAssets(old=>old.map(asset=>asset.key===item.key?{...asset,alt:event.target.value}:asset))}/></label>
            <div className="product-image-card-actions">
              {primaryAssetKey===item.key?<span className="product-primary-label">Ảnh đại diện</span>:<button type="button" className="text-button" onClick={()=>chooseAssetPrimary(item.key)}>Đặt làm đại diện</button>}
              <button type="button" className="text-button product-image-remove" onClick={()=>removePendingAsset(item.key)}>Bỏ ảnh</button>
            </div>
          </article>)}
          {!visibleImages.length&&!pendingFilePreviews.length&&!pendingAssets.length&&<div className="product-image-empty">Chưa có ảnh. Bạn có thể chọn nhiều ảnh cùng lúc hoặc thêm ảnh từ thư mục assets.</div>}
        </div>
        {removedImageIds.length>0&&<small className="product-image-delete-note">{removedImageIds.length} ảnh đã chọn bỏ; thao tác sẽ được áp dụng khi lưu sản phẩm.</small>}
      </div>
      <div className="modal-actions">
        {!recovery.committed&&<button type="button" className="text-button" disabled={saving||closing} onClick={()=>void close(true)}>Hủy</button>}
        <button type="button" className="secondary-button" disabled={saving||closing} onClick={()=>void close()}>
          {closing?"Đang đóng…":recovery.committed?"Đóng":"Lưu nháp"}
        </button>
        <button className="primary-button" disabled={saving||closing}>
          {saving?"Đang lưu...":(isEdit||createdProductCode)?"Lưu thay đổi":"Thêm sản phẩm"}
        </button>
      </div>
    </form>}
  </Modal>;
}

function fetchProducts(term: string, signal: AbortSignal) {
  return apiRequest<{items: Product[]}>("/api/v1/products?keyword=" + encodeURIComponent(term), {signal});
}

export function ProductsPage({ initialCode, username, canManageLabels }: {
  initialCode?: string; username:string; canManageLabels:boolean;
}) {
  const [showLabels,setShowLabels]=useState(false);
  const [items,setItems]=useState<Product[]>([]);const [permissions,setPermissions]=useState<ProductPermissions>({can_add:false,can_edit:false,can_delete:false,can_edit_sale_price:false});
  const [keyword,setKeyword]=usePersistentState("bookhub.pageState.products.keyword","");const [query,setQuery]=usePersistentState("bookhub.pageState.products.query","");const [loading,setLoading]=useState(true);const [error,setError]=useState("");
  const [draft,setDraft]=useState<ProductDraft|null>(null);
  const [recovering,setRecovering]=useState(false);
  const [detail,setDetail]=useState<Product|null>(null);
  const [confirmDelete,setConfirmDelete]=useState<Product|null>(null);const [busy,setBusy]=useState(false);const [notice,setNotice]=useState("");
  const [sortKey,setSortKey]=usePersistentState<ProductSortKey>("bookhub.pageState.products.sortKey","masp");const [sortDirection,setSortDirection]=usePersistentState<SortDirection>("bookhub.pageState.products.sortDirection","asc");
  const imageVersion=useProductImageRevision(true,async signal=>{
    const covers=await refreshCovers(items.map(item=>item.masp),params=>
      apiRequest("/api/v1/products/product-covers?"+params,{signal,headers:{"X-Report-Refresh":"1"}}));
    if(signal.aborted)return;
    setItems(current=>current===items?current.map(item=>covers.has(item.masp)
      ?{...item,image_url:covers.get(item.masp)??null}:item):current);
    // Only refresh the read-only gallery. An editor may contain unsaved changes.
    if(detail){
      const images=await apiRequest<{items:ProductImage[]}>("/api/v1/products/"+encodeURIComponent(detail.masp)+"/images",{signal,headers:{"X-Report-Refresh":"1"}});
      if(!signal.aborted)setDetail(current=>current===detail?{...current,images:images.items,
        image_url:images.items[0]?.image_url??null}:current);
    }
  });
  const [kind,setKind]=useState("");
  const [visibility,setVisibility]=useState("");
  const [stock,setStock]=useState("");
  const [offer,setOffer]=useState("");
  const [tags,setTags]=useState<ProductTags>({});
  const sortedProducts=useMemo(()=>items.filter(p=>
    matchesTags(p,tags) &&
    (!kind || p.loai===kind) && (!visibility || !!p.show_online===(visibility==="online"))
    && (!stock || (stock==="out" ? !p.slton : stock==="low" ? p.slton>0 && p.slton<=5 : p.slton>0))
    && (!offer || (offer==="linked" ? !!p.makm : offer==="none" ? !p.makm : p.offer_scope===offer))
  ).sort((a,b)=>compareSortValues(a[sortKey],b[sortKey])*(sortDirection==="asc"?1:-1)),
    [items,sortKey,sortDirection,kind,visibility,stock,offer,tags]);
  const pages = usePagedRows(sortedProducts, [query,kind,tags,visibility,stock,offer,sortKey,sortDirection]);
  function toggleSort(key:ProductSortKey){if(sortKey===key)setSortDirection(value=>value==="asc"?"desc":"asc");else{setSortKey(key);setSortDirection("asc");}}
  const beginRequest=useLatestRequest();
  const load=useCallback(async(term:string)=>{
    const signal=beginRequest();
    setLoading(true);setError("");
    try{
      const [list,rights]=await Promise.all([
        fetchProducts(term, signal),
        apiRequest<ProductPermissions>("/api/v1/products/permissions",{signal}),
      ]);
      if(signal.aborted)return;
      setItems(list.items);
      setPermissions(rights);
    }catch(reason){
      if(!signal.aborted)setError(reason instanceof Error?reason.message:"Không thể tải sản phẩm.");
    }finally{
      if(!signal.aborted)setLoading(false);
    }
  },[beginRequest]);
  useEffect(() => {
    if (initialCode) {
      setKeyword(initialCode);
      setQuery(initialCode);
    }
    void load(initialCode || query);
  }, [load, initialCode]);
  // Recheck at the first offer expiry, and periodically for newly active or stopped offers.
  useEffect(() => {
    if (loading) return;
    const controller = new AbortController();
    const { signal } = controller;
    const delay = items.reduce((ms, item) => Math.min(ms, item.offer_remaining_ms ?? 60000), 60000);
    let pending = false;
    let timer = window.setTimeout(refresh, Math.max(1000, delay + 100));
    async function refresh() {
      if (document.hidden || pending) return;
      pending = true;
      window.clearTimeout(timer);
      try {
        const list = await fetchProducts(query, signal);
        if (!signal.aborted) setItems(current => current === items ? list.items : current);
      } catch {
        if (!signal.aborted) timer = window.setTimeout(refresh, 60000);
      } finally {
        pending = false;
      }
    }
    document.addEventListener("visibilitychange", refresh);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [items, loading, query]);
  function search(e:FormEvent){e.preventDefault();const term=keyword.trim();setQuery(term);void load(term);}
  async function openDetail(code:string){
    setError("");
    try{
      const [result,imageResult]=await Promise.all([
        apiRequest<{item:Product;permissions:ProductPermissions}>("/api/v1/products/"+encodeURIComponent(code)),
        apiRequest<{items:ProductImage[]}>("/api/v1/products/"+encodeURIComponent(code)+"/images"),
      ]);
      setDetail({...result.item,images:imageResult.items});setPermissions(result.permissions);
    }catch(reason){setError(reason instanceof Error?reason.message:"Không thể tải chi tiết sản phẩm.");}
  }
  async function openForm(code?:string){
    if(busy)return;
    setBusy(true);setError("");setNotice("");
    try{
      const result=code?await apiRequest<{item:Product;permissions:ProductPermissions}>("/api/v1/products/"+encodeURIComponent(code)+"/edit"):null;
      setDraft(await startProduct(result?.item??null));
      if(result)setPermissions(result.permissions);
      setDetail(null);
    }catch(reason){setError(reason instanceof Error?reason.message:"Không thể mở biểu mẫu sản phẩm.");}
    finally{setBusy(false);}
  }
  async function remove(){
    if(!confirmDelete)return;setBusy(true);setError("");setNotice("");
    try{await apiRequest("/api/v1/products/"+encodeURIComponent(confirmDelete.masp),{method:"DELETE"});setNotice("Đã xóa mềm sản phẩm "+confirmDelete.masp+" – "+confirmDelete.tensp+".");setConfirmDelete(null);setDetail(null);await load(query);}
    catch(reason){setError(reason instanceof Error?reason.message:"Không thể xóa sản phẩm.");}
    finally{setBusy(false);}
  }
  return <section className="business-page">
    <div className="business-toolbar product-toolbar"><p className="business-description">Tra cứu, thêm mới, xem chi tiết và chỉnh sửa sách hoặc sản phẩm khác.</p><div className="toolbar-actions">
      {permissions.can_add&&<button className="primary-button action-button" disabled={busy} onClick={()=>void openForm()}><Plus size={16}/>Thêm sản phẩm</button>}
      {canManageLabels && permissions.can_edit && <button className="secondary-button action-button"
        onClick={()=>{setNotice("");setShowLabels(true);}}><Tags size={17}/>Nhãn Shop</button>}
      {showLabels && <ShopLabels close={()=>setShowLabels(false)} saved={count=>{
        setShowLabels(false);
        setNotice("Đã cập nhật nhãn cho "+count+" sản phẩm hoặc nhóm trên Shop.");
      }}/>}
      {(permissions.can_add||permissions.can_edit)&&<>
        <button className="secondary-button action-button" disabled={busy} onClick={()=>{setNotice("");setRecovering(true);}}><FileClock size={16}/>Bản nháp</button>
        <JoinScanner scope="products"/>
      </>}
      <button className="secondary-button action-button" onClick={()=>void load(query)}><RefreshCw size={15}/>Làm mới</button>
    </div></div>
    <form className="search-bar" onSubmit={search}><div className="search-input-wrap"><Search size={17}/><input maxLength={200} value={keyword} onChange={e=>setKeyword(e.target.value)} placeholder="Tìm theo mã, mã vạch, tên…" aria-label="Tìm sản phẩm" title="Tìm theo mã, mã vạch, tên, ISBN, tác giả, thể loại, NXB hoặc thương hiệu"/></div><button className="secondary-button">Tìm kiếm</button><button className="text-button" type="button" onClick={()=>{setKeyword("");setQuery("");void load("");}}>Xóa tìm kiếm</button></form>
    <ErrorMessage message={error} onClose={()=>setError("")}/>
    {notice&&<div className="inline-notice" role="status">{notice}<button type="button" onClick={()=>setNotice("")} aria-label="Đóng thông báo"><X size={14}/></button></div>}
    <div className="stock-controls">
      <select aria-label="Loại sản phẩm" value={kind} onChange={e=>{
        const next=e.target.value;
        setKind(next);
        if(next==="Sách")setTags({...tags,brand:""});
        else if(next)setTags(next==="Sản phẩm khác"?{brand:tags.brand}:{});
      }}>
        <option value="">Mọi loại sản phẩm</option>
        {Array.from(new Set(items.map(p=>p.loai))).map(k=><option key={k}>{k}</option>)}
      </select>
      <ProductTagFilters products={items} tags={tags} onChange={setTags} kind={kind}/>
      <select aria-label="Hiển thị trên Shop" value={visibility} onChange={e=>setVisibility(e.target.value)}>
        <option value="">Mọi trạng thái Shop</option><option value="online">Đang hiển thị</option><option value="hidden">Đang ẩn</option>
      </select>
      <select aria-label="Lượng tồn" value={stock} onChange={e=>setStock(e.target.value)}>
        <option value="">Mọi mức tồn</option><option value="in">Còn hàng</option><option value="low">Còn 1–5</option><option value="out">Hết hàng</option>
      </select>
      <select aria-label="Khuyến mãi sản phẩm" value={offer} onChange={e=>setOffer(e.target.value)}>
        <option value="">Mọi khuyến mãi</option><option value="flash">Đang Flash Sale</option>
        <option value="direct">Đang giảm theo %</option>
        <option value="linked">Có MAKM</option><option value="none">Không có MAKM hiệu lực</option>
      </select>
      <button type="button" className="text-button" onClick={()=>{setKind("");setTags({});setStock("");setVisibility("");setOffer("");}}>Xóa bộ lọc</button>
    </div>
    <div className="product-mobile-sort">
      <label>Sắp xếp theo
        <select value={sortKey} onChange={e=>toggleSort(e.target.value as ProductSortKey)}>
          {productColumns.map(([key,label])=><option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      <button type="button" className="secondary-button" onClick={()=>toggleSort(sortKey)}>
        {sortDirection==="asc"?"↑ Tăng dần":"↓ Giảm dần"}
      </button>
    </div>
    <div className="table-card"><Pagination {...pages.pagination}>{loading?<Loading/>:<div className="table-scroll"><table className="data-table product-table"><thead><tr>
      <th>Ảnh</th>
      {productColumns.map(([key,label])=><th key={key}>
        <SortHeader label={label} active={sortKey===key} direction={sortDirection} onClick={()=>toggleSort(key)}/>
      </th>)}
      <th className="number-cell">Khối lượng (g)</th>
      <th className="number-cell" title="Dài × rộng × cao. Dấu — dùng giá trị mặc định khi tính cước.">Kích thước (mm)</th>
    </tr></thead><tbody>
      {pages.visible.map(item=><tr key={item.masp} onClick={()=>void openDetail(item.masp)} className="interactive-row"><td><img className="product-list-image" src={imageSource(productImageUrl(item),imageVersion)} alt={item.tensp} loading="lazy" onError={handleProductImageError}/></td>
        <td className="code-cell">{item.masp}</td>
        <td className="product-name-cell"><button className="table-link" onClick={event=>{event.stopPropagation();void openDetail(item.masp);}}>{item.tensp}</button>{item.description&&<small className="product-short-description">{descriptionExcerpt(item.description)}</small>}<small className="product-visibility-status">{item.show_online?"Đang hiển thị online":"Đang ẩn khỏi cửa hàng"}</small></td>
        <td data-label="Loại sản phẩm">{item.loai}</td>
        <td data-label="Đơn vị tính">{item.dvt}</td>
        <td className="number-cell" data-label="Giá nhập">{money(item.gianhap)}</td>
        <td className="number-cell" data-label="Giá bán">{money(item.giaban)}</td>
        <td className="number-cell" data-label="Số lượng tồn">{item.slton}</td>
        <td className="number-cell" data-label="VAT (%)">{money(item.vat)}</td>
        <td data-label="Mã vạch">{item.barcode||"—"}</td>
        <td data-label="MAKM">{item.makm||"—"}{!!item.offer_price&&<small className="voucher-code">Shop {money(item.offer_price)}</small>}</td>
        <td className="number-cell" data-label="Khối lượng (g)">{item.packing?.weight_g ?? "Mặc định"}</td>
        <td className="number-cell" data-label="Kích thước (mm)">{productSize(item.packing)}</td>
      </tr>)}
      {!sortedProducts.length&&<tr><td colSpan={13} className="empty-cell">Không có sản phẩm phù hợp.</td></tr>}
    </tbody></table></div>}</Pagination><footer className="table-footer">Tổng số sản phẩm: {sortedProducts.length}</footer></div>
    {recovering&&<ProductRecovery username={username} close={()=>setRecovering(false)}
      resume={(restored,rights)=>{setRecovering(false);setPermissions(rights);setDraft(restored);}}/>}
    {draft&&<ProductForm imageVersion={imageVersion} username={username} draft={draft} permissions={permissions}
      onClose={parked=>{
        setDraft(null);
        if(parked)setNotice(parked==="server"?"Đã lưu nháp sản phẩm. Mở lại trong Bản nháp.":
          "Đã lưu nháp trên trình duyệt này. Nếu có ảnh từ máy, hãy chọn lại khi mở nháp.");
      }}
      onSaved={message=>{setDraft(null);setNotice(message);void load(query);}}/>}
    {detail&&<Modal title="Chi tiết sản phẩm" onClose={()=>setDetail(null)} wide><ErrorMessage message={error} onClose={()=>setError("")}/><div className="detail-content">
      <div className="product-detail-gallery">
        {(detail.images?.length?detail.images:[{image_id:0,image_url:productImageUrl(detail),alt:detail.tensp,is_primary:true,sort_order:0}]).map(image=><div className={"product-detail-gallery-item"+(image.is_primary?" product-detail-gallery-primary":"")} key={image.image_id||image.image_url}>
          <img src={imageSource(image.image_url,imageVersion)} alt={image.alt||detail.tensp} onError={handleProductImageError}/>
          {image.is_primary&&<span>Ảnh đại diện</span>}
        </div>)}
      </div>
      <div className="detail-grid">
      {([["Mã sản phẩm",detail.masp],["Tên sản phẩm",detail.tensp],["Loại sản phẩm",detail.loai],["Mã vạch",detail.barcode||"—"],["Đơn vị tính",detail.dvt],["Giá nhập",money(detail.gianhap)],["Giá bán",money(detail.giaban)],["Số lượng tồn",String(detail.slton)],["VAT (%)",money(detail.vat)],
        ["Khối lượng (g)", String(detail.packing?.weight_g ?? "Mặc định")],
        ["Dài × rộng × cao (mm)", productSize(detail.packing)]] as string[][]).concat(detail.loai==="Sách"?[["ISBN",detail.isbn||"—"],["Năm xuất bản",String(detail.namxb??"—")],["Nhà xuất bản",detail.ten_nxb||"—"],["Tác giả",(detail.authors||[]).join(", ")||"—"],["Thể loại",(detail.genres||[]).join(", ")||"—"]]:[["Ngày sản xuất",detail.ngaysx?String(detail.ngaysx).slice(0,10):"—"],["Thương hiệu",detail.brand_name||"—"],["Xuất xứ",detail.brand_origin||"—"]]).concat([[ "URL cửa hàng",detail.url||"—"],["Hiển thị online",detail.show_online?"Có":"Không"],["Cập nhật web",detail.web_updated_at?String(detail.web_updated_at).slice(0,19):"—"]]).map(([label,value])=><div className="detail-field" key={label}><span>{label}</span><strong>{value}</strong></div>)}
      <div className="detail-field description-detail">
        <span>Mô tả</span>
        <Description text={detail.description || "—"}/>
      </div>
    </div><div className="modal-actions">{permissions.can_edit&&<button className="secondary-button" disabled={busy} onClick={()=>void openForm(detail.masp)}><Pencil size={15}/>Chỉnh sửa</button>}{permissions.can_delete&&<button className="danger-button" onClick={()=>setConfirmDelete(detail)}><Trash2 size={15}/>Xóa sản phẩm</button>}<button className="secondary-button" onClick={()=>setDetail(null)}>Đóng</button></div></div></Modal>}
    {confirmDelete&&<Modal title="Xác nhận xóa sản phẩm" onClose={()=>setConfirmDelete(null)}><div className="confirm-content"><ErrorMessage message={error} onClose={()=>setError("")}/><p>Bạn có chắc muốn xóa <strong>{confirmDelete.masp} – {confirmDelete.tensp}</strong>?</p><p>Sản phẩm sẽ được đánh dấu xóa mềm. Nếu sản phẩm còn tồn kho, SQL Server sẽ từ chối thao tác.</p><div className="modal-actions"><button className="secondary-button" onClick={()=>setConfirmDelete(null)}>Hủy</button><button className="danger-button" disabled={busy} onClick={()=>void remove()}>{busy?"Đang xử lý...":"Xóa sản phẩm"}</button></div></div></Modal>}
  </section>;
}
