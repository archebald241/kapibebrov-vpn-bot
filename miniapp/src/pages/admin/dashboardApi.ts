import { request } from "../../api/http";
import type { Dashboard } from "../../api/types";

export function loadDashboard() {
  return request<Dashboard>("/api/admin/dashboard");
}
