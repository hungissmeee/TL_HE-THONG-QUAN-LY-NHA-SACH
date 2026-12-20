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
  const {game, error} = useBookVote(api, "/book-vote", ready);
  const active = game && !game.finished ? game : null;
  const activeId = active?.id;
  const [introFor, setIntroFor] = useState<number>();
  const [paused, setPaused] = useState(() => window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  const [hovered, setHovered] = useState(false);
  const touch = useRef<React.Touch | null>(null);
  const loading = game === undefined && !error;
  const showingVote = activeId !== undefined && introFor !== activeId;
  const hideIntro = loading || showingVote;

  useEffect(() => {
    if (activeId === undefined || paused || hovered) return;
    const timer = window.setTimeout(() => setIntroFor(showingVote ? activeId : undefined), 5500);
    return () => window.clearTimeout(timer);
  }, [activeId, paused, hovered, showingVote]);

  return <div className={"home-banner" + (active ? " rotating" : "")} role="region" aria-label="Điểm tin nhà sách"
    aria-busy={loading}
    onTouchStart={e => { touch.current = e.touches.length === 1 ? e.touches[0] : null; }}
    onTouchEnd={e => {
      const start = touch.current;
      if (!active || !start) return;
      const dx = e.changedTouches[0].clientX - start.clientX;
      const dy = e.changedTouches[0].clientY - start.clientY;
      if (Math.abs(dx) > 45 && Math.abs(dx) > Math.abs(dy)) setIntroFor(dx < 0 ? active.id : undefined);
    }}>
    <div className={"home-slides" + (active && !showingVote ? " show-intro" : "")} onFocus={() => setPaused(true)}
      onPointerEnter={e => setHovered(e.pointerType === "mouse")} onPointerLeave={() => setHovered(false)}>
      {active && <VoteSlide game={active} hidden={!showingVote}/>}
      <section className="shop-hero" aria-hidden={hideIntro}>
        <div className="shop-hero-content">
          <span className="shop-kicker">NHÀ SÁCH LẠC VIỆT · KHÔNG GIAN MUA SẮM</span>
          <h1>Tri thức mỗi ngày.<br/><em>Niềm vui trong từng lựa chọn.</em></h1>
          <p>Khám phá sách và nhiều sản phẩm thiết thực cho học tập, công việc và cuộc sống tại Nhà sách Lạc Việt.</p>
          <div className="shop-hero-actions"><a tabIndex={hideIntro ? -1 : 0} className="shop-button shop-button-primary" href="#store-products">Khám phá sản phẩm <ArrowRight size={17}/></a>
            <a tabIndex={hideIntro ? -1 : 0} className="shop-button shop-button-light" href="/orders/lookup">Tra cứu đơn hàng</a></div>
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
    </div>
    {active && <div className="banner-controls">
      <button aria-label="Cuộc bình chọn đang mở" aria-pressed={showingVote} onClick={() => setIntroFor(undefined)}/>
      <button aria-label="Giới thiệu nhà sách" aria-pressed={!showingVote} onClick={() => setIntroFor(active.id)}/>
      <button aria-label={paused ? "Tiếp tục chuyển banner" : "Tạm dừng chuyển banner"} onClick={() => setPaused(!paused)}>
        {paused ? <Play size={14} fill="currentColor"/> : <Pause size={14} fill="currentColor"/>}
      </button>
    </div>}
  </div>;
}
