import type { Sample, SessionEvent } from "../../api/types";
import { Sparkline } from "../../components/Sparkline";
import { formatDate } from "../../format";

export function HistorySection({ history }: { history: { traffic: Sample[]; connections: SessionEvent[]; connection_note: string } | null }) {
  return (
    <div className="stack">
      <section className="card">
        <h2>Трафик</h2>
        {history && history.traffic.length ? <Sparkline values={history.traffic.map((item) => item.up_bytes + item.down_bytes)} /> : <p className="empty muted">Статистика появится после первых учтённых сессий. Пока наблюдений нет.</p>}
        <p className="muted">Считаются только байты, которые сервер успел увидеть на уже опознанном соединении. Прошлый трафик задним числом не восстанавливается.</p>
      </section>
      <section className="card">
        <h2>Подключения</h2>
        {history && history.connections.length ? (
          <div className="list">
            {history.connections.map((item) => (
              <div key={item.id} className="row">
                <div>
                  <strong>{item.protocol}</strong>
                  <div className="muted">{item.source_ip}</div>
                </div>
                <div className="muted">{formatDate(item.started_at)}{item.ended_at ? ` – ${formatDate(item.ended_at)}` : " · сейчас"}</div>
              </div>
            ))}
          </div>
        ) : <p className="empty muted">История подключений пуста: сервер ещё не видел сессий этого аккаунта.</p>}
        <p className="muted">{history?.connection_note}</p>
      </section>
    </div>
  );
}
