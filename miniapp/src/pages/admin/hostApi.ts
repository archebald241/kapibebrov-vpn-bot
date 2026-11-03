import { request } from "../../api/http";
import type { HostMetrics } from "../../api/types";

export function loadHost() {
  return request<HostMetrics>("/api/admin/host");
}
