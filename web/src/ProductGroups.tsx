import { Pagination, usePagedRows } from "./Pagination";
import { Description } from "./Description";
import { DescriptionEditor } from "./DescriptionEditor";
import { useEffect, useMemo, useState } from "react";
import { ArrowDown, ArrowUp, Check, Pencil, Plus, RefreshCw, Search, Star, X } from "lucide-react";
import { apiRequest } from "./api";
import { ModalDialog } from "./ModalDialog";
import "./product-groups.css";

type Group = {id:number; name:string; description:string; revision:number};
type Item = {code:string; name:string; group:number|null; visible:boolean; deleted:boolean; representative:boolean};
type Catalog = {groups:Group[]; products:Item[]};
type GroupRow = Group & {members:Item[]; cover?:Item; search:string};
type Panel = {mode:"create"} | {mode:"detail"|"edit"; group:GroupRow};
const collator = new Intl.Collator("vi",{numeric:true,sensitivity:"base"});
const byName = (a:Item,b:Item) => collator.compare(a.name,b.name)||collator.compare(a.code,b.code);
const endpoint = "/api/v1/products/groups";
const normalized = (s:string) => s.toLowerCase().normalize("NFD").replace(/\p{M}/gu,"").replace(/đ/g,"d");

function groupRows(catalog:Catalog) {
  const byGroup = new Map<number,Item[]>();
  for (const item of catalog.products) {
    if (item.group===null || item.deleted) continue;
    const members = byGroup.get(item.group);
    if (members) members.push(item);
    else byGroup.set(item.group,[item]);
  }
  return catalog.groups.map(group=>{
    const members = byGroup.get(group.id) ?? [];
    const search = normalized([group.name, ...members.map(p=>p.code+" "+p.name)].join("\n"));
    const cover = members.find(p=>p.representative && p.visible) ?? members.find(p=>p.visible);
    return {...group, members, cover, search};
  });
}

