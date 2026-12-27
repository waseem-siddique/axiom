import { useEffect, useState } from "react";
import { useAxiom } from "../context/AxiomContext.jsx";
import { useFeedback } from "../context/FeedbackContext.jsx";
import { api } from "../lib/api.js";
import Icon from "./Icon.jsx";

const MODE_OPTIONS = {
  llm_provider: [
    ["auto", "Auto (NVIDIA NIM -> API -> Ollama -> LM Studio)"],
    ["local", "Local first (Ollama -> LM Studio -> Hosted fallback)"],
    ["nvidia", "NVIDIA NIM first"],
    ["api", "Generic OpenAI-compatible API first"],
    ["ollama", "Ollama first"],
    ["lmstudio", "LM Studio first"],
  ],
  plan_engine: [
    ["auto", "Auto (LLM with rules fallback)"],
    ["llm", "LLM preferred"],
    ["rules", "Deterministic rules only"],
  ],
  agent_mode: [
    ["auto", "Auto (LLM with deterministic fallback)"],
    ["llm", "LLM agent loop"],
    ["deterministic", "Deterministic tool loop (offline)"],
    ["off", "Disabled (off)"],
  ],
  embedding_provider: [
    ["auto", "Auto (Hosted -> Local -> TF-IDF fallback)"],
    ["nvidia", "NVIDIA NIM Embed"],
    ["api", "Generic OpenAI-compatible Embed"],
    ["ollama", "Ollama embeddings"],
    ["lmstudio", "LM Studio embeddings"],
  ],
  email_mode: [
    ["outbox", "Offline JSONL outbox"],
    ["smtp", "Live SMTP relay"],
    ["off", "Disabled (off)"],
  ],
};

