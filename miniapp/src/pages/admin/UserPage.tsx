import { FormEvent, useEffect, useRef, useState } from "react";
import {
  Alert,
  Button,
  Card,
  CardContent,
  Checkbox,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControlLabel,
  IconButton,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { useNavigate, useParams } from "react-router-dom";
import type { ClientState, SessionEvent } from "../../api/types";
import { ConnectionsList } from "../../components/ConnectionsList";
import { formatBytes, formatDate, reasonText, tariffText } from "../../format";
import { usePoll } from "../../usePoll";
import {
  blockUser,
  extendUser,
  loadUser,
  loadUserHistory,
  makeUnlimited,
  patchUser,
  removeUser,
  resetCredentials,
  unblockUser,
} from "./userApi";

const PAGE_SIZE = 10;

export function UserPage() {
  const params = useParams();
  const navigate = useNavigate();
  const id = Number(params.id);
  const [user, setUser] = useState<ClientState | null>(null);
  const [error, setError] = useState("");
  const [fresh, setFresh] = useState("");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [limit, setLimit] = useState("");
  const [sessions, setSessions] = useState("");
  const [connections, setConnections] = useState<SessionEvent[]>([]);
  const [connectionsTotal, setConnectionsTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const seeded = useRef<number | null>(null);

  usePoll(
    () => {
      loadUser(id)
        .then((item) => {
          setUser(item);
          if (seeded.current !== id) {
            seeded.current = id;
            setLimit(
              item.traffic_limit_bytes === null
                ? ""
                : String(item.traffic_limit_bytes / 1000 ** 3),
            );
            setSessions(
              item.max_sessions === null ? "" : String(item.max_sessions),
            );
          }
        })
        .catch((exc: Error) => setError(exc.message));
    },
    15000,
    [id],
  );

  useEffect(() => {
    let cancelled = false;
    loadUserHistory(id, { limit: PAGE_SIZE, offset })
      .then((data) => {
        if (cancelled) return;
        setConnections(data.connections);
        setConnectionsTotal(data.connections_total);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [id, offset]);

  if (error && !user) return <Alert severity="error">{error}</Alert>;
  if (!user) return <Typography color="text.secondary">Загрузка…</Typography>;

  async function run(action: () => Promise<unknown>) {
    setError("");
    try {
      await action();
      const item = await loadUser(id);
      setUser(item);
      seeded.current = id;
      setLimit(
        item.traffic_limit_bytes === null
          ? ""
          : String(item.traffic_limit_bytes / 1000 ** 3),
      );
      setSessions(item.max_sessions === null ? "" : String(item.max_sessions));
      return true;
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Action failed");
      return false;
    }
  }

  function saveLimits(event: FormEvent) {
    event.preventDefault();
    run(() =>
      patchUser(id, {
        traffic_unlimited: limit === "",
        traffic_limit_gb: limit === "" ? null : Number(limit),
        sessions_unlimited: sessions === "",
        max_sessions: sessions === "" ? null : Number(sessions),
        vless_enabled: user!.vless_enabled,
      }),
    ).then((ok) => {
      if (ok) setSettingsOpen(false);
    });
  }

  return (
    <Stack spacing={1.5}>
      <Stack
        direction="row"
        sx={{ justifyContent: "space-between", alignItems: "center" }}
      >
        <Button onClick={() => navigate("/admin/users")}>← Назад</Button>
        <IconButton
          aria-label="Настройки"
          onClick={() => setSettingsOpen(true)}
        >
          <Typography component="span" sx={{ fontSize: 20, lineHeight: 1 }}>
            ⚙
          </Typography>
        </IconButton>
      </Stack>

      <Card>
        <CardContent>
          <Stack spacing={1}>
            <Stack
              direction="row"
              sx={{ justifyContent: "space-between", gap: 1 }}
            >
              <Typography variant="h2">
                {user.display_name || user.telegram_id}
              </Typography>
              <Typography
                color={user.block_reason ? "warning.main" : "success.main"}
              >
                {reasonText(user.block_reason) || "активен"}
              </Typography>
            </Stack>
            <Typography color="text.secondary">
              ID {user.telegram_id}
              {user.username ? ` · @${user.username}` : ""} · создан{" "}
              {formatDate(user.created_at)}
            </Typography>
            <Typography color="text.secondary">{tariffText(user)}</Typography>
            <Typography>
              Трафик {formatBytes(user.traffic_used_bytes)}
              {user.traffic_limit_bytes === null
                ? ""
                : ` из ${formatBytes(user.traffic_limit_bytes)}`}
            </Typography>
            <Typography color="text.secondary">
              Сессии {user.active_sessions}
              {user.max_sessions === null
                ? " / без лимита"
                : ` / ${user.max_sessions}`}
            </Typography>
            {fresh ? (
              <Typography
                sx={{
                  fontFamily: "ui-monospace, monospace",
                  wordBreak: "break-all",
                }}
              >
                {fresh}
              </Typography>
            ) : null}
            {error ? <Alert severity="error">{error}</Alert> : null}
          </Stack>
        </CardContent>
      </Card>

      <Card>
        <CardContent>
          <Typography variant="h2">Наблюдения</Typography>
          <ConnectionsList
            items={connections}
            total={connectionsTotal}
            offset={offset}
            limit={PAGE_SIZE}
            emptyText="Подключений этого пользователя ещё не было."
            onPrev={() => setOffset((value) => Math.max(0, value - PAGE_SIZE))}
            onNext={() => setOffset((value) => value + PAGE_SIZE)}
          />
        </CardContent>
      </Card>

      <Dialog
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        fullWidth
        maxWidth="sm"
      >
        <DialogTitle>Настройки</DialogTitle>
        <DialogContent>
          <Stack
            spacing={2}
            sx={{ pt: 1 }}
            component="form"
            id="user-settings-form"
            onSubmit={saveLimits}
          >
            <Stack direction="row" spacing={1} sx={{ flexWrap: "wrap" }}>
              {user.status === "pending" ? (
                <Button
                  variant="contained"
                  onClick={() => run(() => unblockUser(id))}
                >
                  Принять
                </Button>
              ) : null}
              {user.status === "pending" ? (
                <Button
                  color="warning"
                  onClick={() => run(() => blockUser(id))}
                >
                  Отклонить
                </Button>
              ) : null}
              {user.status !== "pending" ? (
                <Button onClick={() => run(() => blockUser(id))}>Блок</Button>
              ) : null}
              {user.status === "blocked" ? (
                <Button onClick={() => run(() => unblockUser(id))}>
                  Разблок
                </Button>
              ) : null}
              <Button onClick={() => run(() => extendUser(id, 30))}>
                +30 дней
              </Button>
              <Button onClick={() => run(() => makeUnlimited(id))}>
                Бессрочно
              </Button>
              <Button
                onClick={() =>
                  run(async () => {
                    const confirmLegacy = user.legacy_preserved
                      ? window.confirm(
                          "Сбросить исходные ключи текущего сервера?",
                        )
                      : true;
                    if (!confirmLegacy) return;
                    const result = await resetCredentials(
                      id,
                      Boolean(user.legacy_preserved),
                    );
                    setFresh(`Новый UUID ${result.account.vless_uuid || ""}`);
                  })
                }
              >
                Сбросить ключи
              </Button>
              <Button
                color="error"
                onClick={() =>
                  run(async () => {
                    const confirmLegacy = user.legacy_preserved
                      ? window.confirm(
                          "Удалить исходный доступ? Текущий клиент перестанет подключаться.",
                        )
                      : window.confirm("Удалить доступ sing-box?");
                    if (!confirmLegacy) return;
                    await removeUser(id, Boolean(user.legacy_preserved));
                    navigate("/admin/users");
                  })
                }
              >
                Удалить
              </Button>
            </Stack>
            <Typography variant="h2">Ограничения</Typography>
            <TextField
              label="Трафик, ГБ"
              placeholder="пусто = безлимит"
              value={limit}
              onChange={(event) => setLimit(event.target.value)}
            />
            <TextField
              label="Одновременные source IP"
              placeholder="пусто = без лимита"
              value={sessions}
              onChange={(event) => setSessions(event.target.value)}
            />
            <FormControlLabel
              control={
                <Checkbox
                  checked={user.vless_enabled}
                  onChange={(event) =>
                    setUser({ ...user, vless_enabled: event.target.checked })
                  }
                />
              }
              label="VLESS"
            />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setSettingsOpen(false)}>Закрыть</Button>
          <Button type="submit" form="user-settings-form" variant="contained">
            Сохранить
          </Button>
        </DialogActions>
      </Dialog>
    </Stack>
  );
}
