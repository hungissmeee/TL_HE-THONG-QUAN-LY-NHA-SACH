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
  const numberText = value === "" || !Number.isFinite(amount) ? "" : format.format(amount);
  const display = numberText && numberText + " đ";

  useLayoutEffect(() => {
    const field = input.current!;
    field.setCustomValidity(value !== "" && (!Number.isFinite(amount) || amount < min || amount > max)
      ? "Nhập số tiền từ " + format.format(min) + " đến " + format.format(max) + " đ." : "");

    // Keep the caret beside the same digits even when grouping moves to the left or right.
    if (digitsAfter.current !== null) {
      let pos = numberText.length;
      while (pos > 0 && digitsAfter.current > 0) {
        if (/\d/.test(numberText[--pos])) digitsAfter.current--;
      }
      field.setSelectionRange(pos, pos);
      digitsAfter.current = null;
    }
  }, [numberText, amount, min, max, value]);

  // Unchanged and rejected edits do not trigger another render.
  function restoreCaret(position: number) {
    const field = input.current!;
    if (field.value !== display) field.value = display;
    const pos = Math.min(position, numberText.length);
    field.setSelectionRange(pos, pos);
  }

  // Repeated End presses or clicks at the same offset may not fire another React select event.
  // Leave ranges intact so select-all, copy and cut include the unit.
  function constrainCaret() {
    const field = input.current!;
    if (field.selectionStart === field.selectionEnd && field.selectionStart! > numberText.length) {
      field.setSelectionRange(numberText.length, numberText.length);
    }
  }

  // Only the number participates in edits, even when the selection includes the unit.
  function edit(start: number, end: number, inserted: string, inputType?: string) {
    start = Math.min(start, numberText.length);
    end = Math.min(end, numberText.length);
    if (start === end && !inserted) return false;
    if (inserted && !/^\d+$/.test(inserted)) {
      const parsed = parseMoney(inserted.trim().replace(/\s*(?:₫|đ|vnđ|vnd)$/i, ""));
      if (parsed === null) return false;
      if (parsed.includes(".") && (!allowFractionalPaste || start !== 0
        || end !== numberText.length || Number(parsed) > max)) return false;
      inserted = parsed.replace(".", ",");
    }

    // Deleting a generated dot should remove the adjacent digit instead.
    if (numberText.slice(start, end) === ".") {
      if (inputType === "deleteContentBackward") start--;
      if (inputType === "deleteContentForward") end++;
    }
    // Never join a remaining fraction to the whole part by deleting the comma.
    if (end < numberText.length && numberText.slice(start, end).includes(",")) return false;
    if (numberText === "0" && start === 0 && inserted) end = 1;

    const after = numberText.slice(end);
    const text = numberText.slice(0, start) + inserted + after;
    const raw = text.replace(/\./g, "").replace(/,$/, "").replace(",", ".").replace(/^0+(?=\d)/, "");
    if (raw && !/^\d{1,15}(?:\.\d{1,2})?$/.test(raw)) return false;
    if (raw === String(value)) {
      restoreCaret(end);
      return true;
    }
    digitsAfter.current = after.replace(/\D/g, "").length;
    onChange(raw);
    return true;
  }

  return <input {...props} className="money-input" type="text" inputMode="numeric" autoComplete="off"
    ref={input} value={display}
    onFocus={event => {
      if (numberText === "0") event.currentTarget.select();
    }}
    onSelect={constrainCaret} onClick={constrainCaret} onKeyUp={constrainCaret}
    onKeyDown={event => {
      if (!event.ctrlKey && !event.metaKey && event.key.length === 1 && !/\d/.test(event.key)) event.preventDefault();
    }}
    onPaste={event => {
      event.preventDefault();
      const field = event.currentTarget;
      const text = event.clipboardData.getData("text");
      if (text && !field.readOnly && !field.disabled) edit(field.selectionStart!, field.selectionEnd!, text);
    }}
    onChange={event => {
      const field = event.currentTarget;
      const { data, inputType } = event.nativeEvent as InputEvent;
      // Infer the replaced range from the unchanged text on either side of the native edit.
      const caret = field.selectionStart!;
      const replaceAll = data == null && !inputType?.startsWith("delete");
      const start = replaceAll ? 0 : caret - (data?.length ?? 0);
      const end = replaceAll ? display.length : display.length - (field.value.length - caret);
      if (!edit(start, end, replaceAll ? field.value : data ?? "", inputType)) restoreCaret(start);
    }}/>;
}
