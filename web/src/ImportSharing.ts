import { useEffect, useLayoutEffect, useState } from "react";
import { type Contents, type Receipt, type ReceiptState, url } from "./ImportRecovery";
import type { Lookups } from "./ImportsPage";
import { post, usePairedDraft, type Choice } from "./PairedDraft";
import type { Supplier } from "./SupplierPicker";

type Field = {action:"price"|"vat"; code:string; expected:string; value:string}
  | {action:"supplier_invoice"|"import_type"; expected:string; value:string}
  | {action:"supplier"; code:string; search:string; expected_code:string; expected_search:string};
type Change = Field | {action:"add"; code:string}
  | {action:"quantity"; code:string; expected:number; quantity:number; expected_price:string; expected_vat:string};

export function joinReceipt(selection?:string) {
  return post<(Receipt & {lookups:Lookups})|{choices:Choice[]}>(url+"/join",{selection});
}

const savedCode = (draft:ReceiptState) => draft.mapn;
function display(contents:Contents, fields:Field[]) {
  const data = {...contents};
  for (const field of fields) {
    if (field.action === "supplier") {
      data.supplier_code = field.code;
      data.supplier_search = field.search;
    } else if ("code" in field) {
      data.items = data.items.map(item => item.product_code === field.code
        ? {...item, [field.action]:field.value} : item);
    } else data[field.action] = field.value;
  }
  return data;
}

export function useSharedReceipt(receipt:Receipt|null, saved:(code:string)=>void) {
  const path = receipt?.draft ? url+"/"+receipt.handle : "";
  const {draft,change,refresh,leave,leaveBody,done,connected,error,setError,expired,pending} =
    usePairedDraft<ReceiptState,Change>(path, receipt?.draft, savedCode, saved);
  const [fields,setFields] = useState<Field[]>([]);
  const [sending,setSending] = useState(false);
  const contents = draft && display(draft.contents,fields);
  const busy = pending > 0 || fields.length > 0;

  // Keep typing local until acknowledged. Only rebase the same field on our
  // own successful write, never on a concurrent edit from the other device.
  function edit(field:Field) {
    setFields(old => {
      const index = old.findIndex(f=>f.action === field.action &&
        (!("code" in f) || f.action === "supplier" || ("code" in field && f.code === field.code)));
      if (index < 0) return [...old,field];
      const prior = old[index];
      return old.map((f,i)=>i !== index ? f : field.action === "supplier" && prior.action === "supplier"
        ? {...field,expected_code:prior.expected_code,expected_search:prior.expected_search}
        : "expected" in field && "expected" in prior ? {...field,expected:prior.expected} : field);
    });
  }
  useLayoutEffect(()=>{
    const body = JSON.stringify({fields});
    leaveBody.current = new Blob([body]).size < 64000 ? body : "";
  },[fields,leaveBody]);
  useEffect(()=>{
    const field = fields[0];
    if (!field || sending || expired) return;
    const timer = window.setTimeout(async ()=>{
      setSending(true);
      const result = await change(field);
      setFields(current=>{
        const [head,...rest] = current;
        if (!result || !head || head === field) return rest;
        if (field.action === "supplier" && head.action === "supplier")
          return [...rest,{...head,expected_code:field.code,expected_search:field.search}];
        if ("value" in field && "value" in head) return [...rest,{...head,expected:field.value}];
        return rest;
      });
      setSending(false);
    }, fields.length > 1 ? 0 : 180);
    return ()=>window.clearTimeout(timer);
  },[fields,change,sending,expired]);

  function supplier(value:Supplier|string) {
    if (!contents) return;
    edit({action:"supplier",expected_code:contents.supplier_code,expected_search:contents.supplier_search,
      code:typeof value === "string" ? "" : value.code,
      search:typeof value === "string" ? value : value.name+" ("+value.code+")"});
  }
  async function save() {
    if (!draft || busy || expired) return;
    setError("");
    try {
      const result = await post<{mapn:string}>(path+"/save",{version:draft.version});
      if (!done.current) {
        done.current = true;
        saved(result.mapn);
      }
    } catch (e) {
      setError((e as Error).message);
      await refresh();
    }
  }
  return {draft,contents,change,edit,supplier,busy,connected,error,expired,save,leave};
}
