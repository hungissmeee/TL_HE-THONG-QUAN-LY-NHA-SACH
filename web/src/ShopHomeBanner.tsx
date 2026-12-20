import { useEffect, useRef, useState } from "react";
import { ArrowRight, BookOpen, Gift, Pause, Pencil, PenLine, Play, ShieldCheck, Sparkles, Trophy } from "lucide-react";
import { atLocalTime, roundName, useBookVote, type Game, type RequestApi } from "./bookVote";
import { Cover } from "./ShopBookVote";
import "./shop-home-banner.css";

function VoteSlide({game, hidden}: {game: Game; hidden: boolean}) {
  const current = game.rounds[game.current - 1];
  const pair = current.find(match => match.books.length === 2);
  return <section className="shop-hero vote-slide" aria-hidden={hidden}>
    <div className="shop-hero-content">
      <span className="shop-kicker"><Trophy size={17}/> ĐANG MỞ BÌNH CHỌN · {roundName(current.length, game.current)}</span>
      <h1>{game.title}</h1>
      <p>{current.length === 1
        ? "Cuốn sách nào sẽ giành ngôi quán quân? Hãy bình chọn cho cuốn bạn yêu thích."
        : "Chọn cuốn sách bạn yêu thích trong mỗi cặp và theo dõi hành trình vào chung kết."}</p>
      <div className="shop-hero-actions">
        <a href="/binh-chon" className="shop-button" tabIndex={hidden ? -1 : 0}>
          Tham gia ngay <ArrowRight size={17}/>
        </a>
      </div>
      {game.deadline && <div className="vote-ends">Vòng này kết thúc lúc {atLocalTime(game.deadline)} (giờ Việt Nam)</div>}
    </div>
    <div className="shop-hero-visual vote-art" aria-hidden="true">
      {pair?.books.map(book => <Cover key={book.code} book={book}/>)}
      <span><Sparkles size={20}/><Trophy size={54} strokeWidth={1.6}/><Sparkles size={14}/></span>
    </div>
  </section>;
}

export function ShopHomeBanner({api, ready}: {api: RequestApi; ready: boolean}) {
  const {game} = useBookVote(api, "/book-vote", ready);
  const active = game && !game.finished ? game : null;
  const activeId = active?.id;
  const [second, setSecond] = useState(false);
  const [paused, setPaused] = useState(() => window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  const [hovered, setHovered] = useState(false);
  const touch = useRef<React.Touch | null>(null);
  const showingVote = Boolean(active && second);

  useEffect(() => {
    if (!activeId) { setSecond(false); return; }
    if (paused || hovered) return;
    const timer = window.setTimeout(() => setSecond(value => !value), 5500);
    return () => window.clearTimeout(timer);
  }, [activeId, paused, hovered, second]);

  return <div className={"home-banner" + (active ? " rotating" : "")} role="region" aria-label="Điểm tin nhà sách"
    onTouchStart={e => { touch.current = e.touches.length === 1 ? e.touches[0] : null; }}
    onTouchEnd={e => {
      const start = touch.current;
      if (!active || !start) return;
      const dx = e.changedTouches[0].clientX - start.clientX;
      const dy = e.changedTouches[0].clientY - start.clientY;
      if (Math.abs(dx) > 45 && Math.abs(dx) > Math.abs(dy)) setSecond(dx < 0);
    }}>
    <div className={"home-slides" + (showingVote ? " show-vote" : "")} onFocus={() => setPaused(true)}
      onPointerEnter={e => setHovered(e.pointerType === "mouse")} onPointerLeave={() => setHovered(false)}>
      <section className="shop-hero" aria-hidden={showingVote}>
        <div className="shop-hero-content">
          <span className="shop-kicker">NHÀ SÁCH LẠC VIỆT · KHÔNG GIAN MUA SẮM</span>
          <h1>Tri thức mỗi ngày.<br/><em>Niềm vui trong từng lựa chọn.</em></h1>
          <p>Khám phá sách và nhiều sản phẩm thiết thực cho học tập, công việc và cuộc sống tại Nhà sách Lạc Việt.</p>
          <div className="shop-hero-actions"><a tabIndex={showingVote ? -1 : 0} className="shop-button shop-button-primary" href="#store-products">Khám phá sản phẩm <ArrowRight size={17}/></a>
            <a tabIndex={showingVote ? -1 : 0} className="shop-button shop-button-light" href="/orders/lookup">Tra cứu đơn hàng</a></div>
          <div className="shop-hero-note"><ShieldCheck size={16}/> Sản phẩm rõ thông tin · Đặt hàng thuận tiện · Theo dõi minh bạch</div>
        </div>
        <div className="shop-hero-visual" aria-hidden="true">
          <div className="shop-hero-orbit orbit-one"/><div className="shop-hero-orbit orbit-two"/>
          <div className="shop-hero-product-stack">
            <div className="hero-object hero-book-object"><BookOpen size={54}/><b>LẠC VIỆT</b><small>TRI THỨC</small></div>
            <div className="hero-object hero-stationery-object"><Pencil size={32}/><PenLine size={30}/></div>
            <div className="hero-object hero-gift-object"><Gift size={36}/></div>
          </div>
        </div>
      </section>
      {active && <VoteSlide game={active} hidden={!showingVote}/>}
    </div>
    {active && <div className="banner-controls">
      <button aria-label="Giới thiệu nhà sách" aria-pressed={!second} onClick={() => setSecond(false)}/>
      <button aria-label="Cuộc bình chọn đang mở" aria-pressed={second} onClick={() => setSecond(true)}/>
      <button aria-label={paused ? "Tiếp tục chuyển banner" : "Tạm dừng chuyển banner"} onClick={() => setPaused(!paused)}>
        {paused ? <Play size={14} fill="currentColor"/> : <Pause size={14} fill="currentColor"/>}
      </button>
    </div>}
  </div>;
}
