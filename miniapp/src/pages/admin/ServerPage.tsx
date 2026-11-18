import { FormEvent, useRef, useState } from "react";
import {
  Alert,
  Button,
  Card,
  CardContent,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  IconButton,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import type { HostMetrics, ServerInfo } from "../../api/types";
import { Sparkline } from "../../components/Sparkline";
import { formatBytes, formatRate } from "../../format";
import { usePoll } from "../../usePoll";
import { loadHost } from "./hostApi";
import {
  applyServerConfig,
  loadServer,
  loadServerConfig,
  rollbackServer,
  syncServer,
} from "./serverApi";

export function ServerPage() {
  const [info, setInfo] = useState<ServerInfo | null>(null);
  const [host, setHost] = useState<HostMetrics | null>(null);
  const [config, setConfig] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [settingsOpen, setSettingsOpen] = useState(false);

  const configLoaded = useRef(false);
  usePoll(() => {
    loadServer()
      .then(setInfo)
      .catch((exc: Error) => setError(exc.message));
    loadHost()
      .then(setHost)
      .catch((exc: Error) => setError(exc.message));
    if (!configLoaded.current) {
      loadServerConfig()
        .then((raw) => {
          configLoaded.current = true;
          setConfig(JSON.stringify(raw.config, null, 2));
        })
        .catch((exc: Error) => setError(exc.message));
    }
  });

  function apply(event: FormEvent) {
    event.preventDefault();
    applyServerConfig(JSON.parse(config))
      .then(() => setMessage("Конфиг проверен и применён"))
      .catch((exc: Error) => setError(exc.message));
  }

  if (!info)
    return (
      <Typography color="text.secondary">{error || "Загрузка…"}</Typography>
    );

  return (
    <Stack spacing={1.5}>
      <Stack
        direction="row"
        sx={{ justifyContent: "space-between", alignItems: "center" }}
      >
        <Typography variant="h2">Хост</Typography>
        <IconButton
          aria-label="Настройки сервера"
          onClick={() => setSettingsOpen(true)}
        >
          <Typography component="span" sx={{ fontSize: 20, lineHeight: 1 }}>
            ⚙
          </Typography>
        </IconButton>
      </Stack>

      <HostPanel metrics={host} />
      {message ? <Alert severity="success">{message}</Alert> : null}
      {error ? <Alert severity="error">{error}</Alert> : null}

      <Dialog
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        fullWidth
        maxWidth="sm"
      >
        <DialogTitle>Настройки сервера</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            <Card variant="outlined">
              <CardContent>
                <Stack spacing={1}>
                  <Typography variant="h2">Параметры</Typography>
                  <Typography color="text.secondary">
                    Применение из базы:{" "}
                    {info.apply_enabled ? "включено" : "выключено"}. Clash API{" "}
                    {info.clash_api}.
                  </Typography>
                  {info.inbounds.map((item) => (
                    <Stack
                      key={item.tag}
                      direction="row"
                      sx={{ justifyContent: "space-between" }}
                    >
                      <Typography>{item.tag}</Typography>
                      <Typography color="text.secondary">
                        {item.type} · {item.port} · пользователей {item.users}
                      </Typography>
                    </Stack>
                  ))}
                  <Typography variant="body2" color="text.secondary">
                    {info.session_note}
                  </Typography>
                  <Button
                    variant="contained"
                    onClick={() =>
                      syncServer()
                        .then(() => setMessage("База применена к конфигу"))
                        .catch((exc: Error) => setError(exc.message))
                    }
                  >
                    Синхронизировать из базы
                  </Button>
                </Stack>
              </CardContent>
            </Card>

            <Card variant="outlined">
              <CardContent>
                <Typography variant="h2">Копии</Typography>
                {info.backups.length === 0 ? (
                  <Typography color="text.secondary">Копий ещё нет.</Typography>
                ) : (
                  info.backups.slice(0, 8).map((item) => (
                    <Stack
                      key={item.name}
                      direction="row"
                      sx={{ justifyContent: "space-between", my: 1, gap: 1 }}
                    >
                      <Typography
                        sx={{
                          wordBreak: "break-all",
                          fontFamily: "ui-monospace, monospace",
                          fontSize: 13,
                        }}
                      >
                        {item.name}
                      </Typography>
                      <Button
                        onClick={() =>
                          rollbackServer(item.name)
                            .then(() => setMessage("Копия восстановлена"))
                            .catch((exc: Error) => setError(exc.message))
                        }
                      >
                        Откатить
                      </Button>
                    </Stack>
                  ))
                )}
              </CardContent>
            </Card>

            <Card component="form" onSubmit={apply} variant="outlined">
              <CardContent>
                <Stack spacing={1.5}>
                  <Typography variant="h2">JSON</Typography>
                  <Typography color="text.secondary">
                    Секреты скрыты. Адрес, порт, путь WebSocket и список
                    пользователей из этого поля не меняются: пользователи
                    управляются карточками.
                  </Typography>
                  <TextField
                    multiline
                    minRows={10}
                    value={config}
                    onChange={(event) => setConfig(event.target.value)}
                  />
                  <Button type="submit" variant="contained">
                    Проверить и применить
                  </Button>
                </Stack>
              </CardContent>
            </Card>
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setSettingsOpen(false)}>Закрыть</Button>
        </DialogActions>
      </Dialog>
    </Stack>
  );
}

function HostPanel({ metrics }: { metrics: HostMetrics | null }) {
  if (!metrics || !metrics.available || !metrics.latest) {
    return (
      <Alert severity="info">
        Метрики хоста доступны только на сервере Linux.
      </Alert>
    );
  }
  const latest = metrics.latest;
  const cpu = metrics.samples.map((item) => item.cpu_percent);
  const ram = metrics.samples.map((item) =>
    item.mem_total ? (item.mem_used / item.mem_total) * 100 : 0,
  );
  const disk = metrics.samples.map((item) =>
    item.disk_total ? (item.disk_used / item.disk_total) * 100 : 0,
  );
  const net = metrics.samples.map((item) => item.rx_bps + item.tx_bps);
  const cards = [
    ["Процессор", `${latest.cpu_percent.toFixed(0)}%`, cpu],
    [
      "Память",
      `${formatBytes(latest.mem_used)} / ${formatBytes(latest.mem_total)}`,
      ram,
    ],
    [
      "Диск",
      `${formatBytes(latest.disk_used)} / ${formatBytes(latest.disk_total)}`,
      disk,
    ],
    [
      "Сеть",
      `${latest.iface || "—"} · ↓ ${formatRate(latest.rx_bps)} · ↑ ${formatRate(latest.tx_bps)}`,
      net,
    ],
  ] as const;
  return (
    <Stack spacing={1.5}>
      {cards.map(([label, value, series]) => (
        <Card key={label}>
          <CardContent>
            <Typography variant="overline" color="text.secondary">
              {label}
            </Typography>
            <Typography>{value}</Typography>
            <Sparkline values={[...series]} />
          </CardContent>
        </Card>
      ))}
    </Stack>
  );
}
