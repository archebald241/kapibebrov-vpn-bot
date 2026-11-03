import { useState } from "react";
import { Alert, Button, Card, CardContent, Stack, Typography } from "@mui/material";
import type { ClientState, Sample, SessionEvent } from "../../api/types";
import { reasonText } from "../../format";
import { usePoll } from "../../usePoll";
import { ConnectionsSection } from "./ConnectionsSection";
import { HistorySection } from "./HistorySection";
import { OverviewSection } from "./OverviewSection";
import { loadHistory, loadMe } from "./clientApi";

type History = { traffic: Sample[]; connections: SessionEvent[]; traffic_note: string; connection_note: string };

export function ClientPage() {
  const [state, setState] = useState<ClientState | null>(null);
  const [history, setHistory] = useState<History | null>(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<"home" | "access" | "history">("home");

  usePoll(() => {
    loadMe().then(setState).catch((exc: Error) => setError(exc.message));
    loadHistory().then(setHistory).catch(() => undefined);
  });

  if (error && !state) {
    return (
      <Card>
        <CardContent>
          <Typography variant="h2">Нет подписки</Typography>
          <Typography color="text.secondary" sx={{ mt: 1 }}>{error}</Typography>
        </CardContent>
      </Card>
    );
  }
  if (!state) return <Typography color="text.secondary">Загрузка…</Typography>;
  const reason = reasonText(state.block_reason);
  const vless = state.protocols.find((item) => item.id === "vless");

  return (
    <Stack spacing={2}>
      <Stack direction="row" spacing={1}>
        <Button variant={tab === "home" ? "contained" : "outlined"} onClick={() => setTab("home")}>Обзор</Button>
        <Button variant={tab === "access" ? "contained" : "outlined"} onClick={() => setTab("access")}>Подключения</Button>
        <Button variant={tab === "history" ? "contained" : "outlined"} onClick={() => setTab("history")}>История</Button>
      </Stack>
      {state.block_reason === "pending" ? (
        <Alert severity="info">Заявка отправлена администратору. Ссылки появятся после подтверждения.</Alert>
      ) : null}
      {reason && state.block_reason !== "pending" ? (
        <Alert severity="warning">
          <strong>{reason}</strong>
          <div>Данные для подключения скрыты, пока доступ закрыт.</div>
        </Alert>
      ) : null}
      {tab === "home" ? <OverviewSection state={state} /> : null}
      {tab === "access" ? <ConnectionsSection clashUrl={state.clash_subscription} vlessLink={vless?.link || null} /> : null}
      {tab === "history" ? <HistorySection history={history} /> : null}
    </Stack>
  );
}
