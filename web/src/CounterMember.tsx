import { useEffect, useState } from "react";
import { apiRequest } from "./api";
import { CircleCheck, UserRoundSearch, X } from "lucide-react";
import "./counter-member.css";

export type CounterMember = {code:string;name:string;tier:number;orders:number;spend:number|string};
export type MemberDetails = {contact:string;full_name?:string;additional_contact?:string};
const tiers = ["","Đồng","Bạc","Vàng","Kim cương"];

type Props = {
  member:CounterMember|null; disabled:boolean;
  choose:(data:MemberDetails|null)=>Promise<CounterMember|null>;
  blockCheckout:(blocked:boolean)=>void;
};

export function CounterMemberField({member,disabled,choose,blockCheckout}:Props) {
  const [contact,setContact]=useState("");
  const [name,setName]=useState("");
  const [email,setEmail]=useState("");
  const [phone,setPhone]=useState("");
  const [creating,setCreating]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [focused,setFocused]=useState(false);
  const [phones,setPhones]=useState<{phone:string;name:string}[]>([]);
  const [active,setActive]=useState(-1);
  const [unavailable,setUnavailable]=useState(false);
  const locked=disabled||busy;
  const prefix=contact.replace(/[\s.()-]/g,"").replace(/^\+84/,"0");
  const suggest=focused&&!locked&&!creating&&!member&&/^[0-9]{5,14}$/.test(prefix);
  const expanded=suggest&&phones.length>0;
  useEffect(()=>{
    if(!suggest)return;
    const controller=new AbortController();
    const {signal}=controller;
    const timer=window.setTimeout(async()=>{
      try {
        const result=await apiRequest<{phones:string[];members?:{phone:string;name:string}[]}>("/api/v1/invoices/member/suggestions",{
          method:"POST",body:JSON.stringify({prefix}),signal,
        });
        if(!signal.aborted)setPhones(result.members ?? result.phones.map(phone=>({phone,name:""})));
      } catch {
        if(!signal.aborted)setUnavailable(true);
      }
    },250);
    return ()=>{window.clearTimeout(timer);controller.abort()};
  },[prefix,suggest]);
  const validEmail=/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim()) && !/[^\x00-\x7F]/.test(email);
  const canSubmit=creating?name.trim().length>=2&&validEmail:!!contact.trim();
  function edit(value:string) {
    setPhones([]);
    setActive(-1);
    setUnavailable(false);
    setContact(value);
    setName("");
    setEmail("");
    setPhone("");
    setCreating(false);
    setError("");
    blockCheckout(!!value.trim());
  }
  async function find(selected?:string) {
    if(disabled||busy||(!member&&!canSubmit))return;
    setFocused(false);
    if(selected)setContact(selected);
    setBusy(true);
    setError("");
    blockCheckout(true);
    try {
      const result=await choose(member?null:creating?{
        contact:email.trim(),full_name:name.trim(),additional_contact:phone.trim()||undefined,
      }:{contact:selected??contact.trim()});
      if(member||result)edit("");
      else if(!creating){
        if(contact.includes("@"))setEmail(contact.trim());
        else setPhone(selected??contact.trim());
        setCreating(true);
      }
    } catch(reason) {
      setError((reason as Error).message);
      blockCheckout(!member);
    } finally {setBusy(false)}
  }
  return <div className="counter-member" onKeyDown={e=>{
    if(e.key==="Enter"&&e.target instanceof HTMLInputElement&&!e.nativeEvent.isComposing){
      e.preventDefault();
      void find(expanded&&active>=0?phones[active].phone:undefined);
    }
  }}>
    {member?<div className="counter-member-active">
      <CircleCheck size={18}/>
      <div><strong>{member.name} · {tiers[member.tier]}</strong>
        <small>{member.code} · {member.orders} đơn · {Number(member.spend).toLocaleString("vi-VN")} đ trong năm</small>
      </div>
      <button disabled={locked} type="button" className="small-icon-button" aria-label="Bỏ hội viên" onClick={()=>void find()}><X size={16}/></button>
    </div>:<>
      {!creating?<><label htmlFor="member-contact">Tích điểm hội viên</label>
        <div className="counter-member-row">
          <input id="member-contact" aria-label="Số điện thoại hoặc email" placeholder="Số điện thoại hoặc email"
            role="combobox" aria-autocomplete="list" aria-expanded={expanded}
            aria-controls={expanded?"member-suggestions":undefined}
            aria-activedescendant={expanded&&active>=0?"member-phone-"+active:undefined}
            autoComplete="off" maxLength={254} disabled={locked} value={contact}
            onFocus={()=>setFocused(true)} onBlur={()=>{setFocused(false);setActive(-1);setPhones([])}}
            onChange={e=>{edit(e.target.value);setFocused(true)}}
            onKeyDown={e=>{
              if(e.key==="Escape"){setFocused(false);setActive(-1)}
              if(expanded&&(e.key==="ArrowDown"||e.key==="ArrowUp")){
                e.preventDefault();
                setActive(i=>e.key==="ArrowDown"?(i+1)%phones.length:i<=0?phones.length-1:i-1);
              }
            }}/>
          <button className="secondary-button" type="button" disabled={locked||!canSubmit}
            aria-label="Tra hội viên" title="Tra hội viên" onClick={()=>void find()}><UserRoundSearch size={18}/></button>
        </div>
        {expanded&&<div id="member-suggestions" className="member-suggestions" role="listbox" aria-label="Số điện thoại gợi ý">
          {phones.map(({phone:value,name},i)=><button type="button" key={value} role="option" tabIndex={-1}
            id={"member-phone-"+i} aria-selected={active===i} onMouseDown={e=>e.preventDefault()}
            onClick={()=>void find(value)}>{value}{name && <span> · {name}</span>}</button>)}
        </div>}
        {suggest&&unavailable&&<small role="status">Chưa tải được gợi ý. Nhập đủ số để tra trực tiếp.</small>}
        {focused&&/^\d{1,4}$/.test(prefix)&&<small>Nhập 5 chữ số đầu để xem gợi ý.</small>}
      </>:<>
        <div className="counter-member-row"><strong>Tích điểm hội viên</strong>
          <button type="button" className="text-button" disabled={locked} onClick={()=>edit(contact)}>Tra lại</button>
        </div>
        <small role="status">Chưa có hồ sơ. Tạo mới để tính cả hóa đơn này.</small>
        <label>Họ tên khách hàng<input required disabled={locked} autoComplete="off" maxLength={150} value={name}
          onChange={e=>setName(e.target.value)} placeholder="Nhập họ và tên"/></label>
        <label>Email (bắt buộc)<input type="email" required autoComplete="off" disabled={locked} maxLength={254}
          value={email} onChange={e=>setEmail(e.target.value)} placeholder="Nhập email khách hàng"/></label>
        {email.trim()&&!validEmail&&<small className="business-error">Vui lòng nhập email hợp lệ.</small>}
        <label>Số điện thoại (tùy chọn)<input type="tel" autoComplete="off" disabled={locked} maxLength={24}
          value={phone} onChange={e=>setPhone(e.target.value)} placeholder="Có thể bỏ trống"/></label>
        <small>Khi khách xác minh email này trên Shop, số điện thoại Shop sẽ thay số tại quầy.</small>
        <button className="primary-button" type="button" disabled={locked||!canSubmit} onClick={()=>void find()}>Tạo hồ sơ và chọn</button>
      </>}
      {contact.trim()&&<button className="text-button" type="button" disabled={locked} onClick={()=>edit("")}>Tiếp tục với khách lẻ</button>}
    </>}
    {busy&&<small role="status">Đang xử lý…</small>}
    {error&&<small role="alert" className="business-error">{error}</small>}
  </div>;
}
