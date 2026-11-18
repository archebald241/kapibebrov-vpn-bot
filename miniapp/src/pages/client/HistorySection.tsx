import { useEffect, useState } from "react";
import { Card, CardContent, Stack, Typography } from "@mui/material";
import type { Sample, SessionEvent } from "../../api/types";
import { ConnectionsList } from "../../components/ConnectionsList";
import { Sparkline } from "../../components/Sparkline";
import { loadHistory } from "./clientApi";

const PAGE_SIZE = 10;

type HistoryPayload = {
  traffic: Sample[];
  connections: SessionEvent[];
  connections_total: number;
  traffic_note: string;
  connection_note: string;
};

export function HistorySection() {
  const [history, setHistory] = useState<HistoryPayload | null>(null);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    loadHistory({ limit: PAGE_SIZE, offset })
      .then((data) => {
        if (!cancelled) {
          setHistory(data);
          setError("");
        }
      })
      .catch((exc: Error) => {
        if (!cancelled) setError(exc.message);
      });
    return () => {
      cancelled = true;
    };
  }, [offset]);

  return (
    <Stack spacing={1.5}>
      <Card>
        <CardContent>
          <Typography variant="h2">Трафик</Typography>
          {history && history.traffic.length ? (
            <Sparkline
              values={history.traffic.map(
                (item) => item.up_bytes + item.down_bytes,
              )}
            />
          ) : (
            <Typography color="text.secondary" sx={{ mt: 1 }}>
              Статистика появится после первых учтённых сессий. Пока наблюдений
              нет.
            </Typography>
          )}
          <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
            {history?.traffic_note}
          </Typography>
        </CardContent>
      </Card>
      <Card>
        <CardContent>
          <Typography variant="h2">Подключения</Typography>
          {error ? (
            <Typography color="error.main" sx={{ mt: 1 }}>
              {error}
            </Typography>
          ) : history ? (
            <ConnectionsList
              items={history.connections}
              total={history.connections_total}
              offset={offset}
              limit={PAGE_SIZE}
              emptyText="История подключений пуста: сервер ещё не видел сессий этого аккаунта."
              onPrev={() =>
                setOffset((value) => Math.max(0, value - PAGE_SIZE))
              }
              onNext={() => setOffset((value) => value + PAGE_SIZE)}
            />
          ) : (
            <Typography color="text.secondary" sx={{ mt: 1 }}>
              Загрузка…
            </Typography>
          )}
          <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
            {history?.connection_note}
          </Typography>
        </CardContent>
      </Card>
    </Stack>
  );
}
