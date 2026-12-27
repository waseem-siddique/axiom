import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { motion } from "motion/react";
import { useAxiom } from "../context/AxiomContext.jsx";
import { useFeedback } from "../context/FeedbackContext.jsx";
import { api } from "../lib/api.js";
import { EASE_GLIDE } from "../lib/motion.js";
import { usePersistentState, useScrollRestore, useViewport } from "../lib/uiState.js";
import AnalysisView from "../components/AnalysisView.jsx";
import Badge from "../components/Badge.jsx";
import BranchSelect from "../components/BranchSelect.jsx";
import Drawer from "../components/Drawer.jsx";
import FacultyWeek from "../components/FacultyWeek.jsx";
import Icon from "../components/Icon.jsx";
import PlanView from "../components/PlanView.jsx";
import { CountUp, Reveal } from "../components/Motion.jsx";
import SegmentedTabs from "../components/SegmentedTabs.jsx";
import { bandLabel } from "../lib/bands.js";

const LEVEL_WORD = {
  OK: bandLabel("OK"),
  REGULAR: bandLabel("REGULAR"),
  WATCH: bandLabel("WATCH"),
  CRITICAL: bandLabel("CRITICAL"),
  INSUFFICIENT_DATA: bandLabel("INSUFFICIENT_DATA"),
};

const TABS = [
  { value: "overview", label: "Marks" },
  { value: "analysis", label: "Analysis" },
  { value: "plan", label: "Plan" },
  { value: "week", label: "This week" },
];

