import { defaultPageSize, fetchPage, type PageSize, OffsetPagination } from "./Pagination";
import { useEffect, useState } from "react";
import { ArrowDown, ArrowRight, ArrowUp, Ban, Check, EyeOff, Plus, Search, Shuffle, Trophy, X } from "lucide-react";
import { apiRequest } from "./api";
import { ModalDialog } from "./ModalDialog";
import { atLocalTime, branches, roundName, useBookVote, type Book, type Game } from "./bookVote";
import { Scores, VoteHistory, RoundTime } from "./VoteHistory";
import "./book-vote-admin.css";

const path = "/api/v1/book-vote";
type Actions = {busy: boolean; send: (body: object, suffix?: string) => Promise<void>};

function Catalog({chosen, toggle}: {chosen: Book[]; toggle: (book: Book) => void}) {
  const [term, setTerm] = useState("");
  const [offset, setOffset] = useState(0);
  const [size,setSize] = useState<PageSize>(defaultPageSize);
  const [page, setPage] = useState<{items: Book[]; total: number}>();
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setPage(undefined);
    setError("");
    const timer = window.setTimeout(async () => {
      try {
        const result = await fetchPage(offset,size,100,(start,limit)=>{
          const query = new URLSearchParams({keyword:term.trim(),offset:String(start),limit:String(limit)});
          return apiRequest<{items:Book[];total:number}>(path+"/books?"+query,{signal:controller.signal});
        });
        if (!controller.signal.aborted) setPage(result);
      } catch (reason) {
        if (!controller.signal.aborted) setError((reason as Error).message);
      }
    }, 220);
    return () => { controller.abort(); clearTimeout(timer); };
  }, [term, offset, size, retry]);

  return <section className="bv-box">
    <h2>Chọn sách trên Shop</h2>
    <label className="bv-search"><Search size={16}/>
      <input value={term} type="search" aria-label="Tìm sách" placeholder="Tên sách, mã hoặc tác giả" maxLength={150}
        onChange={e => { setTerm(e.target.value); setOffset(0); }}/>
    </label>
    {error && <p role="alert">{error} <button onClick={() => setRetry(n => n+1)}>Tải lại</button></p>}
    {!page && !error && <p>Đang tải sách…</p>}
    {page && <OffsetPagination total={page.total} size={size} offset={offset}
      onOffset={setOffset} onSize={setSize}>
      <div className="bv-catalog">
        {!page.items.length && <p>Không có sách phù hợp.</p>}
        {page.items.map(book => {
          const picked = chosen.some(b => b.code === book.code);
          return <button key={book.code} aria-pressed={picked} onClick={() => toggle(book)}>
            <span><strong>{book.name}</strong>
              <small>{book.group_size && `Nhóm ${book.group_size} sách · `}{book.code}{book.author && " · " + book.author}</small>
            </span>
            {picked ? <Check size={18}/> : <Plus size={18}/>}
          </button>;
        })}
      </div>
    </OffsetPagination>}
  </section>;
}

