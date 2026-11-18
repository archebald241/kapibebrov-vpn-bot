import { Button, Stack } from "@mui/material";
import {
  Link as RouterLink,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import { AuditPage } from "./AuditPage";
import { CreateServerPage } from "./CreateServerPage";
import { CreateUserPage } from "./CreateUserPage";
import { DashboardPage } from "./DashboardPage";
import { ServerDetailPage } from "./ServerDetailPage";
import { ServerPage } from "./ServerPage";
import { ServersPage } from "./ServersPage";
import { UserPage } from "./UserPage";
import { UsersPage } from "./UsersPage";

function sectionOf(
  pathname: string,
): "home" | "users" | "audit" | "servers" | "server" {
  if (pathname.startsWith("/admin/users")) return "users";
  if (pathname.startsWith("/admin/servers")) return "servers";
  if (pathname.startsWith("/admin/server")) return "server";
  if (pathname.startsWith("/admin/audit")) return "audit";
  return "home";
}

export function AdminPage() {
  const location = useLocation();
  const section = sectionOf(location.pathname);
  const hideNav = /^\/admin\/users\/\d+$/.test(location.pathname);

  return (
    <Stack spacing={2}>
      {hideNav ? null : (
        <Stack direction="row" spacing={1} sx={{ flexWrap: "wrap" }}>
          <Button
            component={RouterLink}
            to="/admin"
            variant={section === "home" ? "contained" : "text"}
          >
            Сводка
          </Button>
          <Button
            component={RouterLink}
            to="/admin/users"
            variant={section === "users" ? "contained" : "text"}
          >
            Пользователи
          </Button>
          <Button
            component={RouterLink}
            to="/admin/servers"
            variant={section === "servers" ? "contained" : "text"}
          >
            Сервера
          </Button>
          <Button
            component={RouterLink}
            to="/admin/audit"
            variant={section === "audit" ? "contained" : "text"}
          >
            Журнал
          </Button>
          <Button
            component={RouterLink}
            to="/admin/server"
            variant={section === "server" ? "contained" : "text"}
          >
            Сервер
          </Button>
        </Stack>
      )}
      <Routes>
        <Route index element={<DashboardPage />} />
        <Route path="users" element={<UsersPage />} />
        <Route path="users/new" element={<CreateUserPage />} />
        <Route path="users/:id" element={<UserPage />} />
        <Route path="servers" element={<ServersPage />} />
        <Route path="servers/new" element={<CreateServerPage />} />
        <Route path="servers/:id" element={<ServerDetailPage />} />
        <Route path="audit" element={<AuditPage />} />
        <Route path="server" element={<ServerPage />} />
      </Routes>
    </Stack>
  );
}
