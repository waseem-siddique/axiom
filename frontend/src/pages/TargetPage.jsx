import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAxiom } from "../context/AxiomContext.jsx";
import { useFeedback } from "../context/FeedbackContext.jsx";
import { api } from "../lib/api.js";
import { useScrollRestore } from "../lib/uiState.js";
import GapView from "../components/GapView.jsx";
import Icon from "../components/Icon.jsx";

export default function TargetPage() {
  const [target, setTarget] = useState(null);
  const [percentage, setPercentage] = useState("");
  const [gpa, setGpa] = useState("");
  const [note, setNote] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [building, setBuilding] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const navigate = useNavigate();
  const { runAiOperation, isAiBusy } = useAxiom();
  const { toast } = useFeedback();
  useScrollRestore("student-target");

  useEffect(() => {
    let cancelled = false;
    api
      .studentTarget()
      .then((payload) => {
        if (cancelled) return;
        setTarget(payload);
        setPercentage(String(payload.target_percentage ?? ""));
        setGpa(payload.target_gpa != null ? String(payload.target_gpa) : "");
        setNote(payload.note || "");
      })
      .catch((problem) => !cancelled && setError(problem.message))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, []);

  async function save(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const value = Number(percentage);
      if (!Number.isFinite(value) || value < 0 || value > 100) {
        setError("A target is a percentage between 0 and 100.");
        return;
      }
      const payload = await api.setStudentTarget({
        target_percentage: value,
        target_gpa: gpa === "" ? null : Number(gpa),
        note: note.trim() || null,
      });
      setTarget(payload);
      setNotice("Target saved. The gap and the week follow from it.");
      toast.success("Target saved.");
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setSaving(false);
    }
  }

  async function buildWeek() {
    setBuilding(true);
    setError("");
    try {
      await runAiOperation({
        title: "Building your weekly study plan",
        subtitle: "Based on your target and marks gap",
        execute: async (opId) => api.buildWeek(null, opId),
        summarize: () => "Study week generated from your target and priorities.",
      });
      toast.success("Weekly study plan built.");
      navigate("/student/tasks");
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBuilding(false);
    }
  }

  if (loading) return <p className="text-sm text-faint">Reading your target...</p>;

  return (
    <div className="space-y-8">
      <header>
        <p className="eyebrow">Target and gap</p>
        <h2 className="mt-1 text-[1.5rem] leading-tight">What you are aiming at</h2>
        <p className="mt-1 max-w-[62ch] text-[0.85rem] text-soft">
          The target is yours to set. The gap under it is arithmetic on the marks your faculty
          imported, and the weekly plan is built from both.
        </p>
      </header>

      {error ? (
        <p className="text-sm" style={{ color: "var(--danger)" }}>
          {error}
        </p>
      ) : null}
      {notice ? (
        <p className="text-[0.84rem]" style={{ color: "var(--good)" }}>
          {notice}
        </p>
      ) : null}

      <section className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="min-w-0">
          <GapView target={target} />
        </div>

        <aside className="min-w-0 border-t border-line pt-4 lg:border-l lg:border-t-0 lg:pl-6 lg:pt-0">
          <form className="space-y-3" onSubmit={save}>
            <div>
              <label className="label" htmlFor="target-percentage">
                Target percentage
              </label>
              <input
                id="target-percentage"
                className="input num"
                inputMode="decimal"
                value={percentage}
                onChange={(event) => setPercentage(event.target.value.replace(/[^0-9.]/g, ""))}
                placeholder="80"
              />
            </div>
            <div>
              <label className="label" htmlFor="target-gpa">
                Target GPA (optional)
              </label>
              <input
                id="target-gpa"
                className="input num"
                inputMode="decimal"
                value={gpa}
                onChange={(event) => setGpa(event.target.value.replace(/[^0-9.]/g, ""))}
                placeholder="8.0"
              />
            </div>
            <div>
              <label className="label" htmlFor="target-note">
                Why this number (optional)
              </label>
              <textarea
                id="target-note"
                className="input min-h-[4.5rem]"
                value={note}
                maxLength={300}
                onChange={(event) => setNote(event.target.value)}
                placeholder="Placement requirement, higher studies, a family expectation"
              />
            </div>
            <button type="submit" className="btn btn-primary w-full" disabled={saving}>
              {saving ? "Saving..." : "Save target"}
            </button>
            <p className="text-[0.72rem] text-faint">
              {target?.is_explicit
                ? `Set by you for ${target.term}.`
                : `Showing the department default of ${target?.default_target_percent ?? 80}% until you set one.`}
            </p>
          </form>

          <div className="mt-5 border-t border-line pt-3">
            <button
              type="button"
              className="btn btn-ghost w-full"
              onClick={buildWeek}
              disabled={building || isAiBusy}
            >
              <Icon name="plan" size={15} />
              {building ? "Building..." : "Build the week from this target"}
            </button>
            <p className="mt-2 text-[0.72rem] text-faint">
              Sessions follow the plan's priorities first; when the gap is still open, the subjects
              with the most room join at a lower weight.
            </p>
          </div>
        </aside>
      </section>
    </div>
  );
}
