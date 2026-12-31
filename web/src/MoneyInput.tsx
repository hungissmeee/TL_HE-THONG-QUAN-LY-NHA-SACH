import { useLayoutEffect, useRef, type InputHTMLAttributes } from "react";
import "./money-input.css";

type Props = Pick<InputHTMLAttributes<HTMLInputElement>,
  "aria-label" | "autoFocus" | "disabled" | "placeholder" | "readOnly" | "required"> & {
  value: string | number;
  onChange: (raw: string) => void;
  min?: number;
  max?: number;
  allowFractionalPaste?: boolean;
};

const format = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 2 });

// Old cash drafts and copied totals can use either Vietnamese or US grouping.
// Never turn malformed or fractional amounts into larger integers by stripping punctuation.
export function parseMoney(text: string): string | null {
  const value = text.trim();
  if (/^\d+(?:[.,]\d{1,2})?$/.test(value)) return value.replace(",", ".");
  if (/^\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?$/.test(value)) return value.replace(/\./g, "").replace(",", ".");
  if (/^\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?$/.test(value)) return value.replace(/,/g, "");
  if (/^\d{1,3}(?:\s\d{3})+(?:[.,]\d{1,2})?$/.test(value)) return value.replace(/\s/g, "").replace(",", ".");
  return null;
}

export function MoneyInput({ value, onChange, min = 0, max = 9_999_999_999_999.99,
  allowFractionalPaste = false, ...props }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const digitsAfter = useRef<number | null>(null);
  const amount = Number(value);
  const display = value === "" ? "" : format.format(amount);

  useLayoutEffect(() => {
    const field = input.current!;
    field.setCustomValidity(value !== "" && (!Number.isFinite(amount) || amount < min || amount > max)
      ? "Nhập số tiền từ " + format.format(min) + " đến " + format.format(max) + " đ." : "");

    // Keep the caret beside the same digits even when grouping moves to the left or right.
    if (digitsAfter.current !== null) {
      let pos = display.length;
      while (pos > 0 && digitsAfter.current > 0) {
        if (/\d/.test(display[--pos])) digitsAfter.current--;
      }
      field.setSelectionRange(pos, pos);
      digitsAfter.current = null;
    }
  }, [display, amount, min, max, value]);

  function edit(text: string, caret: number) {
    // Typing before the default zero must not multiply the amount by ten.
    if (display === "0" && text.slice(caret) === "0") text = text.slice(0, caret);
    const raw = text.replace(/\./g, "").replace(/,$/, "").replace(",", ".").replace(/^0+(?=\d)/, "");
    if (raw && !/^\d{1,15}(?:\.\d{1,2})?$/.test(raw)) return;
    if (raw === String(value)) return;
    digitsAfter.current = text.slice(caret).replace(/\D/g, "").length;
    onChange(raw);
  }

  function insertFormatted(text: string, start: number, end: number) {
    const raw = parseMoney(text.trim().replace(/\s*(?:₫|đ|vnđ|vnd)$/i, ""));
    if (raw === null) return;
    if (raw.includes(".")) {
      if (allowFractionalPaste && start === 0 && end === display.length && Number(raw) <= max) onChange(raw);
      return;
    }
    edit(display.slice(0, start) + raw + display.slice(end), start + raw.length);
  }

  return <span className="money-input">
    <input {...props} type="text" inputMode="numeric" autoComplete="off" ref={input} value={display}
      onFocus={event => {
        if (display === "0") event.currentTarget.select();
      }}
      onKeyDown={event => {
        if (!event.ctrlKey && !event.metaKey && event.key.length === 1 && !/\d/.test(event.key)) event.preventDefault();
      }}
      onPaste={event => {
        const text = event.clipboardData.getData("text");
        if (/^\d+$/.test(text)) return;
        event.preventDefault();
        const field = event.currentTarget;
        if (!field.readOnly) insertFormatted(text, field.selectionStart!, field.selectionEnd!);
      }}
      onChange={event => {
        const { data, inputType } = event.nativeEvent as InputEvent;
        const text = event.currentTarget.value;
        const pos = event.currentTarget.selectionStart!;
        if (data && /\D/.test(data)) {
          // Keyboard replacements and autofill can bypass keydown and paste.
          if (data.length > 1) insertFormatted(data, pos - data.length, display.length - (text.length - pos));
          return;
        }
        // Deleting just a generated dot should also remove the adjacent digit.
        if ((inputType === "deleteContentBackward" || inputType === "deleteContentForward")
          && display[pos] === "." && text === display.slice(0, pos) + display.slice(pos + 1)) {
          const index = inputType === "deleteContentBackward" ? pos - 1 : pos;
          edit(text.slice(0, index) + text.slice(index + 1), index);
          return;
        }
        // Removing the decimal comma from an existing price must not merge the cents into the đồng.
        if (display.includes(",") && !text.includes(",") && pos < text.length) return;
        edit(text, pos);
      }}/>
    {display && <span aria-hidden="true">đ</span>}
  </span>;
}
