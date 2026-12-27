import { useEffect, useState } from "react";
import { api } from "../lib/api.js";
import { useScrollRestore } from "../lib/uiState.js";
import AnalysisView from "../components/AnalysisView.jsx";
import PlanView from "../components/PlanView.jsx";

export default function PlanPage() {
  const [analysis, setAnalysis] = useState(null);
  const [plan, setPlan] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useScrollRestore("student-plan");

  useEffect(() => {
    let cancelled = false;
    Promise.all([api.studentAnalysis(), api.studentPlan()])
      .then(([analysisPayload, planPayload]) => {
        if (cancelled) return;
        setAnalysis(analysisPayload);
        setPlan(planPayload);
      })
      .catch((problem) => !cancelled && setError(problem.message))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, []);

  if (error) return <p className="text-sm" style={{ color: "var(--danger)" }}>{error}</p>;
  if (loading) return <p className="text-sm text-faint">Reading your term...</p>;

  return (
    <div className="space-y-8">
      <header>
        <p className="eyebrow">Intervention plan</p>
        <h2 className="mt-1 text-[1.5rem] leading-tight">
          {analysis ? analysis.full_name : "Your plan"}
        </h2>
        <p className="mt-1 text-[0.82rem] text-soft">
          {analysis
            ? `${analysis.term} · semester ${analysis.semester} · target ${analysis.target_percentage.toFixed(0)}%`
            : ""}
        </p>
      </header>

      <section>
        <PlanView
          plan={plan}
          emptyHint="Your mentor has not generated a plan for this term yet. When they do, it appears here with the evidence behind it."
        />
      </section>

      <section className="border-t border-line pt-6">
        <div className="mb-4">
          <p className="eyebrow">The evidence</p>
          <h2 className="mt-1 text-[1.2rem]">What the analysis found</h2>
          <p className="mt-1 max-w-[62ch] text-[0.85rem] text-soft">
            Every number here comes from the marks and attendance your faculty imported. Nothing in
            this page is estimated.
          </p>
        </div>
        <AnalysisView analysis={analysis} />
      </section>
    </div>
  );
}