/** Live runtime mode viewer and toggle panel shared across Settings and Admin. */
export default function RuntimeModesPanel({
  title = "AI & runtime modes",
  description = "Control Demo Mode, model provider routing, planning engine, agent runtime, and notifications in real time.",
  compact = false,
  onChanged,
}) {
  const { runtimeModes, refreshRuntimeModes, updateRuntimeModes, resetRuntimeModes } = useAxiom();
  const { toast } = useFeedback();
  const [savingKey, setSavingKey] = useState("");
  const [providerReport, setProviderReport] = useState(null);
  const [checkingProviders, setCheckingProviders] = useState(false);

  useEffect(() => {
    if (!runtimeModes) {
      refreshRuntimeModes();
    }
  }, [runtimeModes, refreshRuntimeModes]);

  const canEdit = Boolean(runtimeModes?.can_edit);
  const overridesCount = Object.keys(runtimeModes?.overrides || {}).length;
  const eff = runtimeModes?.effective || {};

  async function applyPatch(key, patch, label) {
    setSavingKey(key);
    try {
      const updated = await updateRuntimeModes(patch);
      if (onChanged) onChanged(updated);
      toast.success(label);
    } catch (problem) {
      toast.error(problem.message);
    } finally {
      setSavingKey("");
    }
  }

  async function handleReset() {
    setSavingKey("reset");
    try {
      const updated = await resetRuntimeModes();
      if (onChanged) onChanged(updated);
      toast.success("Runtime modes reset to configured .env defaults.");
    } catch (problem) {
      toast.error(problem.message);
    } finally {
      setSavingKey("");
    }
  }

  async function runProviderCheck() {
    setCheckingProviders(true);
    try {
      const report = await api.aiProviders();
      setProviderReport(report);
      if (report?.modes) await refreshRuntimeModes();
    } catch (problem) {
      toast.error(problem.message);
    } finally {
      setCheckingProviders(false);
    }
  }

  if (!runtimeModes) {
    return (
      <section className="space-y-2 border-t border-line pt-5">
        <p className="text-sm text-faint">Loading runtime mode configuration...</p>
      </section>
    );
  }

  const isDemo = Boolean(runtimeModes.demo_mode);

  return (
    <section
      className={compact ? "card card-pad space-y-4" : "space-y-4 border-t border-line pt-5"}
      aria-labelledby="runtime-modes-title"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h3 id="runtime-modes-title" className="text-[1.05rem]">
              {title}
            </h3>
            <span
              className="inline-flex items-center gap-1 rounded-pill border px-2 py-0.5 text-[0.7rem] font-medium"
              style={
                isDemo
                  ? {
                      borderColor: "var(--warn)",
                      background: "var(--warn-soft)",
                      color: "var(--warn)",
                    }
                  : {
                      borderColor: "var(--good)",
                      background: "var(--good-soft)",
                      color: "var(--good)",
                    }
              }
            >
              <span
                className="h-1.5 w-1.5 rounded-full"
                style={{ background: isDemo ? "var(--warn)" : "var(--good)" }}
              />
              {isDemo ? "DEMO_MODE · Offline deterministic" : "Live AI enabled"}
            </span>
          </div>
          <p className="mt-1 text-[0.82rem] text-soft">{description}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {canEdit && overridesCount > 0 ? (
            <button
              type="button"
              className="btn btn-quiet px-3 py-1.5 text-xs"
              disabled={Boolean(savingKey)}
              onClick={handleReset}
            >
              {savingKey === "reset" ? "Resetting..." : "Reset to .env"}
            </button>
          ) : null}
          <button
            type="button"
            className="btn btn-quiet px-3 py-1.5 text-xs"
            onClick={runProviderCheck}
            disabled={checkingProviders}
          >
            {checkingProviders ? "Checking..." : providerReport ? "Check models again" : "Check live models"}
          </button>
        </div>
      </div>

      {/* Live effective summary pills */}
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-line bg-surface px-3 py-2.5">
          <p className="eyebrow">Plan engine</p>
          <p className="mt-0.5 text-sm font-medium capitalize">{eff.plan_engine?.mode || runtimeModes.plan_engine}</p>
          <p className="mt-0.5 truncate text-[0.72rem] text-faint">
            {eff.plan_engine?.model || "rules"}
          </p>
        </div>
        <div className="rounded-xl border border-line bg-surface px-3 py-2.5">
          <p className="eyebrow">Agent runtime</p>
          <p className="mt-0.5 text-sm font-medium capitalize">{eff.agent?.mode || runtimeModes.agent_mode}</p>
          <p className="mt-0.5 truncate text-[0.72rem] text-faint">
            {eff.agent?.llm_configured ? eff.agent?.model : "Deterministic loop"}
          </p>
        </div>
        <div className="rounded-xl border border-line bg-surface px-3 py-2.5">
          <p className="eyebrow">Embeddings</p>
          <p className="mt-0.5 text-sm font-medium">{eff.embeddings?.mode || runtimeModes.embedding_provider}</p>
          <p className="mt-0.5 truncate text-[0.72rem] text-faint">{eff.embeddings?.model || "auto"}</p>
        </div>
        <div className="rounded-xl border border-line bg-surface px-3 py-2.5">
          <p className="eyebrow">Email delivery</p>
          <p className="mt-0.5 text-sm font-medium uppercase">{eff.email?.mode || runtimeModes.email_mode}</p>
          <p className="mt-0.5 truncate text-[0.72rem] text-faint">
            {isDemo ? "Forced outbox in Demo Mode" : eff.email?.mode === "smtp" ? "Live SMTP relay" : "Local outbox log"}
          </p>
        </div>
      </div>

      {/* Interactive live toggles for Faculty & Admin */}
      {canEdit ? (
        <div className="space-y-3 rounded-xl border border-line bg-surface-sunk p-3.5">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
            <div className="min-w-0 flex-1">
              <p className="text-sm font-medium text-ink">Offline Demo Mode (`DEMO_MODE`)</p>
              <p className="mt-0.5 text-[0.76rem] text-soft">
                Forces deterministic agent, rule-based planner, offline TF-IDF embeddings, and outbox email. Hosted and local LLM calls stay blocked until turned off.
              </p>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={isDemo}
              aria-label="Toggle Offline Demo Mode"
              disabled={Boolean(savingKey)}
              onClick={() =>
                applyPatch(
                  "demo_mode",
                  { demo_mode: !isDemo },
                  !isDemo
                    ? "Offline Demo Mode enabled cleanly."
                    : "Demo Mode disabled — live AI providers re-enabled.",
                )
              }
              className={`btn shrink-0 px-3 py-1.5 text-xs ${isDemo ? "btn-primary" : "btn-ghost"}`}
            >
              <Icon name={isDemo ? "lock" : "unlock"} size={14} />
              <span>{savingKey === "demo_mode" ? "Updating..." : isDemo ? "Demo Mode ON" : "Turn Demo Mode ON"}</span>
            </button>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {[
              ["llm_provider", "LLM provider priority"],
              ["plan_engine", "Intervention plan engine"],
              ["agent_mode", "Agent & Ask AXIOM mode"],
              ["embedding_provider", "Embedding provider"],
              ["email_mode", "Email delivery mode"],
            ].map(([field, label]) => (
              <div key={field}>
                <label className="label" htmlFor={`mode-${field}`}>
                  {label}
                </label>
                <select
                  id={`mode-${field}`}
                  className="input text-[0.84rem]"
                  value={runtimeModes[field] || ""}
                  disabled={Boolean(savingKey) || (isDemo && field !== "demo_mode")}
                  onChange={(event) =>
                    applyPatch(
                      field,
                      { [field]: event.target.value },
                      `Updated ${label.toLowerCase()} to ${event.target.value}.`,
                    )
                  }
                >
                  {MODE_OPTIONS[field].map(([val, text]) => (
                    <option key={val} value={val}>
                      {text}
                    </option>
                  ))}
                </select>
              </div>
            ))}
          </div>
          {isDemo ? (
            <p className="text-[0.75rem]" style={{ color: "var(--warn)" }}>
              Turn off Demo Mode above to switch provider or engine overrides.
            </p>
          ) : null}
        </div>
      ) : (
        <p className="text-[0.78rem] text-faint">
          Runtime AI modes are managed by faculty and administrators.
        </p>
      )}

      {/* On-demand live provider catalog check */}
      {providerReport ? (
        <div className="grid gap-2 sm:grid-cols-2" aria-live="polite">
          {(providerReport.providers || []).map((provider) => (
            <article className="rounded-xl border border-line bg-surface p-3" key={provider.provider}>
              <div className="flex items-center justify-between gap-2">
                <p className="text-sm font-medium">
                  {provider.provider === "lmstudio"
                    ? "LM Studio"
                    : provider.provider === "nvidia"
                      ? "NVIDIA NIM"
                      : provider.provider === "api"
                        ? "API model"
                        : "Ollama"}
                </p>
                <span className={`text-xs font-medium ${provider.ready ? "text-accent" : "text-faint"}`}>
                  {provider.ready ? "Ready" : "Unavailable"}
                </span>
              </div>
              <p className="mt-1 break-words text-xs text-soft">
                {provider.models?.length ? provider.models.join(", ") : provider.reason}
              </p>
            </article>
          ))}
          {providerReport.demo_mode ? (
            <p className="text-xs text-soft sm:col-span-2">
              {providerReport.message || "AI model checks are paused while DEMO_MODE is active."}
            </p>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
