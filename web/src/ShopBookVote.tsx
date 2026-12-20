import { useEffect, useRef, useState } from "react";
import { BookOpen, Check, CircleCheck, Clock3, GitBranch, Heart, Sparkles, Trophy } from "lucide-react";
import { atLocalTime, branches, roundName, useBookVote, type Candidate, type Game, type Match, type RequestApi } from "./bookVote";
import { VoteHistory, RoundTime } from "./VoteHistory";
import "./shop-book-vote.css";

export function Cover({book,alt=""}: {book: Pick<Candidate,"code"|"name"|"image">; alt?:string}) {
  const [missing, setMissing] = useState(false);
  const tint = Array.from(book.code).reduce((sum, c) => sum + c.charCodeAt(0), 0) % 6;
  if (missing || book.image?.endsWith("placeholder.svg")) {
    return <span className={"poll-cover poll-fallback tint-" + tint} aria-hidden="true">
      <BookOpen size={20}/><span>{book.name.normalize("NFC")}</span><i>✦</i>
    </span>;
  }
  return <img className="poll-cover" alt={alt} loading="lazy"
    src={book.image || "/assets/products/" + encodeURIComponent(book.code) + ".webp"}
    onError={() => setMissing(true)}/>;
}

function Clock({deadline, now}: {deadline: string; now: string}) {
  const initial = Math.max(0, Date.parse(deadline) - Date.parse(now));
  const [seconds, setSeconds] = useState(Math.ceil(initial / 1000));
  useEffect(() => {
    const end = Date.now() + initial;
    const tick = () => setSeconds(Math.max(0, Math.ceil((end - Date.now()) / 1000)));
    tick();
    const timer = window.setInterval(tick, 1000);
    return () => window.clearInterval(timer);
  }, [initial]);
  const clock = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
    .map(n => String(n).padStart(2, "0")).join(" : ");
  return <div className="poll-clock">
    <span><Clock3 size={15}/> Thời gian còn lại</span>
    <strong>{seconds ? clock : "Đang chốt vòng"}</strong>
    <small>Đến {atLocalTime(deadline)} · Giờ Việt Nam</small>
  </div>;
}

function Duel({match, canVote, onVote, busy}: {
  match: Match; canVote: boolean; onVote: (code: string) => void; busy: boolean;
}) {
  const [a,b] = match.books;
  const total = a.votes + (b?.votes ?? 0);
  const left = total ? Math.round(a.votes * 100 / total) : 0;
  const selected = match.books.some(book => book.chosen);
  if (!b) return <article tabIndex={-1} id={"poll-match-"+match.slot} className="poll-bye">
    <Cover book={a}/><div><small>Miễn vòng đầu</small><strong>{a.name}</strong>
      <span>Vào thẳng vòng sau</span></div>
  </article>;
  const drawn = match.winner && a.votes === b.votes;
  return <article tabIndex={-1} id={"poll-match-"+match.slot} className="poll-duel">
    <div className="poll-pair-label">
      <b>Cặp {match.slot}</b>
      {drawn ? <span>Hòa · Đã bốc thăm</span> : selected ? <span><CircleCheck size={14}/> Đã bình chọn</span> : null}
      <span>{total.toLocaleString("vi-VN")} phiếu</span>
    </div>
    <div className="poll-pair">
      {match.books.map((book, i) => {
        const won = match.winner === book.code;
        const details = <><Cover book={book}/><strong>{book.name}</strong></>;
        return <div className={"poll-option"+(book.chosen ? " chosen" : "")} key={book.code}>
          {book.url ? <a href={book.url} title="Xem chi tiết sách">{details}</a> : <div>{details}</div>}
          <small>{book.author}</small>
          <div className="poll-choice">
            {match.winner ? (won ? <b className="poll-won"><Trophy size={15}/> Thắng</b> : <span>Đã dừng bước</span>)
              : selected ? (book.chosen && <b><Check size={15}/> Bạn đã chọn</b>)
              : canVote && <button disabled={busy} aria-label={"Bình chọn cho " + book.name} onClick={() => onVote(book.code)}>
                <Heart size={16}/> Bình chọn</button>}
            {match.winner && book.chosen && <small>Bạn đã chọn</small>}
          </div>
          <div className="poll-count"><b>{total ? (i === 0 ? left : 100 - left) : 0}%</b> · {book.votes} phiếu</div>
        </div>;
      })}
      <span className="poll-versus" aria-hidden="true">VS</span>
    </div>
    <div className={"poll-meter" + (total ? " has-votes" : "")}><i style={{width: left + "%"}}/></div>
  </article>;
}

