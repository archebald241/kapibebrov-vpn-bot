import { useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import type { Role } from "./api/types";
import { auth, loadToken } from "./api/session";
import { AdminPage } from "./pages/admin/AdminPage";
import { ClientPage } from "./pages/client/ClientPage";
import { bootTelegram, waitForInitData } from "./telegram";

export function App() {
  const [role, setRole] = useState<Role | null>(null);
  const [host, setHost] = useState("");
  const [error, setError] = useState("");
  const [ready, setReady] = useState(false);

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
          setHost(result.endpoint_host || "");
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

  if (!ready) return <main className="shell"><p className="muted">Открываем панель…</p></main>;
  if (!role || !loadToken()) {
    return (
      <main className="shell">
        <p className="eyebrow">VPN</p>
        <h1>Панель недоступна</h1>
        <p className="muted">{error || "Нет сессии Telegram."}</p>
      </main>
    );
  }

  return (
    <main className="shell">
      <header className="top">
        <div className="brand">
          <span className="eyebrow">{host || "VPN"}</span>
          <h1>{role === "admin" ? "Управление" : "Кабинет"}</h1>
        </div>
        <nav className="nav">
        <NavLink className={({ isActive }) => (isActive ? "active" : "")} to="/app">Кабинет</NavLink>
        {role === "admin" ? <NavLink className={({ isActive }) => (isActive ? "active" : "")} to="/admin">Админ</NavLink> : null}
      </nav>
      </header>
      <Routes>
        <Route path="/" element={<Navigate to={role === "admin" ? "/admin" : "/app"} replace />} />
        <Route path="/app" element={<ClientPage />} />
        <Route path="/admin/*" element={role === "admin" ? <AdminPage /> : <Navigate to="/app" replace />} />
      </Routes>
    </main>
  );
}
