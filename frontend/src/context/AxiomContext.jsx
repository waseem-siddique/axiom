import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../lib/api.js";
import { useAuth } from "./AuthContext.jsx";

const AxiomContext = createContext(null);

function newOpId() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `op-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}

export function AxiomProvider({ children }) {
  const { user } = useAuth();
  const [classroomScope, setClassroomScope] = useState(null);
  const [chatOpen, setChatOpen] = useState(false);
  const [processingOpen, setProcessingOpen] = useState(false);
  const [operation, setOperation] = useState(null);
  const [runtimeModes, setRuntimeModes] = useState(null);
  const collapseTimer = useRef(null);
  const abortController = useRef(null);

  const refreshRuntimeModes = useCallback(async () => {
    try {
      const next = await api.runtimeModes();
      setRuntimeModes(next);
      return next;
    } catch {
      return null;
    }
  }, []);

  const updateRuntimeModes = useCallback(async (patch) => {
    const next = await api.updateRuntimeModes(patch);
    setRuntimeModes(next);
    return next;
  }, []);

  const resetRuntimeModes = useCallback(async () => {
    const next = await api.resetRuntimeModes();
    setRuntimeModes(next);
    return next;
  }, []);

  useEffect(() => {
    if (!user?.id) {
      setRuntimeModes(null);
      return;
    }
    let active = true;
    api.runtimeModes()
      .then((data) => {
        if (active) setRuntimeModes(data);
      })
      .catch(() => {
        /* ignore if session ended */
      });
    return () => {
      active = false;
    };
  }, [user?.id]);

  const clearCollapseTimer = useCallback(() => {
    if (collapseTimer.current) {
      clearTimeout(collapseTimer.current);
      collapseTimer.current = null;
    }
  }, []);

  useEffect(() => {
    return () => {
      clearCollapseTimer();
      abortController.current?.abort();
    };
  }, [clearCollapseTimer]);

  const dismissProcessing = useCallback(() => {
    clearCollapseTimer();
    setProcessingOpen(false);
  }, [clearCollapseTimer]);

  const reopenProcessing = useCallback(() => {
    clearCollapseTimer();
    if (operation) {
      setChatOpen(false);
      setProcessingOpen(true);
    }
  }, [clearCollapseTimer, operation]);

  const updateOperation = useCallback((updater) => {
    setOperation((current) => {
      if (!current) return current;
      return typeof updater === "function" ? updater(current) : { ...current, ...updater };
    });
  }, []);

  const runAiOperation = useCallback(
    async ({ title, subtitle = "", initialSteps = [], execute, summarize }) => {
      clearCollapseTimer();
      abortController.current?.abort();
      const controller = new AbortController();
      abortController.current = controller;

      const opId = newOpId();
      const MIN_STEP_MS = 1000;
      const STEP_STAGGER_MS = 85;
      const seededSteps = initialSteps.map((step, index) => ({
        key: step.key || `step-${index}`,
        label: step.label,
        detail: step.detail || "",
        status: step.status || "pending",
        meta: step.meta || null,
      }));

      let serverState = {
        status: "running",
        providerKind: null,
        model: null,
        summary: "",
        error: "",
        steps: seededSteps,
      };
      let displayedSteps = seededSteps.length ? [{ ...seededSteps[0] }] : [];
      let activeStartAt = Date.now();
      let stepTimer = null;
      let finishWaitResolve = null;
      const visualDonePromise = new Promise((resolve) => {
        finishWaitResolve = resolve;
      });

      setChatOpen(false);
      setProcessingOpen(true);
      setOperation({
        id: opId,
        title: title || "AXIOM is working...",
        subtitle,
        status: "running",
        providerKind: null,
        model: null,
        steps: displayedSteps,
        summary: "",
        error: "",
        startedAt: Date.now(),
        finishedAt: null,
      });

      const syncOperationUI = (nextStatus, extra = {}) => {
        setOperation((current) => {
          if (!current || current.id !== opId) return current;
          return {
            ...current,
            status: nextStatus,
            providerKind: serverState.providerKind || current.providerKind,
            model: serverState.model || current.model,
            steps: displayedSteps.map((item) => ({ ...item })),
            summary: extra.summary ?? current.summary,
            error: extra.error ?? current.error,
            finishedAt: nextStatus === "running" ? null : Date.now(),
          };
        });
      };

      const scheduleReconcile = (delayMs) => {
        if (stepTimer) clearTimeout(stepTimer);
        stepTimer = setTimeout(() => {
          stepTimer = null;
          reconcileDisplay();
        }, Math.max(16, delayMs));
      };

      const reconcileDisplay = () => {
        if (controller.signal.aborted) {
          finishWaitResolve?.();
          return;
        }
        const srvSteps = serverState.steps || [];
        const now = Date.now();

        if (!srvSteps.length) {
          if (serverState.status === "completed") {
            syncOperationUI("completed", { summary: serverState.summary || "Completed successfully." });
            finishWaitResolve?.();
          } else if (serverState.status === "error") {
            syncOperationUI("error", { error: serverState.error });
            finishWaitResolve?.();
          }
          return;
        }

        // Handle multi-section PDF parsing rewinds where backend returns to an earlier step key.
        const srvRunningIdx = srvSteps.findIndex((s) => s.status === "running");
        const dispRunningIdx = displayedSteps.findIndex((s) => s.status === "running");
        if (serverState.status === "running" && srvRunningIdx >= 0 && dispRunningIdx > srvRunningIdx) {
          displayedSteps = srvSteps.map((step, index) => ({
            ...step,
            status: index < srvRunningIdx ? "done" : index === srvRunningIdx ? "running" : "pending",
            detail: index > srvRunningIdx ? "" : step.detail || "",
          }));
          // Show steps through current active rewind plus pending downstream outline transparently.
          activeStartAt = now;
          syncOperationUI("running");
          scheduleReconcile(MIN_STEP_MS);
          return;
        }

        // Ensure first step starts spinning when backend begins emitting.
        if (displayedSteps.length === 0 && srvSteps.length > 0) {
          displayedSteps = [
            {
              ...srvSteps[0],
              status: srvSteps[0].status === "error" ? "error" : "running",
            },
          ];
          activeStartAt = now;
          syncOperationUI("running");
          scheduleReconcile(MIN_STEP_MS);
          return;
        }

        // Update label/detail/meta on already visible steps without prematurely jumping statuses.
        for (let i = 0; i < Math.min(displayedSteps.length, srvSteps.length); i += 1) {
          displayedSteps[i] = {
            ...displayedSteps[i],
            label: srvSteps[i].label || displayedSteps[i].label,
            detail:
              displayedSteps[i].status === "pending" && srvSteps[i].status === "pending"
                ? ""
                : srvSteps[i].detail || displayedSteps[i].detail,
            meta: srvSteps[i].meta ?? displayedSteps[i].meta,
          };
        }

        // Pick active running step (or next pending step to promote).
        let activeIdx = displayedSteps.findIndex((s) => s.status === "running");
        if (activeIdx === -1) {
          const nextPendingIdx = displayedSteps.findIndex((s) => s.status === "pending");
          if (nextPendingIdx !== -1) {
            displayedSteps[nextPendingIdx].status = "running";
            activeStartAt = now;
            syncOperationUI("running");
            scheduleReconcile(MIN_STEP_MS);
            return;
          }
          if (displayedSteps.length < srvSteps.length) {
            const nextStep = srvSteps[displayedSteps.length];
            displayedSteps = [
              ...displayedSteps,
              {
                ...nextStep,
                status: nextStep.status === "error" ? "error" : "running",
              },
            ];
            activeStartAt = now;
            syncOperationUI("running");
            scheduleReconcile(MIN_STEP_MS);
            return;
          }
          // All known steps finished on both server & display.
          if (serverState.status === "completed") {
            syncOperationUI("completed", { summary: serverState.summary || "Completed successfully." });
            finishWaitResolve?.();
          } else if (serverState.status === "error") {
            syncOperationUI("error", { error: serverState.error });
            finishWaitResolve?.();
          }
          return;
        }

        // Handle error on active step immediately.
        const srvAtActive = srvSteps[activeIdx];
        if (serverState.status === "error" && (!srvAtActive || srvAtActive.status === "error" || activeIdx === srvSteps.length - 1)) {
          displayedSteps[activeIdx] = {
            ...displayedSteps[activeIdx],
            status: "error",
            detail: srvAtActive?.detail || serverState.error,
          };
          syncOperationUI("error", { error: serverState.error });
          finishWaitResolve?.();
          return;
        }

        // Advance active step only if server moved past it AND >= 1s has elapsed on screen.
        const serverAdvancedPastActive =
          serverState.status === "completed" ||
          srvAtActive?.status === "done" ||
          srvSteps.some((s, idx) => idx > activeIdx && (s.status === "running" || s.status === "done"));

        if (serverAdvancedPastActive) {
          const elapsed = now - activeStartAt;
          if (elapsed < MIN_STEP_MS) {
            syncOperationUI("running");
            scheduleReconcile(MIN_STEP_MS - elapsed);
            return;
          }
          displayedSteps[activeIdx] = { ...displayedSteps[activeIdx], status: "done" };
          syncOperationUI("running");
          const hasMore =
            displayedSteps.length < srvSteps.length ||
            displayedSteps.some((s) => s.status === "pending");
          scheduleReconcile(hasMore ? STEP_STAGGER_MS : 180);
          return;
        }

        syncOperationUI("running");
      };

      const applySnapshot = (snapshot) => {
        if (!snapshot) return;
        const incomingSteps = Array.isArray(snapshot.steps)
          ? snapshot.steps.map((step) => ({
              key: step.key,
              label: step.label,
              detail: step.detail || "",
              status: step.status || "running",
              meta: step.meta || null,
            }))
          : [];
        serverState = {
          ...serverState,
          providerKind: snapshot.provider_kind || serverState.providerKind,
          model: snapshot.model || serverState.model,
          steps: incomingSteps.length ? incomingSteps : serverState.steps,
        };
        reconcileDisplay();
      };

      const streamTask = api
        .streamAiOperation(opId, {
          signal: controller.signal,
          onUpdate: applySnapshot,
        })
        .catch(() => {
          /* Stream disconnect is non-fatal while the primary API call completes */
        });

      const helpers = {
        opId,
        setStep: (key, label, status = "running", detail = "", meta = null) => {
          const exists = serverState.steps.some((step) => step.key === key);
          const nextSteps = exists
            ? serverState.steps.map((step) =>
                step.key === key
                  ? {
                      ...step,
                      label: label || step.label,
                      status,
                      detail: detail ?? step.detail,
                      meta: meta ?? step.meta,
                    }
                  : step,
              )
            : [...serverState.steps, { key, label, status, detail, meta }];
          serverState = { ...serverState, steps: nextSteps };
          reconcileDisplay();
        },
        setMeta: (patch) => {
          serverState = { ...serverState, ...patch };
          syncOperationUI(serverState.status);
        },
      };

      try {
        const result = await execute(opId, helpers);
        let summaryText = "";
        if (typeof summarize === "function") {
          summaryText = summarize(result) || "";
        }

        const finalSnap = await api.aiOperation(opId).catch(() => null);
        const finalSteps = finalSnap?.steps?.length ? finalSnap.steps : serverState.steps;
        serverState = {
          ...serverState,
          status: "completed",
          providerKind: finalSnap?.provider_kind || serverState.providerKind,
          model: finalSnap?.model || serverState.model,
          steps: finalSteps.map((step) =>
            step.status === "running" || step.status === "pending"
              ? { ...step, status: "done" }
              : { ...step },
          ),
          summary: summaryText || finalSnap?.summary || "Completed successfully.",
        };
        reconcileDisplay();
        await visualDonePromise;

        clearCollapseTimer();
        collapseTimer.current = setTimeout(() => {
          setProcessingOpen(false);
        }, 2200);
        return result;
      } catch (problem) {
        if (stepTimer) {
          clearTimeout(stepTimer);
          stepTimer = null;
        }
        const message = problem?.message || "AXIOM could not finish this operation.";
        const baseSteps = serverState.steps.length
          ? serverState.steps
          : [{ key: "error", label: "Operation stopped", status: "error", detail: message, meta: null }];
        const hasRunning = baseSteps.some((step) => step.status === "running");
        serverState = {
          ...serverState,
          status: "error",
          error: message,
          steps: hasRunning
            ? baseSteps.map((step) =>
                step.status === "running" ? { ...step, status: "error", detail: message } : step,
              )
            : baseSteps,
        };
        if (!displayedSteps.length) {
          displayedSteps = serverState.steps.map((s) => ({ ...s }));
        } else {
          const runningIdx = displayedSteps.findIndex((s) => s.status === "running");
          const targetIdx = runningIdx >= 0 ? runningIdx : displayedSteps.length - 1;
          displayedSteps[targetIdx] = { ...displayedSteps[targetIdx], status: "error", detail: message };
        }
        syncOperationUI("error", { error: message });
        finishWaitResolve?.();
        throw problem;
      } finally {
        if (stepTimer) clearTimeout(stepTimer);
        controller.abort();
        await streamTask;
      }
    },
    [clearCollapseTimer],
  );

  const isAiBusy = operation?.status === "running";

  const value = useMemo(
    () => ({
      classroomScope,
      setClassroomScope,
      chatOpen,
      setChatOpen,
      processingOpen,
      setProcessingOpen,
      operation,
      isAiBusy,
      runAiOperation,
      dismissProcessing,
      reopenProcessing,
      runtimeModes,
      refreshRuntimeModes,
      updateRuntimeModes,
      resetRuntimeModes,
    }),
    [
      classroomScope,
      chatOpen,
      processingOpen,
      operation,
      isAiBusy,
      runAiOperation,
      dismissProcessing,
      reopenProcessing,
      runtimeModes,
      refreshRuntimeModes,
      updateRuntimeModes,
      resetRuntimeModes,
    ],
  );

  return <AxiomContext.Provider value={value}>{children}</AxiomContext.Provider>;
}

export function useAxiom() {
  const ctx = useContext(AxiomContext);
  if (!ctx) throw new Error("useAxiom must be used inside AxiomProvider");
  return ctx;
}