export function ProductGroupsPage() {
  const [catalog,setCatalog] = useState<Catalog>();
  const [term,setTerm] = useState("");
  const [panel,setPanel] = useState<Panel>();
  const [error,setError] = useState("");
  const [notice,setNotice] = useState("");
  const [reloadKey,setReloadKey] = useState(0);
  const rows = useMemo(()=>catalog ? groupRows(catalog) : [],[catalog]);
  const keyword = normalized(term.trim());
  const results = rows.filter(row=>row.search.includes(keyword));

  const pages = usePagedRows(results, [keyword]);
  useEffect(() => {
    const controller = new AbortController();
    apiRequest<Catalog>(endpoint+"/catalog",{signal:controller.signal})
      .then(data=>{if (!controller.signal.aborted) setCatalog(data);})
      .catch(e=>{if (!controller.signal.aborted) setError(e.message);});
    return ()=>controller.abort();
  },[reloadKey]);

  function reload(message="") {
    setPanel(undefined);
    setCatalog(undefined);
    setError("");
    setNotice(message);
    setReloadKey(n=>n+1);
  }
  const loading = !catalog && !error;
  return <section className="business-page group-page">
    <div className="business-toolbar">
      <p className="business-description">Bấm vào dòng của nhóm để xem thành viên và sản phẩm đại diện.</p>
      <div className="toolbar-actions">
        <button className="primary-button action-button" disabled={!catalog} onClick={()=>setPanel({mode:"create"})}>
          <Plus size={16}/>Tạo nhóm mới
        </button>
        <button className="secondary-button action-button" disabled={loading} onClick={()=>reload()}><RefreshCw size={15}/>Làm mới</button>
      </div>
    </div>
    <div className="search-bar" role="search">
      <div className="search-input-wrap"><Search size={17}/>
        <input type="search" aria-label="Tìm nhóm sản phẩm" placeholder="Tên nhóm, tên hoặc mã sản phẩm" value={term}
          onChange={e=>setTerm(e.target.value)}/>
      </div>
    </div>
    {notice&&<div className="inline-notice" role="status">{notice}
      <button onClick={()=>setNotice("")} aria-label="Đóng thông báo"><X size={14}/></button>
    </div>}
    {error&&<div className="business-error" role="alert">{error}</div>}
    {loading&&<div role="status" className="business-loading">Đang tải nhóm sản phẩm…</div>}
    {catalog&&<div className="table-card"><Pagination {...pages.pagination}>
      <table className="group-table" aria-label="Danh sách nhóm sản phẩm">
        <thead><tr><th>Tên nhóm</th><th>Số sản phẩm</th><th>Đại diện trên Shop</th></tr></thead>
        <tbody>
          {pages.visible.map(group=>(
            <tr key={group.id} className="interactive-row" onClick={()=>setPanel({mode:"detail",group})}>
              <td><button className="table-link" type="button" aria-haspopup="dialog">{group.name}</button></td>
              <td>{group.members.length}<span className="group-mobile"> sản phẩm</span></td>
              <td>{group.cover ? <><span className="group-mobile">Đại diện · </span>{group.cover.name}
                <small>{group.cover.code}</small></> : <span className="muted">Ẩn trên Shop</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Pagination>
      {!results.length&&<p className="group-empty">{keyword ? "Không tìm thấy nhóm phù hợp." : "Chưa có nhóm sản phẩm. Chọn “Tạo nhóm mới” để bắt đầu."}</p>}
      <footer className="table-footer" aria-live="polite">Hiển thị {results.length} / {rows.length} nhóm</footer>
    </div>}
    {catalog && panel && <GroupPanel key={panel.mode} panel={panel} catalog={catalog}
      onChange={setPanel} onSaved={reload}/>}
  </section>;
}

function GroupPanel({panel,catalog,onChange,onSaved}:{
  panel:Panel; catalog:Catalog; onChange:(panel?:Panel)=>void; onSaved:(message:string)=>void;
}) {
  const [saving,setSaving] = useState(false);
  const [error,setError] = useState("");
  const title = panel.mode==="create" ? "Tạo nhóm mới" : panel.mode==="edit" ? "Chỉnh sửa nhóm" : "Chi tiết nhóm sản phẩm";
  const close = ()=>{if (!saving) onChange();};

  async function submit(request:()=>Promise<unknown>, message:string) {
    if (saving) return;
    setError("");
    setSaving(true);
    try {
      await request();
      onSaved(message);
    } catch(e) {
      setError((e as Error).message);
      setSaving(false);
    }
  }
  function dissolve(group:Group) {
    if (window.confirm("Giải tán nhóm “"+group.name+"”? Các sản phẩm đang bán sẽ hiển thị riêng trên Shop.")) {
      void submit(()=>apiRequest(endpoint+"/"+group.id+"?revision="+group.revision,{method:"DELETE"}),
        "Đã giải tán nhóm và giữ nguyên sản phẩm.");
    }
  }
  return <ModalDialog label={title} className={"business-modal group-modal"+(panel.mode==="detail"?"":" business-modal-wide")} onDismiss={close}>
    <header className="modal-header">
      <h2>{title}</h2><button className="icon-button" onClick={close} disabled={saving} aria-label="Đóng"><X size={19}/></button>
    </header>
    {error&&<div className="business-error" role="alert">{error}</div>}
    {panel.mode==="detail" ? <>
      <div className="detail-content group-detail">
        <h3>{panel.group.name}</h3>
        <Description text={panel.group.description || "Chưa có mô tả nhóm."}/>
        <strong>Thành viên ({panel.group.members.length})</strong>
        <ol className="group-members">
          {panel.group.members.map(p=><li key={p.code}>
            {p.name}<small>{p.code}</small>
            {p===panel.group.cover ? <b><Star size={14} fill="currentColor"/>Đại diện</b> : !p.visible && <small>Ẩn trên Shop</small>}
          </li>)}
        </ol>
        {!panel.group.members.length&&<p>Nhóm không còn sản phẩm trong danh mục.</p>}
      </div>
      <div className="modal-actions">
        <button className="secondary-button" disabled={saving} onClick={()=>dissolve(panel.group)}>Giải tán nhóm</button>
        <button className="primary-button action-button" disabled={saving} onClick={()=>onChange({mode:"edit",group:panel.group})}>
          <Pencil size={15}/>Chỉnh sửa nhóm
        </button>
      </div>
    </> : <GroupForm catalog={catalog} editing={panel.mode==="edit"?panel.group:undefined} saving={saving}
      onCancel={()=>panel.mode==="edit"?onChange({mode:"detail",group:panel.group}):close()}
      onSubmit={data=>panel.mode==="create"
        ? submit(()=>apiRequest(endpoint,{method:"POST",body:JSON.stringify({...data,revision:0})}),"Đã tạo nhóm “"+data.name+"”.")
        : submit(()=>apiRequest(endpoint+"/"+panel.group.id,{method:"PUT",body:JSON.stringify({...data,revision:panel.group.revision})}),"Đã lưu nhóm “"+data.name+"”.")}/>}
  </ModalDialog>;
}

function GroupForm({catalog,editing,saving,onCancel,onSubmit}:{
  catalog:Catalog; editing?:GroupRow; saving:boolean; onCancel:()=>void;
  onSubmit:(data:{name:string;description:string;products:string[];representative_code:string|null})=>void;
}) {
  const [name,setName] = useState(editing?.name??"");
  const [term,setTerm] = useState("");
  const [items,setItems] = useState<Item[]>(editing?.members??[]);
  const [cover,setCover] = useState<Item|undefined>(editing?.cover);
  const keyword = normalized(term.trim());
  const selected = new Set(items.map(p=>p.code));
  const available = useMemo(()=>catalog.products.filter(p=>!p.deleted && (!p.group || p.group===editing?.id)
    && normalized(p.code+" "+p.name).includes(keyword)).sort(byName),[catalog,editing,keyword]);
  const matches = keyword ? available.filter(p=>!selected.has(p.code)) : [];
  function updateMembers(next:Item[]) {
    setItems(next);
    if (!cover || !next.includes(cover)) setCover(next.find(p=>p.visible));
  }
  function move(from:number,to:number){
    const copy = items.slice();
    copy.splice(to,0,...copy.splice(from,1));
    setItems(copy);
  }
  return <form className="business-form product-groups" onSubmit={e=>{
    e.preventDefault();
    const description = String(new FormData(e.currentTarget).get("description") ?? "").trim();
    onSubmit({name:name.trim(),description,products:items.map(p=>p.code),representative_code:cover?.code??null});
  }}>
    <label>Tên nhóm trên Shop
      <input required maxLength={150} value={name} disabled={saving} onChange={e=>setName(e.target.value)} placeholder="Nhập tên chung cho các sản phẩm"/>
    </label>
    <DescriptionEditor label="Mô tả nhóm" rows={10} maxLength={4000} initial={editing?.description}
      disabled={saving} placeholder="Dùng chung cho mọi phiên bản trên Shop. Để trống nếu muốn ẩn mô tả."/>
    <div className="form-grid">
      <section>
        <div className="group-heading">
          <label htmlFor="group-search">Tìm sản phẩm</label>
          {matches.length>1&&<button className="group-add-matches" type="button" disabled={saving}
            onClick={()=>updateMembers([...items,...matches])}>Thêm cả {matches.length} kết quả</button>}
        </div>
        <input id="group-search" type="search" value={term} placeholder="Mã hoặc tên sản phẩm"
          onKeyDown={e=>{if(e.key==="Enter")e.preventDefault();}} onChange={e=>setTerm(e.target.value)}/>
        <div className="group-products">
          {available.map(p=><button className="group-choice" type="button" key={p.code} disabled={saving}
            aria-pressed={selected.has(p.code)} onClick={()=>updateMembers(selected.has(p.code)?items.filter(i=>i!==p):[...items,p])}>
            {selected.has(p.code)?<Check size={16}/>:<Plus size={16}/>}
            <span>{p.name}<small>{p.code}{!p.visible&&" · Ẩn trên Shop"}</small></span>
          </button>)}
          {!available.length&&<p>Không có sản phẩm phù hợp.</p>}
        </div>
      </section>
      <section>
        <div className="group-heading"><b>Đã chọn {items.length} sản phẩm</b>
          {items.length>1&&<button type="button" className="group-add-matches" disabled={saving}
            onClick={()=>setItems([...items].sort(byName))}>Xếp theo tên A–Z</button>}
        </div>
        <p className="group-help">{items.length>0 && !cover
          ? "Nhóm sẽ ẩn cho đến khi có sản phẩm hiển thị trên Shop."
          : "Bấm ngôi sao để chọn đại diện. Dùng mũi tên để đổi thứ tự."}</p>
        <div className="group-products" aria-label="Thứ tự trong nhóm">
          {!items.length&&<p>Chọn sản phẩm để thêm vào nhóm.</p>}
          {items.map((p,i)=><div key={p.code} className="group-choice">
            <span>{p.name}<small>{p.code}{!p.visible&&" · Ẩn trên Shop"}</small></span>
            <button type="button" className="icon-button" title={p===cover?"Đang làm đại diện":"Đặt làm đại diện"} aria-label={"Đặt làm đại diện "+p.name}
              aria-pressed={p===cover} disabled={saving||!p.visible||p===cover} onClick={()=>setCover(p)}><Star size={16} fill={p===cover?"currentColor":"none"}/></button>
            <button type="button" className="icon-button" disabled={saving||!i} title="Đưa lên" aria-label={"Đưa lên "+p.name} onClick={()=>move(i,i-1)}><ArrowUp size={15}/></button>
            <button type="button" className="icon-button" disabled={saving||i===items.length-1} title="Đưa xuống" aria-label={"Đưa xuống "+p.name} onClick={()=>move(i,i+1)}><ArrowDown size={15}/></button>
            <button type="button" className="icon-button" disabled={saving} title="Bỏ" aria-label={"Bỏ "+p.name} onClick={()=>updateMembers(items.filter(x=>x!==p))}><X size={16}/></button>
          </div>)}
        </div>
      </section>
    </div>
    <div className="modal-actions">
      <button type="button" className="secondary-button" disabled={saving} onClick={onCancel}>Hủy</button>
      <button className="primary-button" disabled={saving||!items.length||!name.trim()}>{editing?"Lưu thay đổi":"Tạo nhóm"}</button>
    </div>
  </form>;
}
