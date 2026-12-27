import Badge from "./Badge.jsx";
import { bandLabel } from "../lib/bands.js";

function riskColor(risk) {
  if (risk >= 55) return "var(--danger)";
  if (risk >= 35) return "var(--warn)";
  if (risk >= 20) return "var(--ochre)";
  return "var(--good)";
}

function levelColor(level) {
  return level === "CRITICAL" ? "var(--danger)" : level === "WATCH" ? "var(--warn)" : "var(--good)";
}

// The analysis, as a mentor reads it: the verdict first, then the evidence, then
// every subject with the numbers that produced its risk score.
export default function AnalysisView({ analysis, showRules = true }) {
  if (!analysis) {
    return <p className="text-sm text-faint">No analysis for this term yet.</p>;
  }

  const subjects = [...analysis.subjects]
    .filter((subject) => subject.has_data)
    .sort((a, b) => b.risk - a.risk);
  const rules = analysis.rules || {};

  return (
    <div className="space-y-6">
      <section>
        <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
          <div className="min-w-0">
            <p className="eyebrow">Verdict</p>
            <p
              className="mt-0.5 font-display text-[1.35rem] leading-none"
              style={{ color: levelColor(analysis.level) }}
            >
              {bandLabel(analysis.level)}
            </p>
            <p className="mt-1 text-[0.74rem] text-faint">
              risk <span className="num">{analysis.risk.toFixed(0)}</span>/100 · flagged above{" "}
              {rules.subject_risk_floor ?? 35}
            </p>
          </div>
          <dl className="flex flex-wrap gap-x-6 gap-y-2 text-right">
            <div>
              <dt className="eyebrow">Average</dt>
              <dd className="num text-[1.05rem]">
                {analysis.average_percent != null ? `${analysis.average_percent.toFixed(0)}%` : "-"}
              </dd>
            </div>
            <div>
              <dt className="eyebrow">Attendance</dt>
              <dd className="num text-[1.05rem]">
                {analysis.attendance_percent != null ? `${analysis.attendance_percent.toFixed(0)}%` : "-"}
              </dd>
            </div>
            <div>
              <dt className="eyebrow">Target</dt>
              <dd className="num text-[1.05rem]">{analysis.target_percentage.toFixed(0)}%</dd>
            </div>
            <div>
              <dt className="eyebrow">Coverage</dt>
              <dd className="num text-[1.05rem]">
                {analysis.coverage.with_marks}/{analysis.coverage.subjects}
              </dd>
            </div>
          </dl>
        </div>

        {analysis.reasons.length ? (
          <ul className="mt-3 space-y-1 border-t border-line pt-3 text-[0.86rem] text-soft">
            {analysis.reasons.map((reason) => (
              <li key={reason} className="flex gap-2">
                <span
                  aria-hidden="true"
                  className="mt-[0.5rem] h-[4px] w-[4px] shrink-0 rounded-full"
                  style={{ background: riskColor(analysis.risk) }}
                />
                <span>{reason}</span>
              </li>
            ))}
          </ul>
        ) : null}
      </section>

      <section>
        <div className="flex items-baseline justify-between gap-3 border-b border-line pb-1.5">
          <h3 className="text-[1rem]">Subjects, worst first</h3>
          <p className="hidden text-[0.72rem] text-faint sm:block">risk out of 100</p>
        </div>

        <div className="hidden items-baseline gap-4 pb-1 pt-1.5 sm:flex">
          <p className="eyebrow flex-1 basis-[16rem]">Subject</p>
          <p className="eyebrow w-[3.4rem] text-right">Total</p>
          <p className="eyebrow w-[2.6rem] text-right">Grade</p>
          <p className="eyebrow w-[6.6rem]">Risk</p>
        </div>

        <ul className="divide-y divide-line">
          {subjects.map((subject) => (
            <li key={subject.subject_code} className="py-2.5">
              <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
                <div className="min-w-0 flex-1 basis-[16rem]">
                  <p className="flex flex-wrap items-baseline gap-x-2">
                    <span className="num text-[0.7rem] text-faint">{subject.subject_code}</span>
                    <span className="text-[0.92rem]">{subject.subject_name}</span>
                  </p>
                  <p className="mt-0.5 text-[0.72rem] text-faint">
                    CIE {subject.cie_percent.toFixed(0)}% · SEE {subject.see_percent.toFixed(0)}%
                    {subject.attendance_percent != null
                      ? ` · attendance ${subject.attendance_percent.toFixed(0)}%`
                      : ""}
                    {subject.trend !== "STABLE" ? ` · ${subject.trend.toLowerCase()}` : ""}
                  </p>
                </div>
                <p className="num w-[3.4rem] text-right text-[0.92rem]">{subject.percent.toFixed(0)}%</p>
                <p className="num w-[2.6rem] text-right text-[0.92rem]">{subject.grade}</p>
                <div className="flex w-[6.6rem] items-center gap-2">
                  <span className="num text-[0.92rem]" style={{ color: riskColor(subject.risk) }}>
                    {subject.risk.toFixed(0)}
                  </span>
                  <span
                    className="h-[4px] flex-1 rounded-[2px]"
                    style={{ background: "var(--line)" }}
                    aria-hidden="true"
                  >
                    <span
                      className="block h-full rounded-[2px]"
                      style={{
                        width: `${Math.min(100, subject.risk)}%`,
                        background: riskColor(subject.risk),
                      }}
                    />
                  </span>
                </div>
              </div>

              {subject.signals.length ? (
                <p className="mt-1 text-[0.78rem] text-soft">
                  {subject.signals
                    .slice(0, 2)
                    .map((signal) => signal.detail)
                    .join(" · ")}
                </p>
              ) : null}
              {subject.next_step ? (
                <p className="mt-0.5 text-[0.78rem]">
                  <span className="eyebrow inline-block">Next</span>{" "}
                  <span className="text-soft">{subject.next_step}</span>
                </p>
              ) : null}
            </li>
          ))}
        </ul>
        {subjects.length === 0 ? (
          <p className="py-3 text-sm text-faint">
            No marks have been imported for this term, so there is nothing to analyse yet.
          </p>
        ) : null}
      </section>

      {showRules ? (
        <p className="border-t border-line pt-2 text-[0.72rem] leading-relaxed text-faint">
          How this is scored: each subject starts at (100 − total%) × 0.55, then adds weight for a
          failed paper, an internal or semester-end mark under its requirement, attendance under{" "}
          {rules.attendance_floor_percent ?? 75}% and missing components. A subject is worth acting
          on above a risk of {rules.subject_risk_floor ?? 35}; the overall level comes from the
          credit-weighted average of those subject scores.
        </p>
      ) : null}
    </div>
  );
}
