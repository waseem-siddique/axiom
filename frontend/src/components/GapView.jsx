import Meter from "./Meter.jsx";

// The target and the distance to it, in the same register as the rest of the
// app: the statement first, then the arithmetic, then the subjects that could
// produce the points.
export default function GapView({ target, compact = false }) {
  if (!target) return <p className="text-sm text-faint">No target for this term yet.</p>;

  const gap = target.gap_points;
  const reached = gap != null && gap === 0;

  return (
    <div className="space-y-5">
      <div className="grid gap-x-6 gap-y-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="stat">
          <p className="eyebrow">Average now</p>
          <p className="stat-value">
            {target.current_percent != null ? `${target.current_percent.toFixed(1)}%` : "-"}
          </p>
          <p className="text-[0.7rem] text-faint">
            {target.grade_now ? `grade ${target.grade_now}` : "no marks yet"}
          </p>
        </div>
        <div className="stat">
          <p className="eyebrow">Target</p>
          <p className="stat-value">{target.target_percentage.toFixed(0)}%</p>
          <p className="text-[0.7rem] text-faint">
            {target.grade_at_target ? `grade ${target.grade_at_target}` : ""}
            {target.target_gpa != null ? ` · ${target.target_gpa.toFixed(1)} GPA` : ""}
          </p>
        </div>
        <div className="stat">
          <p className="eyebrow">Gap</p>
          <p
            className="stat-value"
            style={{ color: reached ? "var(--good)" : gap != null ? "var(--warn)" : undefined }}
          >
            {gap != null ? `${gap.toFixed(1)}` : "-"}
          </p>
          <p className="text-[0.7rem] text-faint">
            {gap != null ? (reached ? "points above target" : "points short") : "measured after marks"}
          </p>
        </div>
        <div className="stat">
          <p className="eyebrow">GPA now</p>
          <p className="stat-value">{target.current_gpa != null ? target.current_gpa.toFixed(2) : "-"}</p>
          <p className="text-[0.7rem] text-faint">credit-weighted, from the grade bands</p>
        </div>
      </div>

      {target.current_percent != null ? (
        <div className="max-w-[34rem]">
          <Meter
            value={target.current_percent}
            label={`${target.current_percent.toFixed(1)}% of the ${target.target_percentage.toFixed(0)}% target`}
            tone={reached ? "good" : "warn"}
            size="thin"
          />
        </div>
      ) : null}

      <p className="max-w-[70ch] text-[0.9rem] leading-relaxed text-soft">{target.statement}</p>

      {target.blockers?.length ? (
        <ul className="space-y-1 border-l-2 pl-3 text-[0.83rem]" style={{ borderColor: "var(--warn)", color: "var(--warn)" }}>
          {target.blockers.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      ) : null}

      {!compact && target.routes?.length ? (
        <div>
          <div className="hidden items-baseline gap-3 border-b border-line pb-1 sm:flex">
            <p className="eyebrow flex-1 basis-[13rem]">Subject</p>
            <p className="eyebrow w-[3.4rem] text-right">Credits</p>
            <p className="eyebrow w-[3.6rem] text-right">Now</p>
            <p className="eyebrow w-[4.6rem] text-right">Room</p>
            <p className="eyebrow w-[6.6rem] text-right">Alone needs</p>
          </div>
          <ul className="divide-y divide-line">
            {target.routes.map((route) => (
              <li key={route.subject_code} className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5 py-2">
                <p className="min-w-0 flex-1 basis-[13rem] text-[0.87rem]">
                  <span className="num text-[0.7rem] text-faint">{route.subject_code}</span>{" "}
                  {route.subject_name}
                  {route.attendance_blocked ? (
                    <span className="ml-2 text-[0.7rem]" style={{ color: "var(--warn)" }}>
                      attendance short
                    </span>
                  ) : null}
                </p>
                <p className="num hidden w-[3.4rem] text-right text-[0.8rem] sm:block">
                  {route.credits.toFixed(0)}
                </p>
                <p className="num w-[3.6rem] text-right text-[0.8rem]">{route.percent.toFixed(0)}%</p>
                <p className="num hidden w-[4.6rem] text-right text-[0.8rem] sm:block">
                  {route.room_points.toFixed(0)}
                </p>
                <p
                  className="num hidden w-[6.6rem] text-right text-[0.8rem] sm:block"
                  style={{
                    color:
                      route.points_needed_alone > 100 - route.percent ? "var(--danger)" : "var(--ink-soft)",
                  }}
                >
                  {route.points_needed_alone.toFixed(1)} pts
                </p>
              </li>
            ))}
          </ul>
          <p className="mt-1.5 text-[0.72rem] text-faint">
            Room is the credit-weighted points still available in that subject. &quot;Alone needs&quot;
            is what one subject would have to gain by itself to close the whole gap; anything above
            the room left is impossible, which is why the week spreads the work.
          </p>
        </div>
      ) : null}
    </div>
  );
}
