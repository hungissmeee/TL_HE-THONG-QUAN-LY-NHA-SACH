import { useLayoutEffect, useRef, type MouseEvent, type PointerEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";

function isBackdrop({ target, currentTarget, clientX, clientY }: PointerEvent<HTMLElement>) {
  if (target !== currentTarget) return false;
  // Native dialogs also receive events for their ::backdrop.
  if (!(currentTarget instanceof HTMLDialogElement)) return true;
  const rect = currentTarget.getBoundingClientRect();
  return clientX < rect.left || clientX >= rect.right || clientY < rect.top || clientY >= rect.bottom;
}

function useBackdropDismiss(onDismiss?: () => void) {
  const press = useRef<{ id: number; x: number; y: number } | null>(null);
  const clickedBackdrop = useRef(false);
  return {
    // A click can target the backdrop when a text selection ends outside.
    onPointerDownCapture(event: PointerEvent<HTMLElement>) {
      clickedBackdrop.current = false;
      press.current = onDismiss && event.isPrimary && event.button === 0 && isBackdrop(event)
        ? { id: event.pointerId, x: event.clientX, y: event.clientY } : null;
    },
    onPointerCancelCapture() {
      press.current = null;
      clickedBackdrop.current = false;
    },
    onPointerUpCapture(event: PointerEvent<HTMLElement>) {
      const start = press.current;
      press.current = null;
      clickedBackdrop.current = start?.id === event.pointerId && isBackdrop(event)
        && Math.hypot(event.clientX - start.x, event.clientY - start.y) < 5;
    },
    onClick(event: MouseEvent<HTMLElement>) {
      if (!clickedBackdrop.current) return;
      clickedBackdrop.current = false;
      if (event.target === event.currentTarget) onDismiss?.();
    },
  };
}

export function ModalBackdrop({ onDismiss, className, children }: {
  onDismiss?: () => void; className?: string; children: ReactNode;
}) {
  const handlers = useBackdropDismiss(onDismiss);
  return <div className={className ? "modal-backdrop " + className : "modal-backdrop"} {...handlers}>
    {children}
  </div>;
}

export function ModalDialog({label, className, onDismiss, children}: {
  label:string; className:string; onDismiss:()=>void; children:ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const handlers = useBackdropDismiss(onDismiss);
  useLayoutEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return createPortal(
    <dialog ref={ref} className={className} aria-label={label} {...handlers}
      onCancel={event=>{
        // React propagates Escape through portals to the dialog behind this one.
        event.stopPropagation();
        event.preventDefault();
        onDismiss();
      }}>
      {children}
    </dialog>, document.body);
}
