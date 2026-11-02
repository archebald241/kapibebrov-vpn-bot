import { request } from "../../api/http";
import type { ClientState, Sample, SessionEvent } from "../../api/types";

export function loadMe() {
  return request<ClientState>("/api/client/me");
}

export function loadHistory() {
  return request<{ traffic: Sample[]; connections: SessionEvent[]; traffic_note: string; connection_note: string }>("/api/client/history");
}
