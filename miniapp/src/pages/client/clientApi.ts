import { request } from "../../api/http";
import type { AwgConfig, AwgList, ClientState, Sample, SessionEvent } from "../../api/types";

export function loadMe() {
  return request<ClientState>("/api/client/me");
}

export function loadHistory() {
  return request<{ traffic: Sample[]; connections: SessionEvent[]; traffic_note: string; connection_note: string }>("/api/client/history");
}

export function loadAwg() {
  return request<AwgList>("/api/client/awg");
}

export function createAwg() {
  return request<AwgConfig & { filename: string; config: string }>("/api/client/awg", { method: "POST", body: "{}" });
}

export function loadAwgFile(id: number) {
  return request<{ filename: string; config: string; slot: number }>(`/api/client/awg/${id}`);
}

export function deleteAwg(id: number) {
  return request(`/api/client/awg/${id}`, { method: "DELETE" });
}
