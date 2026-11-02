import { request } from "../../api/http";
import type { ServerInfo } from "../../api/types";

export function loadServer() {
  return request<ServerInfo>("/api/admin/server");
}

export function loadServerConfig() {
  return request<{ config: unknown }>("/api/admin/server/config");
}

export function applyServerConfig(config: unknown) {
  return request("/api/admin/server/config", { method: "POST", body: JSON.stringify({ config, confirm: true }) });
}

export function rollbackServer(name: string) {
  return request("/api/admin/server/rollback", { method: "POST", body: JSON.stringify({ name }) });
}

export function syncServer() {
  return request("/api/admin/server/sync", { method: "POST", body: "{}" });
}
