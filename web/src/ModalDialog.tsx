import { useLayoutEffect, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";

export function ModalDialog({label, className, onDismiss, children}: {
  label:string; className:string; onDismiss:()=>void; children:ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return createPortal(
    <dialog ref={ref} className={className} aria-label={label}
      onCancel={event=>{event.preventDefault(); onDismiss();}}
      onClick={event=>{
        if (event.target !== event.currentTarget) return;
        const rect = event.currentTarget.getBoundingClientRect();
        if (event.clientX < rect.left || event.clientX > rect.right ||
            event.clientY < rect.top || event.clientY > rect.bottom) onDismiss();
      }}>
      {children}
    </dialog>, document.body);
}
