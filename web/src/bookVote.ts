import { vietnamTimeOptions } from "./vietnamDates";
import { useCallback, useEffect, useRef, useState } from "react";

export type Book = {code: string; name: string; author?: string | null; group_size?: number | null};
export type Candidate = Book & {image: string | null; url: string | null; votes: number; chosen: boolean};
export type Match = {slot: number; books: Candidate[]; winner: string | null};
export type Game = {
  id: number; title: string; current: number; rounds: Match[][];
  round_starts: (string | null)[];
  now: string; deadline: string | null; finished: string | null;
  closure: "closed" | "cancelled" | null;
};
export type RequestApi = <T>(path: string, init?: RequestInit) => Promise<T>;

export function roundName(count: number, number: number) {
  if (count === 1) return "Chung kết";
  if (count === 2) return "Bán kết";
  if (count === 4) return "Tứ kết";
  return "Vòng " + number;
}

export function branches<T>(items: T[]) {
  const half = items.length / 2;
  return items.length === 1 ? [items] : [items.slice(0, half), items.slice(half)];
}

export function atLocalTime(value: string) {
  return new Date(value).toLocaleString("vi-VN", {
    ...vietnamTimeOptions, hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", year: "numeric",
  });
}

export function useBookVote(api: RequestApi, path: string, enabled = true) {
  const [game, setGame] = useState<Game | null>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const saving = useRef(false);
  const pending = useRef<AbortController | null>(null);

  const refresh = useCallback(async () => {
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    try {
      const result = await api<{game: Game | null}>(path, {signal: controller.signal});
      if (!controller.signal.aborted) setGame(result.game);
    } catch (reason) {
      if (!controller.signal.aborted) setError((reason as Error).message);
    } finally {
      if (pending.current === controller) pending.current = null;
    }
  }, [api, path]);

  useEffect(() => {
    if (!enabled) return;
    void refresh();
    const sync = () => {
      if (navigator.onLine && !document.hidden && !saving.current && !pending.current) void refresh();
    };
    window.addEventListener("online", sync);
    const interval = window.setInterval(sync, 20000);
    window.addEventListener("focus", sync);
    return () => {
      window.clearInterval(interval);
      window.removeEventListener("online", sync);
      window.removeEventListener("focus", sync);
      pending.current?.abort();
    };
  }, [enabled, refresh]);

  useEffect(() => {
    if (!enabled || !game?.deadline) return;
    const remaining = Date.parse(game.deadline) - Date.parse(game.now);
    const timeout = window.setTimeout(() => { if (!saving.current) void refresh(); }, Math.max(1000, remaining + 300));
    return () => window.clearTimeout(timeout);
  }, [enabled, game, refresh]);

  async function send(body: object, suffix = "") {
    if (saving.current) return;
    saving.current = true;
    pending.current?.abort();
    setBusy(true);
    setError("");
    try {
      await api(path + suffix, {method: "POST", body: JSON.stringify(body)});
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      await refresh();
      saving.current = false;
      setBusy(false);
    }
  }

  function retry() {
    setError("");
    void refresh();
  }
  return {game, busy, error, send, retry};
}
