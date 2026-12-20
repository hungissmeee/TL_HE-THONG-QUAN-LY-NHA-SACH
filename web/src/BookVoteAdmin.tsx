import { useEffect, useState } from "react";
import { ArrowDown, ArrowRight, ArrowUp, Check, Plus, Search, Shuffle, Trophy, X } from "lucide-react";
import { apiRequest } from "./api";
import { atLocalTime, branches, roundName, useBookVote, type Book, type Game, type Match } from "./bookVote";
import "./book-vote-admin.css";

const path = "/api/v1/book-vote";
type Actions = {busy: boolean; send: (body: object, suffix?: string) => Promise<void>};

function Catalog({chosen, toggle}: {chosen: Book[]; toggle: (book: Book) => void}) {
  const [term, setTerm] = useState("");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<{items: Book[]; more: boolean}>();
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setPage(undefined);
    setError("");
    const timer = window.setTimeout(async () => {
      try {
        const query = new URLSearchParams({keyword: term.trim(), offset: String(offset)});
        const result = await apiRequest<{items: Book[]; more: boolean}>(path + "/books?" + query, {signal: controller.signal});
        if (!controller.signal.aborted) setPage(result);
      } catch (reason) {
        if (!controller.signal.aborted) setError((reason as Error).message);
      }
    }, 220);
    return () => { controller.abort(); clearTimeout(timer); };
  }, [term, offset, retry]);

  return <section className="bv-box">
    <h2>Chọn sách trên Shop</h2>
    <label className="bv-search"><Search size={16}/>
      <input value={term} type="search" aria-label="Tìm sách" placeholder="Tên sách, mã hoặc tác giả" maxLength={150}
        onChange={e => { setTerm(e.target.value); setOffset(0); }}/>
    </label>
    {error && <p role="alert">{error} <button onClick={() => setRetry(n => n+1)}>Tải lại</button></p>}
    {!page && !error && <p>Đang tải sách…</p>}
    {page && <>
      <div className="bv-catalog">
        {!page.items.length && <p>Không có sách phù hợp.</p>}
        {page.items.map(book => {
          const picked = chosen.some(b => b.code === book.code);
          return <button key={book.code} aria-pressed={picked} onClick={() => toggle(book)}>
            <span><strong>{book.name}</strong>
              <small>{book.volume_count && `Bộ ${book.volume_count} tập · `}{book.code}{book.author && " · " + book.author}</small>
            </span>
            {picked ? <Check size={18}/> : <Plus size={18}/>}
          </button>;
        })}
      </div>
      <div className="bv-row">
        <button disabled={!offset} onClick={() => setOffset(offset-20)}>Trước</button>
        <span>Trang {offset/20 + 1}</span>
        <button disabled={!page.more} onClick={() => setOffset(offset+20)}>Sau</button>
      </div>
    </>}
  </section>;
}

// SQL ghép các cặp liền nhau trước, sau đó miễn đấu đủ số vị trí còn lại ở mỗi nhánh.
function preview(books: Book[]) {
  if (books.length === 2) return [books];
  const slots = 2 ** (Math.ceil(Math.log2(books.length)) - 1);
  const pairs = (books.length - slots) / 2;
  return branches(books).flatMap(group => Array.from({length: slots/2}, (_, index) =>
    index < pairs ? group.slice(index*2, index*2 + 2) : [group[index+pairs]]));
}

function NewGame({send,busy}: Actions) {
  const [title, setTitle] = useState("Cuốn sách được yêu thích nhất");
  const [books, setBooks] = useState<Book[]>([]);
  const [automatic, setAutomatic] = useState(true);
  const valid = books.length >= 2 && books.length % 2 === 0;
  const slots = valid ? preview(books) : [];
  function toggle(book: Book) {
    setBooks(list => list.some(b => b.code === book.code) ? list.filter(b => b.code !== book.code) : [...list,book]);
  }
  function move(i: number, j: number) {
    const copy = [...books];
    [copy[i],copy[j]] = [copy[j],copy[i]];
    setBooks(copy);
  }
  function shuffle() {
    const copy = [...books];
    for (let i = copy.length-1; i>0; i--) {
      const j = Math.floor(Math.random()*(i+1));
      [copy[i],copy[j]] = [copy[j],copy[i]];
    }
    setBooks(copy);
  }
  return <fieldset className="bv-builder" disabled={busy}>
    <Catalog chosen={books} toggle={toggle}/>
    <section className="bv-box">
      <h2>Tạo cuộc bình chọn</h2>
      <label className="bv-title">Tên hiển thị trên Shop
        <input value={title} onChange={e => setTitle(e.target.value)} maxLength={120}/>
      </label>
      <div className="bv-row">
        <b>Đã chọn {books.length} sách</b>
        <button onClick={shuffle} disabled={books.length<2}><Shuffle size={15}/> Xáo trộn</button>
      </div>
      <div className="bv-list">
        {books.map((book, i) => <div key={book.code}>
          <span>{i+1}. {book.name} <small>({book.code})</small></span>
          <button disabled={!i} aria-label={"Đưa lên " + book.name} onClick={() => move(i,i-1)}><ArrowUp size={15}/></button>
          <button disabled={i===books.length-1} aria-label={"Đưa xuống " + book.name} onClick={() => move(i,i+1)}><ArrowDown size={15}/></button>
          <button aria-label={"Bỏ " + book.name} onClick={() => toggle(book)}><X size={15}/></button>
        </div>)}
      </div>
      {!valid ? <p role="status">Chọn số chẵn từ 2 cuốn để xem trước các cặp.</p> :
        <div className="bv-preview">
          {branches(slots).map((group,i) => <div key={i}>
            <b>{slots.length===1 ? "Chung kết" : i ? "Nhánh B" : "Nhánh A"}</b>
            {group.map(([a,b]) => <p key={a.code}>{a.name} {b ? <><em>gặp</em> {b.name}</> : <em>· Miễn vòng đầu</em>}</p>)}
          </div>)}
        </div>}
      <label className="bv-auto"><input type="checkbox" checked={automatic} onChange={e => setAutomatic(e.target.checked)}/>
        Tự động chốt sau 24 giờ mỗi vòng</label>
      <p>{automatic ? "Có thể chuyển vòng sớm." : "Chỉ chuyển vòng khi quản lý chốt."} Cặp hòa sẽ được bốc thăm, kể cả khi chưa có phiếu. Danh sách sẽ khóa khi mở bình chọn.</p>
      <button className="bv-primary" disabled={!valid || !title.trim() || busy}
        onClick={() => void send({title: title.trim(), automatic, books: books.map(b => b.code)})}>
        Mở bình chọn trên Shop <ArrowRight size={16}/>
      </button>
    </section>
  </fieldset>;
}

