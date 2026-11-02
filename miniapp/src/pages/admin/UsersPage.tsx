import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";
import type { ClientState, UnlinkedAwg } from "../../api/types";
import { reasonText, tariffText } from "../../format";
import { loadUnlinkedAwg } from "./userApi";
import { loadUsers } from "./usersApi";

export function UsersPage() {
  const [users, setUsers] = useState<ClientState[]>([]);
  const [unlinked, setUnlinked] = useState<UnlinkedAwg[]>([]);
  const [error, setError] = useState("");
  useEffect(() => {
    loadUsers().then(setUsers).catch((exc: Error) => setError(exc.message));
    loadUnlinkedAwg().then((data) => setUnlinked(data.clients)).catch(() => undefined);
  }, []);

  return (
    <section className="stack">
      <div className="col">
        <h2>Пользователи</h2>
        <NavLink className="primary" to="/admin/users/new">Создать пользователя</NavLink>
      </div>
      {unlinked.length ? <p className="muted">Свободных конфигов AmneziaWG: {unlinked.length}. Привязка — в карточке пользователя.</p> : null}
      {error ? <p className="bad">{error}</p> : null}
      {users.map((user) => (
        <NavLink className="card user-link" key={user.telegram_id} to={`/admin/users/${user.telegram_id}`}>
          <div className="row">
            <strong>{user.display_name || user.username || user.telegram_id}</strong>
            <span className={user.block_reason ? "bad" : "ok"}>{reasonText(user.block_reason) || "активен"}</span>
          </div>
          <div className="muted">{tariffText(user)} · сессии {user.active_sessions}{user.max_sessions === null ? "" : `/${user.max_sessions}`}</div>
        </NavLink>
      ))}
      {users.length === 0 ? <p className="muted">Пользователей пока нет.</p> : null}
    </section>
  );
}
