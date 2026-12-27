import { useState } from "react";
import { formatDay, todayIso } from "../lib/dates.js";
import Badge from "./Badge.jsx";
import Icon from "./Icon.jsx";
import Meter from "./Meter.jsx";

const DIFFICULTIES = [
  ["EASY", "Easy"],
  ["MODERATE", "Moderate"],
  ["DIFFICULT", "Difficult"],
];

function TaskRow({ task, today, readOnly, onDone, onMissed, busy }) {
  const [open, setOpen] = useState(false);
  const [difficulty, setDifficulty] = useState(task.difficulty || "MODERATE");
  const [minutes, setMinutes] = useState(String(task.estimated_minutes || 40));
  const [note, setNote] = useState("");
  const pending = task.status === "PENDING";
  const late = pending && task.task_date < today;

  return (
    <li className="border-b border-line py-2.5 last:border-b-0">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1.5">
        <div className="min-w-0 flex-1 basis-[15rem]">
          <p className="text-[0.9rem] leading-snug">{task.activity}</p>
          <p className="mt-0.5 text-[0.72rem] text-faint">
            <span className="num">{task.subject_code}</span> {task.subject} ·{" "}
            {task.estimated_minutes} min
            {task.rescheduled_from
              ? ` · moved from ${formatDay(task.rescheduled_from)}`
              : ""}
            {task.check_in_note ? ` · ${task.check_in_note}` : ""}
          </p>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          {pending && !readOnly ? (
            <>
              <button
                type="button"
                className="btn btn-ghost px-2.5 py-1 text-[0.78rem]"
                onClick={() => setOpen((value) => !value)}
                disabled={busy}
                aria-expanded={open}
              >
                <Icon name="check" size={14} />
                Done
              </button>
              <button
                type="button"
                className="btn btn-quiet text-[0.78rem]"
                onClick={() => onMissed(task.id)}
                disabled={busy}
                title="Record that this did not happen"
              >
                Missed
              </button>
            </>
          ) : (
            <Badge value={task.status} label={task.status.toLowerCase()} />
          )}
          {late ? <span className="text-[0.7rem] text-faint">late</span> : null}
        </div>
      </div>

      {open && pending && !readOnly ? (
        <form
          className="mt-2 space-y-2 border-l-2 pl-3"
          style={{ borderColor: "var(--accent)" }}
          onSubmit={async (event) => {
            event.preventDefault();
            await onDone(task.id, {
              status: "DONE",
              difficulty,
              note: note.trim() || null,
              minutes_spent: minutes === "" ? null : Number(minutes),
            });
            setOpen(false);
            setNote("");
          }}
        >
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <div>
              <p className="eyebrow mb-1">How did it feel</p>
              <div className="segmented">
                {DIFFICULTIES.map(([value, label]) => (
                  <button
                    key={value}
                    type="button"
                    aria-pressed={difficulty === value}
                    onClick={() => setDifficulty(value)}
                    className="px-2.5"
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
            <label className="block">
              <span className="eyebrow mb-1">Minutes spent</span>
              <input
                className="input num w-[5.5rem] px-2 py-1 text-[0.85rem]"
                inputMode="numeric"
                value={minutes}
                onChange={(event) => setMinutes(event.target.value.replace(/[^0-9]/g, ""))}
              />
            </label>
            <label className="block min-w-0 flex-1 basis-[12rem]">
              <span className="eyebrow mb-1">Note for your mentor (optional)</span>
              <input
                className="input px-2 py-1 text-[0.85rem]"
                value={note}
                maxLength={400}
                onChange={(event) => setNote(event.target.value)}
                placeholder="What worked, what did not"
              />
            </label>
          </div>
          <div className="flex items-center gap-2">
            <button type="submit" className="btn btn-primary px-3 py-1.5 text-[0.8rem]" disabled={busy}>
              {busy ? "Saving..." : "Save check-in"}
            </button>
            <button
              type="button"
              className="btn btn-quiet text-[0.8rem]"
              onClick={() => setOpen(false)}
            >
              Cancel
            </button>
          </div>
        </form>
      ) : null}
    </li>
  );
}

export default function WeekView({
  week,
  readOnly = false,
  onDone,
  onMissed,
  onRecover,
  onBuild,
  busyTask = null,
  recovering = false,
  building = false,
  emptyHint = "No week has been planned yet.",
}) {
  if (!week) {
    return (
      <div className="space-y-3">
        <p className="text-sm text-soft">{emptyHint}</p>
        {onBuild ? (
          <div>
            <button type="button" className="btn btn-primary" onClick={onBuild} disabled={building}>
              <Icon name="plan" size={16} />
              {building ? "Building..." : "Build the week"}
            </button>
            <p className="mt-2 text-[0.72rem] text-faint">
              Reads the plan, the target and the marks on record, then writes one task per session.
            </p>
          </div>
        ) : null}
      </div>
    );
  }

  const today = todayIso();
  const total = week.counts.pending + week.counts.done + week.counts.missed + week.counts.recovered;
  const finished = week.counts.done + week.counts.recovered;

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_16rem] lg:gap-8">
      <div className="min-w-0">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h2 className="text-[1.3rem] leading-tight">
            {formatDay(week.week_start)} to {formatDay(week.week_end)}
          </h2>
          <div className="flex items-center gap-3">
            <Badge value={week.status} label={week.status.toLowerCase()} />
            <span className="text-[0.74rem] text-faint">revision {week.revision_no}</span>
          </div>
        </div>
        <p className="mt-1 text-[0.78rem] text-faint">{week.basis}</p>

        {total ? (
          <div className="mt-3 max-w-[26rem]">
            <Meter
              value={(finished / total) * 100}
              label={`${finished} of ${total} tasks checked in`}
              tone={finished === total ? "good" : "neutral"}
              size="thin"
            />
          </div>
        ) : null}

        {week.counts.missed > 0 && onRecover ? (
          <div
            className="mt-4 flex flex-wrap items-center justify-between gap-2 border-l-2 pl-3"
            style={{ borderColor: "var(--warn)" }}
          >
            <p className="text-[0.84rem]" style={{ color: "var(--warn)" }}>
              {week.counts.missed} missed. The rest of the week has room.
            </p>
            <button
              type="button"
              className="btn btn-ghost px-2.5 py-1 text-[0.78rem]"
              onClick={onRecover}
              disabled={recovering}
            >
              <Icon name="refresh" size={14} />
              {recovering ? "Moving..." : "Move them into the free days"}
            </button>
          </div>
        ) : null}

        <div className="mt-4 border-t border-line">
          {week.days.map((day) => {
            const isToday = day.date === today;
            const hasTasks = day.tasks.length > 0;
            if (!hasTasks && day.planned_minutes === 0) {
              return (
                <div
                  key={day.date}
                  className="flex items-baseline justify-between gap-3 border-b border-line py-2 text-[0.8rem] text-faint"
                >
                  <p>
                    {day.label} <span className="num">{formatDay(day.date)}</span>
                  </p>
                  <p>rest</p>
                </div>
              );
            }
            return (
              <section
                key={day.date}
                className="border-b border-line py-2.5"
                style={isToday ? { boxShadow: "inset 2px 0 0 var(--accent)", paddingLeft: "0.7rem" } : undefined}
              >
                <div className="flex items-baseline justify-between gap-3">
                  <p className="text-[0.88rem]">
                    {day.label} <span className="num text-[0.78rem] text-faint">{formatDay(day.date)}</span>
                    {isToday ? <span className="eyebrow ml-2 inline-block">today</span> : null}
                  </p>
                  <p className="num text-[0.74rem] text-faint">{day.planned_minutes} min</p>
                </div>
                <ul className="mt-1">
                  {day.tasks.map((task) => (
                    <TaskRow
                      key={task.id}
                      task={task}
                      today={today}
                      readOnly={readOnly}
                      onDone={onDone}
                      onMissed={onMissed}
                      busy={busyTask === task.id}
                    />
                  ))}
                  {day.tasks.length === 0 ? (
                    <li className="py-1 text-[0.8rem] text-faint">
                      {day.sessions.length
                        ? day.sessions.map((session) => session.focus_note).join(" · ")
                        : "No task for this day."}
                    </li>
                  ) : null}
                </ul>
              </section>
            );
          })}
        </div>
      </div>

      <aside className="min-w-0 space-y-4 border-t border-line pt-4 lg:border-l lg:border-t-0 lg:pl-6 lg:pt-0">
        <div>
          <p className="eyebrow">This week</p>
          <dl className="mt-1 space-y-1 text-[0.82rem]">
            <div className="flex justify-between gap-2">
              <dt className="text-soft">Sessions</dt>
              <dd className="num">{week.sessions}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-soft">Minutes</dt>
              <dd className="num">{week.total_minutes}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-soft">Done</dt>
              <dd className="num">{week.counts.done + week.counts.recovered}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-soft">Missed</dt>
              <dd className="num">{week.counts.missed}</dd>
            </div>
          </dl>
        </div>

        {week.by_subject?.length ? (
          <div>
            <p className="eyebrow">Time by subject</p>
            <ul className="mt-1 space-y-1 text-[0.8rem]">
              {week.by_subject.map((subject) => (
                <li key={subject.subject_code} className="flex items-baseline justify-between gap-2">
                  <span className="min-w-0 truncate text-soft">{subject.subject}</span>
                  <span className="num shrink-0 text-faint">
                    {subject.sessions} · {subject.minutes}m
                  </span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {week.plan_version ? (
          <p className="text-[0.72rem] text-faint">
            Sessions follow plan version {week.plan_version}.
          </p>
        ) : null}
      </aside>
    </div>
  );
}
