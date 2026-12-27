import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import Icon from "../components/Icon.jsx";
import { SPRING_PANEL, SPRING_SNAPPY } from "../lib/motion.js";
import { useEscape } from "../lib/uiState.js";

const FeedbackContext = createContext(null);

const TONE_META = {
  success: {
    icon: "checkCircle",
    border: "var(--good)",
    bg: "var(--surface)",
    tint: "var(--good-soft)",
    color: "var(--good)",
    label: "Success",
  },
  error: {
    icon: "alertCircle",
    border: "var(--danger)",
    bg: "var(--surface)",
    tint: "var(--danger-soft)",
    color: "var(--danger)",
    label: "Error",
  },
  warning: {
    icon: "alert",
    border: "var(--warn)",
    bg: "var(--surface)",
    tint: "var(--warn-soft)",
    color: "var(--warn)",
    label: "Warning",
  },
  info: {
    icon: "info",
    border: "var(--accent)",
    bg: "var(--surface)",
    tint: "var(--accent-soft)",
    color: "var(--accent)",
    label: "Notice",
  },
};

export function FeedbackProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const [dialog, setDialog] = useState(null);
  const timers = useRef(new Map());
  const dialogResolver = useRef(null);

  const dismiss = useCallback((id) => {
    const timer = timers.current.get(id);
    if (timer) {
      clearTimeout(timer);
      timers.current.delete(id);
    }
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const notify = useCallback(
    ({ tone = "info", title = "", message = "", duration } = {}) => {
      if (!message && !title) return null;
      const id = `t-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      const ttl = duration ?? (tone === "error" ? 6500 : 4500);
      setToasts((prev) => [...prev.slice(-3), { id, tone, title, message, ttl }]);
      if (ttl > 0) {
        const timer = setTimeout(() => dismiss(id), ttl);
        timers.current.set(id, timer);
      }
      return id;
    },
    [dismiss],
  );

  useEffect(() => {
    const activeTimers = timers.current;
    return () => {
      for (const timer of activeTimers.values()) clearTimeout(timer);
      activeTimers.clear();
    };
  }, []);

  const confirm = useCallback((options = {}) => {
    return new Promise((resolve) => {
      if (dialogResolver.current) {
        dialogResolver.current(false);
      }
      dialogResolver.current = resolve;
      setDialog({
        title: options.title || "Confirm action",
        message: options.message || "Are you sure you want to continue?",
        confirmLabel: options.confirmLabel || "Confirm",
        cancelLabel: options.cancelLabel || "Cancel",
        tone: options.tone || "primary",
      });
    });
  }, []);

  const closeDialog = useCallback((result) => {
    const resolver = dialogResolver.current;
    dialogResolver.current = null;
    setDialog(null);
    if (resolver) resolver(Boolean(result));
  }, []);

  useEscape(() => closeDialog(false), Boolean(dialog));

  const toast = useMemo(
    () => ({
      success: (message, title = "") => notify({ tone: "success", title, message }),
      error: (message, title = "") => notify({ tone: "error", title, message }),
      warning: (message, title = "") => notify({ tone: "warning", title, message }),
      info: (message, title = "") => notify({ tone: "info", title, message }),
    }),
    [notify],
  );

  const value = useMemo(
    () => ({ notify, toast, confirm, dismiss }),
    [notify, toast, confirm, dismiss],
  );

  return (
    <FeedbackContext.Provider value={value}>
      {children}

      {/* Application-themed toast notification stack */}
      <div
        className="pointer-events-none fixed right-4 top-16 z-50 flex w-[min(92vw,24rem)] flex-col gap-2 sm:right-6"
        aria-live="polite"
        aria-label="Notifications"
      >
        <AnimatePresence mode="popLayout">
          {toasts.map((item) => {
            const meta = TONE_META[item.tone] || TONE_META.info;
            return (
              <motion.div
                key={item.id}
                layout
                initial={{ opacity: 0, x: 24, scale: 0.96 }}
                animate={{ opacity: 1, x: 0, scale: 1 }}
                exit={{ opacity: 0, x: 18, scale: 0.95 }}
                transition={SPRING_SNAPPY}
                role={item.tone === "error" ? "alert" : "status"}
                className="pointer-events-auto relative flex items-start gap-2.5 overflow-hidden rounded-xl border bg-surface p-3 shadow-lg"
                style={{
                  borderColor: meta.border,
                  boxShadow: "var(--shadow-elevated), inset 0 1px 0 var(--bevel-top)",
                }}
              >
                <span
                  className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full"
                  style={{ background: meta.tint, color: meta.color }}
                >
                  <Icon name={meta.icon} size={15} />
                </span>
                <div className="min-w-0 flex-1 text-sm">
                  {item.title ? (
                    <p className="font-semibold leading-snug" style={{ color: meta.color }}>
                      {item.title}
                    </p>
                  ) : null}
                  {item.message ? (
                    <p className="text-[0.83rem] leading-snug text-ink">{item.message}</p>
                  ) : null}
                </div>
                <button
                  type="button"
                  onClick={() => dismiss(item.id)}
                  className="btn-icon h-6 w-6 border-transparent bg-transparent p-0 text-faint hover:text-ink"
                  aria-label="Dismiss notification"
                >
                  <Icon name="close" size={14} />
                </button>
                {item.ttl > 0 ? (
                  <motion.span
                    aria-hidden="true"
                    initial={{ scaleX: 1 }}
                    animate={{ scaleX: 0 }}
                    transition={{ duration: item.ttl / 1000, ease: "linear" }}
                    className="pointer-events-none absolute bottom-0 left-0 right-0 h-[2px] origin-left opacity-65"
                    style={{ background: meta.border }}
                  />
                ) : null}
              </motion.div>
            );
          })}
        </AnimatePresence>
      </div>

      {/* Application-themed confirmation modal */}
      <AnimatePresence>
        {dialog ? (
          <div
            className="fixed inset-0 z-50 flex items-center justify-center p-4"
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="axiom-confirm-title"
            aria-describedby="axiom-confirm-desc"
          >
            <motion.button
              type="button"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.16 }}
              className="absolute inset-0 bg-ink/40 backdrop-blur-[2px]"
              aria-label="Cancel dialog"
              onClick={() => closeDialog(false)}
            />
            <motion.div
              initial={{ opacity: 0, scale: 0.95, y: 8 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.96, y: 6 }}
              transition={SPRING_PANEL}
              className="relative w-full max-w-md rounded-2xl border border-line bg-surface p-5"
              style={{ boxShadow: "var(--shadow-elevated), inset 0 1px 0 var(--bevel-top)" }}
            >
              <div className="flex items-start gap-3">
                <span
                  className="grid h-9 w-9 shrink-0 place-items-center rounded-full"
                  style={{
                    background: dialog.tone === "danger" ? "var(--danger-soft)" : "var(--accent-soft)",
                    color: dialog.tone === "danger" ? "var(--danger)" : "var(--accent)",
                  }}
                >
                  <Icon name={dialog.tone === "danger" ? "alert" : "info"} size={18} />
                </span>
                <div className="min-w-0 flex-1">
                  <h3 id="axiom-confirm-title" className="text-lg leading-snug">
                    {dialog.title}
                  </h3>
                  <p id="axiom-confirm-desc" className="mt-1.5 text-sm leading-relaxed text-soft">
                    {dialog.message}
                  </p>
                </div>
              </div>
              <div className="mt-5 flex flex-wrap justify-end gap-2 border-t border-line pt-4">
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => closeDialog(false)}
                >
                  {dialog.cancelLabel}
                </button>
                <button
                  type="button"
                  className={dialog.tone === "danger" ? "btn btn-danger" : "btn btn-primary"}
                  style={
                    dialog.tone === "danger"
                      ? { background: "var(--danger)", borderColor: "var(--danger)", color: "#fff" }
                      : undefined
                  }
                  onClick={() => closeDialog(true)}
                  autoFocus
                >
                  {dialog.confirmLabel}
                </button>
              </div>
            </motion.div>
          </div>
        ) : null}
      </AnimatePresence>
    </FeedbackContext.Provider>
  );
}

export function useFeedback() {
  const ctx = useContext(FeedbackContext);
  if (!ctx) throw new Error("useFeedback must be used inside FeedbackProvider");
  return ctx;
}
