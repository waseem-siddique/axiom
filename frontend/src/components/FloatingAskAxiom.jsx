import { useEffect, useRef } from "react";
import { motion } from "motion/react";
import { useAxiom } from "../context/AxiomContext.jsx";
import { EASE_GLIDE } from "../lib/motion.js";
import { useEscape } from "../lib/uiState.js";
import CopilotPanel from "./CopilotPanel.jsx";
import Icon from "./Icon.jsx";

function ProcessingReportView({ operation, onDismiss }) {
  const isRunning = operation.status === "running";
  const isSuccess = operation.status === "completed";
  const isError = operation.status === "error";

  const providerBadge =
    operation.providerKind === "local"
      ? `Local LLM${operation.model ? ` · ${operation.model}` : ""}`
      : operation.providerKind === "api"
        ? `API Model${operation.model ? ` · ${operation.model}` : ""}`
        : operation.providerKind === "deterministic"
          ? "Deterministic Pipeline"
          : null;

  return (
    <div className="flex h-full min-h-0 flex-col bg-paper">
      <header className="flex shrink-0 items-start justify-between gap-3 border-b border-line bg-surface px-4 py-3.5">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2.5">
            {isRunning ? (
              <span className="axiom-think-dots" aria-hidden="true">
                <i />
                <i />
                <i />
              </span>
            ) : isSuccess ? (
              <Icon name="checkCircle" size={18} className="text-good" />
            ) : (
              <Icon name="alertCircle" size={18} className="text-danger" />
            )}
            <p className="font-display text-[1.1rem] font-semibold leading-tight">
              {isRunning
                ? "Axiom is working..."
                : isSuccess
                  ? "Completed"
                  : "Could not complete"}
            </p>
          </div>
          <p className="mt-1 truncate text-[0.78rem] text-soft">
            {operation.title}
            {operation.subtitle ? ` · ${operation.subtitle}` : ""}
          </p>
          {providerBadge ? (
            <span className="mt-2 inline-flex items-center gap-1.5 rounded-pill border border-line bg-paper px-2 py-0.5 text-[0.68rem] font-medium text-soft">
              <Icon name={operation.providerKind === "local" ? "cpu" : "spark"} size={12} className="text-accent" />
              <span className="truncate max-w-[18rem]">{providerBadge}</span>
            </span>
          ) : null}
        </div>
        <button
          type="button"
          className="btn-icon h-8 w-8 shrink-0"
          onClick={onDismiss}
          aria-label={isRunning ? "Minimize progress window" : "Close progress window"}
          title={isRunning ? "Minimize" : "Close"}
        >
          <Icon name={isRunning ? "chevronDown" : "close"} size={16} />
        </button>
      </header>

      <div className="min-h-0 flex-1 space-y-2.5 overflow-y-auto p-4">
        <div className="rounded-xl border border-line bg-surface p-3">
          <p className="eyebrow mb-2.5">Live processing report</p>
          {operation.steps?.length ? (
            <ol className="space-y-2.5">
              {operation.steps.map((step) => {
                const status = step.status || "pending";
                return (
                  <li
                    key={step.key}
                    className={`axiom-step-item flex items-start gap-2.5 rounded-lg px-2 py-1.5 transition-colors duration-200 ${
                      status === "running"
                        ? "bg-accent-soft/65"
                        : status === "error"
                          ? "bg-danger-soft/60"
                          : ""
                    }`}
                  >
                    <span className="mt-0.5 shrink-0">
                      {status === "done" ? (
                        <Icon name="checkCircle" size={16} className="axiom-tick-pop text-good" />
                      ) : status === "running" ? (
                        <svg
                          className="axiom-step-spinner-svg h-4 w-4 shrink-0"
                          viewBox="0 0 24 24"
                          fill="none"
                          aria-hidden="true"
                        >
                          <circle
                            cx="12"
                            cy="12"
                            r="9"
                            stroke="var(--line-strong)"
                            strokeWidth="2.4"
                          />
                          <path
                            d="M12 3a9 9 0 0 1 9 9"
                            stroke="var(--accent)"
                            strokeWidth="2.5"
                            strokeLinecap="round"
                          />
                        </svg>
                      ) : status === "error" ? (
                        <Icon name="alertCircle" size={16} className="text-danger" />
                      ) : (
                        <span
                          className="block h-4 w-4 rounded-full border-2 border-line-strong opacity-60"
                          aria-hidden="true"
                        />
                      )}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p
                        className={`text-[0.83rem] leading-snug ${
                          status === "pending"
                            ? "text-faint"
                            : status === "error"
                              ? "font-semibold text-danger"
                              : status === "running"
                                ? "font-semibold text-ink"
                                : "font-medium text-ink"
                        }`}
                      >
                        {step.label}
                      </p>
                      {step.detail ? (
                        <p className="mt-0.5 break-words text-[0.73rem] leading-snug text-soft">
                          {step.detail}
                        </p>
                      ) : null}
                    </div>
                  </li>
                );
              })}
            </ol>
          ) : (
            <div className="flex items-center gap-2.5 py-2 text-sm text-soft">
              <svg
                className="axiom-step-spinner-svg h-4 w-4 shrink-0"
                viewBox="0 0 24 24"
                fill="none"
                aria-hidden="true"
              >
                <circle cx="12" cy="12" r="9" stroke="var(--line-strong)" strokeWidth="2.4" />
                <path
                  d="M12 3a9 9 0 0 1 9 9"
                  stroke="var(--accent)"
                  strokeWidth="2.5"
                  strokeLinecap="round"
                />
              </svg>
              <span>Initializing operation pipeline...</span>
            </div>
          )}
        </div>

        {isSuccess && operation.summary ? (
          <motion.div
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.2, ease: EASE_GLIDE }}
            className="rounded-xl border p-3 text-[0.83rem] leading-relaxed"
            style={{
              borderColor: "var(--good)",
              background: "var(--good-soft)",
              color: "var(--good)",
            }}
            role="status"
          >
            <p className="font-semibold">Done</p>
            <p className="mt-0.5 text-ink">{operation.summary}</p>
          </motion.div>
        ) : null}

        {isError && operation.error ? (
          <motion.div
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.2, ease: EASE_GLIDE }}
            className="rounded-xl border p-3 text-[0.83rem] leading-relaxed"
            style={{
              borderColor: "var(--danger)",
              background: "var(--danger-soft)",
              color: "var(--danger)",
            }}
            role="alert"
          >
            <p className="font-semibold">Error</p>
            <p className="mt-0.5">{operation.error}</p>
          </motion.div>
        ) : null}
      </div>

      <footer className="shrink-0 border-t border-line bg-surface px-4 py-2.5">
        {isRunning ? (
          <div className="space-y-1.5">
            <div className="axiom-ai-progress" aria-hidden="true">
              <span />
            </div>
            <p className="text-[0.72rem] text-faint">
              AI actions stay paused until this operation finishes.
            </p>
          </div>
        ) : isSuccess ? (
          <div className="flex items-center justify-between gap-2 text-[0.74rem] text-faint">
            <span>Collapsing back to Ask AXIOM...</span>
            <button type="button" className="btn btn-quiet px-2.5 py-1 text-xs" onClick={onDismiss}>
              Done
            </button>
          </div>
        ) : (
          <div className="flex justify-end">
            <button type="button" className="btn btn-ghost px-3 py-1 text-xs" onClick={onDismiss}>
              Dismiss
            </button>
          </div>
        )}
      </footer>
    </div>
  );
}

