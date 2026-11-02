import { FormEvent, useEffect, useState } from "react";
import type { ServerInfo } from "../../api/types";
import { applyServerConfig, loadServer, loadServerConfig, rollbackServer, syncServer } from "./serverApi";

export function ServerPage() {
  const [info, setInfo] = useState<ServerInfo | null>(null);
  const [config, setConfig] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function load() {
    const [server, raw] = await Promise.all([loadServer(), loadServerConfig()]);
    setInfo(server);
    setConfig(JSON.stringify(raw.config, null, 2));
  }

  useEffect(() => { load().catch((exc: Error) => setError(exc.message)); }, []);

  function apply(event: FormEvent) {
    event.preventDefault();
    applyServerConfig(JSON.parse(config)).then(() => setMessage("Конфиг проверен и применён")).catch((exc: Error) => setError(exc.message));
  }

  if (!info) return <p className="muted">{error || "Загрузка…"}</p>;
  return (
    <div className="stack">
      <section className="card stack">
        <h2>Параметры</h2>
        <p className="muted">Применение из базы: {info.apply_enabled ? "включено" : "выключено"}. Clash API {info.clash_api}.</p>
        {info.inbounds.map((item) => (
          <div className="row" key={item.tag}><span>{item.tag}</span><span className="muted">{item.type} · {item.port} · пользователей {item.users}</span></div>
        ))}
        <p className="muted">{info.session_note}</p>
        <button className="primary" type="button" onClick={() => syncServer().then(() => setMessage("База применена к конфигу")).catch((exc: Error) => setError(exc.message))}>Синхронизировать из базы</button>
      </section>
      <section className="card stack">
        <h2>Копии</h2>
        {info.backups.length === 0 ? <p className="muted">Копий ещё нет.</p> : info.backups.slice(0, 8).map((item) => (
          <div className="row" key={item.name}>
            <span className="secret">{item.name}</span>
            <button className="ghost" type="button" onClick={() => rollbackServer(item.name).then(() => setMessage("Копия восстановлена")).catch((exc: Error) => setError(exc.message))}>Откатить</button>
          </div>
        ))}
      </section>
      <form className="card stack" onSubmit={apply}>
        <h2>JSON</h2>
        <p className="muted">Секреты скрыты. Адрес, порт, путь WebSocket и список пользователей из этого поля не меняются: пользователи управляются карточками.</p>
        <textarea value={config} onChange={(event) => setConfig(event.target.value)} />
        <button className="primary" type="submit">Проверить и применить</button>
      </form>
      {message ? <p className="ok">{message}</p> : null}
      {error ? <p className="bad">{error}</p> : null}
    </div>
  );
}
