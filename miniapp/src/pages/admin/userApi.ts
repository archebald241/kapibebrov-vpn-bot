import { request } from "../../api/http";
import type { AwgList, ClientState, UnlinkedAwg } from "../../api/types";

export function loadUser(id: number) {
  return request<ClientState>(`/api/admin/users/${id}`);
}

export function patchUser(id: number, body: Record<string, unknown>) {
  return request(`/api/admin/users/${id}`, { method: "PATCH", body: JSON.stringify(body) });
}

export function blockUser(id: number) {
  return request(`/api/admin/users/${id}/block`, { method: "POST", body: "{}" });
}

export function unblockUser(id: number) {
  return request(`/api/admin/users/${id}/unblock`, { method: "POST", body: "{}" });
}

export function extendUser(id: number, days: number) {
  return request(`/api/admin/users/${id}/extend`, { method: "POST", body: JSON.stringify({ days }) });
}

export function makeUnlimited(id: number) {
  return request(`/api/admin/users/${id}/extend`, { method: "POST", body: JSON.stringify({ unlimited: true }) });
}

export function resetCredentials(id: number, confirmLegacy: boolean) {
  return request<{ account: { vless_uuid?: string; hy2_password?: string } }>(`/api/admin/users/${id}/reset-credentials`, {
    method: "POST",
    body: JSON.stringify({ confirm_legacy: confirmLegacy, rotate_vless: true, rotate_hy2: true }),
  });
}

export function removeUser(id: number, confirmLegacy: boolean) {
  return request(`/api/admin/users/${id}/delete`, {
    method: "POST",
    body: JSON.stringify({ confirm_legacy: confirmLegacy }),
  });
}

export function loadUserAwg(id: number) {
  return request<AwgList>(`/api/admin/users/${id}/awg`);
}

export function createUserAwg(id: number) {
  return request<AwgList>(`/api/admin/users/${id}/awg`, { method: "POST", body: "{}" });
}

export function setAwgLimit(id: number, maxConfigs: number) {
  return request<AwgList>(`/api/admin/users/${id}/awg/limit`, {
    method: "POST",
    body: JSON.stringify({ max_configs: maxConfigs }),
  });
}

export function assignAwg(id: number, clientId: string) {
  return request<AwgList>(`/api/admin/users/${id}/awg/assign`, {
    method: "POST",
    body: JSON.stringify({ client_id: clientId }),
  });
}

export function enableAwg(id: number, configId: number) {
  return request<AwgList>(`/api/admin/users/${id}/awg/${configId}/enable`, { method: "POST", body: "{}" });
}

export function disableAwg(id: number, configId: number) {
  return request<AwgList>(`/api/admin/users/${id}/awg/${configId}/disable`, { method: "POST", body: "{}" });
}

export function deleteUserAwg(id: number, configId: number) {
  return request<AwgList>(`/api/admin/users/${id}/awg/${configId}`, { method: "DELETE" });
}

export function loadUnlinkedAwg() {
  return request<{ clients: UnlinkedAwg[] }>("/api/admin/awg/unlinked");
}
