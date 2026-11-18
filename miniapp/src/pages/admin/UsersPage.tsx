import { useMemo, useState } from "react";
import {
  Alert,
  Button,
  Card,
  CardActionArea,
  Chip,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { Link as RouterLink } from "react-router-dom";
import type { ClientState } from "../../api/types";
import { formatBytes, reasonText, tariffText } from "../../format";
import { usePoll } from "../../usePoll";
import { loadUsers } from "./usersApi";

type Filter = "all" | "pending" | "active" | "closed";

export function UsersPage() {
  const [users, setUsers] = useState<ClientState[]>([]);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  usePoll(() => {
    loadUsers()
      .then(setUsers)
      .catch((exc: Error) => setError(exc.message));
  });

  const shown = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return users
      .filter((user) => {
        const hay =
          `${user.display_name || ""} ${user.username || ""} ${user.telegram_id}`.toLowerCase();
        if (needle && !hay.includes(needle)) return false;
        if (filter === "pending") return user.block_reason === "pending";
        if (filter === "active") return !user.block_reason;
        if (filter === "closed")
          return Boolean(user.block_reason) && user.block_reason !== "pending";
        return true;
      })
      .sort(
        (left, right) =>
          Number(left.block_reason !== "pending") -
          Number(right.block_reason !== "pending"),
      );
  }, [users, query, filter]);

  return (
    <Stack spacing={1.5}>
      <Stack
        direction="row"
        sx={{ justifyContent: "space-between", alignItems: "center" }}
      >
        <Typography variant="h2">Пользователи</Typography>
        <Button
          component={RouterLink}
          to="/admin/users/new"
          variant="contained"
        >
          Создать
        </Button>
      </Stack>
      <TextField
        label="Поиск"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        placeholder="Имя, username или Telegram ID"
      />
      <Stack direction="row" spacing={1} sx={{ flexWrap: "wrap" }}>
        <Chip
          label="Все"
          color={filter === "all" ? "primary" : "default"}
          onClick={() => setFilter("all")}
        />
        <Chip
          label="Ожидают"
          color={filter === "pending" ? "primary" : "default"}
          onClick={() => setFilter("pending")}
        />
        <Chip
          label="Активные"
          color={filter === "active" ? "primary" : "default"}
          onClick={() => setFilter("active")}
        />
        <Chip
          label="Закрытые"
          color={filter === "closed" ? "primary" : "default"}
          onClick={() => setFilter("closed")}
        />
      </Stack>
      {error ? <Alert severity="error">{error}</Alert> : null}
      {shown.map((user) => (
        <Card key={user.telegram_id}>
          <CardActionArea
            component={RouterLink}
            to={`/admin/users/${user.telegram_id}`}
            sx={{ p: 2 }}
          >
            <Stack
              direction="row"
              sx={{ justifyContent: "space-between", gap: 1 }}
            >
              <Typography>
                {user.display_name || user.username || user.telegram_id}
              </Typography>
              <Typography
                color={user.block_reason ? "warning.main" : "success.main"}
              >
                {reasonText(user.block_reason) || "активен"}
              </Typography>
            </Stack>
            <Typography variant="body2" color="text.secondary">
              {formatBytes(user.traffic_used_bytes)}
              {user.traffic_limit_bytes === null
                ? ""
                : ` / ${formatBytes(user.traffic_limit_bytes)}`}
              {" · "}
              {tariffText(user)}
              {" · сессии "}
              {user.active_sessions}
              {user.max_sessions === null ? "" : `/${user.max_sessions}`}
            </Typography>
          </CardActionArea>
        </Card>
      ))}
      {shown.length === 0 ? (
        <Typography color="text.secondary">Пользователей пока нет.</Typography>
      ) : null}
    </Stack>
  );
}