// Tâm hai lá phải trùng điểm đầu của nét nối, kể cả khi có một sách miễn đấu.
function Paths({books, winner, height, centers}: {
  books: (Candidate | undefined)[]; winner?: string | null; height: number; centers: number[];
}) {
  const paths = centers.map(y => `M0 ${y} H12 V${height/2} H24`);
  const won = books.findIndex(b => b && b.code === winner);
  return <svg className="poll-path" aria-hidden="true" viewBox={`0 0 24 ${height}`}
    fill="none" strokeLinejoin="round">
    {paths.map(d => <path key={d} d={d} stroke="#d0c7c3" strokeWidth="1.5"/>)}
    {won >= 0 && <path className="poll-win-line" d={paths[won]} pathLength="1"
      stroke="currentColor" strokeWidth="3.5"/>}
  </svg>;
}

function Leaf({book, match, name, select}: {
  book?: Candidate; match?: Match; name: string; select: () => void;
}) {
  if (!book || !match) return <div className="poll-leaf empty">
    <BookOpen size={17}/> Chờ kết quả
  </div>;
  const won = match.winner === book.code;
  const bye = match.books.length === 1;
  const score = bye ? "Miễn đấu" : book.votes.toLocaleString("vi-VN") + " phiếu";
  const status = won ? "Đi tiếp" : match.winner ? "Dừng bước" : "Đang mở";
  return <button className={"poll-leaf " + (won ? "won" : match.winner ? "lost" : "open")}
    onClick={select} title={book.name}
    aria-label={name + " · " + book.name + " · " + score + " · " + status + (book.chosen ? " · Bạn chọn" : "")}>
    <Cover key={book.code} book={book}/>
    <span className="poll-leaf-copy">
      <strong>{book.name}</strong>
      <small>{score} {book.chosen && <Heart size={11} fill="currentColor"/>} {won && <Check size={13}/>}</small>
    </span>
  </button>;
}

type SelectMatch = (round: number, slot: number) => void;

function BranchColumn({game, r, side, height, select}: {
  game: Game; r: number; side: "A" | "B"; height: number; select: SelectMatch;
}) {
  const count = game.rounds[0].length / 2**r;
  const final = count === 1;
  const perSide = final ? 1 : count / 2;
  const name = roundName(count,r+1);
  return <div className={"poll-column side-" + side}>
    <strong>{final ? "Chung kết" : "Nhánh " + side + " · " + name}</strong>
    {Array.from({length:perSide}, (_,i) => {
      // Ở chung kết, hai bên cùng trỏ tới một cặp, mỗi bên hiển thị một cuốn.
      const index = !final && side === "B" ? perSide+i : i;
      const match = game.rounds[r]?.[index];
      const offset = final && side === "B" ? 1 : 0;
      const books = final ? [match?.books[offset]] : match?.books ?? [undefined,undefined];
      const rowHeight = height/perSide;
      const middle = rowHeight/2;
      // Ở hai mép, chừa khoảng cách giữa các cặp rộng hơn khoảng cách giữa hai sách cùng cặp.
      const offsetY = r === 0 ? 47 : rowHeight/4;
      const centers = books.length === 1 ? [middle] : [middle-offsetY,middle+offsetY];
      return <div className="poll-node" key={index} style={{height:rowHeight}}>
        <Paths books={books} winner={match?.winner} height={rowHeight} centers={centers}/>
        {books.map((book,j) => <div className="poll-slot" key={j} style={{top:centers[j]}}>
          <Leaf book={book} match={match} name={name}
            select={() => select(r+1,index+1)}/>
        </div>)}
      </div>;
    })}
  </div>;
}

