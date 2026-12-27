import { useEffect } from "react";
import { AnimatePresence, motion } from "motion/react";
import { SPRING_PANEL } from "../lib/motion.js";
import { useEscape } from "../lib/uiState.js";
import Icon from "./Icon.jsx";

export default function Drawer({ open, onClose, title, children, side = "right" }) {
  useEscape(onClose, open);

  useEffect(() => {
    if (!open) return undefined;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previous;
    };
  }, [open]);

  const fromX = side === "right" ? "100%" : "-100%";

  return (
    <AnimatePresence>
      {open ? (
        <div className="fixed inset-0 z-40 flex" role="dialog" aria-modal="true" aria-label={title}>
          <motion.button
            type="button"
            aria-label="Close panel"
            onClick={onClose}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.18 }}
            className="absolute inset-0 bg-ink/35 backdrop-blur-[2px]"
          />
          <motion.div
            initial={{ x: fromX }}
            animate={{ x: 0 }}
            exit={{ x: fromX }}
            transition={SPRING_PANEL}
            className={`relative ml-auto flex h-full w-full max-w-[min(100%,34rem)] flex-col bg-paper shadow-xl ${
              side === "right" ? "border-l border-line" : "mr-auto ml-0 border-r border-line"
            }`}
          >
            <div className="glass-header flex items-center justify-between gap-3 border-b border-line px-4 py-3">
              <h2 className="min-w-0 truncate text-lg">{title}</h2>
              <button type="button" className="btn btn-quiet px-2.5 py-1 text-xs" onClick={onClose}>
                <Icon name="close" size={14} />
                <span>Close</span>
              </button>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4">{children}</div>
          </motion.div>
        </div>
      ) : null}
    </AnimatePresence>
  );
}
