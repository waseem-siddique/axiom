import { useState } from "react";
import Drawer from "../Drawer.jsx";
import SegmentedTabs from "../SegmentedTabs.jsx";
import SyllabusSetupPanel from "./SyllabusSetupPanel.jsx";

export default function SyllabusDrawer({
  open,
  onClose,
  classroom,
  units = [],
  faculty = false,
  onToggleCoverage,
  busy = false,
  aiBusy = false,
  setupProps,
}) {
  const [view, setView] = useState("map");
  const [activeUnitNo, setActiveUnitNo] = useState(1);

  const syllabusUnits = units.filter((u) => u.kind === "UNIT");
  const activeUnit = syllabusUnits.find((u) => u.unit_no === activeUnitNo) || syllabusUnits[0];
  const unitTopics = units.filter(
    (t) => t.kind === "TOPIC" && t.unit_no === (activeUnit?.unit_no ?? activeUnitNo),
  );

  return (
    <Drawer
      open={open}
      onClose={onClose}
      title={`${classroom?.subject_code || "Subject"} · Syllabus`}
    >
      <div className="space-y-4">
        {faculty ? (
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-3">
            <SegmentedTabs
              ariaLabel="Syllabus drawer view"
              value={view}
              onChange={setView}
              items={[
                { value: "map", label: `Topic map (${syllabusUnits.length} units)` },
                { value: "replace", label: "Re-scan / Replace" },
              ]}
            />
          </div>
        ) : null}

        {view === "replace" && faculty ? (
          <SyllabusSetupPanel {...setupProps} compact />
        ) : syllabusUnits.length ? (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-1.5">
              {syllabusUnits.map((unit) => (
                <button
                  key={unit.id}
                  type="button"
                  onClick={() => setActiveUnitNo(unit.unit_no)}
                  className={`chip ${
                    (activeUnit?.unit_no ?? activeUnitNo) === unit.unit_no ? "chip-active" : ""
                  }`}
                >
                  Unit {unit.unit_no}
                </button>
              ))}
            </div>

            {activeUnit ? (
              <div className="space-y-3 rounded-xl border border-line bg-surface p-4">
                <div className="flex flex-wrap items-start justify-between gap-2 border-b border-line pb-2.5">
                  <div>
                    <p className="eyebrow">Unit {activeUnit.unit_no}</p>
                    <h3 className="text-base font-semibold">{activeUnit.title}</h3>
                    <p className="mt-0.5 text-[0.72rem] text-faint">
                      {unitTopics.filter((t) => t.has_notes).length}/{unitTopics.length} topics have
                      uploaded study notes
                    </p>
                  </div>
                  {faculty ? (
                    <label className="flex cursor-pointer items-center gap-2 rounded-pill border border-line bg-paper px-3 py-1 text-xs font-medium text-ink">
                      <input
                        type="checkbox"
                        checked={activeUnit.coverage_status === "COVERED"}
                        onChange={(event) => onToggleCoverage(activeUnit, event.target.checked)}
                        disabled={busy || aiBusy}
                      />
                      <span>Unit covered</span>
                    </label>
                  ) : null}
                </div>

                {activeUnit.content ? (
                  <p className="text-xs leading-relaxed text-soft">{activeUnit.content}</p>
                ) : null}

                <ul className="space-y-1.5">
                  {unitTopics.map((topic) => (
                    <li
                      key={topic.id}
                      className="flex items-center justify-between gap-3 rounded-lg border border-line bg-paper px-3 py-2 text-sm"
                    >
                      <span className="min-w-0 flex-1">{topic.title}</span>
                      {topic.has_notes ? (
                        <span
                          className="shrink-0 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[0.68rem] font-medium text-emerald-700 dark:text-emerald-300"
                          title={
                            topic.note_titles?.length
                              ? `Notes ready: ${topic.note_titles.join(", ")}`
                              : "Uploaded study notes matched to this topic"
                          }
                        >
                          Notes ({topic.note_count || 1})
                        </span>
                      ) : (
                        <span
                          className="shrink-0 rounded-full border border-line bg-surface px-2 py-0.5 text-[0.68rem] text-faint"
                          title="No notes found for this topic yet."
                        >
                          No notes
                        </span>
                      )}
                      {faculty ? (
                        <label className="flex shrink-0 cursor-pointer items-center gap-1.5 text-xs text-soft">
                          <input
                            type="checkbox"
                            checked={topic.coverage_status === "COVERED"}
                            onChange={(event) => onToggleCoverage(topic, event.target.checked)}
                            disabled={busy || aiBusy}
                          />
                          <span>Covered</span>
                        </label>
                      ) : (
                        <span className="text-[0.7rem] uppercase tracking-[0.06em] text-faint">
                          {topic.coverage_status === "COVERED" ? "Covered" : "Upcoming"}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </div>
        ) : (
          <p className="text-sm text-soft">No syllabus units have been registered yet.</p>
        )}
      </div>
    </Drawer>
  );
}
