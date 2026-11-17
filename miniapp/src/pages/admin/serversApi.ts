import { request } from "../../api/http";
import type { DaughterServer } from "../../api/types";

export function loadServers() {
  return request<{ servers: DaughterServer[] }>("/api/admin/servers").then(
    (body) => body.servers,
  );
}

export function loadServerNode(id: number) {
  return request<{ server: DaughterServer }>(`/api/admin/servers/${id}`).then(
    (body) => body.server,
  );
}

export function createServerNode(body: {
  name: string;
  ip: string;
  password: string;
  domain: string;
}) {
  return request<{ server: DaughterServer }>("/api/admin/servers", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function patchServerNode(
  id: number,
  body: { name?: string; domain?: string; password?: string },
) {
  return request<{ server: DaughterServer }>(`/api/admin/servers/${id}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export function bootstrapServerNode(id: number) {
  return request<{ server: DaughterServer }>(
    `/api/admin/servers/${id}/bootstrap`,
    {
      method: "POST",
      body: JSON.stringify({ confirm: true }),
    },
  );
}

export function removeServerNode(id: number) {
  return request(`/api/admin/servers/${id}/delete`, {
    method: "POST",
    body: JSON.stringify({ confirm: true }),
  });
}
