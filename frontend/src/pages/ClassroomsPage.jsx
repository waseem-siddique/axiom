import { useEffect, useMemo, useState } from "react";
import { motion } from "motion/react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { useAxiom } from "../context/AxiomContext.jsx";
import { useFeedback } from "../context/FeedbackContext.jsx";
import { api } from "../lib/api.js";
import { EASE_GLIDE } from "../lib/motion.js";
import { onSpotlightMove } from "../lib/uiState.js";
import Icon from "../components/Icon.jsx";
import { ErrorNote } from "../components/PageBits.jsx";

export default function ClassroomsPage() {
  const { user } = useAuth();
  const { runAiOperation, isAiBusy } = useAxiom();
  const { toast } = useFeedback();
  const faculty = user?.role === "FACULTY";
  const [rooms, setRooms] = useState([]);
  const [section, setSection] = useState("A");
  const [code, setCode] = useState("");
  const [createdCode, setCreatedCode] = useState("");
  const [createdRoom, setCreatedRoom] = useState(null);
  const [syllabusFile, setSyllabusFile] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [manualCode, setManualCode] = useState("");
  const [selectedSemester, setSelectedSemester] = useState("");
  const [selectedSubjectId, setSelectedSubjectId] = useState("");
  const [selectedTermId, setSelectedTermId] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function loadRooms() {
    const data = await api.classrooms();
    setRooms(data.classrooms || []);
  }

  useEffect(() => {
    let active = true;
    api
      .classrooms()
      .then((data) => {
        if (active) setRooms(data.classrooms || []);
      })
      .catch((problem) => active && setError(problem.message));
    return () => {
      active = false;
    };
  }, [faculty]);

  const candidates = useMemo(() => analysis?.candidates || [], [analysis]);
  const semesters = useMemo(() => analysis?.semesters || [], [analysis]);
  const selectedCandidate = useMemo(
    () => candidates.find((candidate) => candidate.subject_id === selectedSubjectId) || null,
    [candidates, selectedSubjectId],
  );
  const visibleCandidates = useMemo(() => {
    if (semesters.length > 1 && !selectedSemester) return [];
    return candidates.filter(
      (candidate) => !selectedSemester || String(candidate.semester) === String(selectedSemester),
    );
  }, [candidates, selectedSemester, semesters.length]);
  const detected = analysis?.detected_subject || null;

  function applyAnalysis(result) {
    setAnalysis(result);
    const list = result.candidates || [];
    const single = result.detected_subject || (list.length === 1 ? list[0] : null);
    if (single) {
      setSelectedSemester(String(single.semester));
      setSelectedSubjectId(single.subject_id);
      setSelectedTermId(single.term_id || single.term_options?.[0]?.id || "");
    } else {
      setSelectedSubjectId("");
      setSelectedTermId("");
      const onlySemester = (result.semesters || []).length === 1 ? String(result.semesters[0]) : "";
      setSelectedSemester(onlySemester);
      if (onlySemester) {
        const inSemester = list.filter((candidate) => String(candidate.semester) === onlySemester);
        if (inSemester.length === 1) {
          setSelectedSubjectId(inSemester[0].subject_id);
          setSelectedTermId(inSemester[0].term_id || inSemester[0].term_options?.[0]?.id || "");
        }
      }
    }
  }

  async function analyzeFile(file) {
    if (!file) return;
    setSyllabusFile(file);
    setAnalyzing(true);
    setError("");
    setNotice("");
    setCreatedCode("");
    setCreatedRoom(null);
    try {
      const result = await runAiOperation({
        title: "Analyzing syllabus PDF",
        subtitle: file.name,
        execute: async (opId) => api.analyzeClassroomSyllabus({ file, operationId: opId }),
        summarize: (res) => res?.message || "Syllabus analyzed.",
      });
      applyAnalysis(result);
    } catch (problem) {
      setAnalysis(null);
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setAnalyzing(false);
    }
  }

  function onFileChange(event) {
    const file = event.target.files?.[0] || null;
    if (file) analyzeFile(file);
    event.target.value = "";
  }

  async function findCode(event) {
    event.preventDefault();
    const clean = manualCode.trim();
    if (!clean) return;
    setAnalyzing(true);
    setError("");
    setNotice("");
    setCreatedCode("");
    setCreatedRoom(null);
    try {
      const result = await api.analyzeClassroomSyllabus({ subjectCode: clean });
      applyAnalysis(result);
    } catch (problem) {
      setError(problem.message);
    } finally {
      setAnalyzing(false);
    }
  }

  function chooseCandidate(subjectId) {
    setSelectedSubjectId(subjectId);
    const candidate = candidates.find((row) => row.subject_id === subjectId);
    if (candidate) {
      setSelectedTermId(candidate.term_id || candidate.term_options?.[0]?.id || "");
      setSelectedSemester(String(candidate.semester));
    }
  }

  function changeSemester(value) {
    setSelectedSemester(value);
    const inSemester = candidates.filter((candidate) => !value || String(candidate.semester) === value);
    if (selectedCandidate && (!value || String(selectedCandidate.semester) === value)) return;
    if (inSemester.length === 1) {
      setSelectedSubjectId(inSemester[0].subject_id);
      setSelectedTermId(inSemester[0].term_id || inSemester[0].term_options?.[0]?.id || "");
    } else {
      setSelectedSubjectId("");
      setSelectedTermId("");
    }
  }

  async function create(event) {
    event.preventDefault();
    if (!selectedCandidate || !selectedTermId) return;
    setBusy(true);
    setError("");
    setNotice("");
    setCreatedCode("");
    setCreatedRoom(null);
    try {
      const result = await api.createClassroom({
        subject_id: selectedCandidate.subject_id,
        term_id: selectedTermId,
        section,
      });
      const classroom = result.classroom;
      setCreatedCode(classroom.join_code);
      setCreatedRoom(classroom);
      if (syllabusFile) {
        try {
          await api.uploadClassroomResource(classroom.id, syllabusFile, syllabusFile.name, "SYLLABUS");
          setNotice("Classroom created and the syllabus PDF was attached.");
          toast.success("Classroom created with syllabus attached.");
        } catch (uploadProblem) {
          setNotice(`Classroom created, but the syllabus PDF could not be attached: ${uploadProblem.message}`);
          toast.warning("Classroom created, but syllabus attachment failed.");
        }
      } else {
        toast.success(`Classroom created (code ${classroom.join_code}).`);
      }
      await loadRooms();
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function join(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.joinClassroom(code.trim().toUpperCase());
      setCode("");
      await loadRooms();
      toast.success("Enrolled in classroom.");
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-7">
      <header>
        <p className="eyebrow">Workspace</p>
        <h2 className="mt-1 text-[1.55rem] leading-tight">My classrooms</h2>
        <p className="mt-1 max-w-[65ch] text-[0.87rem] text-soft">
          {faculty
            ? "Each classroom brings one R23 subject, section and term together."
            : "Your faculty member shares the join code for each subject classroom."}
        </p>
      </header>

      <section aria-labelledby="classroom-list-title">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h3 id="classroom-list-title" className="text-[1.1rem]">
            {faculty ? "Active classrooms" : "Enrolled classrooms"}
          </h3>
          <span className="text-xs text-faint">
            {rooms.length} {rooms.length === 1 ? "classroom" : "classrooms"}
          </span>
        </div>
        {rooms.length ? (
          <div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {rooms.map((room) => (
              <article
                key={room.id}
                onMouseMove={onSpotlightMove}
                className="group card card-interactive card-pad flex min-w-0 flex-col justify-between"
              >
                <div>
                  <p className="eyebrow truncate">
                    {room.subject_code} · Section {room.section}
                  </p>
                  <h4 className="mt-1 line-clamp-2 font-display text-[1.08rem] leading-snug">
                    {room.subject_name}
                  </h4>
                  <p className="mt-2 text-sm text-soft">
                    {room.term} · {room.academic_year}
                  </p>
                  <p className="mt-1 text-xs text-faint">
                    {room.enrollment_count} students · {room.owner_name}
                  </p>
                  {faculty && room.join_code ? (
                    <p className="mt-3 rounded-lg border border-line bg-paper px-2.5 py-1.5 font-mono text-xs tracking-[0.15em]">
                      Join code: <strong>{room.join_code}</strong>
                    </p>
                  ) : null}
                </div>
                <Link
                  className="btn btn-ghost mt-4 w-full justify-center"
                  to={`/classrooms/${room.id}`}
                >
                  <span>Open classroom</span>
                  <Icon
                    name="arrow"
                    size={14}
                    className="transition-transform duration-150 group-hover:translate-x-0.5"
                  />
                </Link>
              </article>
            ))}
          </div>
        ) : (
          <div className="mt-3 border-y border-line py-5 text-sm text-soft">
            {faculty
              ? "No classrooms yet. Create one below to post materials and bring your section together."
              : "No classrooms yet. Ask your faculty member for the class join code, then enter it here."}
          </div>
        )}
      </section>

      <ErrorNote message={error} />

      {faculty ? (
        <section className="border-t border-line pt-5">
          <h3 className="text-[1.1rem]">Create a classroom</h3>
          <p className="mt-1 max-w-[70ch] text-sm text-soft">
            Upload the R23 syllabus PDF. AXIOM reads the subject code and semester from the PDF. If
            the PDF covers several subjects or semesters, choose the right one below.
          </p>

          <div className="mt-4 grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <div className="card card-pad">
              <label className="label" htmlFor="syllabus-file">
                Syllabus PDF
              </label>
              <input
                id="syllabus-file"
                type="file"
                accept=".pdf,application/pdf"
                className="input"
                onChange={onFileChange}
                disabled={analyzing || busy || isAiBusy}
              />
              <p className="mt-1 text-xs text-faint">
                {syllabusFile
                  ? `Selected: ${syllabusFile.name}`
                  : "The PDF is attached to the classroom as its initial syllabus file."}
              </p>
              {analyzing ? (
                <p className="mt-3 flex items-center gap-2 text-sm text-accent" role="status" aria-live="polite">
                  <span className="axiom-think-dots" aria-hidden="true">
                    <i />
                    <i />
                    <i />
                  </span>
                  Reading the syllabus and matching R23 subject codes...
                </p>
              ) : null}

              <form className="mt-4 flex flex-wrap items-end gap-2" onSubmit={findCode}>
                <div className="min-w-[12rem] flex-1">
                  <label className="label" htmlFor="syllabus-code">
                    Or enter the subject code printed on the syllabus
                  </label>
                  <input
                    id="syllabus-code"
                    className="input uppercase"
                    value={manualCode}
                    onChange={(event) => setManualCode(event.target.value.toUpperCase())}
                    placeholder="e.g. 23CS28OE611"
                    maxLength={24}
                  />
                </div>
                <button
                  type="submit"
                  className="btn btn-ghost"
                  disabled={analyzing || busy || isAiBusy || !manualCode.trim()}
                >
                  Find subject
                </button>
              </form>
            </div>

            <div className="card card-pad">
              <p className="eyebrow">Syllabus match</p>
              {analysis ? (
                <motion.div
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.2, ease: EASE_GLIDE }}
                  className="mt-2 space-y-3"
                >
                  <p className="text-sm text-soft" role="status" aria-live="polite">
                    {analysis.message}
                  </p>
                  {detected ? (
                    <div className="rounded-lg border border-line bg-paper px-3 py-2 text-sm">
                      <p className="font-medium">
                        {detected.subject_code} · {detected.subject_name}
                      </p>
                      <p className="mt-0.5 text-soft">
                        Semester {detected.semester} · {detected.branch} ·{" "}
                        {selectedCandidate?.term_name || detected.term_name || "No academic term found"}
                      </p>
                    </div>
                  ) : null}
                  {candidates.length > 1 ? (
                    <div className="grid gap-3 sm:grid-cols-2">
                      {semesters.length > 1 ? (
                        <div>
                          <label className="label" htmlFor="syllabus-semester">
                            Semester in this PDF
                          </label>
                          <select
                            id="syllabus-semester"
                            className="input"
                            value={selectedSemester}
                            onChange={(event) => changeSemester(event.target.value)}
                          >
                            <option value="">Choose a semester</option>
                            {semesters.map((semester) => (
                              <option key={semester} value={String(semester)}>
                                Semester {semester}
                              </option>
                            ))}
                          </select>
                        </div>
                      ) : null}
                      <div className={semesters.length > 1 ? "" : "sm:col-span-2"}>
                        <label className="label" htmlFor="syllabus-subject">
                          Subject code
                        </label>
                        <select
                          id="syllabus-subject"
                          className="input"
                          value={selectedSubjectId}
                          onChange={(event) => chooseCandidate(event.target.value)}
                          disabled={semesters.length > 1 && !selectedSemester}
                        >
                          <option value="">
                            {semesters.length > 1 && !selectedSemester
                              ? "Choose a semester first"
                              : selectedSemester
                                ? `Choose a Semester ${selectedSemester} subject`
                                : "Choose a subject"}
                          </option>
                          {visibleCandidates.map((candidate) => (
                            <option key={candidate.subject_id} value={candidate.subject_id}>
                              {candidate.subject_code} · {candidate.subject_name} · Sem {candidate.semester} ·{" "}
                              {candidate.branch}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>
                  ) : null}
                </motion.div>
              ) : (
                <p className="mt-2 text-sm text-faint">
                  Upload a syllabus PDF or enter its subject code. AXIOM checks the R23 catalogue and
                  works out the semester for you.
                </p>
              )}
            </div>
          </div>

          <form className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4" onSubmit={create}>
            <div>
              <label className="label" htmlFor="classroom-section">
                Section
              </label>
              <input
                id="classroom-section"
                className="input"
                value={section}
                onChange={(event) => setSection(event.target.value)}
                maxLength={32}
                required
              />
            </div>
            <div>
              <label className="label" htmlFor="classroom-term">
                Academic term
              </label>
              {selectedCandidate?.term_options?.length > 1 ? (
                <select
                  id="classroom-term"
                  className="input"
                  value={selectedTermId}
                  onChange={(event) => setSelectedTermId(event.target.value)}
                  required
                >
                  <option value="">Choose a term</option>
                  {selectedCandidate.term_options.map((term) => (
                    <option key={term.id} value={term.id}>
                      {term.name}
                    </option>
                  ))}
                </select>
              ) : (
                <p id="classroom-term" className="input flex items-center bg-surface-sunk text-soft">
                  {selectedCandidate?.term_name ||
                    selectedCandidate?.term_options?.[0]?.name ||
                    "Detected from the subject semester"}
                </p>
              )}
            </div>
            <div className="flex items-end sm:col-span-2 lg:col-span-2">
              <button
                className="btn btn-primary w-full"
                disabled={busy || analyzing || isAiBusy || !selectedCandidate || !selectedTermId}
              >
                {busy ? "Creating..." : "Create classroom"}
              </button>
            </div>
          </form>

          {createdCode ? (
            <div
              role="status"
              className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface px-4 py-3 text-sm"
            >
              <span>
                Classroom created. Share join code{" "}
                <strong className="font-mono tracking-[0.15em]">{createdCode}</strong> with the
                section.
              </span>
              {createdRoom ? (
                <Link className="btn btn-primary py-1.5 text-xs" to={`/classrooms/${createdRoom.id}`}>
                  Open classroom
                </Link>
              ) : null}
            </div>
          ) : null}
          {notice ? (
            <p role="status" className="mt-2 text-sm text-soft">
              {notice}
            </p>
          ) : null}
        </section>
      ) : (
        <section className="border-t border-line pt-5">
          <h3 className="text-[1.1rem]">Join a classroom</h3>
          <p className="mt-1 text-sm text-soft">
            Enter the eight-character code your faculty member shared with your section.
          </p>
          <form className="mt-3 flex max-w-xl flex-wrap gap-2" onSubmit={join}>
            <label className="sr-only" htmlFor="join-code">
              Classroom join code
            </label>
            <input
              id="join-code"
              className="input min-w-0 flex-1 font-mono uppercase tracking-[0.18em]"
              value={code}
              onChange={(event) => setCode(event.target.value.toUpperCase())}
              minLength={8}
              maxLength={8}
              placeholder="8-character code"
              required
            />
            <button className="btn btn-primary" disabled={busy || code.trim().length !== 8}>
              {busy ? "Joining..." : "Join classroom"}
            </button>
          </form>
        </section>
      )}
    </div>
  );
}
