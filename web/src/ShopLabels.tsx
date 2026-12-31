import { Pagination, usePagedRows } from "./Pagination";
import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowDown, ArrowUp, Check, Flame, RotateCcw, Search, Tags, TrendingUp, X } from "lucide-react";
import { apiRequest } from "./api";
import { ModalDialog } from "./ModalDialog";
import "./shop-labels.css";

type Label = "trending" | "popular";
type Overrides = Record<Label, boolean | null>;
type Item = Overrides & {
  code: string | null; group_id: number | null; revision: string | null; name: string;
  members: {code: string; name: string; book: boolean}[];
  auto_trending: boolean; auto_popular: boolean;
  last_import: string | null; sold: number | null; rank: number | null;
};
const path = "/api/v1/products/shop-labels";
const views = ["Tất cả", "Đang hiện", "Ngoại lệ"] as const;
const modes = [[null, "Tự động"], [true, "Luôn hiện"], [false, "Luôn ẩn"]] as const;
const normalize = (s: string) => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d");
const dateLabel = (s: string) => s.slice(0, 10).split("-").reverse().join("/");

export function ShopLabels({ close, saved }: { close: () => void; saved: (count: number) => void }) {
  const [catalog, setCatalog] = useState<Item[]>();
  const [edits, setEdits] = useState(new Map<Item, Overrides>());
  const [label, setLabel] = useState<Label>("trending");
  const [filter, setFilter] = useState<typeof views[number]>("Tất cả");
  const [kind, setKind] = useState("");
  const [search, setSearch] = useState("");
  const [descending, setDescending] = useState(true);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const list = useRef<HTMLDivElement>(null);
  const trend = label === "trending";

  useEffect(() => {
    const controller = new AbortController();
    setError("");
    setCatalog(undefined);
    setEdits(new Map());
    apiRequest<{items: Item[]}>(path, {signal: controller.signal, cache: "no-store"}).then(data => {
      if (!controller.signal.aborted) setCatalog(data.items);
    }).catch(reason => {
      if (!controller.signal.aborted) setError(reason.message);
    });
    return () => controller.abort();
  }, [retry]);

  const rows = useMemo(() => {
    const term = normalize(search.trim());
    return (catalog ?? []).map(item => {
      const mode = (edits.get(item) ?? item)[label];
      const auto = trend ? item.auto_trending : item.auto_popular;
      const active = item.rank !== null && (mode ?? auto);
      return {item, mode, auto, active};
    }).filter(({item, active, mode}) => {
      if (filter === "Đang hiện" && !active) return false;
      if (filter === "Ngoại lệ" && mode === null) return false;
      if (kind && !item.members.some(m => m.book === (kind === "book"))) return false;
      return !term || normalize([item.name, item.code, ...item.members.map(m => m.code+" "+m.name)].join(" ")).includes(term);
    }).sort(({item: a}, {item: b}) => {
      if (a.rank === null || b.rank === null) return Number(a.rank === null) - Number(b.rank === null);
      if (trend && (!a.last_import || !b.last_import)) return Number(!a.last_import) - Number(!b.last_import);
      const order = trend ? (a.last_import ?? "").localeCompare(b.last_import ?? "") : b.rank - a.rank;
      return (descending ? -order : order) || a.name.localeCompare(b.name, "vi");
    });
  }, [catalog, search, filter, kind, edits, label, trend, descending]);

  const pages = usePagedRows(rows, [label,search,filter,kind,descending,retry]);
  useEffect(() => { list.current?.scrollTo(0, 0); }, [label,search,filter,kind,descending,retry,pages.pagination.page,pages.pagination.size]);

  function change(item: Item, mode: boolean | null) {
    setEdits(previous => {
      const next = new Map(previous);
      const {trending, popular} = next.get(item) ?? item;
      const values = item.rank === null ? {trending:null, popular:null} : {trending, popular, [label]:mode};
      if (values.trending === item.trending && values.popular === item.popular) next.delete(item);
      else next.set(item, values);
      return next;
    });
  }

  async function save() {
    if (!edits.size || pending) return;
    setPending(true);
    setError("");
    const changes = Array.from(edits, ([{code, group_id, revision}, values]) => ({code, group_id, revision, ...values}));
    try {
      await apiRequest(path, {method:"PUT", body:JSON.stringify({changes})});
      saved(changes.length);
    } catch (reason) {
      setError((reason as Error).message);
      setPending(false);
    }
  }

  function switchLabel(target: Label) {
    setLabel(target);
    setDescending(true);
  }

  return <ModalDialog className="trend-picker" label="Nhãn sản phẩm" onDismiss={() => !pending && close()}>
    <header>
      <h2><Tags aria-hidden="true" size={23}/>Nhãn sản phẩm</h2>
      <button className="icon-button" aria-label="Đóng" disabled={pending} onClick={close}><X size={20}/></button>
    </header>
    <div className="trend-controls">
      <div className="label-switch" role="group" aria-label="Chọn nhãn">
        <button aria-pressed={trend} onClick={() => switchLabel("trending")}><TrendingUp size={18}/>Xu hướng</button>
        <button aria-pressed={!trend} onClick={() => switchLabel("popular")}><Flame size={18}/>Phổ biến</button>
      </div>
      <p className="label-rule">{trend
        ? "Tự động gắn cho hàng nhập trong 30 ngày qua, kể cả nhập bổ sung."
        : "Tự động gắn cho top 10 theo số bán ròng trong 30 ngày qua, tối thiểu 5 đơn vị."}</p>
      <label className="search-input-wrap"><Search size={18} aria-hidden="true"/>
        <input type="search" aria-label="Tìm sản phẩm" placeholder="Tìm tên, mã sản phẩm hoặc nhóm" value={search}
          onChange={e => setSearch(e.target.value)}/>
      </label>
      <div className="trend-filters" role="group" aria-label="Lọc sản phẩm">
        {views.map(option => <button key={option} aria-pressed={filter === option} onClick={() => setFilter(option)}>
          {option}
        </button>)}
        <select aria-label="Loại sản phẩm" value={kind} onChange={e=>setKind(e.target.value)}>
          <option value="">Mọi loại</option><option value="book">Sách</option><option value="other">Sản phẩm khác</option>
        </select>
      </div>
    </div>
    {error && <div className="trend-error" role="alert">{error}
      <button onClick={() => setRetry(n => n + 1)}>{edits.size ? "Bỏ sửa và tải lại" : "Tải lại"}</button></div>}
    <div className="trend-list-heading">
      <span>{catalog ? rows.length + " kết quả" : "Sản phẩm"}</span>
      <button onClick={() => setDescending(n => !n)}>{trend ? (descending ? "Nhập mới nhất" : "Nhập lâu nhất")
        : (descending ? "Bán nhiều nhất" : "Bán ít nhất")}
        {descending ? <ArrowDown size={16}/> : <ArrowUp size={16}/>}
      </button>
    </div>
    <Pagination {...pages.pagination}>
      <div className="trend-list" ref={list}>
      {!catalog && !error && <p role="status">Đang tải sản phẩm…</p>}
      {catalog && !rows.length && <p>{filter === "Ngoại lệ" && !search && !kind
        ? "Chưa có ngoại lệ cho nhãn này." : "Không tìm thấy sản phẩm phù hợp."}</p>}
      {pages.visible.map(({item, mode, active, auto}) => <div key={item.code === null ? "G"+item.group_id : "P"+item.code}
        className="trend-row" data-active={active} role="group" aria-label={item.name}>
        <div className="trend-product">
          <strong>{item.name}</strong>
          <small>{item.code ?? "Nhóm · "+item.members.length+" phiên bản"}
            <span>{item.rank === null ? "Không hiển thị riêng" : active ? "Có nhãn" : "Không gắn"}</span>
          </small>
        </div>
        <span className="trend-metric">
          {item.rank === null ? "—" : trend ? item.last_import ? dateLabel(item.last_import) : "Chưa nhập"
            : item.sold?.toLocaleString("vi-VN")+" đã bán"}
          {item.rank !== null && <small>{mode !== null ? "Tự động sẽ "+(auto ? "gắn" : "ẩn")
            : trend ? item.last_import?.slice(11,16) : "Hạng "+item.rank}</small>}
        </span>
        {item.rank === null
          ? <button className="secondary-button label-reset" disabled={pending || edits.has(item)}
              onClick={()=>change(item,null)}><RotateCcw size={14}/>{edits.has(item) ? "Sẽ gỡ khi lưu" : "Gỡ mọi ngoại lệ"}</button>
          : <div className="label-modes">
              {modes.map(([value, name]) => <button key={name} disabled={pending} aria-pressed={value===mode}
                onClick={()=>change(item,value)}>{name}</button>)}
            </div>}
      </div>)}
    </div>
    </Pagination>
    <footer>
      <span aria-live="polite">{edits.size ? edits.size+" thay đổi" : "Chưa thay đổi"}</span>
      <button className="secondary-button" disabled={pending} onClick={close}>Hủy</button>
      <button className="primary-button" disabled={!edits.size || pending} onClick={save}>
        <Check size={17}/>{pending ? "Đang lưu…" : "Lưu thay đổi"}
      </button>
    </footer>
  </ModalDialog>;
}
