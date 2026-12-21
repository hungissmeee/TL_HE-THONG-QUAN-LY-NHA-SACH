import { useEffect, useId, useRef, useState } from "react";
import { ChevronDown, LockKeyhole } from "lucide-react";

export type Supplier = { code: string; name: string };

function normalize(text: string) {
  return text.trim().toLowerCase().normalize("NFD").replace(/\p{M}/gu, "").replace(/đ/g, "d");
}

export function SupplierPicker({ suppliers, value, disabled, onChange }: {
  suppliers: Supplier[];
  value: Supplier | string;
  disabled: boolean;
  onChange: (value: Supplier | string) => void;
}) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const locked = typeof value !== "string";
  const expanded = open && !locked && !disabled;
  const display = locked ? value.code + " · " + value.name : value;
  const term = locked ? "" : normalize(value);
  const matches = term
    ? suppliers.filter(item => normalize(item.code + " " + item.name).includes(term))
    : suppliers;

  useEffect(() => {
    if (expanded) input.current?.focus();
  }, [expanded]);

  useEffect(() => {
    if (expanded && active >= 0) {
      document.getElementById(id + "-" + active)?.scrollIntoView({ block: "nearest" });
    }
  }, [expanded, active, id]);

  function close() {
    setOpen(false);
    setActive(-1);
  }

  function choose(item: Supplier) {
    onChange(item);
    close();
  }

  return <div className="import-supplier-field">
    <label htmlFor={id}>Nhà cung cấp</label>
    <div className="import-supplier-entry">
      <input ref={input} id={id} role="combobox" autoComplete="off" maxLength={250}
        aria-autocomplete="list" aria-expanded={expanded} aria-controls={expanded ? id + "-list" : undefined}
        aria-activedescendant={expanded && active >= 0 ? id + "-" + active : undefined}
        disabled={disabled} readOnly={locked}
        value={display} title={locked ? display : undefined}
        placeholder={expanded ? "Tìm theo mã hoặc tên" : "Chọn nhà cung cấp"}
        onFocus={() => { if (!locked) setOpen(true); }}
        onClick={() => { if (!locked) setOpen(true); }}
        onChange={event => {
          onChange(event.target.value);
          setActive(-1);
          setOpen(true);
        }}
        onBlur={close}
        onKeyDown={event => {
          if (locked || event.nativeEvent.isComposing) return;
          if (event.key === "Escape") close();
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            setOpen(true);
            if (matches.length) setActive(event.key === "ArrowDown"
              ? Math.min(active + 1, matches.length - 1)
              : active < 0 ? matches.length - 1 : Math.max(0, active - 1));
          }
          if (event.key === "Enter" && expanded) {
            event.preventDefault();
            if (matches[active]) choose(matches[active]);
            else if (term && matches.length === 1) choose(matches[0]);
          }
        }}/>
      {locked ? <button type="button" className="import-supplier-unlock" disabled={disabled}
        aria-label="Mở khóa nhà cung cấp" title="Mở khóa để đổi nhà cung cấp"
        onClick={() => { onChange(""); setOpen(true); }}>
        <LockKeyhole size={17} aria-hidden="true"/>
      </button> : <ChevronDown size={17} aria-hidden="true"/>}
      {expanded && <div className="import-supplier-results" id={id + "-list"} role="listbox"
        aria-label="Nhà cung cấp" onMouseDown={event => event.preventDefault()}>
        {matches.map((item, index) => <button key={item.code} id={id + "-" + index}
          type="button" role="option" tabIndex={-1} aria-selected={active === index}
          onClick={() => choose(item)}>
          <strong>{item.code}</strong><span>{item.name}</span>
        </button>)}
        {!matches.length && <span role="status">Không tìm thấy nhà cung cấp phù hợp.</span>}
      </div>}
    </div>
    {!locked && !expanded && term && <small role="status">Hãy chọn nhà cung cấp trong danh sách.</small>}
  </div>;
}
