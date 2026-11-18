import { useEffect, useState } from "react";
import {
  Alert,
  AppBar,
  Box,
  Button,
  Container,
  IconButton,
  Stack,
  Toolbar,
  Typography,
} from "@mui/material";
import {
  Link as RouterLink,
  Navigate,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import type { Role } from "./api/types";
import { auth, loadToken } from "./api/session";
import { AdminPage } from "./pages/admin/AdminPage";
import { ClientPage } from "./pages/client/ClientPage";
import { useThemeMode } from "./ThemeModeProvider";
import { bootTelegram, waitForInitData } from "./telegram";

export function App() {
  const [role, setRole] = useState<Role | null>(null);
  const [error, setError] = useState("");
  const [ready, setReady] = useState(false);
  const location = useLocation();
  const { mode, toggleMode } = useThemeMode();

  useEffect(() => {
    let cancelled = false;
    waitForInitData().then((initData) => {
      if (cancelled) return;
      bootTelegram();
      if (!initData) {
        const insideTelegram = /Telegram/i.test(navigator.userAgent);
        setError(
          insideTelegram
            ? "Telegram открыл панель, но не передал данные входа. Закройте окно и нажмите «Открыть VPN-панель» ещё раз."
            : "Откройте панель кнопкой «Открыть VPN-панель» в Telegram-боте.",
        );
        setReady(true);
        return;
      }
      auth(initData)
        .then((result) => {
          if (cancelled) return;
          setRole(result.role);
        })
        .catch((exc: Error) => {
          if (!cancelled) setError(exc.message);
        })
        .finally(() => {
          if (!cancelled) setReady(true);
        });
    });
    return () => {
      cancelled = true;
    };
  }, []);

  if (!ready) {
    return (
      <Container maxWidth="sm" sx={{ py: 4 }}>
        <Typography color="text.secondary">Открываем панель…</Typography>
      </Container>
    );
  }
  if (!role || !loadToken()) {
    return (
      <Container maxWidth="sm" sx={{ py: 4 }}>
        <Typography variant="overline" color="text.secondary">
          VPN
        </Typography>
        <Typography variant="h1" sx={{ mt: 1 }}>
          Панель недоступна
        </Typography>
        <Typography color="text.secondary" sx={{ mt: 1 }}>
          {error || "Нет сессии Telegram."}
        </Typography>
      </Container>
    );
  }

  const section = location.pathname.startsWith("/admin") ? "/admin" : "/app";

  return (
    <Box sx={{ pb: 4 }}>
      <AppBar
        position="sticky"
        elevation={0}
        sx={{
          bgcolor: "background.default",
          backgroundImage: "none",
          borderBottom: 1,
          borderColor: "divider",
        }}
      >
        <Toolbar sx={{ alignItems: "center", gap: 1 }}>
          <Typography variant="h1" sx={{ flexGrow: 1 }}>
            VPN Kapitanov
          </Typography>
          <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
            {role === "admin" ? (
              <>
                <Button
                  component={RouterLink}
                  to="/app"
                  variant={section === "/app" ? "contained" : "text"}
                >
                  Кабинет
                </Button>
                <Button
                  component={RouterLink}
                  to="/admin"
                  variant={section === "/admin" ? "contained" : "text"}
                >
                  Админ
                </Button>
              </>
            ) : null}
            <IconButton
              aria-label={
                mode === "dark"
                  ? "Включить светлую тему"
                  : "Включить тёмную тему"
              }
              onClick={toggleMode}
              size="small"
            >
              <Typography component="span" sx={{ fontSize: 18, lineHeight: 1 }}>
                {mode === "dark" ? "☀" : "☾"}
              </Typography>
            </IconButton>
          </Stack>
        </Toolbar>
      </AppBar>
      <Container maxWidth="sm" sx={{ pt: 2 }}>
        <Routes>
          <Route
            path="/"
            element={
              <Navigate to={role === "admin" ? "/admin" : "/app"} replace />
            }
          />
          <Route path="/app" element={<ClientPage />} />
          <Route
            path="/admin/*"
            element={
              role === "admin" ? <AdminPage /> : <Navigate to="/app" replace />
            }
          />
          <Route
            path="*"
            element={<Alert severity="warning">Страница не найдена</Alert>}
          />
        </Routes>
      </Container>
    </Box>
  );
}
