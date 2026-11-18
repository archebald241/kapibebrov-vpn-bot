import {
  createTheme,
  type PaletteMode,
  type Theme,
} from "@mui/material/styles";

const shared = {
  shape: { borderRadius: 12 },
  typography: {
    fontFamily: '"Avenir Next", "Segoe UI", sans-serif',
    h1: { fontSize: "1.6rem", fontWeight: 650 },
    h2: { fontSize: "1.15rem", fontWeight: 650 },
  },
} as const;

function palette(mode: PaletteMode) {
  if (mode === "light") {
    return {
      mode: "light" as const,
      primary: { main: "#9a6b2e" },
      background: { default: "#eef2ea", paper: "#ffffff" },
      success: { main: "#2f8f5b" },
      error: { main: "#c24b43" },
      warning: { main: "#a8791c" },
      text: { primary: "#1c2118", secondary: "#5f6758" },
      divider: "rgba(28, 33, 24, 0.12)",
    };
  }
  return {
    mode: "dark" as const,
    primary: { main: "#d7a15f" },
    background: { default: "#10140f", paper: "#1b2218" },
    success: { main: "#7dcea0" },
    error: { main: "#e07a72" },
    warning: { main: "#e0b15a" },
    text: { primary: "#f3f1e7", secondary: "#a3aa98" },
    divider: "rgba(243, 241, 231, 0.12)",
  };
}

export function createAppTheme(mode: PaletteMode): Theme {
  return createTheme({
    ...shared,
    palette: palette(mode),
  });
}

export const STORAGE_KEY = "vpn-theme-mode";

export function readStoredMode(): PaletteMode | null {
  try {
    const value = localStorage.getItem(STORAGE_KEY);
    if (value === "light" || value === "dark") return value;
  } catch {
    // Ignore private mode / blocked storage.
  }
  return null;
}

export function detectPreferredMode(): PaletteMode {
  const stored = readStoredMode();
  if (stored) return stored;
  const telegram = window.Telegram?.WebApp?.colorScheme;
  if (telegram === "light" || telegram === "dark") return telegram;
  if (window.matchMedia?.("(prefers-color-scheme: light)").matches)
    return "light";
  return "dark";
}
