import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { SPRING_SNAPPY } from "../lib/motion.js";
import { useEscape } from "../lib/uiState.js";
import Icon from "./Icon.jsx";

export default function ActionMenu({
  label = "More actions",
  icon = "moreVertical",
  items = [],
  align = "right",
  buttonClassName = "btn-icon h-8 w-8",
}) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef(null);

  useEscape(() => setOpen(false), open);

  useEffect(() => {
    if (!open) return undefined;
    const onPointerDown = (event) => {
      if (rootRef.current && !rootRef.current.contains(event.target)) {
        setOpen(false);
      }
    };
    const onScroll = (event) => {
      if (rootRef.current && event.target instanceof Node && rootRef.current.contains(event.target)) {
        return;
      }
      setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    window.addEventListener("scroll", onScroll, true);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("scroll", onScroll, true);
    };
  }, [open]);

  const visibleItems = items.filter(Boolean);
  if (!visibleItems.length) return null;

  return (
    <div ref={rootRef} className="relative inline-flex shrink-0">
      <button
        type="button"
        className={buttonClassName}
        onClick={() => setOpen((value) => !value)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={label}
        title={label}
      >
        <Icon name={icon} size={16} />
      </button>

      <AnimatePresence>
        {open ? (
          <motion.div
            role="menu"
            aria-label={label}
            initial={{ opacity: 0, y: -5, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -4, scale: 0.97 }}
            transition={SPRING_SNAPPY}
            className={`absolute top-full z-40 mt-1.5 min-w-[13.5rem] rounded-xl border border-line bg-surface p-1.5 ${
              align === "left" ? "left-0 origin-top-left" : "right-0 origin-top-right"
            }`}
            style={{
              boxShadow: "var(--shadow-elevated), inset 0 1px 0 var(--bevel-top)",
            }}
          >
            {visibleItems.map((item, idx) => (
              <div key={item.id || item.label || idx}>
                {item.dividerBefore ? <div className="my-1 border-t border-line" /> : null}
                <button
                  type="button"
                  role="menuitem"
                  disabled={item.disabled}
                  onClick={() => {
                    setOpen(false);
                    item.onClick?.();
                  }}
                  className={`flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[0.83rem] font-medium transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-45 ${
                    item.tone === "danger"
                      ? "text-danger hover:bg-danger-soft"
                      : "text-ink hover:bg-accent-soft hover:text-accent"
                  }`}
                >
                  {item.icon ? <Icon name={item.icon} size={15} /> : null}
                  <span className="min-w-0 flex-1 truncate">{item.label}</span>
                </button>
              </div>
            ))}
          </motion.div>
        ) : null}
      </AnimatePresence>
    </div>
  );
}
