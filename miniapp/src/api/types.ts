export type Role = "admin" | "client";

export type Protocol = {
  id: string;
  title: string;
  enabled: boolean;
  available: boolean;
  server: string | null;
  port: number | null;
  link: string | null;
  uuid?: string | null;
  password?: string | null;
  flow?: string | null;
  server_name?: string | null;
  short_id?: string | null;
  public_key?: string | null;
  sni?: string | null;
};

export type Sample = {
  bucket_start: string;
  up_bytes: number;
  down_bytes: number;
};

export type SessionEvent = {
  id: number;
  protocol: string;
  source_ip: string;
  started_at: string;
  last_seen_at: string;
  ended_at: string | null;
};

export type ClientState = {
  telegram_id: number;
  display_name: string | null;
  username?: string | null;
  status: string;
  block_reason: string | null;
  expires_at: string | null;
  traffic_limit_bytes: number | null;
  traffic_used_bytes: number;
  traffic_up_bytes: number;
  traffic_down_bytes: number;
  traffic_left_bytes: number | null;
  traffic_period: string;
  traffic_reset_at: string | null;
  max_sessions: number | null;
  active_sessions: number;
  session_enforcement: string;
  session_note: string;
  vless_enabled: boolean;
  hy2_enabled: boolean;
  legacy_preserved?: boolean;
  created_at?: string;
  protocols: Protocol[];
  clash_subscription: string | null;
  client_config: { outbounds: unknown[] };
  nodes?: { name: string; host: string; port: number; path: string }[];
  history?: {
    traffic: Sample[];
    connections: SessionEvent[];
  };
};

export type Dashboard = {
  total: number;
  active: number;
  blocked: number;
  pending: number;
  expired: number;
  traffic_used_bytes: number;
  active_sessions: number;
  session_enforcement: string;
  clash_last_ok: number | null;
  clash_age_seconds: number | null;
  clash_stale: boolean;
};

export type AuditRow = {
  id: number;
  actor_telegram_id: number | null;
  action: string;
  target_telegram_id: number | null;
  detail: string | null;
  created_at: string;
};

export type HostSample = {
  at: number;
  cpu_percent: number;
  mem_used: number;
  mem_total: number;
  disk_used: number;
  disk_total: number;
  rx_bps: number;
  tx_bps: number;
  iface: string;
};

export type HostMetrics = {
  available: boolean;
  latest?: HostSample;
  samples: HostSample[];
};

export type ServerInfo = {
  apply_enabled: boolean;
  clash_api: string;
  inbounds: {
    tag: string;
    type: string;
    port: number;
    server_name: string | null;
    users: number;
  }[];
  backups: { name: string; mtime: number }[];
  session_note: string;
};

export type DaughterServer = {
  id: number;
  name: string;
  ip: string;
  domain: string;
  ws_path: string;
  bootstrap_status: "never" | "running" | "ok" | "failed";
  bootstrap_detail: string | null;
  bootstrap_at: string | null;
  reachability: "unknown" | "connected" | "offline";
  last_sync_at: string | null;
  password_set: boolean;
  created_at: string;
  updated_at: string;
};
