import { request } from "../../api/http";
import type { ClientState } from "../../api/types";

export function loadUsers() {
  return request<ClientState[]>("/api/admin/users");
}

export function createUser(body: Record<string, unknown>) {
  return request<{ account: ClientState & { vless_uuid?: string; hy2_password?: string } }>("/api/admin/users", {
    method: "POST",
    body: JSON.stringify(body),
  });
}
