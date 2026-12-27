import { useState } from "react";
import Icon from "../Icon.jsx";

export default function SyllabusSetupPanel({
  classroom,
  syllabusResources,
  selectedSyllabusResourceId,
  onSelectSyllabusResourceId,
  syllabusFile,
  onSelectSyllabusFile,
  onReadExisting,
  onScanFile,
  syllabusOutline,
  onUpdateUnit,
  onUpdateTopic,
  onChangeTopics,
  replaceSyllabus,
  onToggleReplace,
  hasExistingUnits,
  onRegister,
  onDiscard,
  busy,
  aiBusy,
  compact = false,
}) {
  const [activeUnitNo, setActiveUnitNo] = useState(1);
  const currentUnitIndex = Math.max(
    0,
    (syllabusOutline?.units || []).findIndex((u) => u.unit_no === activeUnitNo),
  );
  const activeUnit = syllabusOutline?.units?.[currentUnitIndex] || syllabusOutline?.units?.[0] || null;

  return (
    <div className={compact ? "space-y-4" : "card card-pad space-y-5"}>
      {!compact ? (
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-4">
          <div className="min-w-0">
            <span className="inline-flex items-center gap-1.5 rounded-pill border border-accent/30 bg-accent-soft px-2.5 py-0.5 text-[0.7rem] font-semibold uppercase tracking-[0.08em] text-accent">
              Step 1 · Required setup
            </span>
            <h3 className="mt-2 text-[1.35rem] leading-tight">
              {syllabusOutline
                ? "Review and approve your subject syllabus"
                : "Upload and process your subject syllabus"}
            </h3>
            <p className="mt-1 max-w-[66ch] text-sm text-soft">
              {syllabusOutline
                ? "AXIOM extracted these 5 units and topics from your syllabus page(s). Review or edit the headings, or upload another syllabus PDF. Approving saves only the topic structure—quizzes and classwork will use your uploaded notes."
                : "AXIOM reads only the selected subject\u2019s pages from your syllabus PDF to set up the 5-unit structure. Once approved, this setup step disappears and your classroom features unlock."}
            </p>
          </div>
          <div className="rounded-lg border border-line bg-paper px-3 py-2 text-xs text-soft">
            <p className="font-semibold text-ink">{classroom.subject_code}</p>
            <p className="mt-0.5">{classroom.subject_name}</p>
          </div>
        </div>
      ) : null}

      {!syllabusOutline ? (
        <div className="grid gap-4 lg:grid-cols-2">
          {syllabusResources.length ? (
            <div className="rounded-xl border border-line bg-paper p-4 space-y-3">
              <div>
                <p className="eyebrow">Already uploaded</p>
                <p className="mt-1 text-sm font-medium text-ink">
                  Process the syllabus PDF already attached to this classroom
                </p>
              </div>
              {syllabusResources.length > 1 ? (
                <select
                  className="input"
                  aria-label="Choose uploaded syllabus PDF"
                  value={selectedSyllabusResourceId}
                  onChange={(event) => onSelectSyllabusResourceId(event.target.value)}
                >
                  {syllabusResources.map((resource) => (
                    <option key={resource.id} value={resource.id}>
                      {resource.title}
                    </option>
                  ))}
                </select>
              ) : (
                <p className="rounded-lg border border-line bg-surface px-3 py-2 text-xs text-soft">
                  {syllabusResources.find((resource) => resource.id === selectedSyllabusResourceId)?.title}
                </p>
              )}
              <button
                className="btn btn-primary w-full"
                type="button"
                onClick={() => onReadExisting(selectedSyllabusResourceId)}
                disabled={busy || aiBusy || !selectedSyllabusResourceId}
              >
                <Icon name="spark" size={15} />
                <span>Process uploaded syllabus</span>
              </button>
            </div>
          ) : null}

          <form
            className={`rounded-xl border border-line bg-paper p-4 space-y-3 ${
              syllabusResources.length ? "" : "lg:col-span-2"
            }`}
            onSubmit={onScanFile}
          >
            <div>
              <p className="eyebrow">{syllabusResources.length ? "Or upload another file" : "Upload syllabus PDF"}</p>
              <label className="mt-1 block text-sm font-medium text-ink" htmlFor="setup-syllabus-pdf">
                Syllabus PDF (searchable text PDF or scanned pages)
              </label>
            </div>
            <div className="flex flex-wrap items-end gap-2.5">
              <div className="min-w-[14rem] flex-1">
                <input
                  id="setup-syllabus-pdf"
                  className="input"
                  type="file"
                  accept=".pdf,application/pdf"
                  onChange={(event) => onSelectSyllabusFile(event.target.files?.[0] || null)}
                  required
                />
              </div>
              <button
                className={syllabusResources.length ? "btn btn-ghost" : "btn btn-primary"}
                disabled={busy || aiBusy || !syllabusFile}
              >
                <Icon name="upload" size={15} />
                <span>Upload and read syllabus</span>
              </button>
            </div>
          </form>
        </div>
      ) : (
        <form className="space-y-4" onSubmit={onRegister}>
          <div className="flex flex-wrap items-start justify-between gap-3 rounded-xl border border-line bg-paper p-3.5">
            <div>
              <p className="eyebrow">
                Review topic map · page(s) {(syllabusOutline.source_pages || []).join(", ") || "1"}{" "}
                of {syllabusOutline.page_count} ·{" "}
                {syllabusOutline.cached ? "cached (0 AI tokens)" : `${syllabusOutline.extraction_mode || "text"} extraction`}
              </p>
              <h4 className="mt-1 text-base font-semibold">
                {syllabusOutline.subject_code} · {syllabusOutline.subject_name}
              </h4>
              {syllabusOutline.notes ? (
                <p className="mt-1 text-xs text-soft">AI note: {syllabusOutline.notes}</p>
              ) : null}
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                className="btn btn-quiet text-xs"
                type="button"
                onClick={onDiscard}
                disabled={busy || aiBusy}
              >
                <Icon name="upload" size={13} />
                <span>Upload another syllabus</span>
              </button>
              <button
                className="btn btn-quiet text-xs"
                type="button"
                onClick={onDiscard}
                disabled={busy || aiBusy}
              >
                Discard draft
              </button>
            </div>
          </div>

          {/* Unit tabs to eliminate vertical sprawl while reviewing 5 units */}
          <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Syllabus units">
            {syllabusOutline.units.map((unit) => (
              <button
                key={unit.unit_no}
                type="button"
                role="tab"
                aria-selected={activeUnit?.unit_no === unit.unit_no}
                onClick={() => setActiveUnitNo(unit.unit_no)}
                className={`chip ${activeUnit?.unit_no === unit.unit_no ? "chip-active" : ""}`}
              >
                Unit {unit.unit_no} ({unit.topics.length})
              </button>
            ))}
          </div>

          {activeUnit ? (
            <article className="space-y-3 rounded-xl border border-line bg-paper p-4">
              <div>
                <label className="label" htmlFor={`syllabus-unit-${activeUnit.unit_no}`}>
                  Unit {activeUnit.unit_no} title
                </label>
                <input
                  id={`syllabus-unit-${activeUnit.unit_no}`}
                  className="input"
                  value={activeUnit.title}
                  onChange={(event) =>
                    onUpdateUnit(currentUnitIndex, { title: event.target.value })
                  }
                  required
                  maxLength={200}
                />
              </div>
              <div className="space-y-2">
                <p className="eyebrow">Topics in Unit {activeUnit.unit_no}</p>
                {activeUnit.topics.map((topic, topicIndex) => (
                  <div
                    className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_auto]"
                    key={`${activeUnit.unit_no}-${topicIndex}`}
                  >
                    <input
                      className="input"
                      aria-label={`Unit ${activeUnit.unit_no} topic ${topicIndex + 1}`}
                      value={topic.title}
                      onChange={(event) =>
                        onUpdateTopic(currentUnitIndex, topicIndex, { title: event.target.value })
                      }
                      required
                      maxLength={200}
                    />
                    <button
                      className="btn btn-danger px-3 py-1.5 text-xs"
                      type="button"
                      disabled={activeUnit.topics.length <= 1}
                      aria-label={`Remove topic ${topic.title}`}
                      onClick={() =>
                        onChangeTopics(currentUnitIndex, (topics) =>
                          topics.filter((_, index) => index !== topicIndex),
                        )
                      }
                    >
                      Remove
                    </button>
                  </div>
                ))}
              </div>
              <button
                className="btn btn-quiet text-xs"
                type="button"
                onClick={() =>
                  onChangeTopics(currentUnitIndex, (topics) => [
                    ...topics,
                    { title: "", summary: "" },
                  ])
                }
              >
                <Icon name="plus" size={14} />
                <span>Add topic</span>
              </button>
            </article>
          ) : null}

          {hasExistingUnits ? (
            <label className="flex items-start gap-2.5 rounded-xl border border-line bg-paper p-3 text-sm">
              <input
                type="checkbox"
                className="mt-1"
                checked={replaceSyllabus}
                onChange={(event) => onToggleReplace(event.target.checked)}
              />
              <span>
                Replace the current topic map for this subject. Existing topic links will be
                cleared.
              </span>
            </label>
          ) : null}

          <div className="flex flex-wrap justify-end gap-2 border-t border-line pt-3">
            <button
              className="btn btn-quiet"
              type="button"
              onClick={onDiscard}
              disabled={busy || aiBusy}
            >
              Cancel
            </button>
            <button
              className="btn btn-primary"
              disabled={busy || aiBusy || (hasExistingUnits && !replaceSyllabus)}
            >
              <Icon name="check" size={15} />
              <span>Approve &amp; register syllabus</span>
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
