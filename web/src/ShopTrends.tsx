import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowDown, ArrowUp, BookOpen, Check, Package, Search, TrendingUp, X } from "lucide-react";
import { apiRequest } from "./api";
import { ModalDialog } from "./ModalDialog";
import "./shop-trends.css";

type Item = {
  code: string; name: string; book: boolean; year: number | null;
  group: string | null; visible: boolean;
};
type Catalog = { revision: string; codes: string[]; items: Item[] };
const path = "/api/v1/products/trending/selection";
const filters = ["Tất cả", "Sách", "Sản phẩm khác", "Đã chọn"] as const;
const normalize = (s: string) => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d");

export function ShopTrends({ close, saved }: { close: () => void; saved: (count: number) => void }) {
  const [catalog, setCatalog] = useState<Catalog>();
  const [selected, setSelected] = useState(new Set<string>());
  const [filter, setFilter] = useState<typeof filters[number]>("Tất cả");
  const [search, setSearch] = useState("");
  const [newest, setNewest] = useState(true);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const list = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    setError("");
    setCatalog(undefined);
    apiRequest<Catalog>(path, {signal: controller.signal, cache: "no-store"}).then(data => {
      if (!controller.signal.aborted) {
        setCatalog(data);
        setSelected(new Set(data.codes));
      }
    }).catch(reason => {
      if (!controller.signal.aborted) setError(reason.message);
    });
    return () => controller.abort();
  }, [retry]);

  useEffect(() => { list.current?.scrollTo(0, 0); }, [search, filter, newest, retry]);
  const items = useMemo(() => {
    const term = normalize(search.trim());
    const rows = (catalog?.items ?? []).filter(item => {
      if ((filter === "Sách" && !item.book) || (filter === "Sản phẩm khác" && item.book)) return false;
      if (filter === "Đã chọn" && !selected.has(item.code)) return false;
      return !term || normalize([item.name, item.code, item.group, item.year].join(" ")).includes(term);
    });
    // The API returns the newest years first. Keep unknown years last in both directions.
    if (!newest) rows.sort((a, b) => (a.year ?? 10000) - (b.year ?? 10000));
    return rows;
  }, [catalog, search, filter, selected, newest]);

  const changed = catalog && (catalog.codes.length !== selected.size || catalog.codes.some(c => !selected.has(c)));
  async function save() {
    if (!catalog || !changed || pending) return;
    setPending(true);
    setError("");
    try {
      await apiRequest(path, {
        method: "PUT", body: JSON.stringify({revision: catalog.revision, codes: [...selected]}),
      });
      saved(selected.size);
    } catch (reason) {
      setError((reason as Error).message);
      setPending(false);
    }
  }

  function toggle(code: string) {
    setSelected(previous => {
      const next = new Set(previous);
      if (next.has(code)) next.delete(code);
      else next.add(code);
      return next;
    });
  }

  return <ModalDialog className="trend-picker" label="Sản phẩm xu hướng" onDismiss={() => !pending && close()}>
    <header>
      <h2><TrendingUp aria-hidden="true" size={23}/>Sản phẩm xu hướng</h2>
      <button className="icon-button" aria-label="Đóng" disabled={pending} onClick={close}><X size={20}/></button>
    </header>
    <div className="trend-controls">
      <label className="search-input-wrap"><Search size={18} aria-hidden="true"/>
        <input type="search" aria-label="Tìm sản phẩm xu hướng" placeholder="Tìm tên, mã hoặc năm" value={search}
          onChange={e => setSearch(e.target.value)}/>
      </label>
      <div className="trend-filters" role="group" aria-label="Lọc sản phẩm xu hướng">
        {filters.map(option => <button key={option} aria-pressed={filter === option} onClick={() => setFilter(option)}>
          {option}{option === "Đã chọn" && <span> {selected.size}</span>}
        </button>)}
      </div>
    </div>
    {error && <div className="trend-error" role="alert">{error}
      <button onClick={() => setRetry(n => n + 1)}>Tải lại</button></div>}
    <div className="trend-list-heading">
      <span>{catalog ? items.length + " sản phẩm" : "Sản phẩm"}</span>
      <button onClick={() => setNewest(n => !n)}>{newest ? "Năm mới nhất" : "Năm cũ nhất"}
        {newest ? <ArrowDown size={16}/> : <ArrowUp size={16}/>}
      </button>
    </div>
    <div className="trend-list" ref={list}>
      {!catalog && !error && <p role="status">Đang tải sản phẩm…</p>}
      {catalog && !items.length && <p>{filter === "Đã chọn" && !selected.size
        ? "Chưa chọn sản phẩm nào." : "Không tìm thấy sản phẩm phù hợp."}</p>}
      {items.map(item => {
        const checked = selected.has(item.code);
        const yearLabel = item.book ? "Xuất bản" : "Sản xuất";
        return <label key={item.code} className="trend-row" data-checked={checked}>
          <input type="checkbox" checked={checked} aria-label={item.name + " · " + item.code}
            disabled={pending || (!item.visible && !catalog?.codes.includes(item.code))}
            onChange={() => toggle(item.code)}/>
          <span className="trend-product">
            <strong>{item.name}</strong>
            <small>{item.book ? <BookOpen size={14}/> : <Package size={14}/>}
              {item.code}{item.group && " · " + item.group}{!item.visible && " · Đang ẩn"}
            </small>
          </span>
          <span className="trend-year"><small>{yearLabel}</small>{item.year ?? "Chưa rõ"}</span>
        </label>;
      })}
    </div>
    <footer>
      <span><TrendingUp size={16}/>Đã chọn {selected.size}</span>
      <button className="secondary-button" disabled={pending} onClick={close}>Hủy</button>
      <button className="primary-button" disabled={!changed || pending} onClick={save}>
        <Check size={17}/>{pending ? "Đang lưu…" : "Lưu thay đổi"}
      </button>
    </footer>
  </ModalDialog>;
}
