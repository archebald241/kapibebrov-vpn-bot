import { FormEvent, useState } from "react";
import { Alert, Button, Card, CardContent, Stack, TextField, Typography } from "@mui/material";
import { Link as RouterLink, useNavigate } from "react-router-dom";
import { createUser } from "./usersApi";

export function CreateUserPage() {
  const navigate = useNavigate();
  const [error, setError] = useState("");
  const [form, setForm] = useState({ telegram_id: "", display_name: "", traffic_limit_gb: "", max_sessions: "", expires_at: "" });

  async function create(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      const result = await createUser({
        telegram_id: Number(form.telegram_id),
        display_name: form.display_name || null,
        traffic_limit_gb: form.traffic_limit_gb === "" ? null : Number(form.traffic_limit_gb),
        max_sessions: form.max_sessions === "" ? null : Number(form.max_sessions),
        expires_at: form.expires_at || null,
        unlimited: form.expires_at === "",
      });
      navigate(`/admin/users/${result.account.telegram_id}`);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Create failed");
    }
  }

  return (
    <Card component="form" onSubmit={create}>
      <CardContent>
        <Stack spacing={2}>
          <Stack direction="row" sx={{ justifyContent: "space-between", alignItems: "center" }}>
            <Typography variant="h2">Новый пользователь</Typography>
            <Button component={RouterLink} to="/admin/users">К списку</Button>
          </Stack>
          <Typography color="text.secondary">Создание из админки сразу открывает доступ и записывает пользователя в sing-box.</Typography>
          <TextField label="Telegram ID" required value={form.telegram_id} onChange={(event) => setForm({ ...form, telegram_id: event.target.value })} />
          <TextField label="Имя" value={form.display_name} onChange={(event) => setForm({ ...form, display_name: event.target.value })} />
          <TextField label="Лимит, ГБ" placeholder="пусто = безлимит" value={form.traffic_limit_gb} onChange={(event) => setForm({ ...form, traffic_limit_gb: event.target.value })} />
          <TextField label="Сессии" placeholder="пусто = без лимита" value={form.max_sessions} onChange={(event) => setForm({ ...form, max_sessions: event.target.value })} />
          <TextField label="Окончание" type="date" value={form.expires_at} onChange={(event) => setForm({ ...form, expires_at: event.target.value })} slotProps={{ inputLabel: { shrink: true } }} />
          {error ? <Alert severity="error">{error}</Alert> : null}
          <Button type="submit" variant="contained">Создать</Button>
        </Stack>
      </CardContent>
    </Card>
  );
}
