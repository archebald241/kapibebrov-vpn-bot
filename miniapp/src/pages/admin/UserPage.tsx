import { FormEvent, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import type { ClientState } from "../../api/types";
import { formatBytes, formatDate, reasonText, tariffText } from "../../format";
import {
  blockUser,
  extendUser,
  loadUser,
  makeUnlimited,
  patchUser,
  removeUser,
  resetCredentials,
  unblockUser,
} from "./userApi";

export function UserPage() {
  const params = useParams();
  const navigate = useNavigate();
  const id = Number(params.id);
  const [user, setUser] = useState<ClientState | null>(null);
  const [error, setError] = useState("");
  const [fresh, setFresh] = useState("");
  const [limit, setLimit] = useState("");
  const [sessions, setSessions] = useState("");

  function loadProfile() {
    return loadUser(id).then((item) => {
      setUser(item);
      setLimit(item.traffic_limit_bytes === null ? "" : String(item.traffic_limit_bytes / 1000 ** 3));
      setSessions(item.max_sessions === null ? "" : String(item.max_sessions));
    });
  }

  useEffect(() => {
    setError("");
    loadProfile().catch((exc: Error) => setError(exc.message));
  }, [id]);

  if (error && !user) return <p className="bad">{error}</p>;
  if (!user) return <p className="muted">Загрузка…</p>;

  async function run(action: () => Promise<unknown>) {
    setError("");
    try {
      await action();
      await loadProfile();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Action failed");
    }
  }

  function saveLimits(event: FormEvent) {
    event.preventDefault();
    run(() => patchUser(id, {
      traffic_unlimited: limit === "",
      traffic_limit_gb: limit === "" ? null : Number(limit),
      sessions_unlimited: sessions === "",
      max_sessions: sessions === "" ? null : Number(sessions),
      vless_enabled: user!.vless_enabled,
    }));
  }

  return (
    <div className="stack">
      <section className="card stack">
        <div className="row">
          <h2>{user.display_name || user.telegram_id}</h2>
          <span>{reasonText(user.block_reason) || "активен"}</span>
        </div>
        <p className="muted">ID {user.telegram_id} · создан {formatDate(user.created_at)} · {tariffText(user)}</p>
        <p className="muted">Трафик {formatBytes(user.traffic_used_bytes)} из {formatBytes(user.traffic_limit_bytes)}. Сессии {user.active_sessions}{user.max_sessions === null ? " / без лимита" : ` / ${user.max_sessions}`}.</p>
        <div className="actions">
          <button className="ghost" type="button" onClick={() => run(() => blockUser(id))}>Блок</button>
          <button className="ghost" type="button" onClick={() => run(() => unblockUser(id))}>Разблок</button>
          <button className="ghost" type="button" onClick={() => run(() => extendUser(id, 30))}>+30 дней</button>
          <button className="ghost" type="button" onClick={() => run(() => makeUnlimited(id))}>Бессрочно</button>
          <button className="ghost" type="button" onClick={() => run(async () => {
            const confirmLegacy = user.legacy_preserved ? window.confirm("Сбросить исходные ключи текущего сервера?") : true;
            if (!confirmLegacy) return;
            const result = await resetCredentials(id, Boolean(user.legacy_preserved));
            setFresh(`Новый UUID ${result.account.vless_uuid || ""}`);
          })}>Сбросить ключи</button>
          <button className="danger" type="button" onClick={() => run(async () => {
            const confirmLegacy = user.legacy_preserved ? window.confirm("Удалить исходный доступ? Текущий клиент перестанет подключаться.") : window.confirm("Удалить доступ sing-box?");
            if (!confirmLegacy) return;
            await removeUser(id, Boolean(user.legacy_preserved));
            navigate("/admin/users");
          })}>Удалить</button>
        </div>
        {fresh ? <pre className="secret">{fresh}</pre> : null}
        {error ? <p className="bad">{error}</p> : null}
      </section>
      <form className="card stack" onSubmit={saveLimits}>
        <h2>Ограничения</h2>
        <label className="field">Трафик, ГБ<input value={limit} onChange={(event) => setLimit(event.target.value)} placeholder="пусто = безлимит" /></label>
        <label className="field">Одновременные source IP<input value={sessions} onChange={(event) => setSessions(event.target.value)} placeholder="пусто = без лимита" /></label>
        <label className="field"><span>VLESS</span><input type="checkbox" checked={user.vless_enabled} onChange={(event) => setUser({ ...user, vless_enabled: event.target.checked })} /></label>
        <button className="primary" type="submit">Сохранить</button>
      </form>
      <section className="card">
        <h2>Наблюдения</h2>
        {user.history && user.history.connections.length ? user.history.connections.map((item) => (
          <div className="row" key={item.id}><span>{item.protocol} · {item.source_ip}</span><span className="muted">{formatDate(item.started_at)}</span></div>
        )) : <p className="muted">Подключений этого пользователя ещё не было.</p>}
      </section>
    </div>
  );
}
