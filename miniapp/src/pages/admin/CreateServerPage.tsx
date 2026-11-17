import { FormEvent, useState } from "react";
import {
  Alert,
  Button,
  Card,
  CardContent,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { Link as RouterLink, useNavigate } from "react-router-dom";
import { createServerNode } from "./serversApi";

export function CreateServerPage() {
  const navigate = useNavigate();
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    name: "",
    ip: "",
    password: "",
    domain: "",
  });

  async function create(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      const result = await createServerNode({
        name: form.name.trim(),
        ip: form.ip.trim(),
        password: form.password,
        domain: form.domain.trim(),
      });
      navigate(`/admin/servers/${result.server.id}`);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Create failed");
    }
  }

  return (
    <Card component="form" onSubmit={create}>
      <CardContent>
        <Stack spacing={2}>
          <Stack
            direction="row"
            sx={{ justifyContent: "space-between", alignItems: "center" }}
          >
            <Typography variant="h2">Новый сервер</Typography>
            <Button component={RouterLink} to="/admin/servers">
              К списку
            </Button>
          </Stack>
          <Typography color="text.secondary">
            IP после создания нельзя менять. Домен нужен сразу для TLS и
            подписки. DNS/Cloudflare настраиваешь сам до запуска скрипта.
          </Typography>
          <TextField
            label="Имя"
            required
            value={form.name}
            onChange={(event) => setForm({ ...form, name: event.target.value })}
          />
          <TextField
            label="IP"
            required
            value={form.ip}
            onChange={(event) => setForm({ ...form, ip: event.target.value })}
          />
          <TextField
            label="Домен"
            required
            value={form.domain}
            onChange={(event) =>
              setForm({ ...form, domain: event.target.value })
            }
            placeholder="nl.example.com"
          />
          <TextField
            label="SSH-пароль (root)"
            required
            type="password"
            value={form.password}
            onChange={(event) =>
              setForm({ ...form, password: event.target.value })
            }
            autoComplete="new-password"
          />
          {error ? <Alert severity="error">{error}</Alert> : null}
          <Button type="submit" variant="contained">
            Создать
          </Button>
        </Stack>
      </CardContent>
    </Card>
  );
}
