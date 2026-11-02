import { useEffect, useState } from "react";
import type { ClientState, Sample, SessionEvent } from "../../api/types";
import { reasonText } from "../../format";
import { ConnectionsSection } from "./ConnectionsSection";
import { HistorySection } from "./HistorySection";
import { OverviewSection } from "./OverviewSection";
import { loadHistory, loadMe } from "./clientApi";

export function ClientPage() {
  const [state, setState] = useState<ClientState | null>(null);
  const [history, setHistory] = useState<{ traffic: Sample[]; connections: SessionEvent[]; traffic_note: string; connection_note: string } | null>(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<"home" | "access" | "history">("home");

  useEffect(() => {
    loadMe().then(setState).catch((exc: Error) => setError(exc.message));
    loadHistory().then(setHistory).catch(() => undefined);
  }, []);

  if (error) return <section className="card"><h2>Нет подписки</h2><p className="muted">{error}</p></section>;
  if (!state) return <p className="muted">Загрузка…</p>;
  const reason = reasonText(state.block_reason);

  return (
    <div className="stack">
      <div className="nav">
        <button className={tab === "home" ? "primary" : "ghost"} type="button" onClick={() => setTab("home")}>Обзор</button>
        <button className={tab === "access" ? "primary" : "ghost"} type="button" onClick={() => setTab("access")}>Подключения</button>
        <button className={tab === "history" ? "primary" : "ghost"} type="button" onClick={() => setTab("history")}>История</button>
      </div>
      {reason ? <section className="card reason"><strong>{reason}</strong><p className="muted">Данные для подключения скрыты, пока доступ закрыт.</p></section> : null}
      {tab === "home" ? <OverviewSection state={state} /> : null}
      {tab === "access" ? <ConnectionsSection clashUrl={state.clash_subscription} /> : null}
      {tab === "history" ? <HistorySection history={history} /> : null}
    </div>
  );
}
