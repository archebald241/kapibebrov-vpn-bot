import { request } from "../../api/http";
import type { ClientState, Sample, SessionEvent } from "../../api/types";

export function loadUser(id: number) {
  return request<ClientState>(`/api/admin/users/${id}`);
}

export function loadUserHistory(
  id: number,
  params?: { limit?: number; offset?: number },
) {
  const query = new URLSearchParams();
  if (params?.limit != null) query.set("limit", String(params.limit));
  if (params?.offset != null) query.set("offset", String(params.offset));
  const suffix = query.toString() ? `?${query}` : "";
  return request<{
    traffic: Sample[];
    connections: SessionEvent[];
    connections_total: number;
    connections_limit: number;
    connections_offset: number;
  }>(`/api/admin/users/${id}/history${suffix}`);
}

export function patchUser(id: number, body: Record<string, unknown>) {
  return request(`/api/admin/users/${id}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export function blockUser(id: number) {
  return request(`/api/admin/users/${id}/block`, {
    method: "POST",
    body: "{}",
  });
}

export function unblockUser(id: number) {
  return request(`/api/admin/users/${id}/unblock`, {
    method: "POST",
    body: "{}",
  });
}

export function extendUser(id: number, days: number) {
  return request(`/api/admin/users/${id}/extend`, {
    method: "POST",
    body: JSON.stringify({ days }),
  });
}

export function makeUnlimited(id: number) {
  return request(`/api/admin/users/${id}/extend`, {
    method: "POST",
    body: JSON.stringify({ unlimited: true }),
  });
}

export function resetCredentials(id: number, confirmLegacy: boolean) {
  return request<{ account: { vless_uuid?: string; hy2_password?: string } }>(
    `/api/admin/users/${id}/reset-credentials`,
    {
      method: "POST",
      body: JSON.stringify({
        confirm_legacy: confirmLegacy,
        rotate_vless: true,
        rotate_hy2: true,
      }),
    },
  );
}

export function removeUser(id: number, confirmLegacy: boolean) {
  return request(`/api/admin/users/${id}/delete`, {
    method: "POST",
    body: JSON.stringify({ confirm_legacy: confirmLegacy }),
  });
}