export default function FloatingAskAxiom({ role }) {
  const {
    classroomScope,
    chatOpen,
    setChatOpen,
    processingOpen,
    operation,
    isAiBusy,
    dismissProcessing,
    reopenProcessing,
    runtimeModes,
  } = useAxiom();

  const containerRef = useRef(null);
  const showProcessing = Boolean(processingOpen && operation);
  const showChat = Boolean(!showProcessing && chatOpen);
  const isExpanded = showProcessing || showChat;

  useEscape(() => {
    if (showChat) setChatOpen(false);
    else if (showProcessing && !isAiBusy) dismissProcessing();
  }, isExpanded);

  useEffect(() => {
    if (!isExpanded) return undefined;
    const onPointerDown = (event) => {
      if (containerRef.current && !containerRef.current.contains(event.target)) {
        if (showChat) {
          setChatOpen(false);
        } else if (showProcessing && !isAiBusy) {
          dismissProcessing();
        }
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [isExpanded, showChat, showProcessing, isAiBusy, setChatOpen, dismissProcessing]);

  const togglePill = () => {
    if (isAiBusy) {
      if (processingOpen) dismissProcessing();
      else reopenProcessing();
      return;
    }
    if (showProcessing) {
      dismissProcessing();
      return;
    }
    setChatOpen((value) => !value);
  };

  const panelSizeClass = showProcessing
    ? "h-[min(78dvh,29rem)] w-[min(94vw,29rem)] rounded-[1.25rem] rounded-br-[0.35rem]"
    : "h-[min(76dvh,38rem)] w-[min(94vw,26.5rem)] rounded-[1.25rem] rounded-br-[0.35rem]";

  return (
    <div
      ref={containerRef}
      className="fixed bottom-4 right-4 z-40 flex flex-col items-end sm:bottom-6 sm:right-6"
    >
      {/* Connected teardrop window that blooms out of the pill as a circle on open
          and collapses back into a circle on close. The round morph is driven by
          CSS transitions on the panel so the responsive Tailwind sizes stay intact. */}
      <section
        className={`axiom-float-panel overflow-hidden border bg-paper ${
          isExpanded
            ? `${panelSizeClass} pointer-events-auto translate-y-0 scale-100 border-line opacity-100`
            : "pointer-events-none h-14 w-14 translate-y-2 scale-75 rounded-full border-transparent opacity-0"
        }`}
        style={{ boxShadow: isExpanded ? "var(--shadow-elevated)" : "none" }}
        role="dialog"
        aria-modal="false"
        aria-hidden={!isExpanded}
        aria-label={showProcessing ? "AXIOM processing status" : "Ask AXIOM assistant"}
      >
        {showProcessing ? (
          <ProcessingReportView operation={operation} onDismiss={dismissProcessing} />
        ) : showChat ? (
          <CopilotPanel
            role={role}
            classroomId={classroomScope?.classroomId || ""}
            subjectId={classroomScope?.subjectId || ""}
            classroomLabel={classroomScope?.label || ""}
            onClose={() => setChatOpen(false)}
          />
        ) : null}
      </section>

      {/* Teardrop bridge connecting expanded panel into the anchored pill button */}
      {isExpanded ? (
        <div
          className="relative z-10 -my-px mr-6 h-3 w-5 overflow-hidden pointer-events-none"
          aria-hidden="true"
        >
          <svg viewBox="0 0 20 12" className="h-full w-full" preserveAspectRatio="none">
            <path
              d="M0 0 C5 0, 7 6, 10 12 C13 6, 15 0, 20 0 Z"
              fill="var(--surface)"
            />
            <path
              d="M0 0 C5 0, 7 6, 10 12 C13 6, 15 0, 20 0"
              fill="none"
              stroke="var(--line)"
              strokeWidth="1.25"
            />
          </svg>
        </div>
      ) : null}

      {/* Anchored floating pill button */}
      <motion.button
        type="button"
        whileTap={{ scale: 0.96 }}
        className={`axiom-float-button relative z-20 flex cursor-pointer items-center gap-2 rounded-full border px-4 py-2.5 text-sm font-medium shadow-lg ${
          isExpanded
            ? "border-accent bg-surface text-accent rounded-tr-[0.55rem]"
            : "border-accent bg-accent text-on-accent"
        }`}
        onClick={togglePill}
        aria-expanded={isExpanded}
        aria-label={
          isAiBusy
            ? "AXIOM is working — view progress"
            : isExpanded
              ? "Close Ask AXIOM"
              : "Open Ask AXIOM"
        }
      >
        {isAiBusy ? (
          <>
            <span className="axiom-think-dots" aria-hidden="true">
              <i style={!isExpanded ? { background: "var(--on-accent)" } : undefined} />
              <i style={!isExpanded ? { background: "var(--on-accent)" } : undefined} />
              <i style={!isExpanded ? { background: "var(--on-accent)" } : undefined} />
            </span>
            <span>Axiom is working...</span>
          </>
        ) : (
          <>
            <Icon name={isExpanded ? "close" : "spark"} size={17} />
            <span>
              {isExpanded
                ? "Close AXIOM"
                : runtimeModes?.demo_mode
                  ? "Ask AXIOM · Demo"
                  : "Ask AXIOM"}
            </span>
          </>
        )}
      </motion.button>
    </div>
  );
}
