import { FormEvent, useRef, useState } from "react";
import {
  Alert,
  Button,
  Card,
  CardContent,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { Link as RouterLink, useNavigate, useParams } from "react-router-dom";
import type { DaughterServer } from "../../api/types";
import { formatDate } from "../../format";
import { usePoll } from "../../usePoll";
import {
  bootstrapServerNode,
  loadServerNode,
  patchServerNode,
  removeServerNode,
} from "./serversApi";

function bootstrapLabel(status: DaughterServer["bootstrap_status"]): string {
  if (status === "never") return "Ещё не запускался";
  if (status === "running") return "Выполняется";
  if (status === "ok") return "Успешно";
  return "Ошибка";
}

export function ServerDetailPage() {
  const params = useParams();
  const navigate = useNavigate();
  const id = Number(params.id);
  const [server, setServer] = useState<DaughterServer | null>(null);
  const [error, setError] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [domain, setDomain] = useState("");
  const seeded = useRef<number | null>(null);

  usePoll(
    () => {
      loadServerNode(id)
        .then((item) => {
          setServer(item);
          if (seeded.current !== id) {
            seeded.current = id;
            setName(item.name);
            setDomain(item.domain);
          }
        })
        .catch((exc: Error) => setError(exc.message));
    },
    5000,
    [id],
  );

  if (error && !server) return <Alert severity="error">{error}</Alert>;
  if (!server) return <Typography color="text.secondary">Загрузка…</Typography>;

  async function run(action: () => Promise<unknown>) {
    setError("");
    try {
      await action();
      setServer(await loadServerNode(id));
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Action failed");
    }
  }

  function save(event: FormEvent) {
    event.preventDefault();
    const body: { name?: string; domain?: string; password?: string } = {};
    if (name.trim() && name.trim() !== server!.name) body.name = name.trim();
    if (domain.trim() && domain.trim() !== server!.domain)
      body.domain = domain.trim();
    if (password) body.password = password;
    if (!Object.keys(body).length) {
      setError("Нет изменений для сохранения");
      return;
    }
    run(async () => {
      await patchServerNode(id, body);
      setPassword("");
    });
  }

  return (
    <Stack spacing={1.5}>
      <Stack
        direction="row"
        sx={{ justifyContent: "space-between", alignItems: "center" }}
      >
        <Typography variant="h2">{server.name}</Typography>
        <Button component={RouterLink} to="/admin/servers">
          К списку
        </Button>
      </Stack>
      <Card component="form" onSubmit={save}>
        <CardContent>
          <Stack spacing={2}>
            <TextField
              label="IP"
              value={server.ip}
              slotProps={{ input: { readOnly: true } }}
            />
            <TextField
              label="Имя"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
            <TextField
              label="Домен"
              value={domain}
              onChange={(event) => setDomain(event.target.value)}
            />
            <TextField
              label="Новый SSH-пароль"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder={server.password_set ? "оставлен без изменений" : ""}
              autoComplete="new-password"
            />
            <Typography variant="body2" color="text.secondary">
              Path {server.ws_path} · доступность {server.reachability}
              {server.last_sync_at
                ? ` · синк ${formatDate(server.last_sync_at)}`
                : ""}
            </Typography>
            <Button type="submit" variant="contained">
              Сохранить
            </Button>
          </Stack>
        </CardContent>
      </Card>
      <Card>
        <CardContent>
          <Stack spacing={1.5}>
            <Typography variant="h2">Bootstrap</Typography>
            <Typography>
              Статус: {bootstrapLabel(server.bootstrap_status)}
              {server.bootstrap_at
                ? ` · ${formatDate(server.bootstrap_at)}`
                : ""}
            </Typography>
            {server.bootstrap_detail ? (
              <Typography
                component="pre"
                sx={{
                  m: 0,
                  p: 1.5,
                  borderRadius: 1,
                  bgcolor: "rgba(255,255,255,0.04)",
                  whiteSpace: "pre-wrap",
                  wordBreak: "break-word",
                  fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace",
                  fontSize: 12,
                  maxHeight: 240,
                  overflow: "auto",
                }}
              >
                {server.bootstrap_detail}
              </Typography>
            ) : (
              <Typography color="text.secondary">
                Детали появятся только после запуска скрипта.
              </Typography>
            )}
            <Stack direction="row" spacing={1} sx={{ flexWrap: "wrap" }}>
              <Button
                variant="contained"
                disabled={server.bootstrap_status === "running"}
                onClick={() => {
                  if (
                    !window.confirm(
                      "Запустить bootstrap на этой машине? Скрипт сначала проверит порты, ОС и DNS.",
                    )
                  )
                    return;
                  run(() => bootstrapServerNode(id));
                }}
              >
                Запустить скрипт
              </Button>
              <Button
                color="error"
                disabled={server.bootstrap_status === "running"}
                onClick={() => {
                  if (
                    !window.confirm(
                      "Удалить сервер из панели? Пакеты на удалённой машине не снимаются.",
                    )
                  )
                    return;
                  run(async () => {
                    await removeServerNode(id);
                    navigate("/admin/servers");
                  });
                }}
              >
                Удалить
              </Button>
            </Stack>
            {error ? <Alert severity="error">{error}</Alert> : null}
          </Stack>
        </CardContent>
      </Card>
    </Stack>
  );
}
