import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Camera, CheckCircle2, CircleAlert, ScanBarcode, Search } from "lucide-react";
import { InvoiceCamera } from "./InvoiceCamera";
import { beepOnScanSuccess, prepareScanSound } from "./scanSound";
import { ScanReceiver } from "./ScanLink";
import { productCodes, scanKey as key, type ScanResult } from "./scanCodes";
import "./invoice-scanner.css";

export type Product={masp:string;tensp:string;dvt:string;price:number|string;stock:number;vat:number|string;barcode?:string|null;isbn?:string|null;publication_year?:number|null;publisher?:string|null;manufactured_at?:string|null;brand?:string|null;brand_origin?:string|null;authors?:string|null;genres?:string|null;image_url?:string|null};
export function productImage(product:Product){return product.image_url||"/assets/products/"+encodeURIComponent(product.masp)+".webp";}
export function productImageFallback(event: React.SyntheticEvent<HTMLImageElement>) {
  const image = event.currentTarget;
  const fallback = new URL("assets/products/placeholder.svg", document.baseURI).href;
  if (image.src !== fallback) image.src = fallback;
}
export function productAttributes(product:Product){return (product.isbn?["ISBN "+product.isbn]:[]).concat(product.publication_year?["Năm XB "+product.publication_year]:[]).concat(product.publisher?[product.publisher]:[]).concat(product.authors?[product.authors]:[]).concat(product.genres?[product.genres]:[]).concat(product.brand?[product.brand]:[]).concat(product.brand_origin?[product.brand_origin]:[]).concat(product.manufactured_at?["Ngày SX "+String(product.manufactured_at).slice(0,10)]:[]).join(" · ");}

type Mode = "search" | "reader" | "camera";
type Feedback = {error: boolean; text: string; line?: {code: string; quantity: number}};

const money = new Intl.NumberFormat("vi-VN", {style:"currency", currency:"VND", maximumFractionDigits:2});

// ISBN có thể được nhập kèm dấu cách hoặc gạch nối. Giữ nguyên các số 0 đầu mã.
function codeIndex(products: Product[]) {
  const index = new Map<string, Product | null>();
  for (const product of products) {
    for (const code of productCodes(product)) {
      const prior = index.get(code);
      index.set(code, prior === undefined || prior === product ? product : null);
    }
  }
  return index;
}