function Scores({matches}: {matches: Match[]}) {
  return <div className="bv-scores">
    {branches(matches).map((group,i) => <div key={i}>
      <h3>{matches.length === 1 ? "Chung kết" : i ? "Nhánh B" : "Nhánh A"}</h3>
      {group.map(match => <article key={match.slot}>
        <small>Cặp {match.slot} {match.books.length===1 ? " · Miễn vòng đầu" :
          match.books[0].votes===match.books[1].votes && (match.winner ? " · Đã bốc thăm" : " · Đang hòa")}</small>
        {match.books.map(b => <div key={b.code} className={b.code===match.winner?"bv-winning":""}>
          <span>{b.code === match.winner && <Trophy size={14}/>} {b.name}</span>
          {match.books.length>1 && <b>{b.votes} phiếu</b>}
        </div>)}
      </article>)}
    </div>)}
  </div>;
}

function Manage({game,send,busy}: Actions & {game: Game}) {
  const [confirm, setConfirm] = useState(false);
  const matches = game.rounds[game.current-1];
  const total = matches.flatMap(m => m.books).reduce((sum,b) => sum+b.votes,0);
  const ties = matches.filter(m => m.books.length===2 && m.books[0].votes===m.books[1].votes).length;
  const winner = game.finished && matches[0].books.find(b => b.code===matches[0].winner);
  return <section className="bv-box">
    <div className="bv-row">
      <div>
        <h2>{game.title}</h2>
        <p>{roundName(matches.length,game.current)} · {total} phiếu · {game.finished ? "Đã kết thúc" :
          game.deadline ? "Tự chốt lúc " + atLocalTime(game.deadline) + " (giờ Việt Nam)" : "Chốt thủ công"}</p>
      </div>
      {!game.finished && !confirm && <button className="bv-primary" disabled={busy} onClick={() => setConfirm(true)}>
        {matches.length===1 ? "Chốt chung kết" : "Chuyển vòng tiếp theo"} <ArrowRight size={16}/>
      </button>}
    </div>
    {winner && <h3 className="bv-winning"><Trophy size={17}/> Quán quân · {winner.name}</h3>}
    {confirm && !game.finished && <div className="bv-confirm">
      <p>Chốt tất cả các cặp ngay bây giờ? {ties>0 && <b>{ties} cặp đang hòa sẽ được bốc thăm. </b>}Không thể mở lại vòng này.</p>
      <button disabled={busy} onClick={() => setConfirm(false)}>Quay lại</button>
      <button className="bv-primary" disabled={busy} onClick={async () => {
        await send({game_id:game.id,round:game.current},"/next");
        setConfirm(false);
      }}>Xác nhận chốt vòng</button>
    </div>}
    <Scores matches={matches}/>
    {game.rounds.slice(0,-1).map((r,i) => <details key={i}>
      <summary>Kết quả {roundName(r.length,i+1).toLowerCase()}</summary>
      <Scores matches={r}/>
    </details>)}
  </section>;
}

export function BookVoteAdmin() {
  const {game, busy, send, error, retry} = useBookVote(apiRequest, path);
  const [creating, setCreating] = useState(false);
  useEffect(() => { if (game && !game.finished) setCreating(false); }, [game]);
  return <div className="bv-admin">
    {error && <p role="alert">{error} <button onClick={retry}>Tải lại</button></p>}
    {game === undefined && !error && <p>Đang tải cuộc bình chọn…</p>}
    {game && <Manage key={game.id+"-"+game.current} game={game} busy={busy} send={send}/>}
    {game?.finished && <button onClick={() => setCreating(!creating)} disabled={busy}>
      {creating ? "Đóng biểu mẫu" : "Tạo cuộc bình chọn mới"}
    </button>}
    {(game === null || (game?.finished && creating)) && <NewGame busy={busy} send={send}/>}
  </div>;
}
