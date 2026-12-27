/** Small shared pieces so every new page reads the same. */

export function ErrorNote({ message }) {
  if (!message) return null;
  return (
    <p
      className="mt-3 rounded-lg border px-3 py-2 text-[0.85rem]"
      style={{ borderColor: "var(--danger)", background: "var(--danger-soft)", color: "var(--danger)" }}
      role="alert"
    >
      {message}
    </p>
  );
}

export function Notice({ message, tone = "good" }) {
  if (!message) return null;
  return (
    <p
      className="mt-3 rounded-lg border px-3 py-2 text-[0.85rem]"
      style={
        tone === "good"
          ? { borderColor: "var(--good)", background: "var(--good-soft)", color: "var(--good)" }
          : { borderColor: "var(--warn)", background: "var(--warn-soft)", color: "var(--warn)" }
      }
    >
      {message}
    </p>
  );
}

export function Loading({ label = "Loading..." }) {
  return <p className="py-6 text-[0.85rem] text-faint">{label}</p>;
}

export function Empty({ children }) {
  return <p className="py-4 text-[0.85rem] leading-relaxed text-faint">{children}</p>;
}

export function Section({ eyebrow, title, lead, action, children, className = "" }) {
  return (
    <section className={`mt-5 border-t border-line pt-4 ${className}`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          {eyebrow ? <p className="eyebrow">{eyebrow}</p> : null}
          {title ? <h2 className="mt-0.5 text-[1.15rem] leading-snug">{title}</h2> : null}
          {lead ? <p className="mt-1 max-w-[70ch] text-[0.85rem] leading-relaxed text-soft">{lead}</p> : null}
        </div>
        {action}
      </div>
      <div className="mt-3">{children}</div>
    </section>
  );
}

export function KeyValue({ label, value }) {
  return (
    <div className="stat">
      <dt className="eyebrow">{label}</dt>
      <dd className="mt-0.5 text-[0.9rem] leading-snug">{value}</dd>
    </div>
  );
}

export function formatDate(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString(undefined, { day: "2-digit", month: "short", year: "numeric" });
}

export function formatDateTime(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString(undefined, {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}
