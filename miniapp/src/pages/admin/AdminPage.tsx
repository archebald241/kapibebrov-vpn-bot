import { NavLink, Route, Routes } from "react-router-dom";
import { CreateUserPage } from "./CreateUserPage";
import { DashboardPage } from "./DashboardPage";
import { ServerPage } from "./ServerPage";
import { UserPage } from "./UserPage";
import { UsersPage } from "./UsersPage";

export function AdminPage() {
  return (
    <div className="stack">
      <nav className="nav">
        <NavLink className={({ isActive }) => (isActive ? "active" : "")} to="/admin" end>Сводка</NavLink>
        <NavLink className={({ isActive }) => (isActive ? "active" : "")} to="/admin/users">Пользователи</NavLink>
        <NavLink className={({ isActive }) => (isActive ? "active" : "")} to="/admin/server">Сервер</NavLink>
      </nav>
      <Routes>
        <Route index element={<DashboardPage />} />
        <Route path="users" element={<UsersPage />} />
        <Route path="users/new" element={<CreateUserPage />} />
        <Route path="users/:id" element={<UserPage />} />
        <Route path="server" element={<ServerPage />} />
      </Routes>
    </div>
  );
}
