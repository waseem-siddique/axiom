export default function Meter({ value, label, tone = "neutral", max = 100, size = "normal" }) {
  const percent = Math.max(0, Math.min(100, (Number(value) || 0) / (max / 100)));
  const color =
    tone === "danger"
      ? "var(--danger)"
      : tone === "warn"
        ? "var(--warn)"
        : tone === "good"
          ? "var(--good)"
          : "var(--accent)";

  return (
    <div className="min-w-0">
      {label ? (
        <div className="mb-1 flex items-center justify-between gap-2 text-[0.78rem] text-faint">
          <span className="truncate">{label}</span>
          <span className="num text-soft">{percent.toFixed(0)}%</span>
        </div>
      ) : null}
      <div
        className={`w-full overflow-hidden rounded-[2px] ${size === "thin" ? "h-1" : "h-[5px]"}`}
        style={{ background: "var(--line)" }}
        role="presentation"
      >
        <div
          className="h-full rounded-[2px] transition-[width] duration-700 ease-[cubic-bezier(0.22,1,0.36,1)]"
          style={{ width: `${percent}%`, background: color }}
        />
      </div>
    </div>
  );
}
