import { useState } from "react";
import {
  Alert,
  Box,
  Button,
  Card,
  IconButton,
  Stack,
  Typography,
} from "@mui/material";
import { Link as RouterLink } from "react-router-dom";
import type { DaughterServer } from "../../api/types";
import { usePoll } from "../../usePoll";
import { loadServers } from "./serversApi";

function statusColor(server: DaughterServer): string {
  if (server.bootstrap_status === "running") return "warning.main";
  if (server.bootstrap_status === "failed") return "error.main";
  if (server.reachability === "connected") return "success.main";
  if (server.reachability === "offline") return "error.main";
  return "text.disabled";
}

function statusLabel(server: DaughterServer): string {
  if (server.bootstrap_status === "never") return "Не установлен";
  if (server.bootstrap_status === "running") return "Скрипт выполняется";
  if (server.bootstrap_status === "failed") return "Ошибка скрипта";
  if (server.reachability === "connected") return "Подключено";
  if (server.reachability === "offline") return "Офлайн";
  return "Неизвестно";
}

export function ServersPage() {
  const [servers, setServers] = useState<DaughterServer[]>([]);
  const [error, setError] = useState("");
  usePoll(() => {
    loadServers()
      .then(setServers)
      .catch((exc: Error) => setError(exc.message));
  });

  return (
    <Stack spacing={1.5}>
      <Stack
        direction="row"
        sx={{ justifyContent: "space-between", alignItems: "center" }}
      >
        <Typography variant="h2">Сервера</Typography>
        <Button
          component={RouterLink}
          to="/admin/servers/new"
          variant="contained"
        >
          Добавить
        </Button>
      </Stack>
      <Typography color="text.secondary">
        Дочки только для VPN-входа. Панель и база остаются на основном сервере.
        Перед скриптом повесь DNS/Cloudflare на домен дочки.
      </Typography>
      {error ? <Alert severity="error">{error}</Alert> : null}
      {servers.map((server) => (
        <Card key={server.id} sx={{ p: 2 }}>
          <Stack
            direction="row"
            sx={{
              justifyContent: "space-between",
              alignItems: "center",
              gap: 1,
            }}
          >
            <Stack
              direction="row"
              spacing={1.5}
              sx={{ alignItems: "center", minWidth: 0 }}
            >
              <Box
                sx={{
                  width: 10,
                  height: 10,
                  borderRadius: "50%",
                  bgcolor: statusColor(server),
                  flexShrink: 0,
                }}
              />
              <Box sx={{ minWidth: 0 }}>
                <Typography>{server.name}</Typography>
                <Typography variant="body2" color="text.secondary" noWrap>
                  {server.domain} · {server.ip} · {statusLabel(server)}
                </Typography>
              </Box>
            </Stack>
            <IconButton
              component={RouterLink}
              to={`/admin/servers/${server.id}`}
              aria-label="Настройки"
              size="small"
            >
              <Typography component="span" sx={{ fontSize: 20, lineHeight: 1 }}>
                ⚙
              </Typography>
            </IconButton>
          </Stack>
        </Card>
      ))}
      {servers.length === 0 ? (
        <Typography color="text.secondary">Серверов пока нет.</Typography>
      ) : null}
    </Stack>
  );
}