function Bracket({game, select, champion}: {game: Game; select: SelectMatch; champion?: Candidate}) {
  const [open, setOpen] = useState(true);
  const map = useRef<HTMLDivElement>(null);
  const first = game.rounds[0].length;
  const depth = Math.log2(first)+1;
  const columns = 2*depth+1;
  const height = Math.max(208, first*104);
  const jump = (fraction: number) => {
    const el = map.current;
    if (!el) return;
    el.scrollLeft = (el.scrollWidth-el.clientWidth)*fraction;
    el.scrollTop = fraction === .5 ? (el.scrollHeight-el.clientHeight)/2 : 0;
  };

  return <div className="poll-bracket">
    <div className="poll-map-header">
      <h2><GitBranch size={19}/> Sơ đồ bình chọn</h2>
      <button aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Thu gọn" : "Xem sơ đồ"}</button>
    </div>
    {open && <>
      <p>Bấm vào sách để bình chọn hoặc xem kết quả.
        <span><Heart size={13} fill="currentColor"/> Bạn chọn</span>
        <span><i/> Đường đi của sách thắng</span></p>
      <div className={"poll-jumps" + (columns>7 ? " wide" : "")}>
        <button onClick={() => jump(0)}>Nhánh A</button>
        <button onClick={() => jump(.5)}>Chung kết</button>
        <button onClick={() => jump(1)}>Nhánh B</button>
      </div>
      <div className="poll-map" role="region" tabIndex={0} aria-label="Đường vào chung kết" ref={map}>
        <div className="poll-grid" style={{gridTemplateColumns:"repeat("+columns+", minmax(0,1fr))",
          minWidth:columns*140+(columns-1)*24, maxWidth:columns*220}}>
          {Array.from({length:columns}, (_,col) => {
            if (col !== depth) return <BranchColumn key={col} game={game} select={select}
              r={Math.min(col,columns-1-col)} side={col<depth ? "A" : "B"} height={height}/>;
            return <div className="poll-column podium" key={col}>
              <strong><Trophy size={15}/> Quán quân</strong>
              <div className="poll-node" style={{height}}>
                <button disabled={!game.rounds[depth-1]} onClick={() => select(depth,1)}
                  aria-label={champion ? "Quán quân · " + champion.name : "Xem chung kết"}>
                  {champion ? <><Cover book={champion}/><b>{champion.name}</b></>
                    : <><Trophy size={32} strokeWidth={1.4}/>{game.rounds[depth-1] ? "Đang tranh cúp" : "Chờ chung kết"}</>}
                </button>
              </div>
            </div>;
          })}
        </div>
      </div>
    </>}
  </div>;
}


