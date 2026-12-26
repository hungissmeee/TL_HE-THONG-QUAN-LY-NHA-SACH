import { useCallback, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Maximize, Minus, Move, Plus, Trophy } from "lucide-react";

const MAX_ZOOM = 2.5;
const STEP = 1.25;
type Zoom = number | "auto" | "fit";

export function BracketViewport({columns, children}: {columns: number; children: ReactNode}) {
  const map = useRef<HTMLDivElement>(null);
  const grid = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({width:0, height:0, fit:1, initial:1});
  const [zoom, setZoom] = useState<Zoom>("auto");
  const scale = zoom === "auto" ? size.initial : zoom === "fit" ? size.fit : zoom;
  const minZoom = Math.min(.5, size.fit);
  const pendingScroll = useRef<{left:number; top:number} | null>(null);
  const drag = useRef<{id:number; x:number; y:number; left:number; top:number} | null>(null);
  const moved = useRef(false);

  useLayoutEffect(() => {
    const el = map.current!, content = grid.current!;
    const measure = () => {
      // Đo kích thước gốc để mức thu phóng không ảnh hưởng tới tỉ lệ vừa khung.
      const width = content.offsetWidth, height = content.offsetHeight;
      if (!width || !height || !el.clientWidth) return;
      const limit = parseFloat(getComputedStyle(el).maxHeight);
      const across = Math.min(1, el.clientWidth / width);
      const fit = Math.min(across, limit / height);
      // Giữ tên sách dễ đọc trên điện thoại và với sơ đồ từ 32 sách trở lên.
      const initial = el.clientWidth < 640 ? Math.max(.9, fit)
        : columns > 9 ? Math.max(fit, Math.min(.7, across)) : fit;
      setSize(prev => prev.width === width && prev.height === height && prev.fit === fit && prev.initial === initial
        ? prev : {width, height, fit, initial});
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    observer.observe(content);
    window.addEventListener("resize", measure);
    return () => { observer.disconnect(); window.removeEventListener("resize", measure); };
  }, [columns]);

  // Giữ điểm dưới con trỏ hoặc tâm khung khi thu phóng bằng nút.
  const zoomTo = useCallback((value: number, pointer?: WheelEvent) => {
    const el = map.current!, content = grid.current!;
    const next = Math.min(MAX_ZOOM, Math.max(minZoom, value));
    if (next === scale) return;
    const rect = el.getBoundingClientRect(), bounds = content.getBoundingClientRect();
    const x = pointer ? pointer.clientX - rect.left : rect.width / 2;
    const y = pointer ? pointer.clientY - rect.top : rect.height / 2;
    pendingScroll.current = {
      left: (rect.left + x - bounds.left) * next / scale - x,
      top: (rect.top + y - bounds.top) * next / scale - y,
    };
    setZoom(next);
  }, [scale, minZoom]);

  useLayoutEffect(() => {
    if (!pendingScroll.current) return;
    map.current!.scrollTo(pendingScroll.current);
    pendingScroll.current = null;
  }, [scale]);

  useLayoutEffect(() => {
    const el = map.current!;
    const wheel = (event: WheelEvent) => {
      if (!event.deltaY || event.ctrlKey || event.metaKey) return;
      if (event.deltaY > 0 && scale <= minZoom || event.deltaY < 0 && scale >= MAX_ZOOM) return;
      event.preventDefault();
      const delta = event.deltaY * (event.deltaMode === 1 ? 16 : 1);
      zoomTo(scale * Math.exp(-Math.max(-120, Math.min(120, delta)) / 500), event);
    };
    el.addEventListener("wheel", wheel, {passive:false});
    return () => el.removeEventListener("wheel", wheel);
  }, [zoomTo, scale, minZoom]);

  function jump(fraction: number) {
    const el = map.current!;
    const next = Math.max(scale, 1);
    const left = (size.width * next - el.clientWidth) * fraction;
    const top = fraction === .5 ? (size.height * next - parseFloat(getComputedStyle(el).maxHeight)) / 2 : 0;
    if (scale === next) el.scrollTo(left, top);
    else {
      pendingScroll.current = {left, top};
      setZoom(next);
    }
  }

  return <>
    <div className="poll-tools">
      <div className="poll-jumps" role="group" aria-label="Đi đến vị trí trên sơ đồ">
        <button onClick={() => jump(0)}>Nhánh A</button>
        <button onClick={() => jump(.5)}><Trophy size={14}/> Chung kết</button>
        <button onClick={() => jump(1)}>Nhánh B</button>
      </div>
      <small><Move size={15}/> Kéo để di chuyển · Lăn chuột để thu phóng</small>
      <div className="poll-zoom" role="group" aria-label="Thu phóng sơ đồ">
        <button aria-label="Thu nhỏ sơ đồ" disabled={scale <= minZoom} onClick={() => zoomTo(scale / STEP)}><Minus size={16}/></button>
        <button title="Kích thước gốc" aria-label="Kích thước gốc" onClick={() => zoomTo(1)}>{Math.round(scale * 100)}%</button>
        <button aria-label="Phóng to sơ đồ" disabled={scale >= MAX_ZOOM} onClick={() => zoomTo(scale * STEP)}><Plus size={16}/></button>
        <button onClick={() => setZoom("fit")}><Maximize size={15}/> Vừa khung</button>
      </div>
    </div>
    <div className="poll-map" role="region" tabIndex={0} aria-label="Đường vào chung kết" ref={map}
      onDragStart={e => e.preventDefault()}
      onPointerDown={e => {
        moved.current = false;
        if (e.pointerType === "touch" || e.button !== 0) return;
        const el = e.currentTarget;
        drag.current = {id:e.pointerId, x:e.clientX, y:e.clientY, left:el.scrollLeft, top:el.scrollTop};
        // Giữ sự kiện bấm trên đúng nút kể cả khi bắt đầu kéo từ ảnh bìa.
        ((e.target as Element).closest("button") ?? el).setPointerCapture(e.pointerId);
      }}
      onPointerMove={e => {
        const start = drag.current;
        if (!start || start.id !== e.pointerId) return;
        const dx = e.clientX - start.x, dy = e.clientY - start.y;
        if (!moved.current && Math.hypot(dx, dy) < 5) return;
        moved.current = true;
        e.currentTarget.classList.add("dragging");
        e.currentTarget.scrollTo(start.left - dx, start.top - dy);
      }}
      onLostPointerCapture={e => {
        drag.current = null;
        e.currentTarget.classList.remove("dragging");
      }}
      onClickCapture={e => {
        if (moved.current && e.detail > 0) { e.preventDefault(); e.stopPropagation(); }
      }}>
      <div className="poll-surface" style={{width:size.width * scale, height:size.height * scale}}>
        <div className="poll-grid" ref={grid} style={{gridAutoColumns:(columns <= 5 ? 200 : columns === 7 ? 156 : 144)/16+"rem",
          transform:"scale(" + scale + ")"}}>
          {children}
        </div>
      </div>
    </div>
  </>;
}
