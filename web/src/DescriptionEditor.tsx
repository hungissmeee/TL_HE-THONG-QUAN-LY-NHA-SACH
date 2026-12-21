import { useId, useRef, useState } from "react";
import { Bold, Eye, Italic, List, ListOrdered, Strikethrough, Underline } from "lucide-react";
import { Description, listPrefix, type Mark } from "./Description";
import "./description-editor.css";

const tools = [
  { mark: "**", label: "In đậm", icon: Bold, key: "b" },
  { mark: "*", label: "In nghiêng", icon: Italic, key: "i" },
  { mark: "++", label: "Gạch chân", icon: Underline, key: "u" },
  { mark: "~~", label: "Gạch ngang", icon: Strikethrough, key: "" },
] as const;

export function DescriptionEditor({ label, initial, placeholder, rows, maxLength, disabled, onFormat }: {
  label: string; initial?: string | null; placeholder: string;
  rows: number; maxLength: number; disabled: boolean; onFormat?: () => void;
}) {
  const id = useId();
  const input = useRef<HTMLTextAreaElement>(null);
  const [text, setText] = useState(initial ?? "");
  const [preview, setPreview] = useState(false);
  const [warning, setWarning] = useState("");

  function replace(start: number, end: number, replacement: string, inset = 0) {
    const field = input.current!;
    field.focus();
    if (field.value.length - (end - start) + replacement.length > maxLength) {
      setWarning("Không đủ chỗ cho ký hiệu. Hãy rút ngắn nội dung trước khi định dạng.");
      return false;
    }
    field.setRangeText(replacement, start, end);
    field.setSelectionRange(start + inset, start + replacement.length - inset);
    setText(field.value);
    onFormat?.();
    setWarning("");
    return true;
  }

  function format(mark: Mark) {
    const { value, selectionStart, selectionEnd } = input.current!;
    let start = selectionStart, end = selectionEnd;
    while (start < end && /\s/.test(value[start])) start++;
    while (end > start && /\s/.test(value[end - 1])) end--;
    const selected = value.slice(start, end);
    const before = value.slice(0, start), after = value.slice(end);
    // A pair of stars means bold, not an italic wrapper to be removed.
    const wrapped = (left: string, right: string) => left.endsWith(mark) && right.startsWith(mark)
      && !(mark === "*" && left.endsWith("**") && !left.endsWith("***") && right.startsWith("**"));
    const hasMark = (part: string) => part.length >= mark.length * 2 && wrapped(part, part);
    const toggle = (part: string) => hasMark(part) ? part.slice(mark.length, -mark.length) : mark + part + mark;
    if (selected.includes("\n") || ((!before || before.endsWith("\n")) && listPrefix.test(selected))) {
      // Keep list prefixes outside the marks so each item renders independently.
      const lines = selected.split("\n").map(line => {
        const prefix = line.match(listPrefix)?.[0] ?? "";
        const content = line.slice(prefix.length);
        return { prefix, content, body: content.trim() };
      });
      const remove = lines.every(({ body }) => !body || hasMark(body));
      const next = lines.map(({ prefix, content, body }) => {
        if (!body || hasMark(body) !== remove) return prefix + content;
        return prefix + content.replace(body, () => toggle(body));
      });
      replace(start, end, next.join("\n"));
    } else if (wrapped(before, after)) {
      replace(start - mark.length, end + mark.length, selected);
    } else {
      replace(start, end, toggle(selected), hasMark(selected) ? 0 : mark.length);
    }
  }

  function list(ordered: boolean) {
    const { value, selectionStart, selectionEnd } = input.current!;
    const start = value.slice(0, selectionStart).lastIndexOf("\n") + 1;
    const next = value.indexOf("\n", Math.max(selectionStart, selectionEnd - 1));
    const end = next < 0 ? value.length : next;
    const lines = value.slice(start, end).split("\n");
    const remove = lines.every(line => listPrefix.test(line) && line.startsWith("-") !== ordered);
    const result = lines.map((line, index) => {
      const body = line.replace(listPrefix, "");
      return remove ? body : (ordered ? (index + 1) + ". " : "- ") + body;
    }).join("\n");
    if (replace(start, end, result) && selectionStart === selectionEnd) {
      const caret = Math.max(start, selectionStart + result.length - (end - start));
      input.current!.setSelectionRange(caret, caret);
    }
  }

  return <div className="description-editor span-2">
    <label htmlFor={id}>{label}</label>
    <div className="description-tools" role="group" aria-label="Định dạng văn bản"
      onMouseDown={event => event.preventDefault()}>
      {tools.map(({ mark, label, icon: Icon, key }) => <button key={mark} type="button" disabled={disabled}
        aria-label={label} title={label + (key ? " (Ctrl+" + key.toUpperCase() + ")" : "") + " · " + mark + "chữ" + mark}
        onClick={() => format(mark)}><Icon size={17}/></button>)}
      <button type="button" title="Danh sách dấu đầu dòng" aria-label="Danh sách dấu đầu dòng"
        disabled={disabled} onClick={() => list(false)}><List size={18}/></button>
      <button type="button" title="Danh sách đánh số" aria-label="Danh sách đánh số"
        disabled={disabled} onClick={() => list(true)}><ListOrdered size={18}/></button>
      <button type="button" className="description-toggle" aria-label="Xem trước" title="Xem trước"
        aria-pressed={preview} onClick={() => setPreview(!preview)}>
        <Eye size={17}/><span>Xem trước</span>
      </button>
    </div>
    <textarea ref={input} id={id} name="description" rows={rows} maxLength={maxLength} placeholder={placeholder}
      value={text} disabled={disabled} aria-describedby={id + "-hint"}
      onChange={event => { setText(event.target.value); setWarning(""); }}
      onKeyDown={event => {
        if (!(event.ctrlKey || event.metaKey) || event.altKey || event.nativeEvent.isComposing) return;
        const tool = tools.find(item => item.key === event.key.toLowerCase());
        if (tool) { event.preventDefault(); format(tool.mark); }
      }}/>
    <div className="description-hints">
      <span id={id + "-hint"}>Bôi đen chữ rồi chọn định dạng, hoặc gõ **đậm**, *nghiêng*, ++gạch chân++, ~~gạch ngang~~.</span>
      <span>{text.length.toLocaleString("vi-VN")} / {maxLength.toLocaleString("vi-VN")}</span>
    </div>
    {warning && <small role="alert">{warning}</small>}
    {preview && <div className="description-preview" role="region" aria-label="Xem trước mô tả">
      <div className="description-preview-heading">Xem trước</div>
      <Description text={text.trim() || "Nhập nội dung để xem trước."}/>
    </div>}
  </div>;
}