function Board({game, loggedIn, busy, send}: {
  game: Game; loggedIn: boolean; busy: boolean; send: (body: object) => Promise<void>;
}) {
  const [round, setRound] = useState(game.current);
  const [target, setTarget] = useState<number | null>(null);
  useEffect(() => {
    if (target === null) return;
    const card = document.getElementById("poll-match-" + target);
    card?.focus({preventScroll:true});
    card?.scrollIntoView({block:"start"});
    setTarget(null);
  }, [target]);
  const matches = game.rounds[round - 1];
  const current = game.rounds[game.current - 1];
  const pairs = current.filter(m => m.books.length === 2);
  const done = pairs.filter(m => m.books.some(b => b.chosen)).length;
  const champion = game.finished ? current[0].books.find(b => b.code === current[0].winner) : undefined;
  const total = game.rounds[0].reduce((n,m) => n + m.books.length, 0);
  const active = round === game.current && !game.finished;
  return <>
    <header className="poll-hero">
      <div className="poll-prize" aria-hidden="true"><Sparkles/><Trophy size={58} strokeWidth={1.6}/><Sparkles/></div>
      <div>
        <span className="poll-kicker">Lạc Việt · {total} tựa sách</span>
        <h1>{game.title}</h1>
        <p>{game.finished ? "Đã kết thúc bình chọn lúc " + atLocalTime(game.finished) : roundName(current.length, game.current) + " · Chọn một cuốn bạn thích ở mỗi cặp."}</p>
      </div>
      {game.deadline && <Clock deadline={game.deadline} now={game.now}/>}
    </header>
    {champion && <section className="poll-champion">
      <Cover book={champion}/>
      <div><span><Trophy size={16}/> Sách được yêu thích nhất</span>
        <h2>{champion.name.normalize("NFC")}</h2>
        <p>{champion.author} {champion.author && "· "}{champion.votes} phiếu ở chung kết</p>
        {champion.url && <a href={champion.url}>Xem sách →</a>}
      </div>
    </section>}
    <div className="poll-controls">
      <div role="group" aria-label="Xem từng vòng">
        {game.rounds.map((r,i) => <button aria-pressed={round === i+1} key={i} onClick={() => setRound(i+1)}>
          {roundName(r.length,i+1)}{i+1 === game.current && !game.finished && <i/>}
        </button>)}
      </div>
      {!game.finished && (loggedIn ? <div role="status" className="poll-progress">
        <span>{done === pairs.length ? "Đã chọn đủ" : "Đã chọn"} {done}/{pairs.length} cặp</span>
        <progress value={done} max={pairs.length}/>
      </div> : <a className="poll-login" href="/account?next=binh-chon">Đăng nhập để bình chọn →</a>)}
    </div>
    <RoundTime game={game} index={round-1}/>
    <Bracket game={game} champion={champion} select={(number,slot) => { setRound(number); setTarget(slot); }}/>
    <div className="poll-tree">
      {branches(matches).map((group,i) => <section key={i}>
        <h2><i/>{matches.length === 1 ? "Chung kết" : "Nhánh " + (i ? "B" : "A")}</h2>
        {group.map(match => <Duel key={match.slot} match={match} busy={busy} canVote={loggedIn && active}
          onVote={book => void send({game_id: game.id, round, slot: match.slot, book})}/>)}
      </section>)}
    </div>
    <p className="poll-rules">Mỗi tài khoản được chọn một lần cho mỗi cặp. Sách nhiều phiếu hơn sẽ đi tiếp.
      Nếu hòa, kể cả khi chưa có phiếu, hệ thống bốc thăm. {game.deadline ? "Mỗi vòng kéo dài 24 giờ, trừ khi quản lý chốt sớm." :
        !game.finished && "Quản lý sẽ chốt vòng và mở vòng kế tiếp."}</p>
  </>;
}

export function ShopBookVote({api, loggedIn}: {api: RequestApi; loggedIn: boolean}) {
  const {game, busy, error, send, retry} = useBookVote(api, "/book-vote");
  return <section className="book-poll">
    <VoteHistory api={api} path="/book-vote"/>
    {error && <p className="poll-error" role="alert">{error} <button onClick={retry}>Tải lại</button></p>}
    {game === undefined && !error && <p role="status">Đang tải các cặp sách…</p>}
    {game === null && <div className="poll-empty"><Trophy size={40}/><h1>Bình chọn sách</h1>
      <p>Hiện không có cuộc bình chọn nào đang mở. Cùng khám phá sách trong khi chờ vòng mới nhé!</p>
      <a href="/?type=book">Khám phá sách →</a></div>}
    {game && <Board key={game.id + "-" + game.current} game={game} loggedIn={loggedIn} busy={busy} send={send}/>}
  </section>;
}
