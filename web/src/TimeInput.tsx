import { useId, useLayoutEffect, useRef, useState } from "react";
import { Clock3 } from "lucide-react";
import "./time-input.css";

type Props = {
  value: string;
  onChange: (value: string) => void;
  label: string;
  seconds?: boolean;
  showLabel?: boolean;
};

const parts = ["Giờ", "Phút", "Giây"];
const twoDigits = (n: number) => String(n).padStart(2, "0");

// Native time inputs can still show AM/PM even when the page language is Vietnamese.
export function TimeInput({ value, onChange, label, seconds = false, showLabel }: Props) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const field = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const picker = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const format = seconds ? "HH:mm:ss" : "HH:mm";
  const pattern = "(?:[01][0-9]|2[0-3]):[0-5][0-9]" + (seconds ? ":[0-5][0-9]" : "");
  const title = "Chọn " + label.toLowerCase();
  const units = parts.slice(0, seconds ? 3 : 2);
  const digits = value.split(":");
  const selected = units.map((_, i) => {
    const n = Number(digits[i]);
    return Number.isInteger(n) && n >= 0 && n < (i === 0 ? 24 : 60) ? n : 0;
  });

  useLayoutEffect(() => {
    if (!open) return;
    const panel = picker.current!;
    const anchor = field.current!;
    // A browser may deliver the scroll that revealed the field just after the click.
    // Keep the picker attached while the field is visible in its scrolling form.
    function position(event?: Event) {
      if (event?.target instanceof Node && anchor.contains(event.target)) return;
      const rect = anchor.getBoundingClientRect();
      const bounds = anchor.closest("form")?.getBoundingClientRect();
      if (bounds && (rect.bottom <= bounds.top || rect.top >= bounds.bottom)) {
        setOpen(false);
        return;
      }
      const height = panel.offsetHeight;
      const above = rect.bottom + height + 6 > window.innerHeight && rect.top > window.innerHeight - rect.bottom;
      const top = above ? rect.top - height - 6 : rect.bottom + 6;
      panel.style.top = Math.max(6, Math.min(top, window.innerHeight - height - 6)) + "px";
      panel.style.left = Math.max(6, Math.min(rect.right - panel.offsetWidth, window.innerWidth - panel.offsetWidth - 6)) + "px";
    }
    position();
    for (const option of panel.querySelectorAll<HTMLElement>("input:checked")) {
      const row = option.parentElement!;
      const list = row.parentElement!;
      list.scrollTop = row.offsetTop - (list.clientHeight - row.offsetHeight) / 2;
    }
    if (document.activeElement !== input.current) panel.querySelector<HTMLInputElement>("input:checked")?.focus({preventScroll:true});

    function closeOutside(event: Event) {
      if (!(event.target instanceof Node) || !anchor.contains(event.target)) setOpen(false);
    }
    document.addEventListener("pointerdown", closeOutside, true);
    document.addEventListener("focusin", closeOutside);
    document.addEventListener("scroll", position, true);
    window.addEventListener("resize", position);
    return () => {
      document.removeEventListener("pointerdown", closeOutside, true);
      document.removeEventListener("focusin", closeOutside);
      document.removeEventListener("scroll", position, true);
      window.removeEventListener("resize", position);
    };
  }, [open]);

  function setTime(next: string) {
    input.current?.setCustomValidity("");
    onChange(next);
  }
  function finish(apply: boolean) {
    if (apply) setTime(selected.map(twoDigits).join(":"));
    setOpen(false);
    trigger.current?.focus({preventScroll:true});
  }

  const control = <div className="time-control" ref={field} onKeyDown={event => {
    if (event.key === "ArrowDown" && event.altKey) {
      event.preventDefault();
      trigger.current?.focus();
      setOpen(true);
      picker.current?.querySelector<HTMLInputElement>("input:checked")?.focus();
    } else if (open && (event.key === "Escape" || event.key === "Enter")) {
      event.preventDefault();
      event.stopPropagation();
      finish(event.key === "Enter");
    }
  }}>
    <input ref={input} id={id} type="text" inputMode="numeric" autoComplete="off" required
      aria-label={showLabel ? undefined : label} aria-controls={open ? id + "-picker" : undefined}
      className="time-input" placeholder={format} value={value} pattern={pattern}
      title={"Định dạng 24 giờ (" + format + ")"} maxLength={format.length}
      onPointerDown={event => {
        // Open the picker before the mobile keyboard. A second tap still allows typing.
        if (event.pointerType === "touch" && !open) {
          event.preventDefault();
          trigger.current?.focus({preventScroll:true});
        }
      }}
      onClick={() => setOpen(true)}
      onInvalid={event => event.currentTarget.setCustomValidity(
        "Nhập giờ theo dạng " + format + (seconds ? " (00:00:00 – 23:59:59)." : " (00:00 – 23:59).")
      )}
      onChange={event => {
        setOpen(false);
        let next = event.currentTarget.value;
        // Numeric phone keyboards have no colon. Insert separators as digits are entered.
        if (next.length > value.length || /^\d+$/.test(next)) {
          next = next.replace(/^(\d{2})(\d)/, "$1:$2");
          if (seconds) next = next.replace(/^(\d{2}:\d{2})(\d)/, "$1:$2");
        }
        setTime(next);
      }}/>
    <button ref={trigger} type="button" title={title} className="time-toggle" aria-expanded={open}
      aria-controls={open ? id + "-picker" : undefined} onClick={() => setOpen(!open)}>
      <Clock3 size={17} aria-hidden="true"/>
    </button>
    {open && <div className="time-picker" ref={picker} id={id + "-picker"} role="group" aria-label={title}>
      <div className="time-columns">
        {units.map((unit, index) => <div key={unit} role="radiogroup" aria-label={unit}>
          <strong>{unit}</strong>
          <div className="time-options">
            {Array.from({length: index === 0 ? 24 : 60}, (_, n) =>
              <label key={n}>
                <input type="radio" name={id + unit} checked={selected[index] === n} onChange={() => {
                  const next = [...selected];
                  next[index] = n;
                  setTime(next.map(twoDigits).join(":"));
                }}/>
                {twoDigits(n)}
              </label>)}
          </div>
        </div>)}
      </div>
      <button className="primary-button" type="button" onClick={() => finish(true)}>Xong</button>
    </div>}
  </div>;
  return showLabel ? <div className="time-field"><label htmlFor={id}>{label} *</label>{control}</div> : control;
}
