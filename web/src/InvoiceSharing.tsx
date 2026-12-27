import type { CounterMember, MemberDetails } from "./CounterMember";
import { useEffect, useLayoutEffect, useState } from "react";
import { post, usePairedDraft, type Choice, type PairState } from "./PairedDraft";
import type { PaymentMethod, CheckoutResult } from "./InvoicePayment";
import type { Lookups } from "./InvoicesPage";

export const invoiceDraftsUrl = "/api/v1/invoice-drafts";
export type Contents = {items: Record<string,number>; cash: string; promotion: string; payment_method?:PaymentMethod};
type Draft = Contents & PairState & {member?:CounterMember|null;mahd:string|null;payment_ref?:string|null};
export type Connection = {handle: string; lookups: Lookups; draft: Draft};
type Field = "promotion" | "cash";
type Edit = {action:"add"; code:string} | {action:"quantity"; code:string; expected:number; quantity:number}
  | {action:"payment_method"; value:PaymentMethod; expected:PaymentMethod}
  | {action:Field; value:string; expected:string};

export function startInvoice(contents:Contents = {items:{},cash:"",promotion:""}) {
  return post<Connection>(invoiceDraftsUrl,contents);
}

export function joinInvoice(selection?:string) {
  return post<Connection|{choices:Choice[]}>(invoiceDraftsUrl+"/join",{selection});
}

const savedCode = (draft:Draft) => draft.mahd;

export function useInvoiceDraft(initial:Connection|null, saved:(code:string)=>void) {
  const [connection,setConnection] = useState(initial);
  const url = connection ? invoiceDraftsUrl+"/"+connection.handle : "";
  const {draft,apply,change,refresh,leave,leaveBody,done,connected,error,setError,expired,pending,setPending} =
    usePairedDraft<Draft,Edit>(url,initial?.draft,savedCode,saved);
  async function start(contents:Contents) {
    setError("");
    setPending(n=>n+1);
    try {
      const result = await startInvoice(contents);
      setConnection(result);
      apply(result.draft);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setPending(n=>n-1);
    }
  }

  const cash = useSharedField("cash",draft?.cash,change);
  const promotion = useSharedField("promotion",draft?.promotion,change);
  useLayoutEffect(()=>{
    leaveBody.current = JSON.stringify({fields:[cash.pending,promotion.pending].filter(Boolean)});
  },[cash.pending,promotion.pending]);
  const busy = pending > 0 || cash.dirty || promotion.dirty;
  async function chooseMember(details:MemberDetails|null) {
    setPending(n=>n+1);
    try {
      const result=await post<{member:CounterMember|null;draft:Draft}>(url+"/member",{
        expected:draft?.member?.code??null,details,
      });
      apply(result.draft);
      return result.member;
    } catch (e) {
      await refresh();
      throw e;
    } finally {setPending(n=>n-1)}
  }
  async function save(invoice:unknown) {
    if (!draft || busy || expired) return;
    setError("");
    try {
      const result = await post<CheckoutResult>(url+"/save",{version:draft.version,invoice});
      if (result.payment_ref !== undefined) {
        await refresh();
        return result.payment_ref;
      }
      if (!done.current) {
        done.current = true;
        saved(result.mahd);
      }
    } catch (e) {
      setError((e as Error).message);
      await refresh();
    }
  }
  return {draft,chooseMember,lookups:connection?.lookups,start,change,save,leave,refresh,cash,promotion,busy,connected,error,expired};
}

// Debounce typing without losing keystrokes while a previous write is in flight.
// A change on the other device must match the original value, or the server
// rejects the stale edit and the input returns to the shared value.
function useSharedField(action:Field, value:string|undefined, change:(edit:Edit)=>Promise<Draft|undefined>) {
  const [edit,setEdit] = useState<{value:string; expected:string}|null>(null);
  const [sending,setSending] = useState(false);
  useEffect(()=>{
    if (!edit || sending) return;
    const timer = window.setTimeout(async ()=>{
      setSending(true);
      const result = await change({action,...edit});
      setEdit(current=>!result || !current || current === edit ? null : {...current,expected:edit.value});
      setSending(false);
    },200);
    return ()=>window.clearTimeout(timer);
  },[edit,sending,action,change]);
  return {value:edit?.value ?? value ?? "", dirty:!!edit, pending:edit && {action,...edit},
    set:(next:string)=>setEdit(old=>({expected:old?.expected ?? value ?? "", value:next}))};
}
