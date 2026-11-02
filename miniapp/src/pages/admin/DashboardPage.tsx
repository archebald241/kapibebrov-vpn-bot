import { useEffect, useState } from "react";
import type { Dashboard } from "../../api/types";
import { formatBytes } from "../../format";
import { loadDashboard } from "./dashboardApi";

export function DashboardPage() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { loadDashboard().then(setData).catch((exc: Error) => setError(exc.message)); }, []);
  if (error) return <p className="bad">{error}</p>;
  if (!data) return <p className="muted">Загрузка…</p>;
  const cards = [
    ["Всего", data.total],
    ["Активных", data.active],
    ["Заблокированных", data.blocked],
    ["Истекли", data.expired],
    ["Сессии", data.active_sessions],
    ["Трафик", formatBytes(data.traffic_used_bytes)],
  ];
  return (
    <div className="grid stats">
      {cards.map(([label, value]) => (
        <article className="card" key={label}><div className="label">{label}</div><div className="value">{value}</div></article>
      ))}
      <article className="card wide"><p className="muted">Активные сессии — число наблюдаемых source IP, а не отказ на рукопожатии. {data.session_enforcement}</p></article>
    </div>
  );
}
