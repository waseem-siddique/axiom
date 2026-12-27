import Badge from "./Badge.jsx";
import Icon from "./Icon.jsx";

function formatDate(value) {
  if (!value) return "";
  return new Date(value).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function engineLine(plan) {
  if (!plan) return "";
  if (plan.engine === "llm") {
    return `Written by ${plan.model_name} from the evidence below, then checked against it.`;
  }
  return "Written by the rule engine from the imported marks and attendance. No model was called.";
}

function Confidence({ value }) {
  if (value == null) return null;
  const percent = Math.round(value * 100);
  return (
    <div>
      <p className="eyebrow">Confidence</p>
      <p className="num text-[0.95rem]">{percent}%</p>
      <div className="mt-1 h-[4px] w-full rounded-[2px]" style={{ background: "var(--line)" }}>
        <div
          className="h-full rounded-[2px]"
          style={{ width: `${percent}%`, background: "var(--accent)" }}
        />
      </div>
      <p className="mt-1 text-[0.7rem] leading-snug text-faint">
        How complete the evidence is, not how good the plan is.
      </p>
    </div>
  );
}

export default function PlanView({
  plan,
  canGenerate = false,
  onGenerate,
  generating = false,
  notes = [],
  nextVersion = 1,
  emptyHint = "No plan has been generated for this term yet.",
}) {
  if (!plan) {
    return (
      <div className="space-y-3">
        <p className="text-sm text-soft">{emptyHint}</p>
        {canGenerate ? (
          <div>
            <button type="button" className="btn btn-primary" onClick={onGenerate} disabled={generating}>
              <Icon name="spark" size={16} />
              {generating ? "Generating..." : "Generate a plan"}
            </button>
            <p className="mt-2 text-[0.72rem] text-faint">
              Reads this term's marks and attendance, then writes version 1.
            </p>
          </div>
        ) : null}
      </div>
    );
  }

  const priorities = plan.priorities || [];

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_16.5rem] lg:gap-8">
      <div className="min-w-0">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h2 className="text-[1.35rem] leading-tight">Plan, version {plan.version}</h2>
          <div className="flex items-center gap-3">
            <Badge value={plan.status} label={plan.status.toLowerCase()} />
            {canGenerate ? (
              <button
                type="button"
                className="btn btn-ghost"
                onClick={onGenerate}
                disabled={generating}
                title="Analyse again and store the result as a new version"
              >
                <Icon name="refresh" size={15} />
                {generating ? "Generating..." : `New version (${nextVersion})`}
              </button>
            ) : null}
          </div>
        </div>
        <p className="mt-1 text-[0.78rem] text-faint">
          {formatDate(plan.generated_at)} · {plan.term} · {engineLine(plan)}
        </p>

        {notes.length ? (
          <ul className="mt-3 space-y-1 border-l-2 pl-3 text-[0.8rem]" style={{ borderColor: "var(--warn)", color: "var(--warn)" }}>
            {notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        ) : null}

        <p className="mt-4 font-display text-[1.02rem] leading-relaxed text-ink">{plan.explanation}</p>

        {priorities.length === 0 ? (
          <p className="mt-4 border-t border-line pt-3 text-[0.86rem] text-soft">
            No subject needs an intervention this week. The plan will be rewritten when new marks
            arrive.
          </p>
        ) : (
          <ol className="mt-5 space-y-0 divide-y divide-line border-t border-line">
            {priorities.map((priority) => (
              <li key={`${priority.rank}-${priority.subject_code}`} className="py-4">
                <div className="flex gap-3">
                  <span className="num mt-0.5 w-5 shrink-0 text-[0.85rem] text-faint">
                    {String(priority.rank).padStart(2, "0")}
                  </span>
                  <div className="min-w-0">
                    <p className="flex flex-wrap items-baseline gap-x-2">
                      <span className="text-[1rem] leading-snug">{priority.subject}</span>
                      <span className="num text-[0.7rem] text-faint">{priority.subject_code}</span>
                    </p>
                    {priority.topic ? (
                      <p className="mt-0.5 text-[0.78rem] text-soft">
                        <span className="eyebrow inline-block">Start at</span> {priority.topic}
                      </p>
                    ) : null}
                    <p className="mt-1.5 text-[0.86rem] leading-relaxed text-soft">{priority.reason}</p>
                    {priority.recommended_actions.length ? (
                      <ul className="mt-2 space-y-1">
                        {priority.recommended_actions.map((action) => (
                          <li key={action} className="flex gap-2 text-[0.85rem]">
                            <span
                              aria-hidden="true"
                              className="mt-[0.42rem] h-[7px] w-[7px] shrink-0 rounded-[1px] border"
                              style={{ borderColor: "var(--line-strong)" }}
                            />
                            <span>{action}</span>
                          </li>
                        ))}
                      </ul>
                    ) : null}
                  </div>
                </div>
              </li>
            ))}
          </ol>
        )}
      </div>

      <aside className="min-w-0 space-y-5 border-t border-line pt-4 lg:border-l lg:border-t-0 lg:pl-6 lg:pt-0">
        <div className="space-y-3">
          <div>
            <p className="eyebrow">Engine</p>
            <p className="text-[0.86rem]">
              {plan.engine === "llm" ? "Language model" : "Rules"}
              {plan.model_name ? (
                <span className="num block text-[0.72rem] text-faint">{plan.model_name}</span>
              ) : null}
            </p>
          </div>
          <Confidence value={plan.confidence} />
        </div>

        <div>
          <p className="eyebrow">What this is based on</p>
          <p className="mt-1 text-[0.8rem] leading-relaxed text-soft">{plan.evidence_summary}</p>
        </div>

        {plan.history?.length > 1 ? (
          <div>
            <p className="eyebrow">Earlier versions</p>
            <ul className="mt-1 space-y-1 text-[0.78rem] text-soft">
              {plan.history
                .filter((item) => item.version !== plan.version)
                .map((item) => (
                  <li key={item.id} className="flex items-baseline justify-between gap-2">
                    <span className="num">v{item.version}</span>
                    <span className="text-faint">{formatDate(item.generated_at)}</span>
                    <Badge value={item.status} label={item.status.toLowerCase()} mark={false} />
                  </li>
                ))}
            </ul>
          </div>
        ) : null}
      </aside>
    </div>
  );
}
