import { useEffect, useState } from "react";
import { Empty, ErrorNote, Loading, Notice, Section, formatDateTime } from "../components/PageBits.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useFeedback } from "../context/FeedbackContext.jsx";
import { api } from "../lib/api.js";

const STARS = [1, 2, 3, 4, 5];

function RecommendationBody({ data, onApply, busy, canApply }) {
  if (!data) return null;
  const minutes = data.minutes || {};
  return (
    <div className="mt-2 space-y-3">
      <div className="grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-4">
        <div className="stat">
          <p className="eyebrow">Sessions finished</p>
          <p className="stat-value">
            {data.evidence.sessions_finished}
            <span className="text-[0.8rem] font-normal text-faint"> / {data.evidence.sessions_due}</span>
          </p>
        </div>
        <div className="stat">
          <p className="eyebrow">Missed</p>
          <p className="stat-value">{data.evidence.sessions_missed}</p>
        </div>
        <div className="stat">
          <p className="eyebrow">Rating</p>
          <p className="stat-value">
            {data.evidence.average_rating === null ? "n/a" : data.evidence.average_rating}
          </p>
        </div>
        <div className="stat">
          <p className="eyebrow">Week length</p>
          <p className="stat-value">
            {minutes.to}
            <span className="text-[0.8rem] font-normal text-faint"> min</span>
          </p>
        </div>
      </div>

      {minutes.reason ? (
        <p className="text-[0.85rem] leading-relaxed text-soft">
          <span className="font-medium">The week: </span>
          {minutes.reason}.
        </p>
      ) : null}

      {data.adjustments.length ? (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[30rem] border-collapse text-[0.84rem]">
            <thead>
              <tr className="border-b border-line">
                <th className="table-head py-1.5 pr-2">Subject</th>
                <th className="table-head py-1.5 pr-2 text-right">Was</th>
                <th className="table-head py-1.5 pr-2 text-right">Becomes</th>
                <th className="table-head py-1.5">Why</th>
              </tr>
            </thead>
            <tbody>
              {data.adjustments.map((row) => (
                <tr key={row.subject_id} className="border-b border-line/60">
                  <td className="py-1.5 pr-2">
                    <span className="num text-[0.78rem] text-faint">{row.subject_code}</span>{" "}
                    {row.subject_name}
                  </td>
                  <td className="num py-1.5 pr-2 text-right">{row.from_weight}</td>
                  <td className="num py-1.5 pr-2 text-right">{row.to_weight}</td>
                  <td className="py-1.5 text-[0.8rem] leading-relaxed text-soft">{row.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="text-[0.85rem] text-soft">
          No subject weight changes. The evidence does not support moving one subject above another.
        </p>
      )}

      {data.notes.map((note) => (
        <p key={note} className="text-[0.82rem] leading-relaxed text-faint">
          {note}
        </p>
      ))}

      {canApply ? (
        <button type="button" className="btn btn-primary" onClick={onApply} disabled={busy}>
          {busy ? "Rebuilding..." : "Build the next plan and week from this"}
        </button>
      ) : null}
    </div>
  );
}

function StudentFeedback() {
  const { toast } = useFeedback();
  const [plan, setPlan] = useState(undefined);
  const [history, setHistory] = useState(null);
  const [recs, setRecs] = useState(null);
  const [recsError, setRecsError] = useState("");
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [busy, setBusy] = useState(false);

  function loadHistory() {
    api.myFeedback().then(setHistory).catch((problem) => setError(problem.message));
  }

  function loadRecs() {
    api
      .myRecommendations()
      .then((data) => {
        setRecs(data);
        setRecsError("");
      })
      .catch((problem) => setRecsError(problem.message));
  }

  useEffect(() => {
    api
      .studentPlan()
      .then(setPlan)
      .catch(() => setPlan(null));
    loadHistory();
    loadRecs();
  }, []);

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setSaved("");
    try {
      await api.giveFeedback({ rating, comment, plan_id: plan?.id || null });
      setSaved("Thank you. Your mentor sees this, and it changes the next plan.");
      toast.success("Feedback submitted.");
      setComment("");
      setRating(0);
      loadHistory();
      loadRecs();
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function apply() {
    setBusy(true);
    setError("");
    setSaved("");
    try {
      const result = await api.applyMyRecommendations();
      setSaved(
        `Plan version ${result.plan_version} and week revision ${result.week_revision} written, ` +
          `${result.sessions} session(s) at ${result.weekly_minutes} minutes a week.`,
      );
      toast.success("Updated plan and study week from recommendations.");
      const [nextPlan] = await Promise.all([
        api.studentPlan().catch(() => null),
        api.myRecommendations().then(setRecs).catch(() => {}),
      ]);
      setPlan(nextPlan);
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <p className="eyebrow">Feedback</p>
      <h1 className="mt-0.5 text-[1.35rem]">Tell your mentor what did not fit</h1>
      <p className="mt-1 max-w-[70ch] text-[0.85rem] leading-relaxed text-soft">
        The rating is read against what actually happened in the week: sessions finished, sessions
        missed, how hard they felt. It changes the next plan instead of sitting in a box.
      </p>

      <ErrorNote message={error} />
      <Notice message={saved} />

      <Section eyebrow="This plan" title={plan ? `Version ${plan.version}` : "No plan yet"}>
        {plan === undefined ? (
          <Loading />
        ) : plan === null ? (
          <Empty>There is no plan for this term yet. Your mentor generates it, then this page can rate it.</Empty>
        ) : (
          <form className="space-y-3" onSubmit={submit}>
            <p className="max-w-[80ch] text-[0.86rem] leading-relaxed text-soft">{plan.explanation}</p>
            <div>
              <p className="label">How useful is this plan?</p>
              <div className="flex flex-wrap gap-1.5">
                {STARS.map((value) => (
                  <button
                    key={value}
                    type="button"
                    className={`chip ${rating === value ? "chip-active" : ""}`}
                    onClick={() => setRating(value)}
                    aria-pressed={rating === value}
                  >
                    {value}
                  </button>
                ))}
                <span className="self-center text-[0.78rem] text-faint">
                  {rating === 0
                    ? "1 is not working for me, 5 is right"
                    : rating <= 2
                      ? "too much or not the right work"
                      : rating === 3
                        ? "partly useful"
                        : "it fits"}
                </span>
              </div>
            </div>
            <div>
              <label className="label" htmlFor="feedback-comment">
                Anything to add (optional)
              </label>
              <textarea
                id="feedback-comment"
                className="input min-h-[5rem]"
                value={comment}
                onChange={(event) => setComment(event.target.value)}
                placeholder="The 40-minute blocks are long for one topic. Splitting them would help."
                maxLength={2000}
              />
            </div>
            <button type="submit" className="btn btn-primary" disabled={busy || rating === 0}>
              {busy ? "Sending..." : "Send feedback"}
            </button>
          </form>
        )}
      </Section>

      <Section
        eyebrow="What the evidence says"
        title="The change this week's check-ins support"
        lead="Nothing is applied until you build it."
      >
        {recsError ? (
          <Empty>{recsError}</Empty>
        ) : !recs ? (
          <Loading />
        ) : (
          <RecommendationBody data={recs} onApply={apply} busy={busy} canApply />
        )}
      </Section>

      <Section eyebrow="History" title={history ? `${history.count} entry(s)` : ""}>
        {!history ? (
          <Loading />
        ) : history.entries.length === 0 ? (
          <Empty>You have not rated a plan yet.</Empty>
        ) : (
          <ul className="divide-y divide-line">
            {history.entries.map((entry) => (
              <li key={entry.id} className="py-2">
                <div className="flex flex-wrap items-baseline gap-2">
                  <span className="num text-[0.82rem]">{entry.rating}/5</span>
                  <span className="min-w-0 flex-1 text-[0.84rem] text-soft">{entry.comment || "no comment"}</span>
                  <span className="num text-[0.7rem] text-faint">{formatDateTime(entry.created_at)}</span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}

function FacultyFeedback() {
  const { toast } = useFeedback();
  const [all, setAll] = useState(null);
  const [students, setStudents] = useState([]);
  const [studentId, setStudentId] = useState("");
  const [recs, setRecs] = useState(null);
  const [recsError, setRecsError] = useState("");
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .allFeedback()
      .then(setAll)
      .catch((problem) => setError(problem.message));
    api
      .facultyStudents()
      .then((data) => {
        setStudents(data.students || []);
        if (data.students?.length) setStudentId(data.students[0].id);
      })
      .catch((problem) => setError(problem.message));
  }, []);

  useEffect(() => {
    if (!studentId) return;
    setRecs(null);
    api
      .studentRecommendations(studentId)
      .then((data) => {
        setRecs(data);
        setRecsError("");
      })
      .catch((problem) => {
        setRecs(null);
        setRecsError(problem.message);
      });
  }, [studentId]);

  async function apply() {
    setBusy(true);
    setError("");
    setSaved("");
    try {
      const result = await api.applyRecommendations(studentId);
      setSaved(
        `Plan version ${result.plan_version} and week revision ${result.week_revision} written for the student, ` +
          `${result.sessions} session(s) at ${result.weekly_minutes} minutes a week.`,
      );
      toast.success("Updated student plan and week from recommendations.");
      api.studentRecommendations(studentId).then(setRecs).catch(() => {});
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <p className="eyebrow">Feedback</p>
      <h1 className="mt-0.5 text-[1.35rem]">What the students said, and what it changes</h1>
      <p className="mt-1 max-w-[70ch] text-[0.85rem] leading-relaxed text-soft">
        A low rating is evidence about the plan, not about the student. The recommendation below is
        built from the check-ins, the periodic tests and the rating together, and it is applied only
        when you press the button.
      </p>

      <ErrorNote message={error} />
      <Notice message={saved} />

      <Section eyebrow="Across the department" title={all ? `${all.count} rating(s)` : ""}>
        {!all ? (
          <Loading />
        ) : all.count === 0 ? (
          <Empty>No student has rated a plan yet.</Empty>
        ) : (
          <>
            <div className="grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-4">
              <div className="stat">
                <p className="eyebrow">Average</p>
                <p className="stat-value">{all.average_rating}</p>
              </div>
              <div className="stat">
                <p className="eyebrow">5 and 4</p>
                <p className="stat-value">{(all.distribution["5"] || 0) + (all.distribution["4"] || 0)}</p>
              </div>
              <div className="stat">
                <p className="eyebrow">3</p>
                <p className="stat-value">{all.distribution["3"] || 0}</p>
              </div>
              <div className="stat">
                <p className="eyebrow">2 and 1</p>
                <p className="stat-value">{(all.distribution["2"] || 0) + (all.distribution["1"] || 0)}</p>
              </div>
            </div>
            <ul className="mt-3 divide-y divide-line">
              {all.entries.slice(0, 12).map((entry) => (
                <li key={entry.id} className="py-2">
                  <div className="flex flex-wrap items-baseline gap-2">
                    <span className="num text-[0.82rem]">{entry.rating}/5</span>
                    <span className="text-[0.84rem] font-medium">{entry.submitted_by_name}</span>
                    <span className="min-w-0 flex-1 text-[0.84rem] text-soft">
                      {entry.comment || "no comment"}
                    </span>
                    <span className="num text-[0.7rem] text-faint">{formatDateTime(entry.created_at)}</span>
                  </div>
                </li>
              ))}
            </ul>
          </>
        )}
      </Section>

      <Section eyebrow="One student" title="What to change next">
        <div className="max-w-[26rem]">
          <label className="label" htmlFor="feedback-student">
            Student
          </label>
          <select
            id="feedback-student"
            className="input"
            value={studentId}
            onChange={(event) => setStudentId(event.target.value)}
          >
            {students.map((student) => (
              <option key={student.id} value={student.id}>
                {student.roll_number} · {student.full_name}
              </option>
            ))}
          </select>
        </div>
        <div className="mt-3">
          {recsError ? (
            <Empty>{recsError}</Empty>
          ) : !recs ? (
            <Loading />
          ) : (
            <RecommendationBody data={recs} onApply={apply} busy={busy} canApply />
          )}
        </div>
      </Section>
    </div>
  );
}

export default function FeedbackPage() {
  const { user } = useAuth();
  return user?.role === "FACULTY" ? <FacultyFeedback /> : <StudentFeedback />;
}
