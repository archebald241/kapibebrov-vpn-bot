import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { CssBaseline, ThemeProvider } from "@mui/material";
import type { PaletteMode } from "@mui/material/styles";
import { createAppTheme, detectPreferredMode, STORAGE_KEY } from "./theme";

type ThemeModeContextValue = {
  mode: PaletteMode;
  toggleMode: () => void;
  setMode: (mode: PaletteMode) => void;
};

const ThemeModeContext = createContext<ThemeModeContextValue | null>(null);

function applyTelegramColors(mode: PaletteMode) {
  const app = window.Telegram?.WebApp;
  if (!app) return;
  const bg = mode === "light" ? "#eef2ea" : "#10140f";
  try {
    app.setHeaderColor?.(bg);
    app.setBackgroundColor?.(bg);
  } catch {
    // Older Telegram clients may reject arbitrary colors.
  }
  document.documentElement.dataset.scheme = mode;
}

export function ThemeModeProvider({ children }: { children: ReactNode }) {
  const [mode, setModeState] = useState<PaletteMode>(() =>
    detectPreferredMode(),
  );
  const theme = useMemo(() => createAppTheme(mode), [mode]);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, mode);
    } catch {
      // Ignore private mode / blocked storage.
    }
    applyTelegramColors(mode);
  }, [mode]);

  const value = useMemo<ThemeModeContextValue>(
    () => ({
      mode,
      setMode: setModeState,
      toggleMode: () =>
        setModeState((current) => (current === "dark" ? "light" : "dark")),
    }),
    [mode],
  );

  return (
    <ThemeModeContext.Provider value={value}>
      <ThemeProvider theme={theme}>
        <CssBaseline />
        {children}
      </ThemeProvider>
    </ThemeModeContext.Provider>
  );
}

export function useThemeMode() {
  const value = useContext(ThemeModeContext);
  if (!value)
    throw new Error("useThemeMode must be used within ThemeModeProvider");
  return value;
}
