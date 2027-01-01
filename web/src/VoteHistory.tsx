import { useEffect, useState, type ReactNode } from "react";
import { ArrowLeft, ChevronRight, History, Trophy, X } from "lucide-react";
import { atLocalTime, branches, roundName, type Game, type Match, type RequestApi } from "./bookVote";
import { ModalDialog } from "./ModalDialog";
import "./vote-history.css";

export function Scores({matches,cancelled=false}: {matches: Match[]; cancelled?: boolean}) {
  return <div className="bv-scores">
    {branches(matches).map((group,i) => <div key={i}>
      <h3>{matches.length === 1 ? "Chung kết" : i ? "Nhánh B" : "Nhánh A"}</h3>
      {group.map(match => <article key={match.slot}>
        <small>Cặp {match.slot} {match.books.length===1 ? " · Miễn vòng đầu" :
          !cancelled && match.books[0].votes===match.books[1].votes && (match.winner ? " · Đã bốc thăm" : " · Đang hòa")}</small>
        {match.books.map(b => <div key={b.code} className={b.code===match.winner?"bv-winning":""}>
          <span>{b.code === match.winner && <Trophy size={14}/>} {b.name}{b.chosen && <small> · Bạn đã chọn</small>}</span>
          {match.books.length>1 && <b>{b.votes} phiếu</b>}
        </div>)}
      </article>)}
    </div>)}
  </div>;
}

export function RoundTime({game,index}: {game: Game; index: number}) {
  const start = game.round_starts?.[index];
  const end = index+1 === game.current ? game.finished : game.round_starts?.[index+1];
  return <p className="vote-round-time">
    <span>Bắt đầu vòng · {start ? atLocalTime(start) : "Chưa có dữ liệu"}</span>
    {end && <span>{index+1===game.current && game.closure==="cancelled" ? "Dừng vòng" : "Chốt vòng"} · {atLocalTime(end)}</span>}
    <span>Giờ Việt Nam</span>
  </p>;
}

type Summary = {id: number; title: string; started: string; finished: string; round_count: number; closure: Game["closure"]};
type HistoryPage = {items: Summary[]; more: boolean};
type HistoryProps = {api: RequestApi; path: string; renderAction?: (game: Game, close: ()=>void)=>ReactNode};
const status = {closed: "Đã ẩn khỏi Shop", cancelled: "Đã hủy"};

function Result({game,children}: {game: Game; children: ReactNode}) {
  const [index,setIndex] = useState(game.current-1);
  const final = game.rounds[game.current-1][0];
  const cancelled = game.closure==="cancelled";
  const winner = !cancelled && final.books.find(b => b.code === final.winner);
  return <>
    <h3>{game.title}</h3>
    {game.finished && <p>{cancelled ? "Đã hủy" : "Kết thúc bình chọn"} · {atLocalTime(game.finished)} (giờ Việt Nam)
      {game.closure==="closed" && " · Đã ẩn khỏi Shop"}</p>}
    {winner && <div className="vote-champion"><Trophy size={18}/> Quán quân · {winner.name}</div>}
    <div role="group" aria-label="Xem kết quả từng vòng" className="vote-archive-rounds">
      {game.rounds.map((matches,i) => <button key={i} aria-pressed={index===i} onClick={()=>setIndex(i)}>
        {roundName(matches.length,i+1)}
      </button>)}
    </div>
    <RoundTime game={game} index={index}/>
    <Scores matches={game.rounds[index]} cancelled={cancelled && index===game.current-1}/>
    {winner && !game.closure && children}
  </>;
}

function HistoryDialog({api,path,close,renderAction}: HistoryProps & {close: ()=>void}) {
  const [cursors,setCursors] = useState<number[]>([]);
  const [selected,setSelected] = useState<number>();
  const [data,setData] = useState<HistoryPage | {game: Game}>();
  const [error,setError] = useState("");
  const [retry,setRetry] = useState(0);
  const before = cursors[cursors.length-1];
  const url = path + "/history" + (selected ? "/" + selected : before ? "?before=" + before : "");
  const publicHistory = !renderAction;
  useEffect(() => {
    const controller = new AbortController();
    setData(undefined);
    setError("");
    let loading = false;
    async function load() {
      if (loading) return;
      loading = true;
      try {
        const result = await api<HistoryPage | {game: Game}>(url,{signal:controller.signal});
        if (!controller.signal.aborted) {
          setData(result);
          setError("");
        }
      } catch (reason) {
        if (!controller.signal.aborted) {
          setData(undefined);
          setError((reason as Error).message);
        }
      } finally {
        loading = false;
      }
    }
    void load();
    if (!publicHistory) return () => controller.abort();
    // Admin có thể ẩn kết quả khi khách đang mở lịch sử.
    const sync = () => { if (navigator.onLine && !document.hidden) void load(); };
    window.addEventListener("online", sync);
    const interval = window.setInterval(sync,20000);
    window.addEventListener("focus",sync);
    return () => {
      controller.abort();
      window.clearInterval(interval);
      window.removeEventListener("online", sync);
      window.removeEventListener("focus",sync);
    };
  },[api,url,retry,publicHistory]);

  return <ModalDialog label="Lịch sử bình chọn" className="vote-archive" onDismiss={close}>
    <header>
      {selected && <button aria-label="Quay lại danh sách" onClick={()=>setSelected(undefined)}><ArrowLeft size={19}/></button>}
      <h2>Lịch sử bình chọn</h2>
      <button aria-label="Đóng lịch sử" onClick={close}><X size={19}/></button>
    </header>
    <div className="vote-archive-body" key={url}>
      {error && <p role="alert">{error} <button onClick={()=>setRetry(n=>n+1)}>Tải lại</button></p>}
      {!data && !error && <p role="status">Đang tải kết quả…</p>}
      {data && ("game" in data ? <Result game={data.game}>{renderAction?.(data.game,close)}</Result> : <>
        {!data.items.length ? <p>Chưa có cuộc bình chọn nào kết thúc.</p> :
          <p>Chọn một cuộc bình chọn để xem từng vòng. Thời gian theo giờ Việt Nam.</p>}
        {data.items.map(item => <button key={item.id} className="vote-archive-entry" onClick={()=>setSelected(item.id)}>
          <span>
            <strong>{item.title}</strong>
            <small>#{item.id} · {item.round_count} vòng{item.closure && " · " + status[item.closure]}</small>
            <span>Bắt đầu {atLocalTime(item.started)} · {item.closure==="cancelled" ? "Hủy" : "Kết thúc"} {atLocalTime(item.finished)}</span>
          </span>
          <ChevronRight size={18}/>
        </button>)}
        {(before || data.more) && <footer>
          <button disabled={!before} onClick={()=>setCursors(cursors.slice(0,-1))}>Trước</button>
          Trang {cursors.length+1}
          <button disabled={!data.more} onClick={()=>setCursors([...cursors,data.items[data.items.length-1].id])}>Sau</button>
        </footer>}
      </>)}
    </div>
  </ModalDialog>;
}

export function VoteHistory(props: HistoryProps) {
  const [open,setOpen] = useState(false);
  return <div className="vote-archive-tools">
    <button aria-haspopup="dialog" onClick={()=>setOpen(true)}><History size={17}/> Lịch sử bình chọn</button>
    {open && <HistoryDialog {...props} close={()=>setOpen(false)}/>}
  </div>;
}
