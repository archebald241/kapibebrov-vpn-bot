import { createTheme } from "@mui/material/styles";

export const theme = createTheme({
  palette: {
    mode: "dark",
    primary: { main: "#d7a15f" },
    background: { default: "#10140f", paper: "#1b2218" },
    success: { main: "#7dcea0" },
    error: { main: "#e07a72" },
    warning: { main: "#e0b15a" },
    text: { primary: "#f3f1e7", secondary: "#a3aa98" },
  },
  shape: { borderRadius: 12 },
  typography: {
    fontFamily: '"Avenir Next", "Segoe UI", sans-serif',
    h1: { fontSize: "1.6rem", fontWeight: 650 },
    h2: { fontSize: "1.15rem", fontWeight: 650 },
  },
});