function NewGame({send,busy}: Actions) {
  const [title, setTitle] = useState("Cuốn sách được yêu thích nhất");
  const [books, setBooks] = useState<Book[]>([]);
  const [automatic, setAutomatic] = useState(true);
  const target = 2 ** Math.ceil(Math.log2(Math.max(2, books.length)));
  const valid = books.length === target;
  const slots = valid ? Array.from({length: books.length / 2}, (_, i) => books.slice(2*i, 2*i+2)) : [];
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
      {!valid ? <p role="status">
          Chọn 2, 4, 8, 16, 32… cuốn để mỗi sách đều có đối thủ ngay từ vòng đầu.
          {books.length > 2 && <strong> Chọn thêm {target - books.length} cuốn để đủ {target} hoặc bỏ {books.length - target/2} cuốn để còn {target/2}.</strong>}
        </p> :
        <div className="bv-preview">
          {branches(slots).map((group,i) => <div key={i}>
            <b>{slots.length===1 ? "Chung kết" : i ? "Nhánh B" : "Nhánh A"}</b>
            {group.map(([a,b]) => <p key={a.code}>{a.name} <em>gặp</em> {b.name}</p>)}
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

function EndVote({game,send,busy,onDone}: Actions & {game: Game; onDone?: ()=>void}) {
  const [confirm,setConfirm] = useState(false);
  const finished = !!game.finished;
  const label = finished ? "Kết thúc bình chọn" : "Hủy bình chọn";
  const dismiss = () => { if (!busy) setConfirm(false); };
  return <>
    <button className={finished ? "bv-primary" : "bv-cancel"} disabled={busy} aria-haspopup="dialog"
      onClick={()=>setConfirm(true)}>
      {finished ? <EyeOff size={16}/> : <Ban size={16}/>} {label}
    </button>
    {confirm && <ModalDialog label={label} className="vote-archive bv-end" onDismiss={dismiss}>
      <header><h2>{label}?</h2></header>
      <div className="vote-archive-body">
        <h3>{game.title}</h3>
        <p>{finished
          ? "Kết quả sẽ ẩn khỏi Shop. Chỉ Admin có thể xem lại quán quân, số phiếu và thời gian từng vòng trong lịch sử."
          : "Cuộc thi sẽ dừng ngay và ẩn khỏi Shop. Lịch sử Admin vẫn giữ các phiếu đã nhận. Sẽ không có quán quân."}</p>
        <p>Không thể hoàn tác thao tác này.</p>
        <footer>
          <button disabled={busy} onClick={dismiss}>Quay lại</button>
          <button className="bv-primary" disabled={busy} onClick={async ()=>{
            await send({game_id:game.id,round:game.current},finished ? "/close" : "/cancel");
            setConfirm(false);
            onDone?.();
          }}>{finished ? "Xác nhận kết thúc" : "Xác nhận hủy"}</button>
        </footer>
      </div>
    </ModalDialog>}
  </>;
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
        <p>{roundName(matches.length,game.current)} · {total} phiếu · {game.finished ? "Đã chốt · Đang hiển thị trên Shop" :
          game.deadline ? "Tự chốt lúc " + atLocalTime(game.deadline) + " (giờ Việt Nam)" : "Chốt thủ công"}</p>
      </div>
      {!confirm && <div className="bv-actions">
        {(!game.finished || winner) && <EndVote game={game} send={send} busy={busy}/>}
        {!game.finished && <button className="bv-primary" disabled={busy} onClick={() => setConfirm(true)}>
          {matches.length===1 ? "Chốt chung kết" : "Chuyển vòng tiếp theo"} <ArrowRight size={16}/>
        </button>}
      </div>}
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
    <RoundTime game={game} index={game.current-1}/>
    <Scores matches={matches}/>
    {game.rounds.slice(0,-1).map((r,i) => <details key={i}>
      <summary>Kết quả {roundName(r.length,i+1).toLowerCase()}</summary>
      <RoundTime game={game} index={i}/>
      <Scores matches={r}/>
    </details>)}
  </section>;
}

export function BookVoteAdmin() {
  const {game, busy, send, error, retry} = useBookVote(apiRequest, path);
  const [creating, setCreating] = useState(false);
  useEffect(() => { if (game && !game.finished) setCreating(false); }, [game]);
  return <div className="bv-admin">
    <VoteHistory api={apiRequest} path={path} renderAction={(past,close)=>
      <EndVote game={past} busy={busy} send={send} onDone={close}/>}/>
    {error && <p role="alert">{error} <button onClick={retry}>Tải lại</button></p>}
    {game === undefined && !error && <p>Đang tải cuộc bình chọn…</p>}
    {game && <Manage key={game.id+"-"+game.current+"-"+game.finished} game={game} busy={busy} send={send}/>}
    {game?.finished && <button onClick={() => setCreating(!creating)} disabled={busy}>
      {creating ? "Đóng biểu mẫu" : "Tạo cuộc bình chọn mới"}
    </button>}
    {(game === null || (game?.finished && creating)) && <NewGame busy={busy} send={send}/>}
  </div>;
}
