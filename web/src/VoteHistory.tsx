import { useEffect, useState } from "react";
import { ArrowLeft, ChevronRight, History, Trophy, X } from "lucide-react";
import { atLocalTime, branches, roundName, type Game, type Match, type RequestApi } from "./bookVote";
import { ModalDialog } from "./ModalDialog";
import "./vote-history.css";

export function Scores({matches}: {matches: Match[]}) {
  return <div className="bv-scores">
    {branches(matches).map((group,i) => <div key={i}>
      <h3>{matches.length === 1 ? "Chung kết" : i ? "Nhánh B" : "Nhánh A"}</h3>
      {group.map(match => <article key={match.slot}>
        <small>Cặp {match.slot} {match.books.length===1 ? " · Miễn vòng đầu" :
          match.books[0].votes===match.books[1].votes && (match.winner ? " · Đã bốc thăm" : " · Đang hòa")}</small>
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
    {end && <span>Chốt vòng · {atLocalTime(end)}</span>}
    <span>Giờ Việt Nam</span>
  </p>;
}

type Summary = {id: number; title: string; started: string; finished: string; round_count: number};
type HistoryPage = {items: Summary[]; more: boolean};

function Result({game}: {game: Game}) {
  const [index,setIndex] = useState(game.current-1);
  const final = game.rounds[game.current-1][0];
  const winner = final.books.find(b => b.code === final.winner);
  return <>
    <h3>{game.title}</h3>
    {game.finished && <p>Kết thúc bình chọn · {atLocalTime(game.finished)} (giờ Việt Nam)</p>}
    {winner && <div className="vote-champion"><Trophy size={18}/> Quán quân · {winner.name}</div>}
    <div role="group" aria-label="Xem kết quả từng vòng" className="vote-archive-rounds">
      {game.rounds.map((matches,i) => <button key={i} aria-pressed={index===i} onClick={()=>setIndex(i)}>
        {roundName(matches.length,i+1)}
      </button>)}
    </div>
    <RoundTime game={game} index={index}/>
    <Scores matches={game.rounds[index]}/>
  </>;
}

function HistoryDialog({api,path,close}: {api: RequestApi; path: string; close: ()=>void}) {
  const [cursors,setCursors] = useState<number[]>([]);
  const [selected,setSelected] = useState<number>();
  const [data,setData] = useState<HistoryPage | {game: Game}>();
  const [error,setError] = useState("");
  const [retry,setRetry] = useState(0);
  const before = cursors[cursors.length-1];
  const url = path + "/history" + (selected ? "/" + selected : before ? "?before=" + before : "");
  useEffect(() => {
    const controller = new AbortController();
    setData(undefined);
    setError("");
    api<HistoryPage | {game: Game}>(url,{signal:controller.signal}).then(result => {
      if (!controller.signal.aborted) setData(result);
    }).catch(reason => {
      if (!controller.signal.aborted) setError(reason.message);
    });
    return () => controller.abort();
  },[api,url,retry]);

  return <ModalDialog label="Lịch sử bình chọn" className="vote-archive" onDismiss={close}>
    <header>
      {selected && <button aria-label="Quay lại danh sách" onClick={()=>setSelected(undefined)}><ArrowLeft size={19}/></button>}
      <h2>Lịch sử bình chọn</h2>
      <button aria-label="Đóng lịch sử" onClick={close}><X size={19}/></button>
    </header>
    <div className="vote-archive-body" key={url}>
      {error && <p role="alert">{error} <button onClick={()=>setRetry(n=>n+1)}>Tải lại</button></p>}
      {!data && !error && <p role="status">Đang tải kết quả…</p>}
      {data && ("game" in data ? <Result game={data.game}/> : <>
        {!data.items.length ? <p>Chưa có cuộc bình chọn nào kết thúc.</p> :
          <p>Chọn một cuộc bình chọn để xem từng vòng. Thời gian theo giờ Việt Nam.</p>}
        {data.items.map(item => <button key={item.id} className="vote-archive-entry" onClick={()=>setSelected(item.id)}>
          <span>
            <strong>{item.title}</strong>
            <small>#{item.id} · {item.round_count} vòng</small>
            <span>Bắt đầu {atLocalTime(item.started)} · Kết thúc {atLocalTime(item.finished)}</span>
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

export function VoteHistory({api,path}: {api: RequestApi; path: string}) {
  const [open,setOpen] = useState(false);
  return <div className="vote-archive-tools">
    <button aria-haspopup="dialog" onClick={()=>setOpen(true)}><History size={17}/> Lịch sử bình chọn</button>
    {open && <HistoryDialog api={api} path={path} close={()=>setOpen(false)}/>}
  </div>;
}
