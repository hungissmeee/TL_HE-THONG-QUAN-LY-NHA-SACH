import { useEffect, useState } from "react";
import { ArrowDown, ArrowUp, Check, Plus, Star, X } from "lucide-react";
import { apiRequest } from "./api";
import "./product-groups.css";

type Group = {id:number; name:string; description:string; revision:number};
type Item = {code:string; name:string; group:number|null; visible:boolean; deleted:boolean};
type Catalog = {groups:Group[]; products:Item[]};
const collator = new Intl.Collator("vi",{numeric:true,sensitivity:"base"});
const byName = (a:Item,b:Item) => collator.compare(a.name,b.name)||collator.compare(a.code,b.code);
const endpoint = "/api/v1/products/groups";
const normalized = (s:string) => s.toLowerCase().normalize("NFD").replace(/\p{M}/gu,"").replace(/đ/g,"d");

export function ProductGroups({onSaved}:{onSaved:(message:string)=>void}) {
  const [catalog,setCatalog] = useState<Catalog>();
  const [editing,setEditing] = useState<Group>();
  const [name,setName] = useState("");
  const [description,setDescription] = useState("");
  const [term,setTerm] = useState("");
  const [items,setItems] = useState<Item[]>([]);
  const [error,setError] = useState("");
  const [saving,setSaving] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    apiRequest<Catalog>(endpoint+"/catalog",{signal:controller.signal})
      .then(setCatalog).catch(e=>{ if (!controller.signal.aborted) setError(e.message); });
    return ()=>controller.abort();
  },[]);
  if (!catalog) return <div className="detail-content" role="status">{error || "Đang tải nhóm sản phẩm…"}</div>;

  const keyword = normalized(term.trim());
  const selected = new Set(items.map(p=>p.code));
  const available = catalog.products.filter(p=>!p.deleted && (!p.group || p.group===editing?.id)
    && normalized(p.code+" "+p.name).includes(keyword)).sort(byName);
  const matches = keyword ? available.filter(p=>!selected.has(p.code)) : [];
  const cover = items.find(item=>item.visible);
  function move(from:number,to:number){
    const copy = items.slice();
    copy.splice(to,0,...copy.splice(from,1));
    setItems(copy);
  }
  async function save(remove=false) {
    if (saving) return;
    if (remove && !window.confirm("Giải tán nhóm “"+editing?.name+"”? Các sản phẩm đang bán sẽ hiển thị riêng trên Shop.")) return;
    setError(""); setSaving(true);
    try {
      const path = editing ? endpoint+"/"+editing.id : endpoint;
      if (remove && editing) {
        await apiRequest(path+"?revision="+editing.revision,{method:"DELETE"});
      } else {
        await apiRequest(path,{method:editing?"PUT":"POST", body:JSON.stringify({
          name:name.trim(),description:description.trim(),products:items.map(p=>p.code), revision:editing?.revision??0,
        })});
      }
      onSaved(remove?"Đã giải tán nhóm và giữ nguyên sản phẩm.":"Đã lưu nhóm “"+name.trim()+"”.");
    } catch(e) { setError((e as Error).message); }
    finally { setSaving(false); }
  }

  return <form className="business-form product-groups" onSubmit={e=>{e.preventDefault();void save();}}>
    <div className="form-grid">
      <label>Nhóm sản phẩm
        <select value={editing?.id??""} disabled={saving} onChange={e=>{
          const next=catalog.groups.find(g=>g.id===Number(e.target.value));
          setEditing(next);setName(next?.name??"");setDescription(next?.description??"");setTerm("");setError("");
          setItems(next?catalog.products.filter(p=>p.group===next.id&&!p.deleted):[]);
        }}>
          <option value="">+ Tạo nhóm mới</option>
          {catalog.groups.map(g=><option key={g.id} value={g.id}>{g.name}</option>)}
        </select>
      </label>
      <label>Tên nhóm trên Shop
        <input required maxLength={150} value={name} disabled={saving} onChange={e=>setName(e.target.value)} placeholder="Nhập tên chung cho các sản phẩm"/>
      </label>
    </div>
    <label>Mô tả nhóm
      <textarea rows={3} maxLength={4000} value={description} disabled={saving}
        placeholder="Dùng chung cho mọi phiên bản trên Shop. Để trống nếu muốn ẩn mô tả."
        onChange={e=>setDescription(e.target.value)}/>
    </label>
    <div className="form-grid">
      <section>
        <div className="group-heading">
          <label htmlFor="group-search">Tìm sản phẩm</label>
          {matches.length>1&&<button className="group-add-matches" type="button" disabled={saving}
            onClick={()=>setItems([...items,...matches])}>Thêm cả {matches.length} kết quả</button>}
        </div>
        <input id="group-search" type="search" value={term} placeholder="Mã hoặc tên sản phẩm"
          onKeyDown={e=>{if(e.key==="Enter")e.preventDefault();}} onChange={e=>setTerm(e.target.value)}/>
        <div className="group-products">
          {available.map(p=><button className="group-choice" type="button" key={p.code} disabled={saving}
            aria-pressed={selected.has(p.code)} onClick={()=>setItems(selected.has(p.code)?items.filter(i=>i!==p):[...items,p])}>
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
          : "Chọn ngôi sao để đặt ảnh đại diện. Dùng mũi tên để đổi thứ tự."}</p>
        <div className="group-products" aria-label="Thứ tự trong nhóm">
          {!items.length&&<p>Chọn sản phẩm để thêm vào nhóm.</p>}
          {items.map((p,i)=><div key={p.code} className={p===cover?"group-choice group-cover":"group-choice"}>
            <span>{p.name}<small>{p.code}{p===cover?" · Đại diện":!p.visible?" · Ẩn trên Shop":""}</small></span>
            <button type="button" className="icon-button" title="Đặt làm đại diện" aria-label={"Đặt làm đại diện "+p.name}
              disabled={saving||!p.visible||p===cover} onClick={()=>move(i,0)}><Star size={16} fill={p===cover?"currentColor":"none"}/></button>
            <button type="button" className="icon-button" disabled={saving||!i} title="Đưa lên" aria-label={"Đưa lên "+p.name} onClick={()=>move(i,i-1)}><ArrowUp size={15}/></button>
            <button type="button" className="icon-button" disabled={saving||i===items.length-1} title="Đưa xuống" aria-label={"Đưa xuống "+p.name} onClick={()=>move(i,i+1)}><ArrowDown size={15}/></button>
            <button type="button" className="icon-button" disabled={saving} title="Bỏ" aria-label={"Bỏ "+p.name} onClick={()=>setItems(items.filter(x=>x!==p))}><X size={16}/></button>
          </div>)}
        </div>
      </section>
    </div>
    {error&&<div role="alert">{error}</div>}
    <div className="modal-actions">
      {editing&&<button type="button" className="secondary-button" disabled={saving} onClick={()=>void save(true)}>Giải tán nhóm</button>}
      <button className="primary-button" disabled={saving||!items.length||!name.trim()}>{editing?"Lưu thay đổi":"Tạo nhóm"}</button>
    </div>
  </form>;
}
