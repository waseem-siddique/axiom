import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api.js";
import { useScrollRestore } from "../lib/uiState.js";
import Badge from "../components/Badge.jsx";
import CourseCard, { CourseRowHeader } from "../components/CourseCard.jsx";
import { CountUp, Reveal } from "../components/Motion.jsx";
import { bandLabel } from "../lib/bands.js";

export default function StudentDashboard() {
  const [data, setData] = useState(null);
  const [plan, setPlan] = useState(null);
  const [error, setError] = useState("");
  useScrollRestore("student");

  useEffect(() => {
    let cancelled = false;
    Promise.all([api.studentDashboard(), api.studentPlan().catch(() => null)])
      .then(([dashboard, studentPlan]) => {
        if (cancelled) return;
        setData(dashboard);
        setPlan(studentPlan);
      })
      .catch((problem) => !cancelled && setError(problem.message));
    return () => {
      cancelled = true;
    };
  }, []);

  if (error) return <p className="card card-pad text-sm" style={{ color: "var(--danger)" }}>{error}</p>;
  if (!data) return <p className="text-sm text-faint">Loading your term...</p>;

  const attention = data.attention;
  const scored = data.courses.filter((course) => course.has_data);
  const average = scored.length
    ? scored.reduce((total, course) => total + course.percent, 0) / scored.length
    : null;
  const attendanceValues = scored
    .map((course) => course.attendance_percent)
    .filter((value) => value != null);
  const attendance = attendanceValues.length
    ? attendanceValues.reduce((total, value) => total + value, 0) / attendanceValues.length
    : null;
  const topPriority = plan?.priorities?.[0] || null;

  return (
    <div className="space-y-7">
      <header className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
        <div className="min-w-0">
          <h2 className="text-[1.5rem] leading-tight">{data.student.full_name}</h2>
          <p className="mt-1 text-[0.85rem] text-soft">
            <span className="num">{data.student.roll_number}</span> · semester {data.student.semester} ·{" "}
            {data.student.programme}
          </p>
          <p className="text-[0.76rem] text-faint">
            {data.term || "No current term"}
            {data.student.mentor_name ? ` · mentor ${data.student.mentor_name}` : ""}
          </p>
        </div>
        {attention ? (
          <div className="text-right">
            <p className="eyebrow">Standing</p>
            <p className="mt-0.5 flex items-center justify-end gap-2">
              <Badge value={attention.level} label={bandLabel(attention.level)} />
            </p>
            <p className="mt-0.5 text-[0.72rem] text-faint">
              {attention.level === "INSUFFICIENT_DATA" ? (
                "not enough evidence yet"
              ) : (
                <>risk <span className="num">{Math.max(0, 100 - attention.score).toFixed(0)}</span>/100</>
              )}
            </p>
          </div>
        ) : null}
      </header>

      <section className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-3 lg:grid-cols-5">
        <Reveal delay={0.02} className="stat">
          <p className="eyebrow">Average</p>
          <p className="stat-value">
            {average != null ? <CountUp to={average} suffix="%" /> : "-"}
          </p>
          <p className="text-[0.7rem] text-faint">across {scored.length} subjects</p>
        </Reveal>
        <Reveal delay={0.06} className="stat">
          <p className="eyebrow">Target</p>
          <p className="stat-value">
            {data.target_percentage ? <CountUp to={data.target_percentage} suffix="%" /> : "-"}
          </p>
          <p className="text-[0.7rem] text-faint">
            {average != null && data.target_percentage
              ? `${Math.max(0, data.target_percentage - average).toFixed(0)} points to go`
              : "set with your mentor"}
          </p>
        </Reveal>
        <Reveal delay={0.1} className="stat">
          <p className="eyebrow">Attendance</p>
          <p className="stat-value">
            {attendance != null ? <CountUp to={attendance} suffix="%" /> : "-"}
          </p>
          <p className="text-[0.7rem] text-faint">average, all subjects</p>
        </Reveal>
        <Reveal delay={0.14} className="stat">
          <p className="eyebrow">Below pass</p>
          <p className="stat-value">
            <CountUp to={scored.filter((course) => !course.is_pass).length} />
          </p>
          <p className="text-[0.7rem] text-faint">of {scored.length} with marks</p>
        </Reveal>
        <Reveal delay={0.18} className="stat">
          <p className="eyebrow">Tasks open</p>
          <p className="stat-value">
            <CountUp to={data.task_summary.pending} />
          </p>
          <p className="text-[0.7rem] text-faint">{data.task_summary.missed} missed</p>
        </Reveal>
      </section>

      {attention?.reasons?.length ? (
        <section className="grid gap-4 border-t border-line pt-4 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-start">
          <div className="min-w-0">
            <p className="eyebrow">What the analysis says</p>
            <ul className="mt-1.5 space-y-1 text-[0.87rem] text-soft">
              {attention.reasons.slice(0, 3).map((reason) => (
                <li key={reason} className="flex gap-2">
                  <span
                    aria-hidden="true"
                    className="mt-[0.5rem] h-[4px] w-[4px] shrink-0 rounded-full"
                    style={{ background: "var(--ink-faint)" }}
                  />
                  <span>{reason}</span>
                </li>
              ))}
            </ul>
          </div>
          <Link to="/student/plan" className="link-quiet shrink-0 text-[0.82rem]">
            Full analysis and plan
          </Link>
        </section>
      ) : null}

      <section>
        <div className="flex items-baseline justify-between gap-3 border-b border-line pb-1.5">
          <h2 className="text-[1.1rem]">Subjects this semester</h2>
          <p className="hidden text-[0.74rem] text-faint sm:block">
            CIE and SEE from the R23 assessment pattern
          </p>
        </div>
        <Reveal delay={0.2} inView>
          <CourseRowHeader />
        </Reveal>
        <Reveal delay={0.24} inView>
          <div className="divide-y divide-line">
            {data.courses.map((course) => (
              <CourseCard key={course.subject_code} course={course} />
            ))}
          </div>
        </Reveal>
        {data.courses.length === 0 ? (
          <p className="py-3 text-sm text-faint">
            No subjects are set up for semester {data.student.semester} yet.
          </p>
        ) : null}
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <div>
          <div className="flex items-baseline justify-between gap-3 border-b border-line pb-1.5">
            <h2 className="text-[1.1rem]">This week's plan</h2>
            <Link to="/student/plan" className="link-quiet text-[0.78rem]">
              Open
            </Link>
          </div>
          {plan ? (
            <div className="pt-3">
              <p className="text-[0.8rem] text-faint">
                Version {plan.version} · {plan.priorities.length} priorit
                {plan.priorities.length === 1 ? "y" : "ies"} ·{" "}
                {plan.engine === "llm" ? plan.model_name : "rules engine"}
              </p>
              {topPriority ? (
                <>
                  <p className="mt-1.5 text-[0.95rem]">{topPriority.subject}</p>
                  <p className="mt-0.5 text-[0.83rem] text-soft">{topPriority.reason}</p>
                  <ul className="mt-2 space-y-1">
                    {topPriority.recommended_actions.slice(0, 2).map((action) => (
                      <li key={action} className="flex gap-2 text-[0.83rem]">
                        <span
                          aria-hidden="true"
                          className="mt-[0.42rem] h-[7px] w-[7px] shrink-0 rounded-[1px] border"
                          style={{ borderColor: "var(--line-strong)" }}
                        />
                        <span>{action}</span>
                      </li>
                    ))}
                  </ul>
                </>
              ) : (
                <p className="mt-1.5 text-[0.86rem] text-soft">{plan.explanation}</p>
              )}
            </div>
          ) : (
            <p className="pt-3 text-sm text-faint">
              No plan for this term yet. Your mentor generates it after the marks are in.
            </p>
          )}
        </div>

        <div>
          <div className="flex items-baseline justify-between gap-3 border-b border-line pb-1.5">
            <h2 className="text-[1.1rem]">Today</h2>
            <div className="flex items-baseline gap-3">
              <p className="text-[0.74rem] text-faint">
                {data.task_summary.pending} open · {data.task_summary.done} done
              </p>
              <Link to="/student/tasks" className="link-quiet text-[0.78rem]">
                Check in
              </Link>
            </div>
          </div>
          {data.today_tasks.length === 0 ? (
            <p className="pt-3 text-sm text-faint">
              Nothing scheduled. Your next tasks appear here.
            </p>
          ) : (
            <ul className="divide-y divide-line">
              {data.today_tasks.map((task) => (
                <li key={task.id} className="flex flex-wrap items-baseline justify-between gap-2 py-2">
                  <div className="min-w-0">
                    <p className="text-[0.88rem]">{task.activity}</p>
                    <p className="text-[0.74rem] text-faint">
                      {task.subject} · {task.estimated_minutes} min
                    </p>
                  </div>
                  <Badge value={task.status} label={task.status.toLowerCase()} />
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

    </div>
  );
}
