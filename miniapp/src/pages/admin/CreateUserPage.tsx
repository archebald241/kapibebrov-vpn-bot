import { FormEvent, useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { createUser } from "./usersApi";

export function CreateUserPage() {
  const navigate = useNavigate();
  const [error, setError] = useState("");
  const [form, setForm] = useState({ telegram_id: "", display_name: "", traffic_limit_gb: "", max_sessions: "", expires_at: "" });

  async function create(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      const result = await createUser({
        telegram_id: Number(form.telegram_id),
        display_name: form.display_name || null,
        traffic_limit_gb: form.traffic_limit_gb === "" ? null : Number(form.traffic_limit_gb),
        max_sessions: form.max_sessions === "" ? null : Number(form.max_sessions),
        expires_at: form.expires_at || null,
        unlimited: form.expires_at === "",
      });
      navigate(`/admin/users/${result.account.telegram_id}`);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Create failed");
    }
  }

  return (
    <form className="card stack" onSubmit={create}>
      <div className="row">
        <h2>Новый пользователь</h2>
        <NavLink className="ghost" to="/admin/users">К списку</NavLink>
      </div>
      <label className="field">Telegram ID<input value={form.telegram_id} onChange={(event) => setForm({ ...form, telegram_id: event.target.value })} required /></label>
      <label className="field">Имя<input value={form.display_name} onChange={(event) => setForm({ ...form, display_name: event.target.value })} /></label>
      <label className="field">Лимит, ГБ<input value={form.traffic_limit_gb} onChange={(event) => setForm({ ...form, traffic_limit_gb: event.target.value })} placeholder="пусто = безлимит" /></label>
      <label className="field">Сессии<input value={form.max_sessions} onChange={(event) => setForm({ ...form, max_sessions: event.target.value })} placeholder="пусто = без лимита" /></label>
      <label className="field">Окончание<input type="date" value={form.expires_at} onChange={(event) => setForm({ ...form, expires_at: event.target.value })} /></label>
      {error ? <p className="bad">{error}</p> : null}
      <button className="primary" type="submit">Создать</button>
    </form>
  );
}
