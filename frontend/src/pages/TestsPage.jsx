import { useEffect, useMemo, useState } from "react";
import { Empty, ErrorNote, Loading, Notice, Section, formatDate } from "../components/PageBits.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useFeedback } from "../context/FeedbackContext.jsx";
import BranchSelect from "../components/BranchSelect.jsx";
import { api } from "../lib/api.js";

function todayIso() {
  return new Date().toISOString().slice(0, 10);
}

function FacultyTests() {
  const { user } = useAuth();
  const { confirm, toast } = useFeedback();
  const [branch, setBranch] = useState(user?.branch === "HS" ? "CSE" : (user?.branch || "CSE"));
  const [semester, setSemester] = useState(7);
  const [subjects, setSubjects] = useState([]);
  const [subjectId, setSubjectId] = useState("");
  const [snapshot, setSnapshot] = useState(null);
  const [tests, setTests] = useState(null);
  const [open, setOpen] = useState(null);
  const [marks, setMarks] = useState({});
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [busy, setBusy] = useState(false);
  const [chosen, setChosen] = useState({});
  const [form, setForm] = useState({
    title: "",
    scheduled_on: todayIso(),
    max_marks: 20,
    unit_from: 0,
    unit_to: 0,
    audience: "TARGETED",
  });

  useEffect(() => {
    let active = true;
    api
      .subjects(semester, "", branch)
      .then((data) => {
        if (!active) return;
        // Core subjects first: an elective may have no marks for anyone yet, and
        // opening on one makes the screen look empty for no reason.
        const ordered = [...(data.subjects || [])].sort(
          (a, b) => Number(a.is_elective) - Number(b.is_elective) || a.semester - b.semester,
        );
        setSubjects(ordered);
        setSubjectId(ordered[0]?.id || "");
      })
      .catch((problem) => active && setError(problem.message));
    return () => { active = false; };
  }, [branch, semester]);

  useEffect(() => {
    if (!subjectId) return;
    setError("");
    api
      .subjectSnapshot(subjectId)
      .then((data) => {
        setSnapshot(data);
        const initial = {};
        (data.students || []).forEach((student) => {
          initial[student.student_id] = student.lacking;
        });
        setChosen(initial);
      })
      .catch((problem) => setError(problem.message));
    api
      .facultyTests(subjectId)
      .then(setTests)
      .catch((problem) => setError(problem.message));
  }, [subjectId]);

  const subject = useMemo(() => subjects.find((item) => item.id === subjectId), [subjects, subjectId]);
  const picked = Object.entries(chosen).filter(([, value]) => value).map(([id]) => id);

  function reloadTests() {
    api.facultyTests(subjectId).then(setTests).catch((problem) => setError(problem.message));
  }

  async function create(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setSaved("");
    try {
      const created = await api.createTest({
        subject_id: subjectId,
        title: form.title,
        scheduled_on: form.scheduled_on,
        max_marks: Number(form.max_marks),
        unit_from: Number(form.unit_from) || 0,
        unit_to: Number(form.unit_to) || 0,
        audience: form.audience,
        student_ids: form.audience === "TARGETED" ? picked : null,
      });
      setSaved(
        `${created.title} is scheduled for ${created.results.length} student(s). ` +
          (created.summary.recorded ? "" : "Enter the marks when the test has been held."),
      );
      setForm({ ...form, title: "" });
      reloadTests();
      setOpen(created);
      const initial = {};
      created.results.forEach((row) => {
        initial[row.student_id] = row.marks === null ? "" : String(row.marks);
      });
      setMarks(initial);
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function loadDetail(id) {
    setError("");
    try {
      const detail = await api.facultyTest(id);
      setOpen(detail);
      const initial = {};
      detail.results.forEach((row) => {
        initial[row.student_id] = row.marks === null ? "" : String(row.marks);
      });
      setMarks(initial);
    } catch (problem) {
      setError(problem.message);
    }
  }

  async function saveMarks(test) {
    if (Number(test.questions_count) > 0) {
      setError("Quiz marks are recorded automatically from student attempts and cannot be edited by faculty.");
      return;
    }
    setBusy(true);
    setError("");
    setSaved("");
    try {
      const results = test.results.map((row) => ({
        student_id: row.student_id,
        marks: marks[row.student_id] === "" ? null : Number(marks[row.student_id]),
        remarks: row.remarks,
      }));
      const detail = await api.recordTestResults(test.id, results);
      setOpen(detail);
      setSaved(`Marks saved. ${detail.summary.improved} student(s) improved on their earlier average.`);
      reloadTests();
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <p className="eyebrow">Periodic tests</p>
      <h1 className="mt-0.5 text-[1.35rem]">A test aimed at the students who are losing a subject</h1>
      <p className="mt-1 max-w-[70ch] text-[0.85rem] leading-relaxed text-soft">
        The audience defaults to the students the analysis flags in this subject. Each row keeps the
        marks the student had before the test, so the screen shows whether it moved them. Test marks
        are kept apart from the R23 assessment record.
      </p>

      <div className="mt-4 flex flex-wrap items-end gap-2">
        <BranchSelect id="test-branch" value={branch} onChange={(value) => { setSubjects([]); setSubjectId(""); setSnapshot(null); setTests(null); setOpen(null); setChosen({}); setForm({ title: "", scheduled_on: todayIso(), max_marks: 20, unit_from: 0, unit_to: 0, audience: "TARGETED" }); setBranch(value); }} />
        <div className="w-24">
          <label className="label" htmlFor="test-semester">Semester</label>
          <select className="input" id="test-semester" value={semester} onChange={(event) => { setSubjects([]); setSubjectId(""); setSnapshot(null); setTests(null); setOpen(null); setChosen({}); setForm({ title: "", scheduled_on: todayIso(), max_marks: 20, unit_from: 0, unit_to: 0, audience: "TARGETED" }); setSemester(Number(event.target.value)); }}>
            {Array.from({ length: 8 }, (_, i) => <option key={i + 1} value={i + 1}>{i + 1}</option>)}
          </select>
        </div>
        <div className="min-w-0 flex-1 basis-52">
          <label className="label" htmlFor="test-subject">
            Subject
          </label>
          <select id="test-subject" className="input" value={subjectId} onChange={(event) => { setSubjectId(event.target.value); setSnapshot(null); setTests(null); setOpen(null); setChosen({}); }}>
            {subjects.map((item) => (
              <option key={item.id} value={item.id}>
                Semester {item.semester} · {item.code} {item.name}
              </option>
            ))}
          </select>
        </div>
        {snapshot ? (
          <p className="pb-2 text-[0.78rem] text-faint">
            {snapshot.lacking_count} of {snapshot.students.length} student(s) flagged in {snapshot.subject_code}
          </p>
        ) : null}
      </div>

      <ErrorNote message={error} />
      <Notice message={saved} />

      {snapshot ? (
        <Section eyebrow="Audience" title="Who sits this test">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[34rem] border-collapse text-[0.84rem]">
              <thead>
                <tr className="border-b border-line">
                  <th className="table-head py-1.5 pr-2">Sit</th>
                  <th className="table-head py-1.5 pr-2">Roll</th>
                  <th className="table-head py-1.5 pr-2">Name</th>
                  <th className="table-head py-1.5 pr-2 text-right">Subject %</th>
                  <th className="table-head py-1.5 pr-2 text-right">Attendance</th>
                  <th className="table-head py-1.5">Why flagged</th>
                </tr>
              </thead>
              <tbody>
                {snapshot.students.map((student) => (
                  <tr key={student.student_id} className="border-b border-line/60">
                    <td className="py-1.5 pr-2">
                      <input
                        type="checkbox"
                        checked={Boolean(chosen[student.student_id])}
                        onChange={(event) =>
                          setChosen({ ...chosen, [student.student_id]: event.target.checked })
                        }
                        aria-label={`Include ${student.full_name}`}
                      />
                    </td>
                    <td className="num py-1.5 pr-2">{student.roll_number}</td>
                    <td className="py-1.5 pr-2">{student.full_name}</td>
                    <td className="num py-1.5 pr-2 text-right">
                      {student.percent === null ? "no marks" : `${student.percent}%`}
                    </td>
                    <td className="num py-1.5 pr-2 text-right">
                      {student.attendance_percent === null ? "n/a" : `${student.attendance_percent}%`}
                    </td>
                    <td className="py-1.5 text-[0.78rem] text-soft">
                      {student.reasons.length ? student.reasons.join("; ") : "clear"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      ) : null}

      <Section eyebrow="New test" title={`Schedule a test${subject ? ` in ${subject.code}` : ""}`}>
        <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3" onSubmit={create}>
          <div className="sm:col-span-2">
            <label className="label" htmlFor="test-title">
              Title
            </label>
            <input
              id="test-title"
              className="input"
              value={form.title}
              onChange={(event) => setForm({ ...form, title: event.target.value })}
              placeholder="Class test - units 1 and 2"
              required
              maxLength={160}
            />
          </div>
          <div>
            <label className="label" htmlFor="test-date">
              Date
            </label>
            <input
              id="test-date"
              type="date"
              className="input"
              value={form.scheduled_on}
              onChange={(event) => setForm({ ...form, scheduled_on: event.target.value })}
              required
            />
          </div>
          <div>
            <label className="label" htmlFor="test-max">
              Max marks
            </label>
            <input
              id="test-max"
              type="number"
              min="1"
              max="200"
              className="input"
              value={form.max_marks}
              onChange={(event) => setForm({ ...form, max_marks: event.target.value })}
              required
            />
          </div>
          <div>
            <label className="label" htmlFor="test-from">
              From unit
            </label>
            <input
              id="test-from"
              type="number"
              min="0"
              max="20"
              className="input"
              value={form.unit_from}
              onChange={(event) => setForm({ ...form, unit_from: event.target.value })}
            />
          </div>
          <div>
            <label className="label" htmlFor="test-to">
              To unit
            </label>
            <input
              id="test-to"
              type="number"
              min="0"
              max="20"
              className="input"
              value={form.unit_to}
              onChange={(event) => setForm({ ...form, unit_to: event.target.value })}
            />
          </div>
          <div>
            <label className="label" htmlFor="test-audience">
              Audience
            </label>
            <select
              id="test-audience"
              className="input"
              value={form.audience}
              onChange={(event) => setForm({ ...form, audience: event.target.value })}
            >
              <option value="TARGETED">The students flagged in this subject</option>
              <option value="ALL">My students taking this subject</option>
            </select>
          </div>
          <div className="flex items-end">
            <button
              type="submit"
              className="btn btn-primary w-full"
              disabled={busy || !subjectId || (form.audience === "TARGETED" && picked.length === 0)}
              title={
                form.audience === "TARGETED" && picked.length === 0
                  ? "Tick the students who sit this test, or schedule it for your roster"
                  : undefined
              }
            >
              {busy
                ? "Scheduling..."
                : form.audience === "ALL"
                  ? "Schedule for my roster"
                  : picked.length === 0
                    ? "Tick the students who sit it"
                    : `Schedule for ${picked.length} student(s)`}
            </button>
          </div>
        </form>
      </Section>

      <Section eyebrow="This subject" title={tests ? `${tests.count} test(s)` : ""}>
        {!tests ? (
          <Loading />
        ) : tests.tests.length === 0 ? (
          <Empty>No test has been scheduled in this subject yet.</Empty>
        ) : (
          <ul className="divide-y divide-line">
            {tests.tests.map((test) => (
              <li key={test.id} className="py-2.5">
                <div className="flex flex-wrap items-baseline gap-2">
                  <span className="min-w-0 flex-1">
                    <span className="block text-[0.9rem] font-medium leading-snug">{test.title}</span>
                    <span className="mt-0.5 block text-[0.74rem] text-faint">
                      {formatDate(test.scheduled_on)} · out of {test.max_marks} ·{" "}
                      {test.audience === "ALL" ? "my roster" : "targeted"} ·{" "}
                      {test.summary.recorded}/{test.summary.students} recorded
                      {test.summary.average_percent !== null ? ` · average ${test.summary.average_percent}%` : ""}
                      {test.summary.improved ? ` · ${test.summary.improved} improved` : ""}
                    </span>
                  </span>
                  <button type="button" className="btn btn-quiet text-[0.74rem]" onClick={() => loadDetail(test.id)}>
                    Open
                  </button>
                  <button
                    type="button"
                    className="btn btn-quiet text-[0.74rem]"
                    style={{ color: "var(--danger)" }}
                    onClick={async () => {
                      const ok = await confirm({
                        title: "Delete periodic test?",
                        message: `Remove "${test.title}" and its recorded attempts?`,
                        confirmLabel: "Delete",
                        tone: "danger",
                      });
                      if (!ok) return;
                      try {
                        await api.deleteTest(test.id);
                        if (open?.id === test.id) {
                          setOpen(null);
                          setMarks({});
                        }
                        reloadTests();
                        toast.success("Test deleted.");
                      } catch (problem) {
                        setError(problem.message);
                        toast.error(problem.message);
                      }
                    }}
                  >
                    Delete
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Section>

      {open ? (
        <Section eyebrow="Marks" title={`${open.title} · out of ${open.max_marks}`} lead={open.rationale}>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[32rem] border-collapse text-[0.84rem]">
              <thead>
                <tr className="border-b border-line">
                  <th className="table-head py-1.5 pr-2">Roll</th>
                  <th className="table-head py-1.5 pr-2">Name</th>
                  <th className="table-head py-1.5 pr-2 text-right">Before</th>
                  <th className="table-head py-1.5 pr-2">Marks</th>
                  <th className="table-head py-1.5 pr-2 text-right">This test</th>
                  <th className="table-head py-1.5 text-right">Change</th>
                </tr>
              </thead>
              <tbody>
                {open.results.map((row) => (
                  <tr key={row.student_id} className="border-b border-line/60">
                    <td className="num py-1.5 pr-2">{row.roll_number}</td>
                    <td className="py-1.5 pr-2">{row.full_name}</td>
                    <td className="num py-1.5 pr-2 text-right">
                      {row.baseline_percent === null ? "n/a" : `${row.baseline_percent}%`}
                    </td>
                    <td className="py-1.5 pr-2">
                      {Number(open.questions_count) > 0 ? (
                        <span>{row.marks === null ? "not attempted" : `${row.marks}/${open.max_marks}`}</span>
                      ) : (
                        <input
                          type="number"
                          min="0"
                          max={open.max_marks}
                          step="0.5"
                          className="input w-20"
                          value={marks[row.student_id] ?? ""}
                          onChange={(event) => setMarks({ ...marks, [row.student_id]: event.target.value })}
                          aria-label={`Marks for ${row.full_name}`}
                        />
                      )}
                    </td>
                    <td className="num py-1.5 pr-2 text-right">
                      {row.percent === null ? "not recorded" : `${row.percent}%`}
                    </td>
                    <td
                      className="num py-1.5 text-right"
                      style={{
                        color:
                          row.change === null
                            ? "var(--ink-faint)"
                            : row.change >= 0
                              ? "var(--good)"
                              : "var(--danger)",
                      }}
                    >
                      {row.change === null ? "n/a" : `${row.change > 0 ? "+" : ""}${row.change}`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <p className="text-[0.78rem] text-faint">
              {Number(open.questions_count) > 0
                ? "Quiz marks are recorded automatically from student attempts and cannot be edited by faculty."
                : `${open.summary.still_below_pass} student(s) still below the pass mark after this test.`}
            </p>
            <div className="flex gap-2">
              <button type="button" className="btn btn-ghost" onClick={() => setOpen(null)}>
                Close
              </button>
              {Number(open.questions_count) > 0 ? null : (
                <button type="button" className="btn btn-primary" onClick={() => saveMarks(open)} disabled={busy}>
                  {busy ? "Saving..." : "Save marks"}
                </button>
              )}
            </div>
          </div>
        </Section>
      ) : null}
    </div>
  );
}

function StudentTests() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .studentTests()
      .then(setData)
      .catch((problem) => setError(problem.message));
  }, []);

  if (!data) return error ? <ErrorNote message={error} /> : <Loading />;

  const today = todayIso();
  const upcoming = data.tests.filter((test) => test.scheduled_on >= today);
  const held = data.tests.filter((test) => test.scheduled_on < today);

  return (
    <div>
      <p className="eyebrow">Periodic tests</p>
      <h1 className="mt-0.5 text-[1.35rem]">The class tests scheduled for you</h1>
      <p className="mt-1 max-w-[70ch] text-[0.85rem] leading-relaxed text-soft">
        These are the small tests your faculty set for the subjects that need work. Your marks here
        are kept apart from the semester assessment, and the change is measured against the average
        you had before the test.
      </p>

      <ErrorNote message={error} />

      <Section eyebrow="Coming up" title={`${upcoming.length} scheduled`}>
        {upcoming.length === 0 ? (
          <Empty>Nothing scheduled. Check the notices for anything added.</Empty>
        ) : (
          <ul className="divide-y divide-line">
            {upcoming.map((test) => (
              <li key={test.id} className="py-2.5">
                <p className="text-[0.9rem] font-medium leading-snug">
                  {test.subject_code} · {test.title}
                </p>
                <p className="mt-0.5 text-[0.76rem] text-faint">
                  {formatDate(test.scheduled_on)} · out of {test.max_marks}
                  {test.unit_to ? ` · units ${test.unit_from} to ${test.unit_to}` : ""}
                </p>
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section eyebrow="Results" title={`${held.length} held`}>
        {held.length === 0 ? (
          <Empty>No results yet.</Empty>
        ) : (
          <ul className="divide-y divide-line">
            {held.map((test) => (
              <li key={test.id} className="py-2.5">
                <div className="flex flex-wrap items-baseline gap-2">
                  <span className="min-w-0 flex-1">
                    <span className="block text-[0.9rem] font-medium leading-snug">
                      {test.subject_code} · {test.title}
                    </span>
                    <span className="mt-0.5 block text-[0.76rem] text-faint">
                      {formatDate(test.scheduled_on)} · out of {test.max_marks}
                      {test.summary.average_percent !== null
                        ? ` · class average ${test.summary.average_percent}%`
                        : ""}
                    </span>
                  </span>
                  <span className="num text-right text-[0.85rem]">
                    {test.mine?.marks === null || test.mine === null || test.mine === undefined ? (
                      <span className="text-faint">not recorded</span>
                    ) : (
                      <>
                        {test.mine.marks}/{test.max_marks}
                        <span className="ml-2 text-faint">{test.mine.percent}%</span>
                        {test.mine.change !== null ? (
                          <span
                            className="ml-2"
                            style={{ color: test.mine.change >= 0 ? "var(--good)" : "var(--danger)" }}
                          >
                            {test.mine.change > 0 ? "+" : ""}
                            {test.mine.change}
                          </span>
                        ) : null}
                      </>
                    )}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}

export default function TestsPage() {
  const { user } = useAuth();
  return user?.role === "FACULTY" ? <FacultyTests /> : <StudentTests />;
}
