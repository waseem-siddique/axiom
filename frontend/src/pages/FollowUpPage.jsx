import { useEffect, useState } from "react";
import { Empty, ErrorNote, Loading, Notice, Section, formatDate } from "../components/PageBits.jsx";
import { api } from "../lib/api.js";

export default function FollowUpPage() {
  const [data, setData] = useState(null);
  const [students, setStudents] = useState([]);
  const [studentId, setStudentId] = useState("");
  const [note, setNote] = useState("");
  const [reviewOn, setReviewOn] = useState("");
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [busy, setBusy] = useState(false);

  function load() {
    api
      .followUpDue()
      .then(setData)
      .catch((problem) => setError(problem.message));
  }

  useEffect(() => {
    load();
    api
      .facultyStudents()
      .then((result) => {
        setStudents(result.students || []);
        if (result.students?.length) setStudentId(result.students[0].id);
      })
      .catch((problem) => setError(problem.message));
  }, []);

  async function save(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setSaved("");
    try {
      await api.addFollowUp(studentId, {
        note,
        next_review_on: reviewOn || null,
      });
      setSaved("Follow-up saved." + (reviewOn ? " It will come back as a review on that date." : ""));
      setNote("");
      setReviewOn("");
      load();
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <p className="eyebrow">Follow-up</p>
      <h1 className="mt-0.5 text-[1.35rem]">The conversations, and when to have the next one</h1>
      <p className="mt-1 max-w-[70ch] text-[0.85rem] leading-relaxed text-soft">
        A note records what was agreed with a student. A review date brings it back on this page, so
        the follow-up does not depend on remembering it.
      </p>

      <ErrorNote message={error} />
      <Notice message={saved} />

      <Section eyebrow="Due" title={data ? `${data.due_count} review(s) due` : ""}>
        {!data ? (
          <Loading />
        ) : data.due.length === 0 ? (
          <Empty>Nothing is due. Set a review date on a note and it will appear here.</Empty>
        ) : (
          <ul className="divide-y divide-line">
            {data.due.map((row) => (
              <li key={row.id} className="py-2.5">
                <div className="flex flex-wrap items-baseline gap-2">
                  <span className="min-w-0 flex-1">
                    <span className="block text-[0.9rem] font-medium leading-snug">
                      {row.student_name}{" "}
                      <span className="num text-[0.76rem] font-normal text-faint">{row.roll_number}</span>
                    </span>
                    <span className="mt-0.5 block text-[0.82rem] leading-relaxed text-soft">{row.note}</span>
                    <span className="mt-0.5 block text-[0.74rem] text-faint">
                      {row.faculty_name} · review {formatDate(row.next_review_on)}
                    </span>
                  </span>
                  <span
                    className="shrink-0 text-[0.68rem] font-semibold uppercase tracking-[0.08em]"
                    style={{ color: "var(--danger)" }}
                  >
                    Due
                  </span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Section>

      {data?.upcoming?.length ? (
        <Section eyebrow="Coming up" title={`${data.upcoming.length} scheduled`}>
          <ul className="divide-y divide-line">
            {data.upcoming.map((row) => (
              <li key={row.id} className="py-2">
                <p className="text-[0.88rem] leading-snug">
                  {row.student_name}{" "}
                  <span className="num text-[0.76rem] text-faint">{row.roll_number}</span>
                  <span className="text-faint"> · {formatDate(row.next_review_on)}</span>
                </p>
                <p className="mt-0.5 text-[0.8rem] leading-relaxed text-soft">{row.note}</p>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}

      <Section eyebrow="New note" title="Record a conversation">
        <form className="space-y-3" onSubmit={save}>
          <div className="grid gap-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <div>
              <label className="label" htmlFor="follow-student">
                Student
              </label>
              <select
                id="follow-student"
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
            <div>
              <label className="label" htmlFor="follow-date">
                Next review (optional)
              </label>
              <input
                id="follow-date"
                type="date"
                className="input"
                value={reviewOn}
                onChange={(event) => setReviewOn(event.target.value)}
              />
            </div>
          </div>
          <div>
            <label className="label" htmlFor="follow-note">
              What was agreed
            </label>
            <textarea
              id="follow-note"
              className="input min-h-[6rem]"
              value={note}
              onChange={(event) => setNote(event.target.value)}
              placeholder="Discussed the two mid marks. Agreed on two extra lab sessions a week and a review after the next test."
              required
            />
          </div>
          <button type="submit" className="btn btn-primary" disabled={busy || !studentId}>
            {busy ? "Saving..." : "Save follow-up"}
          </button>
        </form>
      </Section>
    </div>
  );
}
