import { useId } from "react";
import { motion } from "motion/react";
import { SPRING_SNAPPY } from "../lib/motion.js";

/** Shared segmented control with a smoothly gliding active indicator pill. */
export default function SegmentedTabs({
  items = [],
  value,
  onChange,
  role = "tablist",
  ariaLabel,
  title,
  className = "",
  buttonClassName = "",
  layoutGroupId,
}) {
  const autoId = useId();
  const groupId = layoutGroupId || `seg-${autoId}`;

  return (
    <div
      className={`segmented segmented-motion ${className}`.trim()}
      role={role}
      aria-label={ariaLabel}
      title={title}
    >
      {items.map((item) => {
        const active = item.value === value;
        return (
          <button
            key={item.value}
            type="button"
            role={role === "tablist" ? "tab" : undefined}
            aria-pressed={active}
            aria-label={item.ariaLabel}
            title={item.title}
            disabled={item.disabled}
            onClick={() => onChange(item.value)}
            className={`relative ${buttonClassName}`.trim()}
          >
            {active ? (
              <motion.span
                layoutId={groupId}
                transition={SPRING_SNAPPY}
                aria-hidden="true"
                className="pointer-events-none absolute inset-0 rounded-pill border border-accent/25 bg-accent-soft"
                style={{ boxShadow: "inset 0 1px 0 var(--bevel-top)" }}
              />
            ) : null}
            <span className="relative z-10 inline-flex items-center gap-1.5">
              {item.render ? item.render(active) : item.label}
            </span>
          </button>
        );
      })}
    </div>
  );
}
