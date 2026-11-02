import type { ClientState } from "../../api/types";
import { formatBytes, formatDate, reasonText, tariffText } from "../../format";

export function OverviewSection({ state }: { state: ClientState }) {
  const reason = reasonText(state.block_reason);
  const limit = state.traffic_limit_bytes;
  const ratio = limit ? Math.min(100, (state.traffic_used_bytes / limit) * 100) : 0;
  return (
    <div className="grid stats">
      <article className="card"><div className="label">Статус</div><div className={`value ${reason ? "bad" : "ok"}`}>{reason ? "Закрыт" : "Активен"}</div></article>
      <article className="card"><div className="label">Тариф</div><div className="value" style={{ fontSize: 18 }}>{tariffText(state)}</div></article>
      <article className="card"><div className="label">Использовано</div><div className="value">{formatBytes(state.traffic_used_bytes)}</div></article>
      <article className="card"><div className="label">Осталось</div><div className="value">{formatBytes(state.traffic_left_bytes)}</div></article>
      <article className="card wide">
        <div className="row"><span className="label">Трафик</span><span className="muted">{state.traffic_up_bytes ? `↑ ${formatBytes(state.traffic_up_bytes)} · ↓ ${formatBytes(state.traffic_down_bytes)}` : "входящий и исходящий"}</span></div>
        <div className="bar" style={{ marginTop: 10 }}><span style={{ width: `${limit ? ratio : 8}%` }} /></div>
      </article>
      <article className="card"><div className="label">Сессии</div><div className="value">{state.active_sessions}{state.max_sessions === null ? "" : ` / ${state.max_sessions}`}</div></article>
      <article className="card"><div className="label">Окончание</div><div className="value" style={{ fontSize: 18 }}>{formatDate(state.expires_at)}</div></article>
      <article className="card wide"><p className="muted">{state.session_note}</p></article>
    </div>
  );
}