export function ProductPicker({products, cart, saving, add, purpose="sale", shared=false}: {
  products: Product[]; cart: Record<string, {quantity: number; price?: string}>; saving: boolean;
  add: (product: Product) => number | Promise<number | undefined>; purpose?: "sale"|"import"|"issue"; shared?: boolean;
}) {
  const receiving = purpose==="import";
  const [mode, setMode] = useState<Mode>("search");
  const [query, setQuery] = useState("");
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const index = useMemo(() => codeIndex(products), [products]);
  const matches = useMemo(() => {
    const term = key(query);
    if (mode !== "search" || !term) return [];
    return products.filter(p => [p.masp, p.tensp, p.barcode, p.isbn, p.publisher, p.authors, p.genres,
      p.brand, p.brand_origin].some(value => value && key(value).includes(term)))
      .sort((a,b) => a.masp.localeCompare(b.masp,"vi",{numeric:true,sensitivity:"base"}));
  }, [query, mode, products]);

  const choose = useCallback((next: Mode) => {
    if (next !== "search") prepareScanSound();
    if (next === "camera" && mode === "camera") return;
    setFeedback(null);
    setQuery("");
    setMode(next);
    if (next === mode) input.current?.focus();
  }, [mode]);

  useEffect(() => {
    const line = feedback?.line;
    if (line && cart[line.code]?.quantity !== line.quantity) setFeedback(null);
  }, [cart, feedback]);

  useEffect(() => {
    if (saving) {
      // Không tự bật lại camera khi máy chủ từ chối lưu hóa đơn.
      if (mode === "camera") choose("search");
      return;
    }
    function shortcut(event: KeyboardEvent) {
      if (event.key !== "F2" || event.ctrlKey || event.altKey || event.metaKey) return;
      event.preventDefault();
      choose("reader");
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, [saving, mode, choose]);

  function report(result:Feedback) {
    setFeedback(result);
    return result;
  }

  async function pick(product: Product, remote=false):Promise<ScanResult> {
    if (saving) return {error:true,text:"Chưa thể thêm sản phẩm lúc này."};
    const result = add(product);
    if (!remote) {
      setQuery("");
      input.current?.focus();
    }
    const quantity = typeof result === "number" ? result : await result;
    if (quantity === undefined) {
      setFeedback(null); // The sharing panel shows the server error.
      return {error:true,text:"Chưa thể thêm sản phẩm."};
    }
    if (!quantity) {
      if (receiving) return report({error:true,text:cart[product.masp]
        ? "Số lượng tối đa cho một sản phẩm là 999.999." : "Phiếu nhập có tối đa 500 mặt hàng."});
      return report({error:true, text:"Không đủ tồn kho cho " + product.tensp + " (còn " + product.stock + ").",
        line:{code:product.masp, quantity:cart[product.masp]?.quantity}});
    }
    const price = Number(cart[product.masp]?.price ?? product.price);
    const text = product.masp + " · " + product.tensp + (receiving
      ? " · Trong phiếu " + quantity + (price>0 ? " · Giá nhập " + money.format(price) : " · Cần nhập đơn giá")
      : purpose==="issue" ? " · Số lượng xuất " + quantity
      : " · Đã thêm 1 × " + money.format(price) + " · Trong giỏ " + quantity);
    setFeedback(!remote && mode === "search" ? null : {error:false,line:{code:product.masp,quantity},text});
    // For a paired receipt the phone beeps once it receives the reply.
    if (!remote && mode !== "search") beepOnScanSuccess();
    // Chỉ giữ các mã trỏ duy nhất đến sản phẩm vừa thêm.
    const aliases = productCodes(product).filter(code => index.get(code) === product);
    return {error:false,text,aliases};
  }

  async function resolve(raw: string, upcA = false, remote = false):Promise<ScanResult> {
    const term = key(raw);
    if (!term || saving) return {error:true,text:"Chưa thể nhận mã lúc này."};
    let product = index.get(term);
    // Một nhãn UPC-A cũng có thể được lưu dưới dạng EAN-13 có số 0 ở đầu.
    if (upcA) {
      const ean = index.get("0" + term);
      if (ean !== undefined) product = product === undefined || product === ean ? ean : null;
    }
    if (product) return pick(product,remote);
    // Máy quét luôn yêu cầu mã khớp hoàn toàn, kể cả khi chỉ có một gợi ý.
    const searching = !remote && mode === "search";
    if (searching && product === undefined && matches.length === 1 && !/^\d+$/.test(term)
      && (receiving || key(matches[0].tensp).includes(term))) return pick(matches[0]);
    const ambiguous = product === null || (searching && matches.length > 1);
    if (!remote) {
      if (mode === "reader") setQuery("");
      input.current?.focus();
      input.current?.select();
    }
    return report({error:true, text:ambiguous
      ? "Có nhiều sản phẩm phù hợp. Hãy chọn đúng sản phẩm trong danh sách tìm kiếm."
      : "Không tìm thấy sản phẩm" + (receiving ? "" : " còn hàng") + " cho mã “" + raw.trim() + "”."});
  }

  const reader = mode === "reader";
  return <section className="pos-panel pos-product-panel">
    <div className="pos-panel-heading">
      <h3>Chọn sản phẩm</h3>
      {!receiving && <span className="pos-count">{Object.keys(cart).length} mặt hàng</span>}
    </div>
    {purpose!=="sale" && !shared && <ScanReceiver target={receiving?"receipt":"issue"} onRead={(code,upcA)=>resolve(code,upcA,true)}/>}
    <div className="invoice-input-modes" role="group" aria-label="Cách thêm sản phẩm">
      <button type="button" disabled={saving} aria-pressed={mode === "search"} onClick={() => choose("search")}>
        <Search size={16}/>Tìm kiếm
      </button>
      <button type="button" disabled={saving} aria-pressed={reader} onClick={() => choose("reader")}
        aria-keyshortcuts="F2"><ScanBarcode size={17}/>Máy quét <kbd aria-hidden="true">F2</kbd></button>
      <button type="button" disabled={saving} aria-pressed={mode === "camera"} onClick={() => choose("camera")}>
        <Camera size={17}/>Camera
      </button>
    </div>
    {mode === "camera" ? !saving && <InvoiceCamera onRead={resolve} close={() => choose("search")}
      clearFeedback={() => setFeedback(null)}/> : <>
      <div className="invoice-code-entry">
        <div className="pos-search-control">
          {reader ? <ScanBarcode size={19}/> : <Search size={17}/>}
          <input ref={input} key={mode} autoFocus disabled={saving} autoComplete="off" spellCheck={false}
            aria-label={reader ? "Quét mã vạch" : "Tìm sản phẩm"}
            placeholder={reader ? "Mã vạch hoặc ISBN" : "Mã, tên, mã vạch, ISBN"}
            value={query} onChange={e => {setQuery(e.target.value);setFeedback(null);}}
            onKeyDown={e => {
              if (e.nativeEvent.isComposing) return;
              if (e.key === "Enter" || (e.key === "Tab" && !e.shiftKey && reader && query.trim())) {
                e.preventDefault();
                resolve(e.currentTarget.value);
              }
            }}/>
        </div>
        {reader && <button type="button" className="secondary-button" disabled={!query.trim() || saving}
          onClick={() => resolve(query)}>Thêm</button>}
      </div>
      {!feedback && <p className="pos-helper">{reader
        ? "Đặt con trỏ trong ô quét. Mỗi lần quét thêm 1 sản phẩm. Đầu đọc cần gửi Enter hoặc Tab sau mã."
        : "Chọn một gợi ý hoặc nhập mã và nhấn Enter. Nhấn F2 để quét liên tục."}</p>}
    </>}
    {feedback && <div className={"invoice-scan-feedback" + (feedback.error ? " failed" : "")}
      role={feedback.error ? "alert" : "status"}>
      {feedback.error ? <CircleAlert size={16}/> : <CheckCircle2 size={16}/>}<span>{feedback.text}</span>
    </div>}
    {matches.length > 0 && <div className={(receiving?"import":"invoice")+"-product-results pos-product-results"}>
      {matches.map(p => <button type="button" key={p.masp} disabled={saving} onClick={() => pick(p)}>
        <span className="catalog-result-row">
          <img src={productImage(p)} alt="" loading="lazy" onError={productImageFallback}/>
          <span><strong>{p.masp} · {p.tensp}</strong>
            {purpose==="issue"?<small>{p.dvt||"—"} · Khả dụng {p.stock} · Giá vốn {money.format(Number(p.price))}</small>:<small>{p.dvt||"—"} · Tồn {p.stock} · {receiving?"Giá nhập ":""}{money.format(Number(p.price))} · VAT {Number(p.vat)}%</small>}
            {productAttributes(p) && <small>{productAttributes(p)}</small>}
          </span>
        </span>
      </button>)}
    </div>}
  </section>;
}
