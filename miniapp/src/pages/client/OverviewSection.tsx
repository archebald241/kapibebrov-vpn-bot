import {
  Card,
  CardContent,
  LinearProgress,
  Stack,
  Typography,
} from "@mui/material";
import type { ClientState } from "../../api/types";
import { formatBytes, formatDate, reasonText, tariffText } from "../../format";

export function OverviewSection({ state }: { state: ClientState }) {
  const reason = reasonText(state.block_reason);
  const limit = state.traffic_limit_bytes;
  const ratio = limit
    ? Math.min(100, (state.traffic_used_bytes / limit) * 100)
    : 0;
  return (
    <Stack spacing={1.5}>
      <Stack direction="row" spacing={1.5}>
        <Metric
          label="Статус"
          value={reason ? "Закрыт" : "Активен"}
          tone={reason ? "error.main" : "success.main"}
        />
        <Metric label="Тариф" value={tariffText(state)} />
      </Stack>
      <Stack direction="row" spacing={1.5}>
        <Metric
          label="Использовано"
          value={formatBytes(state.traffic_used_bytes)}
        />
        <Metric
          label="Осталось"
          value={formatBytes(state.traffic_left_bytes)}
        />
      </Stack>
      <Card>
        <CardContent>
          <Stack direction="row" sx={{ justifyContent: "space-between" }}>
            <Typography variant="overline" color="text.secondary">
              Трафик
            </Typography>
            <Typography variant="body2" color="text.secondary">
              {state.traffic_up_bytes
                ? `↑ ${formatBytes(state.traffic_up_bytes)} · ↓ ${formatBytes(state.traffic_down_bytes)}`
                : "входящий и исходящий"}
            </Typography>
          </Stack>
          {limit ? (
            <LinearProgress
              variant="determinate"
              value={ratio}
              sx={{ mt: 1.5 }}
            />
          ) : (
            <Typography sx={{ mt: 1.5 }}>
              {formatBytes(state.traffic_used_bytes)} · безлимит
            </Typography>
          )}
        </CardContent>
      </Card>
      <Stack direction="row" spacing={1.5}>
        <Metric
          label="Сессии"
          value={`${state.active_sessions}${state.max_sessions === null ? "" : ` / ${state.max_sessions}`}`}
        />
        <Metric label="Окончание" value={formatDate(state.expires_at)} />
      </Stack>
      <Typography variant="body2" color="text.secondary">
        {state.session_note}
      </Typography>
    </Stack>
  );
}

function Metric({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone?: string;
}) {
  return (
    <Card sx={{ flex: 1 }}>
      <CardContent>
        <Typography variant="overline" color="text.secondary">
          {label}
        </Typography>
        <Typography sx={{ color: tone, fontSize: 18 }}>{value}</Typography>
      </CardContent>
    </Card>
  );
}
