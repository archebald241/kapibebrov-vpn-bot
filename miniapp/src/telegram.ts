interface TelegramWebApp {
  ready: () => void;
  expand: () => void;
  initData: string;
  colorScheme?: string;
  setHeaderColor?: (color: string) => void;
  setBackgroundColor?: (color: string) => void;
}

declare global {
  interface Window {
    Telegram?: { WebApp?: TelegramWebApp };
  }
}

function queryValue(input: string): string {
  const params = new URLSearchParams(input);
  return params.get("tgWebAppData") || "";
}

export function readInitData(): string {
  const fromApp = window.Telegram?.WebApp?.initData || "";
  if (fromApp) return fromApp;

  const hash = window.location.hash.startsWith("#")
    ? window.location.hash.slice(1)
    : window.location.hash;
  const search = window.location.search.startsWith("?")
    ? window.location.search.slice(1)
    : window.location.search;
  for (const source of [hash, search]) {
    if (!source) continue;
    const direct = queryValue(source);
    if (direct) return direct;
    const nestedAt = source.indexOf("?");
    if (nestedAt >= 0) {
      const nested = queryValue(source.slice(nestedAt + 1));
      if (nested) return nested;
    }
  }

  try {
    const stored = sessionStorage.getItem("__telegram__initParams");
    if (stored) {
      const parsed = JSON.parse(stored) as { tgWebAppData?: string };
      if (parsed.tgWebAppData) return parsed.tgWebAppData;
    }
  } catch {
    // Ignore a broken Telegram session cache.
  }
  return "";
}

export function bootTelegram() {
  const app = window.Telegram?.WebApp;
  if (!app) return;
  app.ready();
  app.expand();
  document.documentElement.dataset.scheme = app.colorScheme || "";
}

export function waitForInitData(timeoutMs = 2500): Promise<string> {
  const existing = readInitData();
  if (existing) return Promise.resolve(existing);
  return new Promise((resolve) => {
    const started = Date.now();
    const timer = window.setInterval(() => {
      const value = readInitData();
      if (value || Date.now() - started >= timeoutMs) {
        window.clearInterval(timer);
        window.removeEventListener("hashchange", onHash);
        resolve(value);
      }
    }, 50);
    const onHash = () => {
      const value = readInitData();
      if (!value) return;
      window.clearInterval(timer);
      window.removeEventListener("hashchange", onHash);
      resolve(value);
    };
    window.addEventListener("hashchange", onHash);
  });
}
