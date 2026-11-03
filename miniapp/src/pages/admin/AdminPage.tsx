import { Button, Stack } from "@mui/material";
import { Link as RouterLink, Route, Routes, useLocation } from "react-router-dom";
import { AuditPage } from "./AuditPage";
import { CreateUserPage } from "./CreateUserPage";
import { DashboardPage } from "./DashboardPage";
import { ServerPage } from "./ServerPage";
import { UserPage } from "./UserPage";
import { UsersPage } from "./UsersPage";

export function AdminPage() {
  const location = useLocation();
  const section = location.pathname.startsWith("/admin/users")
    ? "users"
    : location.pathname.startsWith("/admin/server")
      ? "server"
      : location.pathname.startsWith("/admin/audit")
        ? "audit"
        : "home";
  return (
    <Stack spacing={2}>
      <Stack direction="row" spacing={1} sx={{ flexWrap: "wrap" }}>
        <Button component={RouterLink} to="/admin" variant={section === "home" ? "contained" : "text"}>Сводка</Button>
        <Button component={RouterLink} to="/admin/users" variant={section === "users" ? "contained" : "text"}>Пользователи</Button>
        <Button component={RouterLink} to="/admin/audit" variant={section === "audit" ? "contained" : "text"}>Журнал</Button>
        <Button component={RouterLink} to="/admin/server" variant={section === "server" ? "contained" : "text"}>Сервер</Button>
      </Stack>
      <Routes>
        <Route index element={<DashboardPage />} />
        <Route path="users" element={<UsersPage />} />
        <Route path="users/new" element={<CreateUserPage />} />
        <Route path="users/:id" element={<UserPage />} />
        <Route path="audit" element={<AuditPage />} />
        <Route path="server" element={<ServerPage />} />
      </Routes>
    </Stack>
  );
}
