import { useState } from "react";
import { Minus, Plus } from "lucide-react";

type Props = {
  label: string;
  value: number;
  min?: number;
  max: number;
  disabled?: boolean;
  onChange: (value: number) => void;
  // Cart changes go to the server. Local forms can update totals while typing.
  commitOnBlur?: boolean;
  // Staff must explicitly correct invalid quantities on online return requests.
  requireCorrection?: boolean;
};

export function QuantityInput({ label, value, min = 1, max, disabled, onChange, commitOnBlur, requireCorrection }: Props) {
  const [draft, setDraft] = useState<string | null>(null);
  const locked = disabled || max < min;
  const current = draft ? Number(draft) : value;
  const bound = (n: number) => Math.min(max, Math.max(min, n));
  const action = label.charAt(0).toLowerCase() + label.slice(1);

  function commit(next: number) {
    setDraft(null);
    if (!locked && next !== value) onChange(next);
  }

  return <div className="quantity-input" onBlur={event => {
    // Moving to a step button must not submit the draft before the click.
    if (event.currentTarget.contains(event.relatedTarget)) return;
    if (draft) commit(bound(current));
    else setDraft(null);
  }}>
    <button type="button" aria-label={"Giảm " + action} disabled={locked || current <= min}
      onMouseDown={event => event.preventDefault()} onClick={() => commit(bound(current - 1))}><Minus size={16} /></button>
    <input type="number" inputMode="numeric" aria-label={label} min={min} max={max} step={1}
      disabled={locked} value={draft ?? value}
      onFocus={event => event.currentTarget.select()}
      onKeyDown={event => {
        if (event.key === "Enter") {
          event.preventDefault();
          event.currentTarget.blur();
        } else if (event.key === "Escape") {
          setDraft(null);
        } else if (["e", "E", "-", "+", ".", ","].includes(event.key)) {
          event.preventDefault();
        }
      }}
      onChange={event => {
        const text = event.target.value;
        if (!/^\d*$/.test(text)) return;
        if (!text || commitOnBlur) setDraft(text);
        else commit(requireCorrection ? Number(text) : bound(Number(text)));
      }} />
    <button type="button" aria-label={"Tăng " + action} disabled={locked || current >= max}
      onMouseDown={event => event.preventDefault()} onClick={() => commit(bound(current + 1))}><Plus size={16} /></button>
  </div>;
}
