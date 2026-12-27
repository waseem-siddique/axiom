import { useState } from "react";
import Badge from "./Badge.jsx";

function toneFor(course) {
  if (!course.has_data) return "neutral";
  if (!course.is_pass) return "danger";
  if (course.percent < 60) return "warn";
  return "good";
}

// The column headings, printed once above the register.
export function CourseRowHeader() {
  return (
    <div className="hidden items-baseline gap-4 border-b border-line pb-1 sm:flex">
      <p className="eyebrow flex-1 basis-[15rem]">Subject</p>
      <p className="eyebrow w-[3.6rem] text-right">CIE</p>
      <p className="eyebrow w-[3.6rem] text-right">SEE</p>
      <p className="eyebrow w-[3.4rem] text-right">Total</p>
      <p className="eyebrow w-[2.6rem] text-right">Grade</p>
      <p className="eyebrow w-[6.4rem]">Status</p>
      <p className="eyebrow w-[2.8rem] text-right">Split</p>
    </div>
  );
}

// One subject as a line in the register, not a boxed card: the marks are the
// point, and eight boxes push the numbers apart.
export default function CourseCard({ course, showAttendance = true }) {
  const [open, setOpen] = useState(false);
  const components = course.components || [];
  const tone = toneFor(course);
  const color =
    tone === "danger"
      ? "var(--danger)"
      : tone === "warn"
        ? "var(--warn)"
        : tone === "good"
          ? "var(--good)"
          : "var(--ink-faint)";

  return (
    <article className="min-w-0">
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1 py-2.5">
        <div className="min-w-0 flex-1 basis-[15rem]">
          <p className="flex flex-wrap items-baseline gap-x-2">
            <span className="num text-[0.7rem] text-faint">{course.subject_code}</span>
            <span className="text-[0.94rem] leading-snug">{course.subject_name}</span>
          </p>
          <p className="mt-0.5 text-[0.72rem] text-faint">
            {course.course_type.toLowerCase()} · sem {course.semester}
            {course.credits ? ` · ${course.credits} credits` : ""}
            {showAttendance && course.attendance_percent != null
              ? ` · attendance ${course.attendance_percent.toFixed(0)}%`
              : ""}
          </p>
        </div>

        <p className="num hidden w-[3.6rem] text-right text-[0.82rem] sm:block">
          {course.has_data ? `${course.cie_marks.toFixed(0)}/${course.cie_max.toFixed(0)}` : "-"}
        </p>
        <p className="num hidden w-[3.6rem] text-right text-[0.82rem] sm:block">
          {course.has_data && course.see_max
            ? `${course.see_marks.toFixed(0)}/${course.see_max.toFixed(0)}`
            : course.see_max
              ? "-"
              : "none"}
        </p>
        <p className="num w-[3.4rem] text-right text-[0.92rem]" style={{ color }}>
          {course.has_data ? `${course.percent.toFixed(0)}%` : "-"}
        </p>
        <p className="num w-[2.6rem] text-right text-[0.92rem]">
          {course.has_data ? course.grade : "-"}
        </p>
        <p className="w-[6.4rem]">
          {course.has_data ? (
            <Badge value={course.is_pass ? "PASS" : "FAIL"} label={course.is_pass ? "Pass" : "Below pass"} />
          ) : (
            <Badge value="PENDING" label="No marks" />
          )}
        </p>
        <p className="w-[2.8rem] text-right">
          {components.length ? (
            <button
              type="button"
              className="btn btn-quiet px-2.5 py-0.5 text-[0.72rem]"
              aria-expanded={open}
              onClick={() => setOpen((value) => !value)}
            >
              {open ? "Hide" : "Split"}
            </button>
          ) : null}
        </p>
      </div>

      {course.has_data && course.remarks?.length ? (
        <ul className="mb-2 space-y-0.5 text-[0.78rem]" style={{ color: "var(--danger)" }}>
          {course.remarks.map((remark) => (
            <li key={remark}>{remark}</li>
          ))}
        </ul>
      ) : null}

      {/* A subject nobody has entered marks for is not a failed subject. Saying
          "0/30 is below the requirement" before the first import reads as a
          result, which it is not. */}
      {!course.has_data ? (
        <p className="mb-2 text-[0.78rem] text-faint">
          No marks have been entered for this subject yet, so there is nothing to judge.
        </p>
      ) : null}

      {open ? (
        <div className="mb-3 overflow-x-auto">
          <table className="w-full min-w-[20rem] border-collapse text-left text-[0.8rem]">
            <thead>
              <tr className="border-b border-line">
                <th className="table-head py-1.5">Component</th>
                <th className="table-head py-1.5 text-right">Marks</th>
                <th className="table-head py-1.5 text-right">Counts</th>
              </tr>
            </thead>
            <tbody>
              {components.map((component) => (
                <tr key={component.code} className="border-b border-line/60 last:border-0">
                  <td className="py-1.5 pr-2">
                    <span className="text-ink">{component.name}</span>
                    <span className="ml-1 text-[0.68rem] uppercase tracking-[0.06em] text-faint">
                      {component.category}
                    </span>
                  </td>
                  <td className="num py-1.5 text-right">
                    {component.recorded
                      ? `${component.marks.toFixed(0)}/${component.max_marks.toFixed(0)}`
                      : "not entered"}
                  </td>
                  <td className="num py-1.5 text-right text-soft">{component.weight.toFixed(0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </article>
  );
}
