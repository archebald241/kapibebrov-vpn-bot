import { FormEvent, useRef, useState } from "react";
import { Alert, Button, Card, CardContent, Checkbox, FormControlLabel, Stack, TextField, Typography } from "@mui/material";
import { useNavigate, useParams } from "react-router-dom";
import type { ClientState } from "../../api/types";
import { formatBytes, formatDate, reasonText, tariffText } from "../../format";
import { usePoll } from "../../usePoll";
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
  const seeded = useRef<number | null>(null);

  usePoll(() => {
    loadUser(id).then((item) => {
      setUser(item);
      if (seeded.current !== id) {
        seeded.current = id;
        setLimit(item.traffic_limit_bytes === null ? "" : String(item.traffic_limit_bytes / 1000 ** 3));
        setSessions(item.max_sessions === null ? "" : String(item.max_sessions));
      }
    }).catch((exc: Error) => setError(exc.message));
  }, 15000, [id]);

  if (error && !user) return <Alert severity="error">{error}</Alert>;
  if (!user) return <Typography color="text.secondary">Загрузка…</Typography>;

  async function run(action: () => Promise<unknown>) {
    setError("");
    try {
      await action();
      const item = await loadUser(id);
      setUser(item);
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
    <Stack spacing={1.5}>
      <Card>
        <CardContent>
          <Stack spacing={1.5}>
            <Stack direction="row" sx={{ justifyContent: "space-between", gap: 1 }}>
              <Typography variant="h2">{user.display_name || user.telegram_id}</Typography>
              <Typography color={user.block_reason ? "warning.main" : "success.main"}>{reasonText(user.block_reason) || "активен"}</Typography>
            </Stack>
            <Typography color="text.secondary">ID {user.telegram_id}{user.username ? ` · @${user.username}` : ""} · создан {formatDate(user.created_at)} · {tariffText(user)}</Typography>
            <Typography color="text.secondary">Трафик {formatBytes(user.traffic_used_bytes)} из {formatBytes(user.traffic_limit_bytes)}. Сессии {user.active_sessions}{user.max_sessions === null ? " / без лимита" : ` / ${user.max_sessions}`}.</Typography>
            <Stack direction="row" spacing={1} sx={{ flexWrap: "wrap" }}>
              {user.status === "pending" ? <Button variant="contained" onClick={() => run(() => unblockUser(id))}>Принять</Button> : null}
              {user.status === "pending" ? <Button color="warning" onClick={() => run(() => blockUser(id))}>Отклонить</Button> : null}
              {user.status !== "pending" ? <Button onClick={() => run(() => blockUser(id))}>Блок</Button> : null}
              {user.status === "blocked" ? <Button onClick={() => run(() => unblockUser(id))}>Разблок</Button> : null}
              <Button onClick={() => run(() => extendUser(id, 30))}>+30 дней</Button>
              <Button onClick={() => run(() => makeUnlimited(id))}>Бессрочно</Button>
              <Button onClick={() => run(async () => {
                const confirmLegacy = user.legacy_preserved ? window.confirm("Сбросить исходные ключи текущего сервера?") : true;
                if (!confirmLegacy) return;
                const result = await resetCredentials(id, Boolean(user.legacy_preserved));
                setFresh(`Новый UUID ${result.account.vless_uuid || ""}`);
              })}>Сбросить ключи</Button>
              <Button color="error" onClick={() => run(async () => {
                const confirmLegacy = user.legacy_preserved ? window.confirm("Удалить исходный доступ? Текущий клиент перестанет подключаться.") : window.confirm("Удалить доступ sing-box?");
                if (!confirmLegacy) return;
                await removeUser(id, Boolean(user.legacy_preserved));
                navigate("/admin/users");
              })}>Удалить</Button>
            </Stack>
            {fresh ? <Typography sx={{ fontFamily: "ui-monospace, monospace", wordBreak: "break-all" }}>{fresh}</Typography> : null}
            {error ? <Alert severity="error">{error}</Alert> : null}
          </Stack>
        </CardContent>
      </Card>
      <Card component="form" onSubmit={saveLimits}>
        <CardContent>
          <Stack spacing={2}>
            <Typography variant="h2">Ограничения</Typography>
            <TextField label="Трафик, ГБ" placeholder="пусто = безлимит" value={limit} onChange={(event) => setLimit(event.target.value)} />
            <TextField label="Одновременные source IP" placeholder="пусто = без лимита" value={sessions} onChange={(event) => setSessions(event.target.value)} />
            <FormControlLabel
              control={<Checkbox checked={user.vless_enabled} onChange={(event) => setUser({ ...user, vless_enabled: event.target.checked })} />}
              label="VLESS"
            />
            <Button type="submit" variant="contained">Сохранить</Button>
          </Stack>
        </CardContent>
      </Card>
      <Card>
        <CardContent>
          <Typography variant="h2">Наблюдения</Typography>
          {user.history && user.history.connections.length ? (
            <Stack spacing={1} sx={{ mt: 1 }}>
              {user.history.connections.map((item) => (
                <Stack key={item.id} direction="row" sx={{ justifyContent: "space-between" }}>
                  <Typography>{item.protocol} · {item.source_ip}</Typography>
                  <Typography color="text.secondary">{formatDate(item.started_at)}</Typography>
                </Stack>
              ))}
            </Stack>
          ) : <Typography color="text.secondary" sx={{ mt: 1 }}>Подключений этого пользователя ещё не было.</Typography>}
        </CardContent>
      </Card>
    </Stack>
  );
}
