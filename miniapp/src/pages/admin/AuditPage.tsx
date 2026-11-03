import { useState } from "react";
import { Alert, Card, CardContent, Stack, Typography } from "@mui/material";
import type { AuditRow } from "../../api/types";
import { formatDate } from "../../format";
import { usePoll } from "../../usePoll";
import { loadAudit } from "./auditApi";

const ACTIONS: Record<string, string> = {
  create_user: "Создание",
  update_user: "Изменение",
  block_user: "Блок",
  unblock_user: "Разблок",
  approve_user: "Принятие",
  extend_user: "Продление",
  reset_credentials: "Сброс ключей",
  delete_user: "Удаление",
  apply_config: "Применение конфига",
  rollback: "Откат",
  sync: "Синхронизация",
};

export function AuditPage() {
  const [rows, setRows] = useState<AuditRow[]>([]);
  const [error, setError] = useState("");
  usePoll(() => {
    loadAudit().then(setRows).catch((exc: Error) => setError(exc.message));
  });
  if (error && rows.length === 0) return <Alert severity="error">{error}</Alert>;
  return (
    <Stack spacing={1.5}>
      <Typography variant="h2">Журнал</Typography>
      {rows.length === 0 ? <Typography color="text.secondary">Записей пока нет.</Typography> : null}
      {rows.map((row) => (
        <Card key={row.id}>
          <CardContent>
            <Stack direction="row" sx={{ justifyContent: "space-between", gap: 1 }}>
              <Typography>{ACTIONS[row.action] || row.action}</Typography>
              <Typography variant="body2" color="text.secondary">{formatDate(row.created_at)}</Typography>
            </Stack>
            <Typography variant="body2" color="text.secondary">
              Кто {row.actor_telegram_id ?? "—"} · кого {row.target_telegram_id ?? "—"}
            </Typography>
            {row.detail ? <Typography variant="body2" sx={{ wordBreak: "break-all" }}>{row.detail}</Typography> : null}
          </CardContent>
        </Card>
      ))}
    </Stack>
  );
}