// Presentational only: the data and the open tab live in the page above, so a
// fold, an unfold or a switch between the side panel and the sheet never throws
// away what was already loaded.
function StudentPanel({
  detail,
  analysis,
  plan,
  notes,
  loading,
  error,
  tab,
  onTab,
  onGenerate,
  generating,
  target,
  week,
  progress,
  onBuildWeek,
  buildingWeek,
  aiBusy,
}) {
  if (loading && !detail) return <p className="text-sm text-faint">Loading student...</p>;
  if (error && !detail) {
    return (
      <p className="text-sm" style={{ color: "var(--danger)" }}>
        {error}
      </p>
    );
  }
  if (!detail) return <p className="text-sm text-faint">Pick a student.</p>;

  const scored = detail.courses.filter((course) => course.has_data);
  const average = scored.length
    ? scored.reduce((total, course) => total + course.percent, 0) / scored.length
    : null;

  return (
    <div className="space-y-4">
      <div>
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-[1.35rem] leading-tight">{detail.student.full_name}</h2>
          {detail.attention ? (
            <Badge value={detail.attention.level} label={LEVEL_WORD[detail.attention.level]} />
          ) : null}
        </div>
        <p className="mt-0.5 text-[0.84rem] text-soft">
          <span className="num">{detail.student.roll_number}</span> · semester {detail.student.semester}
          {detail.student.mentor_name ? ` · mentor ${detail.student.mentor_name}` : ""}
        </p>
        <p className="text-[0.74rem] text-faint">{detail.student.email}</p>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 border-y border-line py-1.5">
        <SegmentedTabs
          ariaLabel="Student detail"
          value={tab}
          onChange={onTab}
          buttonClassName="px-3"
          items={TABS}
        />
        {error ? (
          <p className="text-[0.78rem]" style={{ color: "var(--danger)" }}>
            {error}
          </p>
        ) : null}
      </div>

      {tab === "overview" ? (
        <div className="space-y-5">
          <dl className="grid grid-cols-2 gap-x-5 gap-y-3 sm:grid-cols-4">
            <Reveal delay={0.02} className="stat">
              <dt className="eyebrow">Average</dt>
              <dd className="stat-value">
                {average != null ? <CountUp to={average} suffix="%" /> : "-"}
              </dd>
            </Reveal>
            <Reveal delay={0.06} className="stat">
              <dt className="eyebrow">Target</dt>
              <dd className="stat-value">
                {detail.target_percentage ? (
                  <CountUp to={detail.target_percentage} suffix="%" />
                ) : (
                  "-"
                )}
              </dd>
            </Reveal>
            <Reveal delay={0.1} className="stat">
              <dt className="eyebrow">Below pass</dt>
              <dd className="stat-value">
                <CountUp to={scored.filter((course) => !course.is_pass).length} />
              </dd>
            </Reveal>
            <Reveal delay={0.14} className="stat">
              <dt className="eyebrow">Tasks open</dt>
              <dd className="stat-value">
                <CountUp to={detail.task_summary.pending} />
              </dd>
            </Reveal>
          </dl>

          {detail.attention?.reasons?.length ? (
            <ul className="space-y-1 text-[0.85rem] text-soft">
              {detail.attention.reasons.map((reason) => (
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
          ) : null}

          <div>
            <div className="flex items-baseline justify-between border-b border-line pb-1.5">
              <h3 className="text-[1rem]">Marks by subject</h3>
              <p className="text-[0.72rem] text-faint">CIE · SEE · total</p>
            </div>
            <div className="divide-y divide-line">
              {detail.courses.map((course) => (
                <div key={course.subject_code} className="flex items-baseline gap-3 py-2">
                  <p className="min-w-0 flex-1 truncate text-[0.88rem]">
                    <span className="num text-[0.7rem] text-faint">{course.subject_code}</span>{" "}
                    {course.subject_name}
                  </p>
                  <p className="num hidden shrink-0 text-[0.78rem] text-soft sm:block">
                    {course.has_data
                      ? `${course.cie_marks.toFixed(0)}/${course.cie_max.toFixed(0)} · ${course.see_marks.toFixed(0)}/${course.see_max.toFixed(0)} · ${course.total_marks.toFixed(0)}/${course.total_max.toFixed(0)}`
                      : "no marks"}
                  </p>
                  <p className="num w-[3.2rem] shrink-0 text-right text-[0.85rem]">
                    {course.has_data ? `${course.percent.toFixed(0)}%` : "-"}
                  </p>
                  <p className="num w-[2rem] shrink-0 text-right text-[0.85rem]">
                    {course.has_data ? course.grade : "-"}
                  </p>
                </div>
              ))}
            </div>
          </div>

          {detail.follow_up_notes?.length ? (
            <div>
              <h3 className="border-b border-line pb-1.5 text-[1rem]">Follow-up notes</h3>
              <ul className="divide-y divide-line">
                {detail.follow_up_notes.map((note) => (
                  <li key={`${note.created_at}-${note.note}`} className="py-2 text-[0.82rem]">
                    <p className="text-soft">{note.note}</p>
                    <p className="text-[0.72rem] text-faint">
                      {note.faculty_name} · {new Date(note.created_at).toLocaleDateString()}
                      {note.next_review_on ? ` · review ${note.next_review_on}` : ""}
                    </p>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      ) : null}

      {tab === "analysis" ? <AnalysisView analysis={analysis} /> : null}

      {tab === "plan" ? (
        <PlanView
          plan={plan}
          canGenerate
          onGenerate={onGenerate}
          generating={generating || aiBusy}
          notes={notes}
          nextVersion={plan ? plan.version + 1 : 1}
          emptyHint="No plan for this term yet. Generating one reads the marks and attendance on record and stores version 1."
        />
      ) : null}

      {tab === "week" ? (
        <FacultyWeek
          target={target}
          week={week}
          progress={progress}
          onBuild={onBuildWeek}
          building={buildingWeek || aiBusy}
        />
      ) : null}
    </div>
  );
}

export default function FacultyStudents() {
  const viewport = useViewport();
  const { runAiOperation, isAiBusy } = useAxiom();
  const { toast } = useFeedback();
  const [branch, setBranch] = usePersistentState("axiom:faculty:branch", "");
  const [query, setQuery] = usePersistentState("axiom:faculty:q", "");
  const [filter, setFilter] = usePersistentState("axiom:faculty:filter", "");
  const [selected, setSelected] = usePersistentState("axiom:faculty:selected", null);
  const [tab, setTab] = useState("overview");
  const [students, setStudents] = useState([]);
  const [studentsLoaded, setStudentsLoaded] = useState(false);
  const [term, setTerm] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [reloadKey, setReloadKey] = useState(0);
  const [recomputing, setRecomputing] = useState(false);
  const [panel, setPanel] = useState({
    detail: null,
    analysis: null,
    plan: null,
    target: null,
    week: null,
    progress: null,
    notes: [],
    loading: false,
    error: "",
  });
  const [generating, setGenerating] = useState(false);
  const [buildingWeek, setBuildingWeek] = useState(false);
  useScrollRestore("faculty");

  useEffect(() => {
    let cancelled = false;
    const timer = setTimeout(() => {
      setLoading(true);
      api
        .facultyStudents(query, filter, branch)
        .then((payload) => {
          if (cancelled) return;
          const list = payload.students || [];
          setStudents(list);
          setTerm(payload.term);
          setStudentsLoaded(true);
          setSelected((current) => {
            if (!current) return null;
            if (!query && !filter && !branch && !list.some((item) => item.id === current)) {
              return null;
            }
            return current;
          });
        })
        .catch((problem) => !cancelled && setError(problem.message))
        .finally(() => !cancelled && setLoading(false));
    }, 220);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query, filter, branch, reloadKey]);

  const panelRequest = useRef(0);
  const loadPanel = useCallback(async (studentId) => {
    const request = ++panelRequest.current;
    if (!studentId) {
      setPanel({
        detail: null,
        analysis: null,
        plan: null,
        target: null,
        week: null,
        progress: null,
        notes: [],
        loading: false,
        error: "",
      });
      return;
    }
    setPanel({
      detail: null,
      analysis: null,
      plan: null,
      target: null,
      week: null,
      progress: null,
      notes: [],
      loading: true,
      error: "",
    });
    try {
      const detail = await api.facultyStudent(studentId);
      if (request !== panelRequest.current) return;
      const [analysis, plan, target, week, progress] = await Promise.all([
        api.facultyAnalysis(studentId).catch(() => null),
        api.facultyPlan(studentId).catch(() => null),
        api.facultyTarget(studentId).catch(() => null),
        api.facultyWeek(studentId).catch(() => null),
        api.facultyProgress(studentId).catch(() => null),
      ]);
      if (request !== panelRequest.current) return;
      setPanel({
        detail,
        analysis,
        plan,
        target,
        week,
        progress,
        notes: [],
        loading: false,
        error: "",
      });
    } catch (problem) {
      if (request === panelRequest.current) {
        if (problem?.status === 404) {
          setSelected(null);
          setPanel((current) => ({ ...current, loading: false, error: "" }));
        } else {
          setPanel((current) => ({ ...current, loading: false, error: problem.message }));
        }
      }
    }
  }, [setSelected]);

  const buildWeek = useCallback(async () => {
    if (!selected) return;
    setBuildingWeek(true);
    setPanel((current) => ({ ...current, error: "" }));
    try {
      await runAiOperation({
        title: "Building weekly study schedule",
        subtitle: panel.detail?.student?.roll_number || "",
        execute: async (opId) => api.buildFacultyWeek(selected, null, opId),
        summarize: () => "Updated this week's scheduled study sessions.",
      });
      const [week, progress, detail] = await Promise.all([
        api.facultyWeek(selected).catch(() => null),
        api.facultyProgress(selected).catch(() => null),
        api.facultyStudent(selected).catch(() => null),
      ]);
      setPanel((current) => ({ ...current, week, progress, ...(detail ? { detail } : {}) }));
      setReloadKey((value) => value + 1);
      toast.success("Weekly study plan built.");
    } catch (problem) {
      setPanel((current) => ({ ...current, error: problem.message }));
      toast.error(problem.message);
    } finally {
      setBuildingWeek(false);
    }
  }, [selected, panel.detail?.student?.roll_number, runAiOperation, toast]);

  useEffect(() => {
    if (!studentsLoaded) return;
    loadPanel(selected);
  }, [selected, studentsLoaded, loadPanel]);

  async function generate() {
    if (!selected) return;
    setGenerating(true);
    setPanel((current) => ({ ...current, error: "" }));
    try {
      const result = await runAiOperation({
        title: "Generating intervention plan",
        subtitle: panel.detail?.student?.full_name || "",
        execute: async (opId) => api.generatePlan(selected, null, opId),
        summarize: (res) =>
          `Generated intervention plan v${res?.plan?.version || 1} (${res?.plan?.model_name || "rules"}).`,
      });
      const [analysis, detail] = await Promise.all([
        api.facultyAnalysis(selected).catch(() => null),
        api.facultyStudent(selected).catch(() => null),
      ]);
      setPanel((current) => ({
        ...current,
        plan: result.plan,
        analysis,
        notes: result.notes || [],
        ...(detail ? { detail } : {}),
      }));
      setReloadKey((value) => value + 1);
      toast.success(`Intervention plan v${result.plan.version} saved.`);
    } catch (problem) {
      setPanel((current) => ({ ...current, error: problem.message }));
      toast.error(problem.message);
    } finally {
      setGenerating(false);
    }
  }

  async function recomputeAll() {
    setRecomputing(true);
    try {
      const res = await runAiOperation({
        title: "Recomputing roster analysis",
        subtitle: term || "Active terms",
        execute: async (opId) => api.recomputeAnalysis(opId),
        summarize: (summary) =>
          `Recomputed analysis for ${summary?.students ?? 0} students (${summary?.snapshots ?? 0} snapshots).`,
      });
      setReloadKey((value) => value + 1);
      if (selected) {
        const [detail, analysis] = await Promise.all([
          api.facultyStudent(selected).catch(() => null),
          api.facultyAnalysis(selected).catch(() => null),
        ]);
        setPanel((current) => ({
          ...current,
          ...(detail ? { detail } : {}),
          ...(analysis ? { analysis } : {}),
        }));
      }
      toast.success(`Recomputed ${res?.students ?? 0} student records.`);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setRecomputing(false);
    }
  }

  const selectedStudent = useMemo(
    () => students.find((student) => student.id === selected) || null,
    [students, selected],
  );

  const panelProps = {
    ...panel,
    tab,
    onTab: setTab,
    onGenerate: generate,
    generating,
    onBuildWeek: buildWeek,
    buildingWeek,
    aiBusy: isAiBusy,
  };

  return (
    <div className="grid gap-6 lg:h-[calc(100dvh-7.5rem)] lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-6 lg:overflow-hidden">
      {/* Left pane: student roster with sticky filters & independent vertical scroll */}
      <section className="flex min-h-0 min-w-0 flex-col lg:h-full">
        <div className="shrink-0 space-y-2 pb-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <input
              className="input max-w-full flex-1"
              placeholder="Search students"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              aria-label="Search students"
            />
            <button
              type="button"
              className="btn btn-ghost shrink-0"
              onClick={recomputeAll}
              disabled={recomputing || isAiBusy}
              title="Recompute term analysis for students on your roster"
            >
              <Icon name="refresh" size={15} />
              <span className="hidden sm:inline">{recomputing ? "Recomputing..." : "Recompute"}</span>
            </button>
          </div>

          <div>
            <BranchSelect
              id="student-list-branch"
              value={branch}
              onChange={(value) => {
                setBranch(value);
                setSelected(null);
              }}
              includeAll
            />
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {[
              ["", "All"],
              ["CRITICAL", "Critical"],
              ["WATCH", "Watch"],
              ["OK", "On track"],
              ["INSUFFICIENT_DATA", "Insufficient data"],
            ].map(([value, label]) => (
              <button
                key={label}
                type="button"
                className={`chip ${filter === value ? "chip-active" : ""}`}
                onClick={() => setFilter(value)}
              >
                {label}
              </button>
            ))}
            <span className="ml-auto self-center text-[0.72rem] text-faint">
              {loading ? "loading..." : `${students.length} student${students.length === 1 ? "" : "s"}`}
              {term ? ` · ${term}` : ""}
            </span>
          </div>

          {error ? (
            <p className="text-sm" style={{ color: "var(--danger)" }}>
              {error}
            </p>
          ) : null}
        </div>

        <div className="min-h-0 flex-1 border-t border-line lg:overflow-y-auto lg:pr-2">
          {students.map((student, index) => (
            <motion.button
              key={student.id}
              type="button"
              initial={{ opacity: 0, x: -10 }}
              whileInView={{ opacity: 1, x: 0 }}
              viewport={{ once: true, margin: "-40px" }}
              transition={{ duration: 0.28, delay: Math.min(index * 0.022, 0.35), ease: EASE_GLIDE }}
              onClick={() => setSelected(student.id)}
              className={`block w-full cursor-pointer border-b border-line px-2 py-2.5 text-left transition-colors hover:bg-accent-soft ${
                selected === student.id ? "bg-accent-soft" : ""
              }`}
            >
              <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                <div className="min-w-0 flex-1 basis-[11rem]">
                  <p className="truncate text-[0.92rem] font-medium">{student.full_name}</p>
                  <p className="num text-[0.7rem] text-faint">
                    {student.roll_number}
                    {student.branch ? ` · ${student.branch}` : ""}
                  </p>
                </div>
                <div className="flex items-baseline gap-4 text-right">
                  <div>
                    <p className="eyebrow">Marks</p>
                    <p className="num text-[0.82rem]">
                      {student.marks_percent != null ? `${student.marks_percent.toFixed(0)}%` : "-"}
                    </p>
                  </div>
                  <div className="hidden sm:block">
                    <p className="eyebrow">Att.</p>
                    <p className="num text-[0.82rem]">
                      {student.attendance_percent != null
                        ? `${student.attendance_percent.toFixed(0)}%`
                        : "-"}
                    </p>
                  </div>
                  <div className="hidden sm:block">
                    <p className="eyebrow">Below</p>
                    <p className="num text-[0.82rem]">{student.failed_courses}</p>
                  </div>
                  <div className="w-[5.2rem] text-left">
                    <Badge value={student.attention_level} label={LEVEL_WORD[student.attention_level]} />
                  </div>
                </div>
              </div>
            </motion.button>
          ))}
          {!loading && students.length === 0 ? (
            <p className="py-4 text-sm text-faint">
              {query || filter || branch
                ? "No student on your roster matches these filters."
                : "No students on your roster yet. Upload a student list above."}
            </p>
          ) : null}
        </div>
      </section>

      {/* Right pane: selected student marks, analysis, and plan with independent vertical scroll */}
      {!viewport.compact ? (
        <section className="min-h-0 min-w-0 lg:h-full lg:overflow-y-auto lg:border-l lg:border-line lg:pl-6 lg:pr-2">
          {selected ? (
            <motion.div
              key={selected}
              initial={{ opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.16, ease: EASE_GLIDE }}
            >
              <StudentPanel {...panelProps} />
            </motion.div>
          ) : (
            <div className="border-t border-line pt-4 text-sm text-faint">
              Pick a student to see the marks split, the analysis behind their attention flag, and
              the plan the engine would write for them.
            </div>
          )}
        </section>
      ) : null}

      <Drawer
        open={viewport.compact && Boolean(selected)}
        onClose={() => setSelected(null)}
        title={selectedStudent?.full_name || "Student"}
      >
        <StudentPanel {...panelProps} />
      </Drawer>
    </div>
  );
}
