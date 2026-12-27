import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../lib/api.js";
import { usePersistentState, useScrollRestore } from "../lib/uiState.js";
import Badge from "../components/Badge.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import BranchSelect from "../components/BranchSelect.jsx";
import Drawer from "../components/Drawer.jsx";

const SEMESTERS = [1, 2, 3, 4, 5, 6, 7, 8];

export default function SubjectsPage() {
  const { user } = useAuth();
  const [searchParams] = useSearchParams();
  const citedSubjectId = searchParams.get("subject") || "";
  const citedUnitParam = searchParams.get("unit");
  const citedUnitNo = citedUnitParam != null && citedUnitParam !== "" ? Number(citedUnitParam) : null;
  const [branch, setBranch] = usePersistentState(`axiom:subjects:branch:${user?.id || "guest"}`, user?.branch === "HS" ? "CSE" : (user?.branch || "CSE"));
  const [branches, setBranches] = useState([]);
  const selectedBranch = branches.find((item) => item.code === branch);
  const [semester, setSemester] = usePersistentState("axiom:subjects:semester", user?.semester || 7);
  const [search, setSearch] = usePersistentState("axiom:subjects:search", "");
  const [subjects, setSubjects] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [openSubject, setOpenSubject] = useState(null);
  const [detail, setDetail] = useState(null);
  const [detailError, setDetailError] = useState("");
  const topics = detail?.topics ?? null;
  useScrollRestore(`subjects:${branch}:${semester}`);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");
    const timer = setTimeout(() => {
      api
        .subjects(semester, search, branch)
        .then((payload) => !cancelled && setSubjects(payload.subjects))
        .catch((problem) => !cancelled && setError(problem.message))
        .finally(() => !cancelled && setLoading(false));
    }, 200);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [semester, search, branch]);

  useEffect(() => {
    if (!citedSubjectId) return;
    let active = true;
    api
      .subjectTopics(citedSubjectId)
      .then((payload) => {
        if (!active || !payload?.subject) return;
        setOpenSubject(payload.subject);
        setDetail(payload);
        setDetailError("");
      })
      .catch((problem) => active && setDetailError(problem.message));
    return () => {
      active = false;
    };
  }, [citedSubjectId]);

  useEffect(() => {
    if (!openSubject) return;
    let active = true;
    api.subjectTopics(openSubject.id)
      .then((payload) => active && setDetail(payload))
      .catch((problem) => active && setDetailError(problem.message));
    return () => { active = false; };
  }, [openSubject]);

  function open(subject) {
    setDetail(null);
    setDetailError("");
    setOpenSubject(subject);
  }

  return (
    <div className="space-y-4">
      <section className="card card-pad">
        <div className="flex flex-wrap items-end gap-3">
          <BranchSelect id="catalog-branch" value={branch} onChange={setBranch} onBranches={setBranches} />
          <div className="min-w-0 flex-1 basis-52">
            <label className="label" htmlFor="search">
              Search the R23 catalogue
            </label>
            <input
              id="search"
              className="input"
              placeholder="Subject name or code"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>
          <p className="w-full text-[0.78rem] text-faint lg:w-auto">
            {loading ? "loading..." : `${subjects.length} subjects in semester ${semester}`}
          </p>
        </div>
        {selectedBranch && <p className="mt-3 text-xs text-soft">
          R23 · Applicable from {selectedBranch.applicable_from} · <a className="underline" href={selectedBranch.source_url} target="_blank" rel="noreferrer">Official syllabus PDF</a>
        </p>}
        <div className="mt-3 flex flex-wrap gap-2">
          {SEMESTERS.map((value) => (
            <button
              key={value}
              type="button"
              className={`chip ${semester === value ? "chip-active" : ""}`}
              onClick={() => setSemester(value)}
            >
              Sem {value}
            </button>
          ))}
        </div>
      </section>

      {error ? <p className="text-sm text-danger">{error}</p> : null}

      <section className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {!loading && !error && subjects.length === 0 && <p className="text-sm text-soft">No subjects match these filters.</p>}
        {!loading && !error && subjects.map((subject) => (
          <button
            key={subject.id}
            type="button"
            className="card card-pad min-w-0 text-left"
            onClick={() => open(subject)}
          >
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="num text-[0.72rem] text-faint">{subject.code}</p>
                <p className="text-[0.95rem] leading-snug">{subject.name}</p>
              </div>
              <span className="chip shrink-0 text-[0.7rem]">{subject.course_type.toLowerCase()}</span>
            </div>
            <p className="mt-2 text-[0.75rem] text-faint">
              {subject.category} · {subject.credits ?? 0} credits · L-T-P {subject.lecture}-{subject.tutorial}-
              {subject.practical}
            </p>
            <p className="text-[0.75rem] text-faint">
              {subject.units} units
              {subject.experiments ? ` · ${subject.experiments} experiments` : ""}
              {subject.is_elective ? ` · ${subject.elective_group}` : ""}
            </p>
          </button>
        ))}
      </section>

      <Drawer
        open={Boolean(openSubject)}
        onClose={() => setOpenSubject(null)}
        title={openSubject?.name || "Subject"}
      >
        {openSubject ? (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2 text-[0.8rem] text-faint">
              <Badge value={openSubject.course_type} label={openSubject.course_type.toLowerCase()} />
              <span className="num">{openSubject.code}</span>
              <span>semester {openSubject.semester}</span>
              <span>{openSubject.credits ?? 0} credits</span>
            </div>
            {detail?.source_url && <a className="text-sm text-soft underline" href={detail.source_url} target="_blank" rel="noreferrer">Open the official syllabus PDF</a>}
            {detailError && <p className="text-sm text-danger">{detailError}</p>}
            {!detailError && topics === null ? <p className="text-sm text-faint">Loading syllabus...</p> : null}
            {topics?.length === 0 ? (
              <p className="text-sm text-faint">
                No separate units or experiments are listed here. See the official syllabus for the course outline.
              </p>
            ) : null}
            <ol className="space-y-3">
              {(topics || []).map((topic) => {
                const isCited = citedUnitNo != null && topic.unit_no === citedUnitNo;
                return (
                  <li
                    key={topic.id}
                    className={isCited ? "border-l-2 border-accent pl-3" : ""}
                  >
                    <p className="text-[0.75rem] text-faint">
                      {topic.title === "Laboratory outline" ? "Syllabus" : topic.kind === "EXPERIMENT" ? "Experiment" : `Unit ${topic.unit_no}`}
                      {isCited ? " · Cited reference" : ""}
                    </p>
                    <p className="text-[0.9rem] font-medium">{topic.title}</p>
                    {topic.content ? (
                      <p className="mt-1 text-[0.82rem] leading-relaxed text-soft">{topic.content}</p>
                    ) : null}
                  </li>
                );
              })}
            </ol>
          </div>
        ) : null}
      </Drawer>
    </div>
  );
}
