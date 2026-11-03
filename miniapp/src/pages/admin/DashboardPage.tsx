import { useState } from "react";
import { Alert, Card, CardContent, Stack, Typography } from "@mui/material";
import type { Dashboard } from "../../api/types";
import { clashProbeText, formatBytes } from "../../format";
import { usePoll } from "../../usePoll";
import { loadDashboard } from "./dashboardApi";

export function DashboardPage() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState("");
  usePoll(() => {
    loadDashboard().then(setData).catch((exc: Error) => setError(exc.message));
  });
  if (error && !data) return <Alert severity="error">{error}</Alert>;
  if (!data) return <Typography color="text.secondary">Загрузка…</Typography>;
  const cards = [
    ["Всего", data.total],
    ["Активных", data.active],
    ["Ожидают", data.pending],
    ["Заблокированных", data.blocked],
    ["Истекли", data.expired],
    ["Сессии", data.active_sessions],
    ["Трафик", formatBytes(data.traffic_used_bytes)],
  ];
  const probe = clashProbeText(data.clash_last_ok, data.clash_stale, data.clash_age_seconds);
  return (
    <Stack spacing={1.5}>
      <Alert severity={data.clash_stale ? "warning" : "success"}>{probe}</Alert>
      <Stack direction="row" sx={{ flexWrap: "wrap", gap: 1.5 }}>
        {cards.map(([label, value]) => (
          <Card key={label} sx={{ flex: "1 1 140px" }}>
            <CardContent>
              <Typography variant="overline" color="text.secondary">{label}</Typography>
              <Typography sx={{ fontSize: 22 }}>{value}</Typography>
            </CardContent>
          </Card>
        ))}
      </Stack>
      <Typography variant="body2" color="text.secondary">
        Активные сессии — число наблюдаемых source IP, а не отказ на рукопожатии.
      </Typography>
    </Stack>
  );
}
