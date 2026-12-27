// A status label, set like a printed tick: a coloured mark and small capitals.
// The pill-shaped chip everywhere is what makes a dashboard look machine-made,
// so this one reads as a printed annotation instead.
const TONES = {
  OK: "good",
  STRONG: "good",
  DONE: "good",
  RECOVERED: "good",
  PASS: "good",
  VALIDATED: "good",
  ACTIVE: "good",
  SHARED: "good",
  REGULAR: "good",
  WATCH: "warn",
  AVERAGE: "warn",
  PARTIAL: "warn",
  PENDING: "warn",
  DRAFT: "warn",
  CRITICAL: "danger",
  WEAK: "danger",
  FAIL: "danger",
  FAILED: "danger",
  MISSED: "danger",
  REVISED: "neutral",
  CLOSED: "neutral",
  INSUFFICIENT_DATA: "neutral",
};

const COLOR = {
  good: { text: "var(--good)", mark: "var(--good)" },
  warn: { text: "var(--warn)", mark: "var(--warn)" },
  danger: { text: "var(--danger)", mark: "var(--danger)" },
  neutral: { text: "var(--ink-soft)", mark: "var(--ink-faint)" },
};

export default function Badge({ value, label, mark = true }) {
  const tone = COLOR[TONES[value] || "neutral"];
  return (
    <span
      className="inline-flex items-center gap-1.5 whitespace-nowrap text-[0.68rem] font-semibold uppercase tracking-[0.07em]"
      style={{ color: tone.text }}
    >
      {mark ? (
        <span
          aria-hidden="true"
          className="inline-block h-[5px] w-[5px] rounded-full"
          style={{ background: tone.mark }}
        />
      ) : null}
      {label || value}
    </span>
  );
}
