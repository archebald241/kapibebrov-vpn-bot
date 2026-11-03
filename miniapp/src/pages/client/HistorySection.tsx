import { Card, CardContent, Stack, Typography } from "@mui/material";
import type { Sample, SessionEvent } from "../../api/types";
import { Sparkline } from "../../components/Sparkline";
import { formatDate } from "../../format";

export function HistorySection({ history }: { history: { traffic: Sample[]; connections: SessionEvent[]; traffic_note: string; connection_note: string } | null }) {
  return (
    <Stack spacing={1.5}>
      <Card>
        <CardContent>
          <Typography variant="h2">Трафик</Typography>
          {history && history.traffic.length ? <Sparkline values={history.traffic.map((item) => item.up_bytes + item.down_bytes)} /> : (
            <Typography color="text.secondary" sx={{ mt: 1 }}>Статистика появится после первых учтённых сессий. Пока наблюдений нет.</Typography>
          )}
          <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>{history?.traffic_note}</Typography>
        </CardContent>
      </Card>
      <Card>
        <CardContent>
          <Typography variant="h2">Подключения</Typography>
          {history && history.connections.length ? (
            <Stack spacing={1} sx={{ mt: 1 }}>
              {history.connections.map((item) => (
                <Stack key={item.id} direction="row" sx={{ justifyContent: "space-between", gap: 1 }}>
                  <div>
                    <Typography>{item.protocol}</Typography>
                    <Typography variant="body2" color="text.secondary">{item.source_ip}</Typography>
                  </div>
                  <Typography variant="body2" color="text.secondary">
                    {formatDate(item.started_at)}{item.ended_at ? ` – ${formatDate(item.ended_at)}` : " · сейчас"}
                  </Typography>
                </Stack>
              ))}
            </Stack>
          ) : (
            <Typography color="text.secondary" sx={{ mt: 1 }}>История подключений пуста: сервер ещё не видел сессий этого аккаунта.</Typography>
          )}
          <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>{history?.connection_note}</Typography>
        </CardContent>
      </Card>
    </Stack>
  );
}
