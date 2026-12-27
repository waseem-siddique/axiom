import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAxiom } from "../context/AxiomContext.jsx";
import { useFeedback } from "../context/FeedbackContext.jsx";
import { api } from "../lib/api.js";
import { formatLongDay, shiftDays, todayIso } from "../lib/dates.js";
import { useScrollRestore } from "../lib/uiState.js";
import Badge from "../components/Badge.jsx";
import Icon from "../components/Icon.jsx";
import Meter from "../components/Meter.jsx";
import WeekView from "../components/WeekView.jsx";

export default function TasksPage() {
  const [weekStart, setWeekStart] = useState(null);
  const [week, setWeek] = useState(null);
  const [progress, setProgress] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busyTask, setBusyTask] = useState(null);
  const [recovering, setRecovering] = useState(false);
  const [building, setBuilding] = useState(false);
  const { runAiOperation, isAiBusy } = useAxiom();
  const { toast } = useFeedback();
  useScrollRestore("student-tasks");

  const load = useCallback(async (start) => {
    setLoading(true);
    try {
      const [weekPayload, progressPayload, historyPayload] = await Promise.all([
        api.studentWeek(start),
        api.studentProgress(),
        api.studentTasksHistory(12),
      ]);
      setWeek(weekPayload);
      setProgress(progressPayload);
      setHistory(historyPayload || []);
      setError("");
    } catch (problem) {
      setError(problem.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load(weekStart);
  }, [weekStart, load]);

  async function checkIn(taskId, payload) {
    setBusyTask(taskId);
    setNotice("");
    try {
      await api.checkInTask(taskId, payload);
      await load(weekStart);
      if (payload.status === "DONE") setNotice("Checked in. The record keeps the difficulty and the time.");
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusyTask(null);
    }
  }

  async function markMissed(taskId) {
    setBusyTask(taskId);
    setNotice("");
    try {
      await api.checkInTask(taskId, { status: "MISSED" });
      await load(weekStart);
      setNotice("Marked missed. The free days are still there if you want to move it.");
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusyTask(null);
    }
  }

  async function recover() {
    setRecovering(true);
    setNotice("");
    try {
      const result = await api.recoverTasks(week?.week_start || null);
      await load(weekStart);
      const moved = result.moved?.length || 0;
      const unplaced = result.unplaced?.length || 0;
      setNotice(
        moved
          ? `${moved} task${moved === 1 ? "" : "s"} moved into the free days.`
          : "Nothing could be moved: the rest of the week has no room.",
      );
      if (unplaced) {
        setNotice((current) => `${current} ${unplaced} stayed missed: ${result.unplaced[0].reason}`);
      }
    } catch (problem) {
      setError(problem.message);
    } finally {
      setRecovering(false);
    }
  }

  async function build() {
    setBuilding(true);
    setNotice("");
    try {
      await runAiOperation({
        title: week ? "Re-planning your study week" : "Building your study week",
        subtitle: "Allocating study sessions",
        execute: async (opId) => api.buildWeek(weekStart, opId),
        summarize: () => "Study week updated with one task per session.",
      });
      await load(weekStart);
      setNotice("The week is planned. Each session is one task.");
      toast.success("Study week planned.");
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBuilding(false);
    }
  }

  const currentWeek = week ? week.week_start : null;
  const today = todayIso();

  return (
    <div className="space-y-8">
      <header className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
        <div className="min-w-0">
          <p className="eyebrow">Daily tasks</p>
          <h2 className="mt-1 text-[1.5rem] leading-tight">This week</h2>
          <p className="mt-1 max-w-[62ch] text-[0.85rem] text-soft">
            One task per study session. Tick it off when it is done, or mark it missed and move it
            into a day that still has room.
          </p>
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            className="btn btn-quiet"
            onClick={() => setWeekStart(shiftDays(currentWeek || today, -7))}
            aria-label="Previous week"
          >
            <Icon name="chevron" className="rotate-180" />
          </button>
          <button type="button" className="btn btn-quiet text-[0.8rem]" onClick={() => setWeekStart(null)}>
            This week
          </button>
          <button
            type="button"
            className="btn btn-quiet"
            onClick={() => setWeekStart(shiftDays(currentWeek || today, 7))}
            aria-label="Next week"
          >
            <Icon name="chevron" />
          </button>
        </div>
      </header>

      {progress ? (
        <section className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-3 lg:grid-cols-5">
          <div className="stat">
            <p className="eyebrow">Checked in</p>
            <p className="stat-value">
              {progress.completion_rate != null ? `${progress.completion_rate.toFixed(0)}%` : "-"}
            </p>
            <p className="text-[0.7rem] text-faint">of the tasks that were due</p>
          </div>
          <div className="stat">
            <p className="eyebrow">Done this week</p>
            <p className="stat-value">{progress.week.done}</p>
            <p className="text-[0.7rem] text-faint">of {progress.week.tasks} planned</p>
          </div>
          <div className="stat">
            <p className="eyebrow">Minutes</p>
            <p className="stat-value">{progress.week.completed_minutes}</p>
            <p className="text-[0.7rem] text-faint">of {progress.week.planned_minutes} planned</p>
          </div>
          <div className="stat">
            <p className="eyebrow">Missed</p>
            <p className="stat-value">{progress.counts.missed}</p>
            <p className="text-[0.7rem] text-faint">all time</p>
          </div>
          <div className="stat">
            <p className="eyebrow">Streak</p>
            <p className="stat-value">{progress.streak_days}</p>
            <p className="text-[0.7rem] text-faint">
              day{progress.streak_days === 1 ? "" : "s"} with everything done
            </p>
          </div>
        </section>
      ) : null}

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

      <section>
        {loading && !week ? (
          <p className="text-sm text-faint">Reading your week...</p>
        ) : (
          <WeekView
            week={week}
            onDone={checkIn}
            onMissed={markMissed}
            onRecover={recover}
            onBuild={build}
            busyTask={busyTask}
            recovering={recovering}
            building={building || isAiBusy}
            emptyHint="No week is planned yet. Building one reads your plan and target and writes a task per session."
          />
        )}

        {week ? (
          <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-line pt-3">
            <button
              type="button"
              className="btn btn-ghost px-2.5 py-1 text-[0.78rem]"
              onClick={build}
              disabled={building || isAiBusy}
              title="Re-plan this week. Checked-in tasks stay; open ones are replaced."
            >
              <Icon name="refresh" size={14} />
              {building ? "Re-planning..." : "Re-plan this week"}
            </button>
            <Link to="/student/target" className="link-quiet text-[0.8rem]">
              Change the target
            </Link>
            <Link to="/student/plan" className="link-quiet text-[0.8rem]">
              See the plan behind it
            </Link>
          </div>
        ) : null}
      </section>

      {progress?.per_subject?.length ? (
        <section>
          <div className="flex items-baseline justify-between gap-3 border-b border-line pb-1.5">
            <h2 className="text-[1.1rem]">Progress by subject</h2>
            <p className="text-[0.74rem] text-faint">this week</p>
          </div>
          <ul className="divide-y divide-line">
            {progress.per_subject.map((row) => (
              <li key={row.subject_code} className="flex items-center gap-4 py-2">
                <p className="min-w-0 flex-1 truncate text-[0.86rem]">
                  <span className="num text-[0.7rem] text-faint">{row.subject_code}</span> {row.subject}
                </p>
                <div className="w-[7rem] shrink-0">
                  <Meter
                    value={row.total ? (row.done / row.total) * 100 : 0}
                    label={`${row.done}/${row.total}`}
                    size="thin"
                    tone={row.done === row.total ? "good" : "neutral"}
                  />
                </div>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section>
        <div className="flex items-baseline justify-between gap-3 border-b border-line pb-1.5">
          <h2 className="text-[1.1rem]">Recent check-ins</h2>
          <p className="text-[0.74rem] text-faint">every change is kept</p>
        </div>
        {history.length === 0 ? (
          <p className="py-3 text-sm text-faint">Nothing checked in yet.</p>
        ) : (
          <ul className="divide-y divide-line">
            {history.map((item) => (
              <li key={item.id} className="py-2">
                <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                  <p className="min-w-0 flex-1 basis-[16rem] text-[0.86rem]">{item.activity}</p>
                  <Badge value={item.status} label={item.status.toLowerCase()} />
                </div>
                <p className="text-[0.72rem] text-faint">
                  {item.subject_code} {item.subject} · {formatLongDay(item.task_date)}
                  {item.difficulty ? ` · felt ${item.difficulty.toLowerCase()}` : ""}
                  {item.minutes_spent ? ` · ${item.minutes_spent} min` : ""}
                  {item.note ? ` · ${item.note}` : ""}
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
