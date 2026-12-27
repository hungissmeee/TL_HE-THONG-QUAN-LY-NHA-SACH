import { useState } from "react";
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
  const [extra,setExtra]=useState("");
  const [creating,setCreating]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const email=contact.includes("@");
  function edit(value:string) {
    setContact(value);
    setName("");
    setExtra("");
    setCreating(false);
    setError("");
    blockCheckout(!!value.trim());
  }
  async function find() {
    if(disabled||busy)return;
    setBusy(true);
    setError("");
    blockCheckout(true);
    try {
      const result=await choose(member?null:{
        contact:contact.trim(),
        ...(creating?{full_name:name.trim(),additional_contact:extra.trim()||undefined}:{}),
      });
      if(member||result)edit("");
      else setCreating(true);
    } catch(reason) {
      setError((reason as Error).message);
      blockCheckout(!member);
    } finally {setBusy(false)}
  }
  const locked=disabled||busy;
  const canSearch=!!contact.trim()&&(!creating||name.trim().length>=2);
  return <div className="counter-member" onKeyDown={e=>{
    if(e.key==="Enter"&&e.target instanceof HTMLInputElement&&!e.nativeEvent.isComposing){
      e.preventDefault();
      if(canSearch)void find();
    }
  }}>
    {member?<div className="counter-member-active">
      <CircleCheck size={18}/>
      <div><strong>{member.name} · {tiers[member.tier]}</strong>
        <small>{member.code} · {member.orders} đơn · {Number(member.spend).toLocaleString("vi-VN")} đ trong năm</small>
      </div>
      <button disabled={locked} type="button" className="small-icon-button" aria-label="Bỏ hội viên" onClick={()=>void find()}><X size={16}/></button>
    </div>:<>
      <label htmlFor="member-contact">Tích điểm hội viên</label>
      <div className="counter-member-row">
        <input id="member-contact" aria-label="Số điện thoại hoặc email" placeholder="Số điện thoại hoặc email"
          autoComplete="off" maxLength={254} disabled={locked} value={contact} onChange={e=>edit(e.target.value)}/>
        {!creating&&<button className="secondary-button" type="button" disabled={locked||!canSearch}
          aria-label="Tra hội viên" title="Tra hội viên" onClick={()=>void find()}><UserRoundSearch size={18}/></button>}
      </div>
      {creating&&<>
        <small role="status">Chưa có hồ sơ. Tạo mới để tính cả hóa đơn này.</small>
        <label>Họ tên khách hàng<input disabled={locked} autoComplete="off" maxLength={150} value={name}
          onChange={e=>setName(e.target.value)} placeholder="Nhập họ và tên"/></label>
        <label>{email?"Số điện thoại (tùy chọn)":"Email (tùy chọn)"}<input autoComplete="off" disabled={locked}
          value={extra} onChange={e=>setExtra(e.target.value)} maxLength={email?24:254} inputMode={email?"tel":"email"}/></label>
        <small>Dùng cùng email khi đăng ký và xác minh trên Shop để cộng chung lịch sử mua hàng.</small>
        <button className="primary-button" type="button" disabled={locked||!canSearch} onClick={()=>void find()}>Tạo hồ sơ và chọn</button>
      </>}
      {contact.trim()&&<button className="text-button" type="button" disabled={locked} onClick={()=>edit("")}>Tiếp tục với khách lẻ</button>}
    </>}
    {busy&&<small role="status">Đang xử lý…</small>}
    {error&&<small role="alert" className="business-error">{error}</small>}
  </div>;
}
