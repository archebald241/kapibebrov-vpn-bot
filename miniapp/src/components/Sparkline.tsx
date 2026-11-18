import { useTheme } from "@mui/material/styles";

export function Sparkline({ values }: { values: number[] }) {
  const theme = useTheme();
  if (values.length === 0) return null;
  const max = Math.max(...values, 1);
  const step = values.length > 1 ? 100 / (values.length - 1) : 100;
  const points = values
    .map((value, index) => `${index * step},${30 - (value / max) * 26}`)
    .join(" ");
  return (
    <svg
      viewBox="0 0 100 32"
      preserveAspectRatio="none"
      style={{ width: "100%", height: 48, color: theme.palette.primary.main }}
    >
      <polyline
        fill="none"
        stroke="currentColor"
        strokeWidth="1.4"
        points={points}
      />
    </svg>
  );
}
