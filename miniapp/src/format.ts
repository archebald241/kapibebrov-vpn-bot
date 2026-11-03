export function formatBytes(value: number | null | undefined): string {
  if (value === null || value === undefined) return "безлимит";
  const units = ["Б", "КБ", "МБ", "ГБ", "ТБ"];
  let size = value;
  let unit = 0;
  while (size >= 1000 && unit < units.length - 1) {
    size /= 1000;
    unit += 1;
  }
  const digits = size >= 100 || unit === 0 ? 0 : 1;
  return `${size.toFixed(digits)} ${units[unit]}`;
}

export function formatRate(bytesPerSecond: number): string {
  return `${formatBytes(bytesPerSecond)}/с`;
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "бессрочно";
  return value.replace("T", " ").slice(0, 16);
}

export function reasonText(code: string | null): string | null {
  if (code === "pending") return "Ожидает подтверждения";
  if (code === "traffic") return "Превышен лимит трафика";
  if (code === "expired") return "Истекла подписка";
  if (code === "disabled") return "Доступ отключён администратором";
  return null;
}

export function tariffText(state: { traffic_limit_bytes: number | null; traffic_period: string; expires_at: string | null }): string {
  const traffic = state.traffic_limit_bytes === null
    ? "Безлимит"
    : `${formatBytes(state.traffic_limit_bytes)} / ${state.traffic_period === "month" ? "месяц" : "весь срок"}`;
  const term = state.expires_at ? `до ${formatDate(state.expires_at)}` : "без даты окончания";
  return `${traffic}, ${term}`;
}

export function clashProbeText(lastOk: number | null, stale: boolean, age: number | null): string {
  if (lastOk === null) return "Опрос Clash API ещё не был";
  if (stale) return "Нет успешного опроса Clash API больше минуты";
  return `Clash API отвечал ${Math.round(age ?? 0)} с назад`;
}
