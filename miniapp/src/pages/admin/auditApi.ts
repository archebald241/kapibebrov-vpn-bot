import { request } from "../../api/http";
import type { AuditRow } from "../../api/types";

export function loadAudit() {
  return request<AuditRow[]>("/api/admin/audit");
}
