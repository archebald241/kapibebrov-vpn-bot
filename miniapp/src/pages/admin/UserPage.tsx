import { FormEvent, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import type { AwgList, ClientState, UnlinkedAwg } from "../../api/types";
import { AwgConfigList } from "../../components/AwgConfigList";
import { formatBytes, formatDate, reasonText, tariffText } from "../../format";
import {
  assignAwg,
  blockUser,
  createUserAwg,
  deleteUserAwg,
  disableAwg,
  enableAwg,
  extendUser,
  loadUnlinkedAwg,
  loadUser,
  loadUserAwg,
  makeUnlimited,
  patchUser,
  removeUser,
  resetCredentials,
  setAwgLimit as saveAwgMax,
  unblockUser,
} from "./userApi";

export function UserPage() {
  const params = useParams();
  const navigate = useNavigate();
  const id = Number(params.id);
  const [user, setUser] = useState<ClientState | null>(null);
  const [awg, setAwg] = useState<AwgList | null>(null);
  const [unlinked, setUnlinked] = useState<UnlinkedAwg[]>([]);
  const [error, setError] = useState("");
  const [fresh, setFresh] = useState("");
  const [limit, setLimit] = useState("");
  const [sessions, setSessions] = useState("");
  const [awgLimit, setAwgLimit] = useState("");
  const [attachId, setAttachId] = useState("");

  function loadProfile() {
    return loadUser(id).then((item) => {
      setUser(item);
      setLimit(item.traffic_limit_bytes === null ? "" : String(item.traffic_limit_bytes / 1000 ** 3));
      setSessions(item.max_sessions === null ? "" : String(item.max_sessions));
    });
  }

  function loadAwg() {
    return loadUserAwg(id).then((item) => {
      setAwg(item);
      setAwgLimit(String(item.max_configs));
    });
  }

  useEffect(() => {
    setError("");
    loadProfile().catch((exc: Error) => setError(exc.message));
    loadAwg().catch((exc: Error) => setError(exc.message));
    loadUnlinkedAwg().then((data) => setUnlinked(data.clients)).catch(() => undefined);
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

  async function runAwg(action: () => Promise<unknown>) {
    setError("");
    try {
      await action();
      await loadAwg();
      const data = await loadUnlinkedAwg();
      setUnlinked(data.clients);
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

  function saveAwgLimit(event: FormEvent) {
    event.preventDefault();
    runAwg(() => saveAwgMax(id, Number(awgLimit)));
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
      <section className="card stack">
        <div className="row">
          <h2>AmneziaWG</h2>
          <span className="muted">{awg ? `${awg.used}/${awg.max_configs}` : "…"}</span>
        </div>
        <p className="muted">Лимит — сколько конфигов AmneziaWG может быть у этого Telegram. Лишние старые отключаются.</p>
        <form className="row" onSubmit={saveAwgLimit}>
          <label className="field">Лимит конфигов<input value={awgLimit} onChange={(event) => setAwgLimit(event.target.value)} /></label>
          <button className="ghost" type="submit">Сохранить лимит</button>
        </form>
        <button className="primary" type="button" disabled={Boolean(awg && awg.used >= awg.max_configs)} onClick={() => runAwg(() => createUserAwg(id))}>Добавить конфиг</button>
        {unlinked.length ? (
          <form className="stack" onSubmit={(event) => {
            event.preventDefault();
            if (!attachId) return;
            runAwg(() => assignAwg(id, attachId));
          }}>
            <label className="field">Свободный конфиг
              <select value={attachId} onChange={(event) => setAttachId(event.target.value)}>
                <option value="">Выберите</option>
                {unlinked.map((item) => <option key={item.client_id} value={item.client_id}>{item.name || item.client_id}</option>)}
              </select>
            </label>
            <button className="ghost" type="submit">Привязать к этому пользователю</button>
          </form>
        ) : null}
        <AwgConfigList
          items={awg?.configs || []}
          onEnable={(item) => runAwg(() => enableAwg(id, item.id))}
          onDisable={(item) => runAwg(() => disableAwg(id, item.id))}
          onDelete={(item) => {
            if (!window.confirm(`Удалить конфиг #${item.slot}?`)) return;
            runAwg(() => deleteUserAwg(id, item.id));
          }}
        />
      </section>
      <section className="card">
        <h2>Наблюдения</h2>
        {user.history && user.history.connections.length ? user.history.connections.map((item) => (
          <div className="row" key={item.id}><span>{item.protocol} · {item.source_ip}</span><span className="muted">{formatDate(item.started_at)}</span></div>
        )) : <p className="muted">Подключений этого пользователя ещё не было.</p>}
      </section>
    </div>
  );
}
