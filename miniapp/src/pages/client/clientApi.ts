import { request } from "../../api/http";
import type { ClientState, Sample, SessionEvent } from "../../api/types";

export function loadMe() {
  return request<ClientState>("/api/client/me");
}

export function loadHistory(params?: { limit?: number; offset?: number }) {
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
    traffic_note: string;
    connection_note: string;
  }>(`/api/client/history${suffix}`);
}
