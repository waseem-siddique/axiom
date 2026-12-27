import { useEffect, useState } from "react";
import { Empty, ErrorNote, Loading, Notice, Section, formatDateTime } from "../components/PageBits.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useFeedback } from "../context/FeedbackContext.jsx";
import { api } from "../lib/api.js";
import { bandLabel } from "../lib/bands.js";

async function saveReportPdf(role, reportId) {
  const path = role === "FACULTY" ? `/faculty/reports/${reportId}/pdf` : `/student/reports/${reportId}/pdf`;
  const blob = await api.downloadBlob(path);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `axiom-report-${reportId}.pdf`;
  document.body.append(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

const TYPE_LABEL = {
  INDIVIDUAL: "Individual",
  GROUP: "Class",
  PROGRESS: "Progress",
  DATA_QUALITY: "Data quality",
};

function ReportBody({ report }) {
  const payload = report.payload || {};
  const courses = payload.courses || [];
  return (
    <div className="mt-2 space-y-3">
      <div>
        <p className="eyebrow">Summary</p>
        <p className="mt-1 max-w-[80ch] text-[0.86rem] leading-relaxed text-soft">{report.summary}</p>
      </div>
      {report.recommendations ? (
        <div>
          <p className="eyebrow">What to do next</p>
          <p className="mt-1 whitespace-pre-line text-[0.86rem] leading-relaxed text-soft">
            {report.recommendations}
          </p>
        </div>
      ) : null}
      {courses.length ? (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[30rem] border-collapse text-[0.84rem]">
            <thead>
              <tr className="border-b border-line">
                <th className="table-head py-1.5 pr-2">Course</th>
                <th className="table-head py-1.5 pr-2 text-right">CIE</th>
                <th className="table-head py-1.5 pr-2 text-right">SEE</th>
                <th className="table-head py-1.5 pr-2 text-right">Total</th>
                <th className="table-head py-1.5 pr-2">Grade</th>
                <th className="table-head py-1.5 text-right">Attendance</th>
              </tr>
            </thead>
            <tbody>
              {courses.map((course) => (
                <tr key={course.subject_code} className="border-b border-line/60">
                  <td className="py-1.5 pr-2">
                    <span className="num text-[0.78rem] text-faint">{course.subject_code}</span>{" "}
                    {course.subject_name}
                  </td>
                  <td className="num py-1.5 pr-2 text-right">
                    {course.cie_marks === null ? "n/a" : `${course.cie_marks}/${course.cie_max}`}
                  </td>
                  <td className="num py-1.5 pr-2 text-right">
                    {course.see_marks === null ? "n/a" : `${course.see_marks}/${course.see_max}`}
                  </td>
                  <td className="num py-1.5 pr-2 text-right">
                    {course.percent === null ? "n/a" : `${course.percent}%`}
                  </td>
                  <td className="py-1.5 pr-2">{course.grade || "n/a"}</td>
                  <td className="num py-1.5 text-right">
                    {course.attendance_percent === null ? "n/a" : `${course.attendance_percent}%`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {payload.students?.length ? (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[32rem] border-collapse text-[0.84rem]">
            <thead>
              <tr className="border-b border-line">
                <th className="table-head py-1.5 pr-2">Roll</th>
                <th className="table-head py-1.5 pr-2">Name</th>
                <th className="table-head py-1.5 pr-2">Level</th>
                <th className="table-head py-1.5 pr-2 text-right">Average</th>
                <th className="table-head py-1.5 pr-2 text-right">Attendance</th>
                <th className="table-head py-1.5">Below pass in</th>
              </tr>
            </thead>
            <tbody>
              {payload.students.map((student) => (
                <tr key={student.student_id} className="border-b border-line/60">
                  <td className="num py-1.5 pr-2">{student.roll_number}</td>
                  <td className="py-1.5 pr-2">{student.full_name}</td>
                  <td className="py-1.5 pr-2">{bandLabel(student.attention_level)}</td>
                  <td className="num py-1.5 pr-2 text-right">
                    {student.average_percent === null ? "n/a" : `${student.average_percent}%`}
                  </td>
                  <td className="num py-1.5 pr-2 text-right">
                    {student.attendance_percent === null ? "n/a" : `${student.attendance_percent}%`}
                  </td>
                  <td className="py-1.5 text-[0.8rem] text-soft">
                    {student.failed_courses.length ? student.failed_courses.join(", ") : "none"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}

function FacultyReports() {
  const { toast } = useFeedback();
  const [students, setStudents] = useState([]);
  const [studentId, setStudentId] = useState("");
  const [reports, setReports] = useState(null);
  const [openId, setOpenId] = useState("");
  const [open, setOpen] = useState(null);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [busy, setBusy] = useState("");

  useEffect(() => {
    api
      .facultyStudents()
      .then((data) => {
        setStudents(data.students || []);
        if (data.students?.length) setStudentId(data.students[0].id);
      })
      .catch((problem) => setError(problem.message));
    reload();
  }, []);

  function reload() {
    api
      .facultyReports()
      .then(setReports)
      .catch((problem) => setError(problem.message));
  }

  async function generate(kind) {
    setBusy(kind);
    setError("");
    setSaved("");
    try {
      const body =
        kind === "group" ? {} : { student_id: studentId };
      const created = await api.generateReport(kind, body);
      setOpen(created);
      setOpenId(created.id);
      const msg = `${TYPE_LABEL[created.report_type]} report generated.`;
      setSaved(msg);
      toast.success(msg);
      reload();
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy("");
    }
  }

  async function share(report) {
    setError("");
    setSaved("");
    try {
      const shared = await api.shareReport(report.id);
      const msg = `Shared with ${shared.student_name || "the student"}. They have a notice for it.`;
      setSaved(msg);
      toast.success(msg);
      setOpen(shared);
      setOpenId(shared.id);
      reload();
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    }
  }

  async function view(id) {
    setError("");
    try {
      const report = await api.facultyReport(id);
      setOpen(report);
      setOpenId(id);
    } catch (problem) {
      setError(problem.message);
    }
  }

  return (
    <div>
      <p className="eyebrow">Reports</p>
      <h1 className="mt-0.5 text-[1.35rem]">A report that says what changed, and why</h1>
      <p className="mt-1 max-w-[70ch] text-[0.85rem] leading-relaxed text-soft">
        A report is a snapshot: the marks, the attention level and its reasons, the target and the
        gap, the plan, the week and the tests, all as they were when it was written. Sharing one
        puts a notice in the student's list.
      </p>

      <div className="mt-4 flex flex-wrap items-end gap-2">
        <div className="min-w-[16rem] flex-1">
          <label className="label" htmlFor="report-student">
            Student
          </label>
          <select
            id="report-student"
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
        <button type="button" className="btn btn-primary" onClick={() => generate("individual")} disabled={!studentId || Boolean(busy)}>
          {busy === "individual" ? "Writing..." : "Individual report"}
        </button>
        <button type="button" className="btn btn-ghost" onClick={() => generate("progress")} disabled={!studentId || Boolean(busy)}>
          {busy === "progress" ? "Writing..." : "Progress report"}
        </button>
        <button type="button" className="btn btn-ghost" onClick={() => generate("group")} disabled={Boolean(busy)}>
          {busy === "group" ? "Writing..." : "Class report"}
        </button>
      </div>

      <ErrorNote message={error} />
      <Notice message={saved} />

      {open ? (
        <Section
          eyebrow={`${TYPE_LABEL[open.report_type]} · ${open.term}`}
          title={open.student_name || "Whole class"}
          lead={`Generated ${formatDateTime(open.generated_at)} by ${open.generated_by}`}
          action={
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn btn-quiet" onClick={() => setOpen(null)}>
                Close
              </button>
              <button type="button" className="btn btn-quiet" onClick={() => saveReportPdf("FACULTY", open.id)}>
                Download PDF
              </button>
              {open.student_id ? (
                <button type="button" className="btn btn-ghost" onClick={() => share(open)}>
                  {open.shared_at ? "Shared again" : "Share with student"}
                </button>
              ) : null}
            </div>
          }
        >
          <ReportBody report={open} />
        </Section>
      ) : null}

      <Section eyebrow="History" title={reports ? `${reports.count} report(s)` : ""}>
        {!reports ? (
          <Loading />
        ) : reports.reports.length === 0 ? (
          <Empty>No reports yet. Generate one above.</Empty>
        ) : (
          <ul className="divide-y divide-line">
            {reports.reports.map((report) => (
              <li key={report.id} className="py-2.5">
                <div className="flex flex-wrap items-baseline gap-2">
                  <span className="min-w-0 flex-1">
                    <span className="block text-[0.88rem] leading-snug">
                      <span className="text-faint">{TYPE_LABEL[report.report_type]}</span>{" "}
                      {report.student_name || "Whole class"} · {report.term}
                    </span>
                    <span className="mt-0.5 block truncate text-[0.76rem] text-faint">{report.summary}</span>
                  </span>
                  <span className="num text-[0.7rem] text-faint">{formatDateTime(report.generated_at)}</span>
                  <button
                    type="button"
                    className="btn btn-quiet text-[0.74rem]"
                    onClick={() => (openId === report.id ? setOpen(null) : view(report.id))}
                  >
                    {openId === report.id ? "Hide" : "Open"}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}

function StudentReports() {
  const [data, setData] = useState(null);
  const [openId, setOpenId] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .studentReports()
      .then(setData)
      .catch((problem) => setError(problem.message));
  }, []);

  if (!data) return error ? <ErrorNote message={error} /> : <Loading />;

  return (
    <div>
      <p className="eyebrow">Reports</p>
      <h1 className="mt-0.5 text-[1.35rem]">Reports your mentor shared</h1>
      <p className="mt-1 max-w-[70ch] text-[0.85rem] leading-relaxed text-soft">
        Each one is a snapshot of where you stood on the day it was written, with the evidence behind
        it and what to do next.
      </p>

      <ErrorNote message={error} />

      {data.count === 0 ? (
        <Empty>Nothing shared yet. Your mentor can share a report from the faculty side.</Empty>
      ) : (
        <div className="mt-3">
          {data.reports.map((report) => (
            <div key={report.id} className="border-t border-line py-3">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <div className="min-w-0">
                  <p className="text-[0.95rem] font-medium leading-snug">
                    {TYPE_LABEL[report.report_type]} report · {report.term}
                  </p>
                  <p className="mt-0.5 text-[0.74rem] text-faint">
                    Shared {formatDateTime(report.shared_at || report.generated_at)}
                  </p>
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    className="btn btn-quiet text-[0.76rem]"
                    onClick={() => saveReportPdf("STUDENT", report.id)}
                  >
                    PDF
                  </button>
                  <button
                    type="button"
                    className="btn btn-quiet text-[0.76rem]"
                    onClick={() => setOpenId(openId === report.id ? "" : report.id)}
                  >
                    {openId === report.id ? "Hide" : "Read"}
                  </button>
                </div>
              </div>
              <p className="mt-1 max-w-[80ch] text-[0.85rem] leading-relaxed text-soft">{report.summary}</p>
              {openId === report.id ? <ReportBody report={report} /> : null}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function ReportsPage() {
  const { user } = useAuth();
  return user?.role === "FACULTY" ? <FacultyReports /> : <StudentReports />;
}
