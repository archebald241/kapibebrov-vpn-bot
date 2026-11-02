export function Sparkline({ values }: { values: number[] }) {
  const max = Math.max(...values, 1);
  const step = values.length > 1 ? 100 / (values.length - 1) : 100;
  const points = values.map((value, index) => `${index * step},${30 - (value / max) * 26}`).join(" ");
  return (
    <svg className="chart" viewBox="0 0 100 32" preserveAspectRatio="none">
      <polyline fill="none" stroke="currentColor" strokeWidth="1.4" points={points} />
    </svg>
  );
}
