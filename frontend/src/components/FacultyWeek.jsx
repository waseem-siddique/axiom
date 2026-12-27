import GapView from "./GapView.jsx";
import Icon from "./Icon.jsx";
import WeekView from "./WeekView.jsx";

// The mentor's view of a student's week: the target and the gap, then the week
// as the student sees it, read-only, with the option to plan it again.
//
// The data arrives from the page, which already loads the student's panel in one
// pass. Nothing here fetches, so switching tabs or resizing never restarts a
// request or flashes a spinner.
export default function FacultyWeek({ target, week, progress, onBuild, building = false, error = "" }) {
  return (
    <div className="space-y-6">
      {error ? (
        <p className="text-sm" style={{ color: "var(--danger)" }}>
          {error}
        </p>
      ) : null}

      {progress ? (
        <div className="grid grid-cols-2 gap-x-5 gap-y-3 sm:grid-cols-4">
          <div className="stat">
            <p className="eyebrow">Checked in</p>
            <p className="stat-value">
              {progress.completion_rate != null ? `${progress.completion_rate.toFixed(0)}%` : "-"}
            </p>
          </div>
          <div className="stat">
            <p className="eyebrow">Done this week</p>
            <p className="stat-value">
              {progress.week.done}/{progress.week.tasks}
            </p>
          </div>
          <div className="stat">
            <p className="eyebrow">Missed</p>
            <p className="stat-value">{progress.counts.missed}</p>
          </div>
          <div className="stat">
            <p className="eyebrow">Streak</p>
            <p className="stat-value">{progress.streak_days}</p>
          </div>
        </div>
      ) : null}

      <div>
        <div className="flex items-baseline justify-between gap-3 border-b border-line pb-1.5">
          <h3 className="text-[1.02rem]">Target and gap</h3>
        </div>
        <div className="pt-3">
          <GapView target={target} compact />
        </div>
      </div>

      <div>
        <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-line pb-1.5">
          <h3 className="text-[1.02rem]">The week</h3>
          <button
            type="button"
            className="btn btn-ghost px-2.5 py-1 text-[0.76rem]"
            onClick={onBuild}
            disabled={building}
            title="Re-plan the week. Checked-in tasks stay; open ones are replaced."
          >
            <Icon name="refresh" size={14} />
            {building ? "Planning..." : week ? "Re-plan the week" : "Plan the week"}
          </button>
        </div>
        <div className="pt-3">
          <WeekView
            week={week}
            readOnly
            emptyHint="No week has been planned for this student yet."
          />
        </div>
      </div>
    </div>
  );
}
