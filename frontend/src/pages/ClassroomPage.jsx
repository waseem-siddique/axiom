import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { useAxiom } from "../context/AxiomContext.jsx";
import { useFeedback } from "../context/FeedbackContext.jsx";
import { api } from "../lib/api.js";
import { bandLabel } from "../lib/bands.js";
import ActionMenu from "../components/ActionMenu.jsx";
import Badge from "../components/Badge.jsx";
import Drawer from "../components/Drawer.jsx";
import Icon from "../components/Icon.jsx";
import { ErrorNote } from "../components/PageBits.jsx";
import SegmentedTabs from "../components/SegmentedTabs.jsx";
import ClassworkDrawer from "../components/classroom/ClassworkDrawer.jsx";
import QuizDrawer from "../components/classroom/QuizDrawer.jsx";
import SyllabusDrawer from "../components/classroom/SyllabusDrawer.jsx";
import SyllabusSetupPanel from "../components/classroom/SyllabusSetupPanel.jsx";

const FACULTY_TABS = ["Cohort", "Students", "Stream", "Marks", "Follow-up"];
const STUDENT_TABS = ["Classwork", "Students", "Stream", "Marks"];

function normalizeRequestedTab(raw, faculty, quizParam) {
  if (quizParam) return faculty ? "Cohort" : "Classwork";
  if (!raw) return faculty ? "Cohort" : "Classwork";
  if (raw === "People") return "Students";
  if (raw === "Classwork" && faculty) return "Cohort";
  const allowed = faculty ? FACULTY_TABS : STUDENT_TABS;
  return allowed.includes(raw) ? raw : faculty ? "Cohort" : "Classwork";
}

export default function ClassroomPage() {
  const { classroomId } = useParams();
  const [searchParams] = useSearchParams();
  const { user } = useAuth();
  const { setClassroomScope, runAiOperation, isAiBusy } = useAxiom();
  const { toast, confirm } = useFeedback();
  const navigate = useNavigate();

  const faculty = user?.role === "FACULTY";
  const tabs = useMemo(() => (faculty ? FACULTY_TABS : STUDENT_TABS), [faculty]);
  const requestedTab = searchParams.get("tab");
  const requestedSub = searchParams.get("sub");
  const quizParam = searchParams.get("quiz");

  const [classroom, setClassroom] = useState(null);
  const [tab, setTab] = useState(() => normalizeRequestedTab(requestedTab, faculty, quizParam));
  const [cohortSubTab, setCohortSubTab] = useState(() =>
    requestedTab === "Classwork" || requestedSub === "quizzes" || quizParam ? "quizzes" : "overview",
  );
  const [streamSubTab, setStreamSubTab] = useState("feed");

  const [stream, setStream] = useState([]);
  const [classwork, setClasswork] = useState({ units: [], resources: [], tests: [] });
  const [classworkLoaded, setClassworkLoaded] = useState(false);
  const [people, setPeople] = useState({ faculty: null, students: [] });
  const [marks, setMarks] = useState({ marks: [], distribution: [] });
  const [classification, setClassification] = useState(null);
  const [intervention, setIntervention] = useState(null);
  const [studentWeek, setStudentWeek] = useState(null);
  const [studentProgress, setStudentProgress] = useState(null);
  const [followUpReports, setFollowUpReports] = useState([]);
  const [selectedTest, setSelectedTest] = useState(null);
  const [testMarks, setTestMarks] = useState({});
  const [checkinDifficulty, setCheckinDifficulty] = useState("MODERATE");
  const [checkinMinutes, setCheckinMinutes] = useState("");
  const [cohortSort, setCohortSort] = useState({ key: "rank", direction: "asc" });
  const [cohortSearch, setCohortSearch] = useState("");
  const [cohortEvidenceRow, setCohortEvidenceRow] = useState(null);

  // Stream & Materials state
  const [composerOpen, setComposerOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [kind, setKind] = useState("NOTE");
  const [resourceDrawerOpen, setResourceDrawerOpen] = useState(false);
  const [resourceTitle, setResourceTitle] = useState("");
  const [fileResourceTitle, setFileResourceTitle] = useState("");
  const [resourceUrl, setResourceUrl] = useState("");
  const [resourceFile, setResourceFile] = useState(null);
  const [resourceKind, setResourceKind] = useState("NOTE");
  const [resourceUnitRef, setResourceUnitRef] = useState("");
  const [pendingMaterialApproval, setPendingMaterialApproval] = useState(null);
  const [editingResource, setEditingResource] = useState(null);

  // Quizzes & Syllabus state
  const [aiQuizTopicId, setAiQuizTopicId] = useState("");
  const [activeQuiz, setActiveQuiz] = useState(null);
  const [activeClassworkTaskId, setActiveClassworkTaskId] = useState(null);
  const [quizAnswers, setQuizAnswers] = useState({});
  const [quizResult, setQuizResult] = useState(null);
  const [guideTopicId, setGuideTopicId] = useState("");
  const [syllabusFile, setSyllabusFile] = useState(null);
  const [syllabusOutline, setSyllabusOutline] = useState(null);
  const [syllabusResourceId, setSyllabusResourceId] = useState("");
  const [replaceSyllabus, setReplaceSyllabus] = useState(false);
  const [syllabusDrawerOpen, setSyllabusDrawerOpen] = useState(false);
  const [activeUnitNo, setActiveUnitNo] = useState(1);

  // Students & Marks filters/panels
  const [studentSearch, setStudentSearch] = useState("");
  const [rosterPanelOpen, setRosterPanelOpen] = useState(false);
  const [rosterFile, setRosterFile] = useState(null);
  const [marksSearch, setMarksSearch] = useState("");
  const [marksImportOpen, setMarksImportOpen] = useState(false);
  const [marksFile, setMarksFile] = useState(null);
  const [mapping, setMapping] = useState("");

  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const loadStudentCycle = useCallback(async () => {
    if (faculty || !user?.id) return;
    const [classificationResult, reportResult] = await Promise.all([
      api.classroomClassification(classroomId),
      api.classroomFollowUpReports(classroomId),
    ]);
    setClassification(classificationResult);
    setFollowUpReports(reportResult.reports || []);
    const band = classificationResult.classification?.band;
    if (band !== "CRITICAL") {
      setIntervention({ critical: false, plan: null });
      setStudentWeek(null);
      setStudentProgress(null);
      return;
    }
    const [plan, week, progress] = await Promise.all([
      api.classroomIntervention(classroomId, user.id),
      api.classroomWeek(classroomId, user.id),
      api.classroomProgress(classroomId, user.id),
    ]);
    setIntervention(plan);
    setStudentWeek(week.week);
    setStudentProgress(progress.progress);
  }, [classroomId, faculty, user?.id]);

  const loadClassroom = useCallback(async () => {
    const result = await api.classroom(classroomId);
    setClassroom(result.classroom);
  }, [classroomId]);

  const loadStream = useCallback(
    async () => setStream((await api.classroomStream(classroomId)).posts || []),
    [classroomId],
  );

  const loadTab = useCallback(
    async (name) => {
      if (name === "Classwork") {
        setClasswork(await api.classroomClasswork(classroomId));
        setClassworkLoaded(true);
      } else if (name === "Students") {
        setPeople(await api.classroomPeople(classroomId));
      } else if (name === "Marks") {
        setMarks(await api.classroomMarks(classroomId));
      } else if (name === "Cohort") {
        const [cw, cls] = await Promise.all([
          api.classroomClasswork(classroomId),
          api.classroomClassification(classroomId),
        ]);
        setClasswork(cw);
        setClassworkLoaded(true);
        setClassification(cls);
      } else if (name === "Follow-up") {
        const result = await api.classroomFollowUpReports(classroomId);
        setFollowUpReports(result.reports || []);
      } else if (name === "Stream") {
        const [posts, cw] = await Promise.all([
          api.classroomStream(classroomId),
          api.classroomClasswork(classroomId),
        ]);
        setStream(posts.posts || []);
        setClasswork(cw);
        setClassworkLoaded(true);
      }
    },
    [classroomId],
  );

  useEffect(() => {
    let active = true;
    setClassworkLoaded(false);
    Promise.all([
      api.classroom(classroomId),
      api.classroomClasswork(classroomId),
      api.classroomStream(classroomId),
    ])
      .then(([room, cw, feed]) => {
        if (!active) return;
        setClassroom(room.classroom);
        setClasswork(cw);
        setClassworkLoaded(true);
        setStream(feed.posts || []);
      })
      .catch((problem) => active && setError(problem.message));

    if (!faculty) {
      loadStudentCycle().catch((problem) => active && setError(problem.message));
    } else {
      api
        .classroomClassification(classroomId)
        .then((cls) => active && setClassification(cls))
        .catch(() => {});
    }

    const initialTab = normalizeRequestedTab(requestedTab, faculty, quizParam);
    setTab(initialTab);
    if (requestedTab === "Classwork" || requestedSub === "quizzes" || quizParam) {
      setCohortSubTab("quizzes");
    }
    if (initialTab !== "Stream" && initialTab !== "Classwork") {
      loadTab(initialTab).catch((problem) => active && setError(problem.message));
    }
    return () => {
      active = false;
    };
  }, [classroomId, faculty, loadStudentCycle, loadTab, requestedTab, requestedSub, quizParam]);

  useEffect(() => {
    if (!quizParam) return undefined;
    let active = true;
    if (faculty) {
      setTab("Cohort");
      setCohortSubTab("quizzes");
    } else {
      setTab("Classwork");
    }
    api
      .classroomQuiz(classroomId, quizParam)
      .then((quiz) => {
        if (!active) return;
        setActiveQuiz(quiz);
        setQuizAnswers({});
        setQuizResult(quiz.result || null);
      })
      .catch((problem) => active && setError(problem.message));
    return () => {
      active = false;
    };
  }, [classroomId, quizParam, faculty]);

  const selectTab = useCallback(
    async (next) => {
      setTab(next);
      setError("");
      try {
        await loadTab(next);
      } catch (problem) {
        setError(problem.message);
      }
    },
    [loadTab],
  );

  const syllabusUnits = useMemo(
    () => (classwork.units || []).filter((unit) => unit.kind === "UNIT"),
    [classwork.units],
  );
  const syllabusTopics = useMemo(
    () => (classwork.units || []).filter((unit) => unit.kind === "TOPIC"),
    [classwork.units],
  );
  const coveredTopics = useMemo(
    () => (classwork.units || []).filter((unit) => unit.kind === "TOPIC" && unit.coverage_status === "COVERED"),
    [classwork.units],
  );
  const quizReadyTopics = useMemo(
    () => coveredTopics.filter((topic) => Boolean(topic.has_notes)),
    [coveredTopics],
  );
  const notedTopicsCount = useMemo(
    () => syllabusTopics.filter((topic) => Boolean(topic.has_notes)).length,
    [syllabusTopics],
  );
  const syllabusResources = useMemo(
    () => (classwork.resources || []).filter((resource) => resource.kind === "SYLLABUS"),
    [classwork.resources],
  );
  const materialResources = useMemo(
    () => (classwork.resources || []).filter((resource) => resource.kind !== "SYLLABUS"),
    [classwork.resources],
  );
  const hasSyllabus = syllabusUnits.length > 0;
  const needsSyllabusSetup = faculty && classworkLoaded && !hasSyllabus;

  // Register active classroom context with global AxiomProvider (used by sidebar & Ask AXIOM pill)
  useEffect(() => {
    if (!classroom) return undefined;
    setClassroomScope({
      classroomId: classroom.id,
      subjectId: classroom.subject_id,
      subjectCode: classroom.subject_code,
      label: `${classroom.subject_code} · Sec ${classroom.section}`,
      tabs,
      lockedTabs: needsSyllabusSetup ? ["Cohort", "Follow-up"] : [],
      activeTab: tab,
      onSelectTab: selectTab,
    });
    return () => setClassroomScope(null);
  }, [classroom, tabs, needsSyllabusSetup, tab, selectTab, setClassroomScope]);

  const selectedSyllabusResourceId = syllabusResources.some(
    (resource) => resource.id === syllabusResourceId,
  )
    ? syllabusResourceId
    : syllabusResources[0]?.id || "";
  const autoLoadedSyllabusRef = useRef("");
  useEffect(() => {
    if (!needsSyllabusSetup || syllabusOutline || busy || isAiBusy) return;
    const candidate =
      syllabusResources.find((item) => item.id === selectedSyllabusResourceId) ||
      syllabusResources[0];
    if (!candidate || autoLoadedSyllabusRef.current === candidate.id) return;
    const cachedOutline = candidate.material_meta?.outline;
    if (cachedOutline && Array.isArray(cachedOutline.units) && cachedOutline.units.length === 5) {
      autoLoadedSyllabusRef.current = candidate.id;
      setSyllabusOutline({
        units: cachedOutline.units,
        notes: cachedOutline.notes || "",
        model: cachedOutline.model || "r23-unit-parser",
        extraction_mode: "cached",
        cached: true,
        page_count: candidate.material_meta?.original_page_count || 1,
        source_pages: candidate.material_meta?.isolated_pages || [1],
        resource_id: candidate.id,
        resource_title: candidate.title,
        subject_code: classroom?.subject_code,
        subject_name: classroom?.subject_name,
        rag_chunks: 0,
        review_required: true,
      });
      setReplaceSyllabus(false);
    }
  }, [
    needsSyllabusSetup,
    syllabusOutline,
    busy,
    isAiBusy,
    syllabusResources,
    selectedSyllabusResourceId,
    classroom,
  ]);
  const selectedAiTopicId =
    aiQuizTopicId && quizReadyTopics.some((topic) => topic.id === aiQuizTopicId)
      ? aiQuizTopicId
      : quizReadyTopics[0]?.id || "";

  async function publish(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.postToClassroom(classroomId, { kind, title, body });
      setTitle("");
      setBody("");
      setComposerOpen(false);
      await loadStream();
      toast.success("Posted to the classroom stream.");
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function importRoster(event) {
    event.preventDefault();
    if (!rosterFile) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.importClassRoster(classroomId, rosterFile);
      setRosterFile(null);
      setRosterPanelOpen(false);
      await loadClassroom();
      await loadTab("Students");
      toast.success(
        `Roster saved: ${result.created} created, ${result.added} enrolled, ${result.already_enrolled} already enrolled.`,
      );
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function downloadRosterTemplate(provided = false) {
    setError("");
    try {
      const file = provided ? await api.downloadProvidedRoster() : await api.downloadRosterTemplate();
      const url = URL.createObjectURL(file);
      const link = document.createElement("a");
      link.href = url;
      link.download = provided
        ? "4CSEA_Student_Roster_2026-27.xlsx"
        : "60_student_roster_template.xlsx";
      document.body.append(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      toast.success("Roster workbook downloaded.");
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    }
  }

  async function downloadMarksList(format) {
    setError("");
    try {
      const file = await api.downloadClassroomMarksList(classroomId, format);
      const url = URL.createObjectURL(file);
      const link = document.createElement("a");
      const slug = `${classroom.subject_code}-${classroom.section}`
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-");
      link.href = url;
      link.download = `axiom-${slug || "classroom"}-marks.${format}`;
      document.body.append(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      toast.success(`Marks sheet downloaded (${format.toUpperCase()}).`);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    }
  }

  async function addResource(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const res = await runAiOperation({
        title: "Adding classroom link",
        subtitle: resourceTitle,
        execute: async (opId) =>
          api.createClassroomResource(
            classroomId,
            { kind: "LINK", title: resourceTitle, url: resourceUrl },
            opId,
          ),
        summarize: (out) =>
          `Added link and indexed ${out?.resource?.rag_chunks || 0} searchable chunk(s).`,
      });
      setResourceTitle("");
      setResourceUrl("");
      setResourceDrawerOpen(false);
      await loadStream();
      await loadTab("Classwork");
      toast.success(`Resource added (${res.resource?.rag_chunks || 0} indexed chunks).`);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  function openMaterialsUpload(unitNo = null) {
    if (unitNo) {
      setResourceUnitRef(String(unitNo));
    }
    selectTab("Stream");
    setStreamSubTab("materials");
    setResourceDrawerOpen(true);
  }

  function scopePayloadFromValue(value) {
    const trimmed = String(value || "").trim();
    if (!trimmed) return { unit_ref: null, topic_id: null };
    const isUuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(trimmed);
    return isUuid ? { topic_id: trimmed, unit_ref: null } : { unit_ref: trimmed, topic_id: null };
  }

  async function uploadResource(event) {
    event.preventDefault();
    if (!resourceFile) return;
    const form = event.currentTarget;
    const manualScope = Boolean(String(resourceUnitRef || "").trim());
    setBusy(true);
    setError("");
    try {
      const res = await runAiOperation({
        title: manualScope ? "Processing & indexing uploaded material" : "Detecting unit and topic for upload",
        subtitle: fileResourceTitle || resourceFile.name,
        execute: async (opId) =>
          api.uploadClassroomResource(
            classroomId,
            resourceFile,
            fileResourceTitle,
            resourceKind,
            resourceUnitRef,
            opId,
            manualScope,
          ),
        summarize: (out) => {
          const matchNote = out?.topic_match?.match_reason ? ` · ${out.topic_match.match_reason}` : "";
          if (out?.pending_approval) {
            return `Detected scope for "${out?.title || fileResourceTitle}"${matchNote}. Waiting for confirmation before indexing.`;
          }
          return `Uploaded and indexed "${out?.title || fileResourceTitle}" (${out?.rag_chunks || 0} chunks)${matchNote}`;
        },
      });
      setFileResourceTitle("");
      setResourceFile(null);
      setResourceUnitRef("");
      form.reset();
      setResourceDrawerOpen(false);
      await loadStream();
      await loadTab("Classwork");
      if (res?.pending_approval) {
        setPendingMaterialApproval({
          id: res.id,
          title: res.title || "",
          unit_ref: res.unit_ref || "",
          match_reason: res.topic_match?.match_reason || "",
          matched_unit_no: res.topic_match?.matched_unit_no || null,
          scope: res.topic_match?.scope || "",
          covered_topic_titles: res.topic_match?.covered_topic_titles || [],
        });
        toast.info("Unit/topic detected — confirm whether it is correct before indexing & syncing.");
      } else {
        const matchNote = res?.topic_match?.match_reason ? ` · ${res.topic_match.match_reason}` : "";
        toast.success(`Uploaded and indexed (${res.rag_chunks || 0} chunks)${matchNote}`);
      }
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function confirmPendingMaterial(event) {
    event.preventDefault();
    if (!pendingMaterialApproval) return;
    setBusy(true);
    setError("");
    try {
      const res = await runAiOperation({
        title: "Indexing & syncing confirmed material",
        subtitle: pendingMaterialApproval.title,
        execute: async (opId) =>
          api.updateClassroomResource(
            classroomId,
            pendingMaterialApproval.id,
            {
              title: pendingMaterialApproval.title,
              ...scopePayloadFromValue(pendingMaterialApproval.unit_ref),
              confirm_index: true,
            },
            opId,
          ),
        summarize: (out) =>
          `Confirmed "${out?.title || pendingMaterialApproval.title}" and indexed ${out?.rag_chunks || 0} chunk(s).`,
      });
      setPendingMaterialApproval(null);
      await loadStream();
      await loadTab("Classwork");
      toast.success(`Material confirmed and indexed (${res.rag_chunks || 0} chunk(s)).`);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function cancelPendingMaterial() {
    if (!pendingMaterialApproval) return;
    setBusy(true);
    setError("");
    try {
      await api.deleteClassroomResource(classroomId, pendingMaterialApproval.id);
      setPendingMaterialApproval(null);
      await loadStream();
      await loadTab("Classwork");
      toast.info("Cancelled upload and discarded unindexed draft.");
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function saveEditedResource(event) {
    event.preventDefault();
    if (!editingResource) return;
    setBusy(true);
    setError("");
    try {
      const res = await runAiOperation({
        title: "Updating & syncing material",
        subtitle: editingResource.title,
        execute: async (opId) =>
          api.updateClassroomResource(
            classroomId,
            editingResource.id,
            {
              title: editingResource.title,
              ...scopePayloadFromValue(editingResource.unit_ref),
              confirm_index: true,
            },
            opId,
          ),
        summarize: (out) =>
          `Updated "${out?.title || editingResource.title}" (${out?.rag_chunks || 0} chunk(s) synced).`,
      });
      setEditingResource(null);
      await loadStream();
      await loadTab("Classwork");
      toast.success(`Updated "${res.title}"${res.unit_label ? ` · ${res.unit_label}` : ""}.`);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function deleteMaterialResource(resource) {
    const ok = await confirm({
      title: "Delete uploaded material?",
      message: `Remove "${resource.title}" from Stream, Classwork materials, and the AI knowledge index? This cannot be undone.`,
      tone: "danger",
      confirmLabel: "Delete material",
    });
    if (!ok) return;
    setBusy(true);
    setError("");
    try {
      await api.deleteClassroomResource(classroomId, resource.id);
      if (pendingMaterialApproval?.id === resource.id) {
        setPendingMaterialApproval(null);
      }
      if (editingResource?.id === resource.id) {
        setEditingResource(null);
      }
      await loadStream();
      await loadTab("Classwork");
      toast.success(`Deleted "${resource.title}".`);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function toggleSyllabusCoverage(topic, covered) {
    setBusy(true);
    setError("");
    try {
      const result = await api.updateSyllabusCoverage(classroomId, topic.id, covered);
      await loadTab("Classwork");
      if (topic.kind === "UNIT") {
        toast.success(
          `Unit ${topic.unit_no} ${covered ? "marked covered" : "marked not covered"} (${result.updated_topics} topics).`,
        );
      } else {
        toast.success(
          `Topic updated · Unit ${result.unit_no} ${result.unit_covered ? "covered" : "in progress"}.`,
        );
      }
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function generateAIQuiz(event) {
    event.preventDefault();
    const topicId = selectedAiTopicId;
    if (!topicId) return;
    setBusy(true);
    setError("");
    try {
      const created = await runAiOperation({
        title: "Creating AI topic quiz",
        subtitle: coveredTopics.find((t) => t.id === topicId)?.title || "",
        execute: async (opId) => api.createAITopicQuiz(classroomId, { topic_id: topicId }, opId),
        summarize: (res) =>
          `Created ${res.questions} questions using ${res.model} and notified ${res.students_scheduled} students.`,
      });
      await loadTab("Classwork");
      const quiz = await api.classroomQuiz(classroomId, created.id);
      setActiveQuiz(quiz);
      setQuizAnswers({});
      setQuizResult(null);
      toast.success(`Created ${created.questions}-question quiz and notified ${created.students_scheduled} students.`);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function generateAIQuizFromResource(resource) {
    setBusy(true);
    setError("");
    try {
      const created = await runAiOperation({
        title: "Creating AI quiz from file",
        subtitle: resource.title,
        execute: async (opId) =>
          api.createAITopicQuiz(classroomId, { resource_id: resource.id }, opId),
        summarize: (res) =>
          `Created ${res.questions} questions from "${resource.title}" using ${res.model}.`,
      });
      await loadTab("Classwork");
      const quiz = await api.classroomQuiz(classroomId, created.id);
      setActiveQuiz(quiz);
      setQuizAnswers({});
      setQuizResult(null);
      toast.success(`Created ${created.questions}-question quiz from "${resource.title}".`);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function openQuiz(test) {
    setBusy(true);
    setError("");
    try {
      const quiz = await api.classroomQuiz(classroomId, test.id);
      setSelectedTest(null);
      setActiveQuiz(quiz);
      setQuizAnswers({});
      setQuizResult(quiz.result || null);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  function closeQuiz() {
    setActiveQuiz(null);
    setQuizResult(null);
    if (quizParam) {
      navigate(`/classrooms/${classroomId}?tab=${faculty ? "Cohort&sub=quizzes" : "Classwork"}`, {
        replace: true,
      });
    }
  }

  async function downloadTopicStudySheet(overrideTopicId = null) {
    const notedTopics = syllabusTopics.filter((topic) => Boolean(topic.has_notes));
    const selectedTopicId =
      typeof overrideTopicId === "string" && overrideTopicId
        ? overrideTopicId
        : (guideTopicId && notedTopics.some((topic) => topic.id === guideTopicId)
            ? guideTopicId
            : notedTopics[0]?.id) || "";
    const topic = (classwork.units || []).find(
      (row) => row.kind === "TOPIC" && row.id === selectedTopicId,
    );
    if (!topic) return;
    setBusy(true);
    setError("");
    try {
      const blob = await runAiOperation({
        title: "Preparing AI topic study sheet",
        subtitle: topic.title,
        execute: async (opId) => api.downloadTopicStudySheet(classroomId, topic.id, opId),
        summarize: () => `Generated downloadable study sheet PDF for ${topic.title}.`,
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      const slug = topic.title
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-|-$/g, "");
      link.href = url;
      link.download = `axiom-${slug || "topic"}-study-sheet.pdf`;
      document.body.append(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      toast.success(`Study sheet PDF ready for ${topic.title}.`);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function submitQuiz(event) {
    event.preventDefault();
    if (!activeQuiz) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.submitClassroomQuiz(
        classroomId,
        activeQuiz.id,
        activeQuiz.questions.map((question) => ({
          question_id: question.id,
          selected_option: Number(quizAnswers[question.id]),
        })),
      );
      setQuizResult(result);
      setActiveQuiz((current) => (current ? { ...current, attempted: true } : current));
      toast.success(
        `Quiz scored: ${result.correct_count}/${result.total_questions} correct (${result.percent}%).`,
      );
      await loadTab("Classwork");
      if (!faculty) {
        const week = await api.classroomWeek(classroomId, user.id);
        setStudentWeek(week.week);
      }
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function evaluateStudents(method) {
    setBusy(true);
    setError("");
    try {
      const result = await runAiOperation({
        title: "Evaluating classroom students",
        subtitle: method === "TEST" ? "Topic quizzes only" : "Topic quizzes & marks",
        execute: async (opId) => api.evaluateCriticalStudents(classroomId, method, opId),
        summarize: (res) =>
          `Evaluated ${res.students} students · ${res.critical} student(s) need intervention.`,
      });
      await loadTab("Cohort");
      setCohortSubTab("overview");
      toast.success(`Review complete: ${result.critical} of ${result.students} need intervention.`);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function scanSyllabusFile(event) {
    event.preventDefault();
    if (!syllabusFile || !classroom) return;
    await readSyllabusOutline({
      file: syllabusFile,
      title: syllabusFile.name.replace(/\.pdf$/i, ""),
    });
  }

  async function readExistingSyllabus(resourceId) {
    if (!resourceId || !classroom) return;
    const resource = (classwork.resources || []).find((item) => item.id === resourceId);
    await readSyllabusOutline({ resourceId, title: resource?.title || "" });
  }

  async function readSyllabusOutline({ file = null, resourceId = null, title = "" }) {
    if (!classroom) return;
    setBusy(true);
    setError("");
    try {
      const result = await runAiOperation({
        title: "Reading and mapping syllabus",
        subtitle: title || classroom.subject_code,
        execute: async (opId) =>
          api.scanClassroomSyllabus(classroomId, {
            file,
            resourceId,
            title,
            subjectCode: classroom.subject_code,
            subjectName: classroom.subject_name,
            operationId: opId,
          }),
        summarize: (res) =>
          res?.cached
            ? `Loaded cached 5-unit outline for page(s) ${(res.source_pages || []).join(", ") || "1"} (0 AI tokens spent).`
            : `Extracted 5 units from page(s) ${(res.source_pages || []).join(", ") || "1"} of ${res.page_count} page(s) (${res.extraction_mode} mode). Review and approve.`,
      });
      setSyllabusOutline(result);
      setReplaceSyllabus(hasSyllabus);
      await loadStream();
      await loadTab("Classwork");
      toast.success(
        result?.cached
          ? "Loaded cached syllabus outline (0 AI tokens used). Review and approve."
          : "Syllabus outline extracted from relevant page(s). Review and approve.",
      );
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function registerSyllabus(event) {
    event.preventDefault();
    if (!syllabusOutline) return;
    setBusy(true);
    setError("");
    try {
      const result = await runAiOperation({
        title: "Registering classroom syllabus",
        subtitle: classroom.subject_code,
        execute: async (opId) =>
          api.registerClassroomSyllabus(
            classroomId,
            {
              resource_id: syllabusOutline.resource_id,
              subject_code: classroom.subject_code,
              subject_name: classroom.subject_name,
              units: syllabusOutline.units,
              replace_existing: replaceSyllabus || hasSyllabus,
            },
            opId,
          ),
        summarize: (res) =>
          `Registered ${res.units} units and ${res.topics} topics (structure only — upload notes to index study content).`,
      });
      setSyllabusOutline(null);
      setSyllabusFile(null);
      setReplaceSyllabus(false);
      setSyllabusDrawerOpen(false);
      await loadTab("Cohort");
      setTab("Cohort");
      toast.success(`Registered ${result.units} units and ${result.topics} topics.`);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  function updateSyllabusUnit(unitIndex, patch) {
    setSyllabusOutline((current) => ({
      ...current,
      units: current.units.map((unit, index) => (index === unitIndex ? { ...unit, ...patch } : unit)),
    }));
  }

  function updateSyllabusTopic(unitIndex, topicIndex, patch) {
    setSyllabusOutline((current) => ({
      ...current,
      units: current.units.map((unit, index) =>
        index === unitIndex
          ? {
              ...unit,
              topics: unit.topics.map((topic, topicIndexNow) =>
                topicIndexNow === topicIndex ? { ...topic, ...patch } : topic,
              ),
            }
          : unit,
      ),
    }));
  }

  function changeSyllabusTopics(unitIndex, transform) {
    setSyllabusOutline((current) => ({
      ...current,
      units: current.units.map((unit, index) =>
        index === unitIndex ? { ...unit, topics: transform(unit.topics) } : unit,
      ),
    }));
  }

  async function syncKnowledgeIndex() {
    setBusy(true);
    setError("");
    try {
      const finalJob = await runAiOperation({
        title: "Syncing AI knowledge index",
        subtitle: classroom?.subject_code || "",
        initialSteps: [
          { key: "start", label: "Starting classroom knowledge indexing", status: "running" },
        ],
        execute: async (_opId, helpers) => {
          let job = await api.ragIngest({
            classroom_id: classroomId,
            subject_id: classroom?.subject_id || null,
          });
          const seenPhases = new Set();
          const deadline = Date.now() + 15 * 60 * 1000;
          while (job?.status === "running" && Date.now() < deadline) {
            const phaseKey = job.phase || "working";
            for (const prev of seenPhases) {
              if (prev !== phaseKey) helpers.setStep(prev, null, "done");
            }
            seenPhases.add(phaseKey);
            helpers.setStep(
              phaseKey,
              job.message || "Indexing classroom sources",
              "running",
              `${job.progress ?? 0}% complete`,
            );
            await new Promise((resolve) => setTimeout(resolve, 1100));
            job = await api.ragIngestStatus({ job_id: job.job_id });
          }
          if (job?.status === "failed") {
            throw new Error(job.error || "AXIOM could not finish building the knowledge index.");
          }
          for (const prev of seenPhases) helpers.setStep(prev, null, "done");
          helpers.setStep("start", "Started knowledge indexing", "done");
          helpers.setStep(
            "done",
            "Knowledge index synchronized",
            "done",
            `${job?.result?.total_chunks ?? 0} chunks · ${job?.result?.embedding_mode || "ready"}`,
          );
          return job;
        },
        summarize: (job) => {
          const res = job?.result || {};
          return `Indexed ${res.total_chunks ?? 0} chunks across ${res.total_documents ?? 0} sources (${res.embedding_mode || "ready"}).`;
        },
      });
      await loadTab("Classwork");
      const res = finalJob?.result || {};
      toast.success(`AI Knowledge synchronized (${res.total_chunks ?? 0} chunks).`);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function downloadResource(resource) {
    setError("");
    try {
      const file = await api.downloadClassroomResource(classroomId, resource.id);
      const url = URL.createObjectURL(file);
      const link = document.createElement("a");
      link.href = url;
      link.download = resource.title || "classroom-resource";
      document.body.append(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    }
  }

  async function inspectMarks() {
    if (!marksFile) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.inspectClassMarks(classroomId, marksFile);
      setMapping(JSON.stringify(result.suggested_mapping || {}, null, 2));
      toast.info("Suggested column mapping loaded. Review and import.");
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function importMarks(event) {
    event.preventDefault();
    if (!marksFile) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.importClassMarks(classroomId, marksFile, JSON.parse(mapping || "{}"));
      setMarksFile(null);
      setMapping("");
      setMarksImportOpen(false);
      await loadStream();
      setClassification(await api.classroomClassification(classroomId));
      setTab("Marks");
      await loadTab("Marks");
      toast.success(`Marks imported: ${result.valid_rows} rows saved, ${result.rejected_rows} rejected.`);
    } catch (problem) {
      const msg = problem instanceof SyntaxError ? "Column mapping must be valid JSON." : problem.message;
      setError(msg);
      toast.error(msg);
    } finally {
      setBusy(false);
    }
  }

  async function toggleCode() {
    setBusy(true);
    setError("");
    try {
      const nextActive = !classroom.join_code_active;
      await api.setClassroomJoinCode(classroomId, nextActive);
      await loadClassroom();
      toast.success(nextActive ? "Join code activated." : "Join code deactivated.");
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function regenerateCode() {
    const ok = await confirm({
      title: "Regenerate join code?",
      message: "The previous join code will stop working for new students. Already enrolled students stay enrolled.",
      confirmLabel: "Regenerate code",
      tone: "primary",
    });
    if (!ok) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.regenerateJoinCode(classroomId);
      setClassroom((current) => ({
        ...current,
        join_code: result.join_code,
        join_code_active: true,
      }));
      toast.success(`New join code: ${result.join_code}`);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function copyJoinCode() {
    if (!classroom?.join_code) return;
    try {
      await navigator.clipboard?.writeText(classroom.join_code);
      toast.success(`Copied join code ${classroom.join_code}`);
    } catch {
      toast.info(`Join code: ${classroom.join_code}`);
    }
  }

  async function archive() {
    const ok = await confirm({
      title: "Archive this classroom?",
      message: "Students will no longer be able to join it, and it will move out of your active classrooms list.",
      confirmLabel: "Archive classroom",
      cancelLabel: "Keep classroom",
      tone: "danger",
    });
    if (!ok) return;
    setBusy(true);
    setError("");
    try {
      await api.archiveClassroom(classroomId);
      toast.success("Classroom archived.");
      navigate(faculty ? "/classrooms" : "/student", { replace: true });
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function createCriticalPlans() {
    setBusy(true);
    setError("");
    try {
      const result = await runAiOperation({
        title: "Creating intervention plans",
        subtitle: "Critical cohort",
        execute: async (opId) => api.createCriticalClassroomPlans(classroomId, opId),
        summarize: (res) =>
          res.created
            ? `Created ${res.created} intervention plan${res.created === 1 ? "" : "s"}.`
            : res.message || "No critical students found.",
      });
      await loadTab("Cohort");
      toast.success(
        result.created
          ? `Created ${result.created} intervention plan${result.created === 1 ? "" : "s"}.`
          : result.message,
      );
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function createStudentWeek() {
    if (!user?.id) return;
    setBusy(true);
    setError("");
    try {
      const result = await runAiOperation({
        title: "Building your weekly study plan",
        subtitle: classroom?.subject_code || "",
        execute: async (opId) => api.createClassroomWeek(classroomId, user.id, null, opId),
        summarize: (res) =>
          `Saved revision ${res.week?.revision_no} with ${res.week?.sessions || 0} study sessions.`,
      });
      setStudentWeek(result.week);
      setStudentProgress((await api.classroomProgress(classroomId, user.id)).progress);
      toast.success(`Study week revision ${result.week?.revision_no} saved.`);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function checkIn(task, status) {
    setBusy(true);
    setError("");
    try {
      await api.checkInClassroomTask(classroomId, user.id, task.id, {
        status,
        difficulty: checkinDifficulty,
        minutes_spent: Number(checkinMinutes || task.estimated_minutes),
      });
      const [week, progress] = await Promise.all([
        api.classroomWeek(classroomId, user.id),
        api.classroomProgress(classroomId, user.id),
      ]);
      setStudentWeek(week.week);
      setStudentProgress(progress.progress);
      setActiveClassworkTaskId((current) => (current === task.id ? null : current));
      toast.success(
        status === "DONE"
          ? "Check-in saved. Progress updated."
          : "Marked missed. You can recover this task into an open slot.",
      );
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function recoverClassroomTasks() {
    setBusy(true);
    setError("");
    try {
      const result = await api.recoverClassroomTasks(classroomId, user.id, studentWeek?.week_start);
      const [week, progress] = await Promise.all([
        api.classroomWeek(classroomId, user.id),
        api.classroomProgress(classroomId, user.id),
      ]);
      setStudentWeek(week.week);
      setStudentProgress(progress.progress);
      toast.info(
        `${result.moved.length} missed task${result.moved.length === 1 ? "" : "s"} recovered; ${result.unplaced.length} could not fit this week.`,
      );
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function openTest(test) {
    setBusy(true);
    setError("");
    try {
      const result = await api.classroomTest(classroomId, test.id);
      setActiveQuiz(null);
      setSelectedTest(result);
      setTestMarks(
        Object.fromEntries((result.results || []).map((row) => [row.student_id, row.marks ?? ""])),
      );
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function saveTestResults(event) {
    event.preventDefault();
    if (!selectedTest) return;
    if (Number(selectedTest.questions_count) > 0) {
      setError("Quiz marks are recorded automatically from student attempts and cannot be edited by faculty.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const results = (selectedTest.results || []).map((row) => ({
        student_id: row.student_id,
        marks: testMarks[row.student_id] === "" ? null : Number(testMarks[row.student_id]),
      }));
      const result = await api.recordClassroomTestResults(classroomId, selectedTest.id, results);
      setSelectedTest(result);
      setTestMarks(
        Object.fromEntries((result.results || []).map((row) => [row.student_id, row.marks ?? ""])),
      );
      await loadTab("Classwork");
      setClassification(await api.classroomClassification(classroomId));
      toast.success("Test results saved.");
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function generateFollowUp() {
    setBusy(true);
    setError("");
    try {
      const result = await api.generateClassroomFollowUpReport(classroomId);
      setFollowUpReports((await api.classroomFollowUpReports(classroomId)).reports || []);
      toast.success(`Follow-up report for ${result.period} stored.`);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function shareFollowUp(report) {
    setBusy(true);
    setError("");
    try {
      await api.shareClassroomFollowUpReport(classroomId, report.id);
      setFollowUpReports((await api.classroomFollowUpReports(classroomId)).reports || []);
      await loadStream();
      toast.success("Follow-up summary shared as a classroom notice.");
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function downloadFollowUpPdf(report) {
    setError("");
    try {
      const blob = await api.downloadBlob(
        `/classrooms/${classroomId}/follow-up-reports/${report.id}/pdf`,
      );
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `axiom-followup-${report.id}.pdf`;
      document.body.append(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    }
  }

  function sortCohort(key) {
    setCohortSort((current) => ({
      key,
      direction: current.key === key && current.direction === "asc" ? "desc" : "asc",
    }));
  }

  const cohortRows = useMemo(() => {
    const q = cohortSearch.trim().toLowerCase();
    const list = (classification?.students || []).filter((row) => {
      if (!q) return true;
      return (
        row.full_name?.toLowerCase().includes(q) ||
        row.roll_number?.toLowerCase().includes(q) ||
        bandLabel(row.band).toLowerCase().includes(q)
      );
    });
    return [...list].sort((left, right) => {
      const leftValue = left[cohortSort.key];
      const rightValue = right[cohortSort.key];
      const comparison =
        typeof leftValue === "number" && typeof rightValue === "number"
          ? leftValue - rightValue
          : String(leftValue ?? "").localeCompare(String(rightValue ?? ""));
      return cohortSort.direction === "asc" ? comparison : -comparison;
    });
  }, [classification?.students, cohortSearch, cohortSort]);

  const filteredStudents = useMemo(() => {
    const q = studentSearch.trim().toLowerCase();
    if (!q) return people.students || [];
    return (people.students || []).filter(
      (person) =>
        person.full_name?.toLowerCase().includes(q) ||
        person.roll_number?.toLowerCase().includes(q),
    );
  }, [people.students, studentSearch]);

  const filteredMarks = useMemo(() => {
    const q = marksSearch.trim().toLowerCase();
    if (!q) return marks.marks || [];
    return (marks.marks || []).filter(
      (row) =>
        row.student_name?.toLowerCase().includes(q) ||
        row.roll_number?.toLowerCase().includes(q) ||
        row.assessment?.toLowerCase().includes(q),
    );
  }, [marks.marks, marksSearch]);

  const activeClassworkEntry = useMemo(() => {
    if (!activeClassworkTaskId || !studentWeek?.days?.length) return null;
    for (const day of studentWeek.days) {
      const found = (day.tasks || []).find((row) => row.id === activeClassworkTaskId);
      if (found) return { day, task: found };
    }
    return null;
  }, [activeClassworkTaskId, studentWeek]);

  const classworkContext = useMemo(() => {
    if (!activeClassworkEntry) return null;
    const { task } = activeClassworkEntry;
    const quizzesWithQuestions = (classwork.tests || []).filter((item) => item.questions_count > 0);
    const matchingQuiz =
      (task.topic_quiz_id &&
        quizzesWithQuestions.find((item) => String(item.id) === String(task.topic_quiz_id))) ||
      (task.topic_id &&
        quizzesWithQuestions.find((item) => String(item.topic_id || "") === String(task.topic_id))) ||
      (task.unit_ref &&
        quizzesWithQuestions.find(
          (item) => String(item.unit_ref || item.unit_from || "") === String(task.unit_ref),
        )) ||
      null;
    const studyTopic =
      (task.topic_id && syllabusTopics.find((item) => String(item.id) === String(task.topic_id))) ||
      (task.unit_ref &&
        syllabusTopics.find((item) => String(item.unit_no) === String(task.unit_ref))) ||
      null;
    const matchingResources = (classwork.resources || []).filter((item) => {
      if (task.topic_id && String(item.unit_ref || "") === String(task.topic_id)) return true;
      if (task.unit_ref && String(item.unit_ref || "") === String(task.unit_ref)) return true;
      return item.kind === "SYLLABUS" || item.kind === "NOTE";
    });
    const priorities = intervention?.plan?.priorities || [];
    const matchingPriority =
      priorities.find(
        (item) =>
          (task.topic && item.topic === task.topic) ||
          (task.unit_ref && String(item.unit_ref || "") === String(task.unit_ref)),
      ) ||
      priorities[0] ||
      null;
    const quizRequired = Boolean(task.topic_quiz_required);
    const quizPending = quizRequired && !task.topic_quiz_complete;
    return {
      matchingQuiz,
      studyTopic,
      matchingResources: matchingResources.slice(0, 6),
      matchingPriority,
      quizRequired,
      quizPending,
    };
  }, [activeClassworkEntry, classwork.tests, classwork.resources, syllabusTopics, intervention]);

  const syllabusSetupProps = {
    classroom,
    syllabusResources,
    selectedSyllabusResourceId,
    onSelectSyllabusResourceId: setSyllabusResourceId,
    syllabusFile,
    onSelectSyllabusFile: setSyllabusFile,
    onReadExisting: readExistingSyllabus,
    onScanFile: scanSyllabusFile,
    syllabusOutline,
    onUpdateUnit: updateSyllabusUnit,
    onUpdateTopic: updateSyllabusTopic,
    onChangeTopics: changeSyllabusTopics,
    replaceSyllabus,
    onToggleReplace: setReplaceSyllabus,
    hasExistingUnits: hasSyllabus,
    onRegister: registerSyllabus,
    onDiscard: () => {
      setSyllabusOutline(null);
      setReplaceSyllabus(false);
    },
    busy,
    aiBusy: isAiBusy,
  };

  if (!classroom && !error) {
    return <p className="py-8 text-sm text-faint">Loading classroom...</p>;
  }
  if (!classroom) {
    return (
      <div className="space-y-3">
        <ErrorNote message={error} />
        <Link className="btn btn-quiet" to={faculty ? "/classrooms" : "/student"}>
          Back to classrooms
        </Link>
      </div>
    );
  }

  const facultyMenuItems = faculty
    ? [
        {
          id: "syllabus",
          label: hasSyllabus ? "View / Replace syllabus" : "Upload syllabus",
          icon: "book",
          onClick: () => setSyllabusDrawerOpen(true),
        },
        {
          id: "sync-rag",
          label: "Sync AI knowledge index",
          icon: "refresh",
          disabled: busy || isAiBusy,
          onClick: syncKnowledgeIndex,
        },
        {
          id: "regen-code",
          label: "Regenerate join code",
          icon: "refresh",
          disabled: busy,
          dividerBefore: true,
          onClick: regenerateCode,
        },
        {
          id: "toggle-code",
          label: classroom.join_code_active ? "Deactivate join code" : "Activate join code",
          icon: classroom.join_code_active ? "lock" : "unlock",
          disabled: busy,
          onClick: toggleCode,
        },
        {
          id: "archive",
          label: "Archive classroom",
          icon: "trash",
          tone: "danger",
          dividerBefore: true,
          disabled: busy,
          onClick: archive,
        },
      ]
    : [];

  const activeUnit =
    syllabusUnits.find((unit) => unit.unit_no === activeUnitNo) || syllabusUnits[0] || null;
  const activeUnitTopics = syllabusTopics.filter(
    (topic) => topic.unit_no === (activeUnit?.unit_no ?? activeUnitNo),
  );
  const coveredCount = coveredTopics.length;
  const totalTopicsCount = syllabusTopics.length;

  const isLockedTab = needsSyllabusSetup && (tab === "Cohort" || tab === "Follow-up");

  return (
    <div className="space-y-5">
      {/* Compact Classroom Header */}
      <header className="rounded-2xl border border-line bg-surface p-4 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="eyebrow">
              {classroom.subject_code} · Section {classroom.section} · Semester {classroom.semester}
            </p>
            <h2 className="mt-1 text-[1.45rem] leading-tight">{classroom.subject_name}</h2>
            <p className="mt-1 text-xs text-soft">
              {classroom.term} · {classroom.academic_year} · {classroom.enrollment_count} students
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {faculty && hasSyllabus ? (
              <button
                type="button"
                className="btn btn-quiet rounded-full px-3 py-1.5 text-xs"
                onClick={() => setSyllabusDrawerOpen(true)}
                title="View syllabus topic map and coverage"
              >
                <Icon name="checkCircle" size={14} className="text-good" />
                <span>
                  Syllabus · {coveredCount}/{totalTopicsCount} covered
                </span>
              </button>
            ) : faculty && classworkLoaded ? (
              <span className="inline-flex items-center gap-1.5 rounded-pill border border-warn/40 bg-warn-soft px-3 py-1 text-xs font-medium text-warn">
                <Icon name="alert" size={14} />
                <span>Syllabus setup required</span>
              </span>
            ) : null}

            {faculty && classroom.join_code_active && classroom.join_code ? (
              <button
                type="button"
                onClick={copyJoinCode}
                title="Click to copy classroom join code"
                className="btn btn-quiet rounded-full px-3 py-1.5 text-xs"
              >
                <span className="text-faint">Code</span>
                <span className="font-mono font-semibold tracking-[0.12em] text-ink">
                  {classroom.join_code}
                </span>
                <Icon name="copy" size={13} className="text-soft" />
              </button>
            ) : faculty ? (
              <span className="inline-flex items-center gap-1.5 rounded-pill border border-line bg-paper px-2.5 py-1 text-xs text-faint">
                <Icon name="lock" size={12} />
                <span>Code inactive</span>
              </span>
            ) : null}

            {faculty ? <ActionMenu label="Classroom options" items={facultyMenuItems} /> : null}
          </div>
        </div>
      </header>

      <ErrorNote message={error} />

      {/* Student Academic View & Critical Weekly Support */}
      {!faculty ? (
        <div className="space-y-4">
          <section
            className="card card-pad space-y-2"
            aria-labelledby="student-classification-title"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="eyebrow">Your classroom standing</p>
                <h3 id="student-classification-title" className="text-lg">
                  Classification &amp; evidence
                </h3>
              </div>
              {classification?.classification ? (
                <div className="flex items-center gap-2.5">
                  <Badge
                    value={classification.classification.band}
                    label={bandLabel(classification.classification.band)}
                  />
                  <span className="num text-sm font-semibold">
                    {classification.classification.score == null
                      ? "—"
                      : `${classification.classification.score.toFixed(1)}%`}
                  </span>
                </div>
              ) : null}
            </div>
            {classification?.classification ? (
              <>
                <p className="text-sm leading-relaxed text-soft">
                  {classification.classification.reason}
                </p>
                {classification.classification.trend_signal ? (
                  <p className="text-xs text-soft">{classification.classification.trend_signal}</p>
                ) : null}
                <details className="border-t border-line pt-2 text-xs">
                  <summary className="cursor-pointer font-medium text-soft hover:text-accent">
                    Assessment contributions
                  </summary>
                  {(classification.classification.contributions || []).map((subject) => (
                    <div key={subject.subject_id} className="mt-2 space-y-1">
                      <p className="font-medium text-ink">
                        {subject.subject_code} - {subject.subject_name}:{" "}
                        {subject.subject_score == null
                          ? "no score"
                          : `${subject.subject_score.toFixed(1)}%`}
                      </p>
                      {subject.assessments.map((assessment) => (
                        <p key={assessment.assessment} className="text-soft">
                          {assessment.assessment.replaceAll("_", " ")}:{" "}
                          {assessment.present
                            ? `${assessment.marks}/${assessment.max_marks} (${assessment.percent.toFixed(1)}%) x ${(assessment.applied_weight * 100).toFixed(0)}% = ${assessment.weighted_points.toFixed(1)} pts`
                            : "no marks recorded"}
                        </p>
                      ))}
                    </div>
                  ))}
                </details>
              </>
            ) : (
              <p className="text-sm text-soft">
                Your assessment snapshot is not available yet. It will appear after classroom
                records are processed.
              </p>
            )}
          </section>

          {classification?.classification?.band === "CRITICAL" ? (
            <section className="card card-pad space-y-4" aria-labelledby="intervention-title">
              <header className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="eyebrow">Your weekly support</p>
                  <h3 id="intervention-title" className="text-lg">
                    Intervention &amp; study week
                  </h3>
                  <p className="mt-0.5 text-xs text-soft">
                    Built from your stored marks and unit/topic test evidence.
                  </p>
                </div>
                <button
                  className="btn btn-primary text-xs"
                  onClick={createStudentWeek}
                  disabled={busy || isAiBusy || !intervention?.plan}
                >
                  <Icon name="plan" size={14} />
                  <span>Build this week</span>
                </button>
              </header>

              {intervention?.plan ? (
                <div className="space-y-3 border-y border-line py-3">
                  <div>
                    <p className="eyebrow">
                      Plan version {intervention.plan.version} · {intervention.plan.engine}
                    </p>
                    <p className="mt-1 text-sm text-soft">{intervention.plan.explanation}</p>
                    <details className="mt-1.5 text-xs text-faint">
                      <summary className="cursor-pointer">Evidence used</summary>
                      <p className="mt-1">{intervention.plan.evidence_summary}</p>
                    </details>
                  </div>
                  <div className="grid gap-3 md:grid-cols-2">
                    {intervention.plan.priorities.map((priority) => (
                      <article
                        className="rounded-xl border border-line bg-paper p-3"
                        key={`${priority.rank}-${priority.unit_ref}-${priority.topic}`}
                      >
                        <p className="font-medium text-ink">
                          {priority.subject_code}
                          {priority.focus_kind === "UNIT"
                            ? ` · Unit ${priority.unit_ref}`
                            : priority.focus_kind === "TOPIC"
                              ? ` · ${priority.topic}`
                              : " · Subject focus"}
                        </p>
                        <p className="mt-1 text-xs text-soft">{priority.reason}</p>
                        <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-ink">
                          {priority.recommended_actions.map((action) => (
                            <li key={action}>{action}</li>
                          ))}
                        </ul>
                      </article>
                    ))}
                  </div>
                </div>
              ) : (
                <p className="text-sm text-soft">
                  Your classification is critical. Your faculty can generate the first plan from
                  the Cohort tab.
                </p>
              )}

              {studentWeek ? (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h4 className="font-medium">Week of {studentWeek.week_start}</h4>
                      <p className="text-xs text-faint">
                        Revision {studentWeek.revision_no} · {studentWeek.total_minutes} min ·{" "}
                        {studentWeek.sessions} sessions
                      </p>
                    </div>
                    <button
                      className="btn btn-quiet text-xs"
                      type="button"
                      onClick={recoverClassroomTasks}
                      disabled={busy || isAiBusy}
                    >
                      Recover missed work
                    </button>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <label htmlFor="checkin-difficulty">Difficulty</label>
                    <select
                      id="checkin-difficulty"
                      className="input w-auto py-1 text-xs"
                      value={checkinDifficulty}
                      onChange={(event) => setCheckinDifficulty(event.target.value)}
                    >
                      <option value="EASY">Easy</option>
                      <option value="MODERATE">Moderate</option>
                      <option value="DIFFICULT">Difficult</option>
                    </select>
                    <label htmlFor="checkin-minutes">Minutes</label>
                    <input
                      id="checkin-minutes"
                      className="input w-20 py-1 text-xs"
                      type="number"
                      min="0"
                      max="600"
                      placeholder="est."
                      value={checkinMinutes}
                      onChange={(event) => setCheckinMinutes(event.target.value)}
                    />
                    {studentProgress ? (
                      <span className="ml-auto text-soft">
                        {studentProgress.per_subject?.[0]?.done || 0}/
                        {studentProgress.per_subject?.[0]?.total || 0} completed
                      </span>
                    ) : null}
                  </div>
                  <div className="max-h-72 divide-y divide-line overflow-y-auto rounded-xl border border-line bg-paper px-3">
                    {studentWeek.days
                      .flatMap((day) => day.tasks.map((task) => ({ day, task })))
                      .map(({ day, task }) => {
                        const quizRequired = Boolean(task.topic_quiz_required);
                        const quizPending = quizRequired && !task.topic_quiz_complete;
                        const canCheckIn = task.status === "PENDING" || task.status === "MISSED";
                        return (
                          <article
                            key={task.id}
                            className="flex flex-wrap items-start justify-between gap-3 py-2.5"
                          >
                            <div className="min-w-0 flex-1">
                              <p className="text-sm font-medium">{task.activity}</p>
                              <p className="text-xs text-faint">
                                {day.label} · Unit {task.unit_ref || "—"}
                                {task.topic ? ` · ${task.topic}` : ""} · {task.estimated_minutes} min ·{" "}
                                {task.status.toLowerCase()}
                                {task.mastery_passed
                                  ? ` · Mastery ${task.mastery_percent}%`
                                  : task.has_classwork
                                    ? " · Micro-lesson ready"
                                    : ""}
                              </p>
                              {quizPending && canCheckIn ? (
                                <p className="mt-1 text-xs text-soft">
                                  Complete the linked AI topic quiz inside Classwork to unlock Done.
                                </p>
                              ) : null}
                            </div>
                            <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                              <button
                                className={`btn px-2.5 py-1 text-xs ${
                                  quizPending && canCheckIn ? "btn-primary" : "btn-quiet"
                                }`}
                                type="button"
                                onClick={() => setActiveClassworkTaskId(task.id)}
                                disabled={busy}
                              >
                                <Icon name="book" size={13} />
                                <span>{canCheckIn ? "Open Classwork" : "View Classwork"}</span>
                              </button>
                              {canCheckIn ? (
                                <>
                                  <button
                                    className={`btn px-2.5 py-1 text-xs ${
                                      quizPending ? "btn-quiet" : "btn-primary"
                                    }`}
                                    type="button"
                                    onClick={() => checkIn(task, "DONE")}
                                    disabled={busy || quizPending}
                                    title={
                                      quizPending
                                        ? "Complete the linked AI topic quiz in Classwork first"
                                        : "Mark task completed"
                                    }
                                  >
                                    Done
                                  </button>
                                  <button
                                    className="btn btn-quiet px-2.5 py-1 text-xs"
                                    type="button"
                                    onClick={() => checkIn(task, "MISSED")}
                                    disabled={busy}
                                  >
                                    Missed
                                  </button>
                                </>
                              ) : null}
                            </div>
                          </article>
                        );
                      })}
                  </div>
                </div>
              ) : (
                <p className="text-sm text-soft">
                  No weekly sessions stored yet. Build this week after your faculty creates your
                  intervention plan.
                </p>
              )}

              {followUpReports.length ? (
                <div className="border-t border-line pt-3">
                  <h4 className="text-sm font-semibold">Shared follow-up notices</h4>
                  <ul className="mt-2 space-y-2">
                    {followUpReports.map((report) => (
                      <li key={report.id} className="rounded-lg border border-line bg-paper p-3">
                        <p className="eyebrow">{report.period}</p>
                        <p className="mt-1 text-sm">{report.summary}</p>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </section>
          ) : null}
        </div>
      ) : null}

      {/* Non-blocking reminder when faculty switches to Students/Stream/Marks before Syllabus Setup */}
      {needsSyllabusSetup && !isLockedTab ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-warn/40 bg-warn-soft px-4 py-2.5 text-xs text-warn">
          <span>
            Complete <strong>Step 1: Upload Syllabus</strong> to unlock Cohort interventions, AI topic quizzes, and Follow-up reports.
          </span>
          <button
            type="button"
            className="btn btn-primary py-1 text-xs"
            onClick={() => setTab("Cohort")}
          >
            Complete Syllabus Setup
          </button>
        </div>
      ) : null}

      {/* First-Time Syllabus Setup Gate when syllabus isn't registered yet */}
      {isLockedTab ? <SyllabusSetupPanel {...syllabusSetupProps} /> : null}

      {/* FACULTY COHORT TAB (Main AI Hub: Cohort Interventions + Topics & Quizzes) */}
      {tab === "Cohort" && faculty && !isLockedTab ? (
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <SegmentedTabs
              ariaLabel="Cohort sections"
              value={cohortSubTab}
              onChange={setCohortSubTab}
              items={[
                { value: "overview", label: "Cohort & Interventions" },
                { value: "quizzes", label: `Topics & AI Quizzes (${classwork.tests?.length || 0})` },
              ]}
            />

            <div className="flex flex-wrap items-center gap-2">
              {cohortSubTab === "overview" ? (
                <>
                  <ActionMenu
                    label="Evaluate students"
                    icon="sliders"
                    buttonClassName="btn btn-quiet px-3 py-1.5 text-xs"
                    items={[
                      {
                        id: "eval-test",
                        label: "Evaluate from topic quizzes",
                        icon: "test",
                        disabled:
                          busy ||
                          isAiBusy ||
                          !classwork.tests?.some((t) => t.questions_count > 0),
                        onClick: () => evaluateStudents("TEST"),
                      },
                      {
                        id: "eval-both",
                        label: "Combine quizzes with marks",
                        icon: "analysis",
                        disabled:
                          busy ||
                          isAiBusy ||
                          !classwork.tests?.some((t) => t.questions_count > 0),
                        onClick: () => evaluateStudents("TEST_AND_MARKS"),
                      },
                    ]}
                  />
                  <button
                    className="btn btn-primary py-1.5 text-xs"
                    onClick={createCriticalPlans}
                    disabled={busy || isAiBusy || !classification?.distribution?.CRITICAL}
                  >
                    <Icon name="spark" size={14} />
                    <span>Create critical plans</span>
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  className="btn btn-quiet py-1.5 text-xs"
                  onClick={() => setSyllabusDrawerOpen(true)}
                >
                  <Icon name="book" size={14} />
                  <span>Full syllabus map</span>
                </button>
              )}
            </div>
          </div>

          {cohortSubTab === "overview" ? (
            !classification?.computed ? (
              <div className="card card-pad space-y-3">
                <p className="eyebrow">No cohort evaluation yet</p>
                <p className="text-sm text-soft">
                  Uploading marks or importing the roster does not classify students automatically.
                  Run an evaluation from topic quizzes—or combine topic quizzes with marks—when
                  you are ready to generate Critical, Watch, and On Track categories.
                </p>
                <div className="flex flex-wrap gap-2">
                  {classwork.tests?.some((t) => t.questions_count > 0) ? (
                    <>
                      <button
                        type="button"
                        className="btn btn-primary text-xs"
                        disabled={busy || isAiBusy}
                        onClick={() => evaluateStudents("TEST")}
                      >
                        Evaluate from topic quizzes
                      </button>
                      <button
                        type="button"
                        className="btn btn-quiet text-xs"
                        disabled={busy || isAiBusy}
                        onClick={() => evaluateStudents("TEST_AND_MARKS")}
                      >
                        Combine quizzes with marks
                      </button>
                    </>
                  ) : null}
                  <button
                    type="button"
                    className={`btn text-xs ${
                      classwork.tests?.some((t) => t.questions_count > 0)
                        ? "btn-quiet"
                        : "btn-primary"
                    }`}
                    onClick={() => setCohortSubTab("quizzes")}
                  >
                    Go to Topics &amp; AI Quizzes
                  </button>
                </div>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                  {Object.entries(classification.distribution || {}).map(([band, count]) => (
                    <div className="card px-3.5 py-2.5" key={band}>
                      <Badge value={band} label={bandLabel(band)} />
                      <p className="stat-value mt-1">{count}</p>
                    </div>
                  ))}
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2">
                  <input
                    className="input max-w-xs py-1.5 text-xs"
                    placeholder="Filter cohort by name, roll, or band..."
                    value={cohortSearch}
                    onChange={(event) => setCohortSearch(event.target.value)}
                    aria-label="Filter cohort"
                  />
                  <p className="text-xs text-faint">
                    Showing {cohortRows.length} of {classification.students?.length || 0} students
                  </p>
                </div>

                <div className="max-h-[28rem] overflow-auto rounded-xl border border-line bg-surface">
                  <table className="w-full min-w-[48rem] border-collapse text-sm">
                    <thead className="sticky top-0 z-[1] bg-surface">
                      <tr className="border-b border-line text-left">
                        <th className="px-3 py-2.5">
                          <button
                            type="button"
                            className="btn btn-quiet px-2 py-0.5 text-xs font-semibold"
                            onClick={() => sortCohort("full_name")}
                          >
                            Student {cohortSort.key === "full_name" ? (cohortSort.direction === "asc" ? "↑" : "↓") : ""}
                          </button>
                        </th>
                        <th className="table-head px-3 py-2.5">Roll number</th>
                        <th className="px-3 py-2.5">
                          <button
                            type="button"
                            className="btn btn-quiet px-2 py-0.5 text-xs font-semibold"
                            onClick={() => sortCohort("score")}
                          >
                            Score {cohortSort.key === "score" ? (cohortSort.direction === "asc" ? "↑" : "↓") : ""}
                          </button>
                        </th>
                        <th className="table-head px-3 py-2.5">Band</th>
                        <th className="px-3 py-2.5">
                          <button
                            type="button"
                            className="btn btn-quiet px-2 py-0.5 text-xs font-semibold"
                            onClick={() => sortCohort("trend_percent")}
                          >
                            Trend {cohortSort.key === "trend_percent" ? (cohortSort.direction === "asc" ? "↑" : "↓") : ""}
                          </button>
                        </th>
                        <th className="table-head px-3 py-2.5 text-right">Evidence</th>
                      </tr>
                    </thead>
                    <tbody>
                      {cohortRows.map((row) => (
                        <tr
                          className="border-b border-line last:border-0 hover:bg-paper/60"
                          key={row.student_id}
                        >
                          <td className="px-3 py-2.5 font-medium">{row.full_name}</td>
                          <td className="num px-3 py-2.5 text-xs text-soft">{row.roll_number}</td>
                          <td className="num px-3 py-2.5">
                            {row.score == null ? "—" : `${row.score.toFixed(1)}%`}
                          </td>
                          <td className="px-3 py-2.5">
                            <Badge value={row.band} label={bandLabel(row.band)} />
                          </td>
                          <td className="num px-3 py-2.5 text-xs text-soft">
                            {row.trend_percent == null
                              ? "—"
                              : `${row.trend_percent > 0 ? "+" : ""}${row.trend_percent.toFixed(1)} pts`}
                          </td>
                          <td className="px-3 py-2.5 text-right">
                            <button
                              type="button"
                              className="btn btn-quiet px-2.5 py-1 text-xs"
                              onClick={() => setCohortEvidenceRow(row)}
                            >
                              Details
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )
          ) : (
            /* Sub-tab: Topics & AI Quizzes */
            <div className="grid gap-4 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
              <div className="space-y-4">
                {/* Create AI Topic Quiz */}
                <form
                  className="card card-pad space-y-3"
                  onSubmit={generateAIQuiz}
                  aria-labelledby="ai-quiz-heading"
                >
                  <div>
                    <p className="eyebrow">AI Assessment</p>
                    <h3 id="ai-quiz-heading" className="text-base font-semibold">
                      Create an AI topic quiz
                    </h3>
                    <p className="mt-0.5 text-xs text-soft">
                      Mark a topic covered below and ensure uploaded notes exist for it. AXIOM
                      generates the 10-question quiz strictly from your uploaded study materials.
                    </p>
                  </div>
                  <div className="flex flex-wrap items-end gap-2">
                    <div className="min-w-[12rem] flex-1">
                      <label className="label" htmlFor="ai-quiz-topic">
                        Covered syllabus topic with notes
                      </label>
                      <select
                        id="ai-quiz-topic"
                        className="input"
                        value={selectedAiTopicId}
                        onChange={(event) => setAiQuizTopicId(event.target.value)}
                        required
                        disabled={!quizReadyTopics.length}
                      >
                        <option value="">
                          {!coveredTopics.length
                            ? "Mark a syllabus topic covered first"
                            : !quizReadyTopics.length
                              ? "Upload study notes for a covered topic first"
                              : "Choose a covered topic with notes"}
                        </option>
                        {coveredTopics.map((topic) => (
                          <option key={topic.id} value={topic.id} disabled={!topic.has_notes}>
                            Unit {topic.unit_no} · {topic.title}
                            {topic.has_notes
                              ? ` (${topic.note_count || 1} ${(topic.note_count || 1) === 1 ? "note" : "notes"})`
                              : " — No notes uploaded"}
                          </option>
                        ))}
                      </select>
                    </div>
                    <button
                      className="btn btn-primary shrink-0"
                      disabled={busy || isAiBusy || !selectedAiTopicId}
                    >
                      <Icon name="spark" size={15} />
                      <span>Create topic quiz</span>
                    </button>
                  </div>
                  {coveredTopics.length > 0 && quizReadyTopics.length < coveredTopics.length ? (
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-500/25 bg-amber-500/10 px-3 py-2 text-xs text-amber-800 dark:text-amber-200">
                      <span>
                        {quizReadyTopics.length === 0
                          ? "Covered topics need uploaded notes before creating a topic quiz (syllabus outlines are not used as study material)."
                          : `${coveredTopics.length - quizReadyTopics.length} covered topic(s) have no uploaded notes yet and cannot be quizzed.`}
                      </span>
                      <button
                        type="button"
                        className="btn btn-quiet px-2.5 py-1 text-xs"
                        onClick={() =>
                          openMaterialsUpload(coveredTopics.find((t) => !t.has_notes)?.unit_no)
                        }
                      >
                        <Icon name="upload" size={12} />
                        <span>Upload notes</span>
                      </button>
                    </div>
                  ) : null}
                </form>

                {/* Compact Unit-Tabbed Topic Coverage Selector */}
                <div className="card card-pad space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="eyebrow">Syllabus coverage</p>
                      <h4 className="text-sm font-semibold">Mark covered units &amp; topics</h4>
                    </div>
                    <span className="text-xs text-faint">
                      {coveredCount}/{totalTopicsCount} covered · {notedTopicsCount}/
                      {totalTopicsCount} with notes
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {syllabusUnits.map((unit) => (
                      <button
                        key={unit.id}
                        type="button"
                        onClick={() => setActiveUnitNo(unit.unit_no)}
                        className={`chip text-xs ${
                          (activeUnit?.unit_no ?? activeUnitNo) === unit.unit_no
                            ? "chip-active"
                            : ""
                        }`}
                      >
                        Unit {unit.unit_no}
                      </button>
                    ))}
                  </div>
                  {activeUnit ? (
                    <div className="space-y-2 rounded-xl border border-line bg-paper p-3">
                      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-2">
                        <div className="min-w-0">
                          <p className="text-xs font-semibold text-ink">
                            Unit {activeUnit.unit_no}: {activeUnit.title}
                          </p>
                          <p className="text-[0.7rem] text-faint">
                            {activeUnitTopics.filter((t) => t.has_notes).length}/
                            {activeUnitTopics.length} topics have uploaded notes
                          </p>
                        </div>
                        <div className="flex items-center gap-2">
                          {activeUnitTopics.some((t) => !t.has_notes) ? (
                            <button
                              type="button"
                              className="btn btn-quiet px-2.5 py-1 text-[0.7rem]"
                              onClick={() => openMaterialsUpload(activeUnit.unit_no)}
                            >
                              <Icon name="upload" size={12} />
                              <span>Upload Unit {activeUnit.unit_no} notes</span>
                            </button>
                          ) : null}
                          <label className="flex shrink-0 cursor-pointer items-center gap-1.5 text-xs text-soft">
                            <input
                              type="checkbox"
                              checked={activeUnit.coverage_status === "COVERED"}
                              onChange={(event) =>
                                toggleSyllabusCoverage(activeUnit, event.target.checked)
                              }
                              disabled={busy || isAiBusy}
                            />
                            <span>All covered</span>
                          </label>
                        </div>
                      </div>
                      <ul className="max-h-52 space-y-1.5 overflow-y-auto pr-1">
                        {activeUnitTopics.map((topic) => (
                          <li
                            key={topic.id}
                            className="flex items-center justify-between gap-2 rounded-lg border border-line bg-surface px-2.5 py-1.5 text-xs"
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
                                className="shrink-0 rounded-full border border-line bg-paper px-2 py-0.5 text-[0.68rem] text-faint"
                                title="No notes found for this topic. Upload notes in Stream → Materials before creating an AI quiz."
                              >
                                No notes
                              </span>
                            )}
                            <label className="flex shrink-0 cursor-pointer items-center gap-1.5 text-soft">
                              <input
                                type="checkbox"
                                checked={topic.coverage_status === "COVERED"}
                                onChange={(event) =>
                                  toggleSyllabusCoverage(topic, event.target.checked)
                                }
                                disabled={busy || isAiBusy}
                              />
                              <span>Covered</span>
                            </label>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </div>
              </div>

              {/* Quizzes & Assessments List */}
              <div className="card card-pad flex flex-col space-y-3">
                <div className="flex items-center justify-between gap-2 border-b border-line pb-2.5">
                  <div>
                    <p className="eyebrow">Classroom quizzes</p>
                    <h3 className="text-base font-semibold">Quizzes &amp; assessments</h3>
                  </div>
                  <div className="flex gap-1.5">
                    <button
                      type="button"
                      className="btn btn-quiet px-2.5 py-1 text-xs"
                      disabled={
                        busy ||
                        isAiBusy ||
                        !classwork.tests?.some((t) => t.questions_count > 0)
                      }
                      onClick={() => evaluateStudents("TEST")}
                    >
                      Identify critical
                    </button>
                  </div>
                </div>

                {classwork.tests?.length ? (
                  <ul className="max-h-[26rem] divide-y divide-line overflow-y-auto pr-1">
                    {classwork.tests.map((test) => (
                      <li
                        className="flex flex-wrap items-center justify-between gap-2 py-2.5"
                        key={test.id}
                      >
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm font-medium">{test.title}</p>
                          <p className="text-xs text-faint">
                            {test.kind === "BASELINE"
                              ? "Baseline across syllabus"
                              : test.syllabus_scope || `Unit ${test.unit_ref || test.unit_from}`}{" "}
                            · {test.scheduled_on} · {test.max_marks} marks
                            {test.questions_count ? ` · ${test.questions_count} AI Qs` : ""}
                          </p>
                        </div>
                        <div className="flex shrink-0 flex-wrap gap-1.5">
                          {test.questions_count ? (
                            <button
                              type="button"
                              className="btn btn-quiet px-2.5 py-1 text-xs"
                              onClick={() => openQuiz(test)}
                              disabled={busy}
                            >
                              Preview
                            </button>
                          ) : null}
                          <button
                            type="button"
                            className="btn btn-quiet px-2.5 py-1 text-xs"
                            onClick={() => openTest(test)}
                            disabled={busy}
                          >
                            Results
                          </button>
                        </div>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="py-4 text-sm text-soft">
                    No quizzes created yet. Generate a topic quiz or create one from an uploaded
                    file in Stream → Materials.
                  </p>
                )}
              </div>
            </div>
          )}
        </section>
      ) : null}

      {/* STUDENT CLASSWORK TAB */}
      {tab === "Classwork" && !faculty ? (
        <section className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            {/* Quizzes */}
            <div className="card card-pad space-y-3">
              <div>
                <p className="eyebrow">Assessments</p>
                <h3 className="text-base font-semibold">Quizzes &amp; topic checks</h3>
              </div>
              {classwork.tests?.length ? (
                <ul className="max-h-80 divide-y divide-line overflow-y-auto pr-1">
                  {classwork.tests.map((test) => (
                    <li
                      className="flex flex-wrap items-center justify-between gap-2 py-2.5"
                      key={test.id}
                    >
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-medium">{test.title}</p>
                        <p className="text-xs text-faint">
                          {test.kind === "BASELINE"
                            ? "Baseline"
                            : test.syllabus_scope || `Unit ${test.unit_ref || test.unit_from}`}{" "}
                          · {test.scheduled_on} · {test.max_marks} marks
                        </p>
                      </div>
                      {test.questions_count ? (
                        <button
                          type="button"
                          className="btn btn-primary px-3 py-1 text-xs"
                          onClick={() => openQuiz(test)}
                          disabled={busy}
                        >
                          Take / review
                        </button>
                      ) : (
                        <button
                          type="button"
                          className="btn btn-quiet px-3 py-1 text-xs"
                          onClick={() => openTest(test)}
                          disabled={busy}
                        >
                          View marks
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-soft">No quizzes assigned yet.</p>
              )}
            </div>

            {/* AI Topic Study Sheet + Materials */}
            <div className="space-y-4">
              <div className="card card-pad space-y-3">
                <div>
                  <p className="eyebrow">AI Study Guide</p>
                  <h3 className="text-base font-semibold">Download topic study sheet PDF</h3>
                  <p className="mt-0.5 text-xs text-soft">
                    Grounded explanation, study order, and practice questions from course notes.
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  {(() => {
                    const notedGuideTopics = syllabusTopics.filter((topic) => Boolean(topic.has_notes));
                    const activeGuideTopicId =
                      guideTopicId && notedGuideTopics.some((topic) => topic.id === guideTopicId)
                        ? guideTopicId
                        : notedGuideTopics[0]?.id || "";
                    return (
                      <>
                        <select
                          className="input min-w-[12rem] flex-1"
                          aria-label="Choose a topic for your study sheet"
                          value={activeGuideTopicId}
                          onChange={(event) => setGuideTopicId(event.target.value)}
                          disabled={!notedGuideTopics.length}
                        >
                          <option value="">
                            {notedGuideTopics.length
                              ? "Choose a topic with notes"
                              : "No study notes uploaded for this subject yet"}
                          </option>
                          {syllabusTopics.map((topic) => (
                            <option
                              value={topic.id}
                              key={topic.id}
                              disabled={!topic.has_notes}
                            >
                              Unit {topic.unit_no} · {topic.title}
                              {topic.has_notes ? "" : " — No notes uploaded"}
                            </option>
                          ))}
                        </select>
                        <button
                          className="btn btn-primary shrink-0"
                          type="button"
                          onClick={() => downloadTopicStudySheet()}
                          disabled={busy || isAiBusy || !activeGuideTopicId}
                        >
                          <Icon name="download" size={15} />
                          <span>Generate PDF</span>
                        </button>
                      </>
                    );
                  })()}
                </div>
              </div>

              <div className="card card-pad space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-base font-semibold">Materials &amp; syllabus</h3>
                  {syllabusUnits.length ? (
                    <button
                      type="button"
                      className="btn btn-quiet px-2.5 py-1 text-xs"
                      onClick={() => setSyllabusDrawerOpen(true)}
                    >
                      View syllabus map
                    </button>
                  ) : null}
                </div>
                {classwork.resources?.length ? (
                  <ul className="max-h-56 divide-y divide-line overflow-y-auto pr-1">
                    {classwork.resources.map((resource) => (
                      <li
                        className="flex items-center justify-between gap-2 py-2"
                        key={resource.id}
                      >
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium">{resource.title}</p>
                          <p className="text-[0.7rem] text-faint">{resource.kind}</p>
                        </div>
                        {resource.url ? (
                          <a
                            className="btn btn-quiet px-2.5 py-1 text-xs"
                            href={resource.url}
                            target="_blank"
                            rel="noreferrer"
                          >
                            Open link
                          </a>
                        ) : resource.download_url ? (
                          <button
                            className="btn btn-quiet px-2.5 py-1 text-xs"
                            type="button"
                            onClick={() => downloadResource(resource)}
                          >
                            Download
                          </button>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-soft">No materials attached yet.</p>
                )}
              </div>
            </div>
          </div>
        </section>
      ) : null}

      {/* STUDENTS TAB (Renamed from People) */}
      {tab === "Students" ? (
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="eyebrow">Classroom roster</p>
              <h3 className="text-lg">
                Students ({people.students?.length || 0}) · Faculty:{" "}
                {people.faculty?.full_name || classroom.owner_name}
              </h3>
            </div>
            {faculty ? (
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  className="btn btn-primary text-xs"
                  onClick={() => setRosterPanelOpen((value) => !value)}
                >
                  <Icon name="upload" size={14} />
                  <span>{rosterPanelOpen ? "Close import" : "Import roster"}</span>
                </button>
              </div>
            ) : null}
          </div>

          {faculty && rosterPanelOpen ? (
            <form
              className="card card-pad space-y-3"
              onSubmit={importRoster}
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h4 className="text-base font-semibold">Add students to this classroom</h4>
                  <p className="mt-0.5 text-xs text-soft">
                    Upload CSV or Excel with Roll Number and Full Name (Email &amp; Phone optional).
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    className="btn btn-quiet px-2.5 py-1 text-xs"
                    disabled={busy}
                    onClick={() => downloadRosterTemplate(true)}
                  >
                    <Icon name="download" size={13} />
                    <span>64-student template</span>
                  </button>
                  <button
                    type="button"
                    className="btn btn-quiet px-2.5 py-1 text-xs"
                    disabled={busy}
                    onClick={() => downloadRosterTemplate(false)}
                  >
                    <Icon name="download" size={13} />
                    <span>Blank 60-row template</span>
                  </button>
                </div>
              </div>
              <div className="flex flex-wrap items-end gap-2">
                <input
                  className="input min-w-[14rem] flex-1"
                  type="file"
                  accept=".csv,.xlsx"
                  onChange={(event) => setRosterFile(event.target.files?.[0] || null)}
                  required
                />
                <button className="btn btn-primary" disabled={busy || !rosterFile}>
                  Import student roster
                </button>
              </div>
            </form>
          ) : null}

          <div className="card overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-3.5 py-2.5">
              <input
                className="input max-w-xs py-1.5 text-xs"
                placeholder="Search enrolled students..."
                value={studentSearch}
                onChange={(event) => setStudentSearch(event.target.value)}
                aria-label="Search enrolled students"
              />
              <span className="text-xs text-faint">
                {filteredStudents.length} student{filteredStudents.length === 1 ? "" : "s"}
              </span>
            </div>
            {filteredStudents.length ? (
              <ul className="max-h-[26rem] divide-y divide-line overflow-y-auto px-3.5">
                {filteredStudents.map((person) => (
                  <li
                    className="flex flex-wrap items-center justify-between gap-2 py-2.5"
                    key={person.id}
                  >
                    <div className="min-w-0">
                      <p className="text-sm font-medium">{person.full_name}</p>
                      <p className="num text-xs text-faint">{person.roll_number}</p>
                    </div>
                    {(faculty || person.id === user?.id) && person.band ? (
                      <Badge value={person.band} label={bandLabel(person.band)} />
                    ) : null}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="p-4 text-sm text-soft">
                {people.students?.length
                  ? "No enrolled student matches that search."
                  : "No students have joined yet."}
              </p>
            )}
          </div>
        </section>
      ) : null}

      {/* STREAM TAB (Includes Stream Updates AND Materials & Resources) */}
      {tab === "Stream" ? (
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <SegmentedTabs
              ariaLabel="Stream sections"
              value={streamSubTab}
              onChange={setStreamSubTab}
              items={[
                { value: "feed", label: `Updates & Stream (${stream.length})` },
                { value: "materials", label: `Materials & Resources (${materialResources.length})` },
              ]}
            />

            {faculty ? (
              <div className="flex flex-wrap gap-2">
                {streamSubTab === "feed" ? (
                  <button
                    type="button"
                    className="btn btn-primary py-1.5 text-xs"
                    onClick={() => setComposerOpen((v) => !v)}
                  >
                    <Icon name={composerOpen ? "close" : "plus"} size={14} />
                    <span>{composerOpen ? "Close post" : "New post"}</span>
                  </button>
                ) : (
                  <>
                    <button
                      type="button"
                      className="btn btn-quiet py-1.5 text-xs"
                      onClick={syncKnowledgeIndex}
                      disabled={busy || isAiBusy}
                    >
                      <Icon name="refresh" size={14} />
                      <span>Sync AI index</span>
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary py-1.5 text-xs"
                      onClick={() => setResourceDrawerOpen((v) => !v)}
                    >
                      <Icon name={resourceDrawerOpen ? "close" : "upload"} size={14} />
                      <span>{resourceDrawerOpen ? "Close upload" : "Add material"}</span>
                    </button>
                  </>
                )}
              </div>
            ) : null}
          </div>

          {streamSubTab === "feed" ? (
            <div className="space-y-4">
              {faculty && composerOpen ? (
                <form onSubmit={publish} className="card card-pad space-y-3">
                  <h3 className="text-base font-semibold">Post to classroom stream</h3>
                  <div className="grid gap-3 sm:grid-cols-[10rem_minmax(0,1fr)]">
                    <div>
                      <label className="label" htmlFor="post-kind">
                        Post type
                      </label>
                      <select
                        id="post-kind"
                        className="input"
                        value={kind}
                        onChange={(event) => setKind(event.target.value)}
                      >
                        <option value="NOTE">Note</option>
                        <option value="ANNOUNCEMENT">Announcement</option>
                        <option value="MATERIAL">Material</option>
                        <option value="TEST">Test</option>
                        <option value="MARKS">Marks</option>
                      </select>
                    </div>
                    <div>
                      <label className="label" htmlFor="post-title">
                        Title
                      </label>
                      <input
                        id="post-title"
                        className="input"
                        value={title}
                        onChange={(event) => setTitle(event.target.value)}
                        required
                        maxLength={200}
                      />
                    </div>
                  </div>
                  <div>
                    <label className="label" htmlFor="post-body">
                      Details
                    </label>
                    <textarea
                      id="post-body"
                      className="input min-h-24"
                      value={body}
                      onChange={(event) => setBody(event.target.value)}
                      maxLength={12000}
                    />
                  </div>
                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      className="btn btn-quiet"
                      onClick={() => setComposerOpen(false)}
                    >
                      Cancel
                    </button>
                    <button className="btn btn-primary" disabled={busy}>
                      {busy ? "Posting..." : "Post update"}
                    </button>
                  </div>
                </form>
              ) : null}

              {stream.length ? (
                <div className="max-h-[32rem] space-y-2.5 overflow-y-auto pr-1">
                  {stream.map((post) => (
                    <article className="card p-4" key={post.id}>
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <div>
                          <span className="eyebrow">{post.kind}</span>
                          <h3 className="mt-0.5 text-base font-semibold">{post.title}</h3>
                        </div>
                        <time className="text-xs text-faint">
                          {post.published_at ? new Date(post.published_at).toLocaleString() : ""}
                        </time>
                      </div>
                      {post.body ? (
                        post.kind === "MATERIAL" && /^https?:\/\//i.test(post.body) ? (
                          <p className="mt-2 text-sm">
                            <a
                              className="btn btn-quiet inline-flex py-1 text-xs"
                              href={post.body}
                              target="_blank"
                              rel="noreferrer"
                            >
                              <Icon name="external" size={13} />
                              <span>Open material link</span>
                            </a>
                          </p>
                        ) : (
                          <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-soft">
                            {post.body}
                          </p>
                        )
                      ) : null}
                      <p className="mt-2 text-xs text-faint">
                        {post.author_name}
                        {post.due_at ? ` · Due ${new Date(post.due_at).toLocaleDateString()}` : ""}
                      </p>
                    </article>
                  ))}
                </div>
              ) : (
                <div className="card card-pad text-sm text-soft">
                  The classroom stream is quiet. Faculty announcements, notes, and uploaded
                  materials appear here.
                </div>
              )}
            </div>
          ) : (
            /* Stream -> Materials & Resources (Clean, zero unit-mapping clutter) */
            <div className="space-y-4">
              {faculty && resourceDrawerOpen ? (
                <div className="grid gap-4 lg:grid-cols-2">
                  <form className="card card-pad space-y-3" onSubmit={uploadResource}>
                    <h4 className="text-base font-semibold">Upload notes or reference PDF</h4>
                    <div>
                      <label className="label" htmlFor="resource-file-title">
                        Title
                      </label>
                      <input
                        id="resource-file-title"
                        className="input"
                        value={fileResourceTitle}
                        onChange={(event) => setFileResourceTitle(event.target.value)}
                        placeholder="e.g. Lecture Notes — Algorithms"
                        required
                      />
                    </div>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <div>
                        <label className="label" htmlFor="resource-kind">
                          Resource type
                        </label>
                        <select
                          id="resource-kind"
                          className="input"
                          value={resourceKind}
                          onChange={(event) => setResourceKind(event.target.value)}
                        >
                          <option value="NOTE">Note</option>
                          <option value="PDF">Reference PDF</option>
                        </select>
                      </div>
                      <div>
                        <label className="label" htmlFor="resource-unit-ref">
                          Unit / topic scope
                        </label>
                        <select
                          id="resource-unit-ref"
                          className="input"
                          value={resourceUnitRef}
                          onChange={(event) => setResourceUnitRef(event.target.value)}
                        >
                          <option value="">
                            Auto-detect from PDF (asks your confirmation before indexing)
                          </option>
                          {syllabusUnits.length ? (
                            <optgroup label="Whole unit">
                              {syllabusUnits.map((unit) => (
                                <option key={unit.id} value={String(unit.unit_no)}>
                                  Unit {unit.unit_no} · {unit.title}
                                </option>
                              ))}
                            </optgroup>
                          ) : null}
                          {syllabusTopics.length ? (
                            <optgroup label="Specific topic">
                              {syllabusTopics.map((topic) => (
                                <option key={topic.id} value={topic.id}>
                                  Unit {topic.unit_no} · {topic.title}
                                </option>
                              ))}
                            </optgroup>
                          ) : null}
                        </select>
                      </div>
                    </div>
                    <div>
                      <label className="label" htmlFor="resource-file">
                        PDF or text file
                      </label>
                      <input
                        id="resource-file"
                        className="input"
                        type="file"
                        accept=".pdf,.txt,application/pdf,text/plain"
                        onChange={(event) => setResourceFile(event.target.files?.[0] || null)}
                        required
                      />
                    </div>
                    <button
                      className="btn btn-primary"
                      disabled={busy || isAiBusy || !resourceFile}
                    >
                      <Icon name="upload" size={14} />
                      <span>Upload &amp; index file</span>
                    </button>
                  </form>

                  <form className="card card-pad space-y-3" onSubmit={addResource}>
                    <h4 className="text-base font-semibold">Add external reference link</h4>
                    <div>
                      <label className="label" htmlFor="resource-link-title">
                        Title
                      </label>
                      <input
                        id="resource-link-title"
                        className="input"
                        value={resourceTitle}
                        onChange={(event) => setResourceTitle(event.target.value)}
                        placeholder="Reference article or video"
                        required
                      />
                    </div>
                    <div>
                      <label className="label" htmlFor="resource-url">
                        URL
                      </label>
                      <input
                        id="resource-url"
                        className="input"
                        type="url"
                        value={resourceUrl}
                        onChange={(event) => setResourceUrl(event.target.value)}
                        placeholder="https://"
                        required
                      />
                    </div>
                    <button className="btn btn-ghost" disabled={busy || isAiBusy}>
                      <Icon name="plus" size={14} />
                      <span>Add link</span>
                    </button>
                  </form>
                </div>
              ) : null}

              {faculty && pendingMaterialApproval ? (
                <form
                  className="card card-pad space-y-3 border-accent/40 bg-accent-soft/20"
                  onSubmit={confirmPendingMaterial}
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="eyebrow text-accent">Confirm unit or topic before indexing</p>
                      <h4 className="mt-0.5 text-base font-semibold">
                        Is this the correct unit or topic for &ldquo;{pendingMaterialApproval.title}&rdquo;?
                      </h4>
                      <p className="mt-0.5 text-xs text-soft">
                        {pendingMaterialApproval.match_reason
                          ? `Detected: ${pendingMaterialApproval.match_reason}`
                          : "No specific unit matched automatically — choose the correct unit or topic below before syncing to AI search."}
                      </p>
                    </div>
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div>
                      <label className="label" htmlFor="pending-material-title">
                        Material title
                      </label>
                      <input
                        id="pending-material-title"
                        className="input"
                        value={pendingMaterialApproval.title}
                        onChange={(event) =>
                          setPendingMaterialApproval((prev) =>
                            prev ? { ...prev, title: event.target.value } : prev,
                          )
                        }
                        required
                        maxLength={200}
                      />
                    </div>
                    <div>
                      <label className="label" htmlFor="pending-material-scope">
                        Detected unit or topic
                      </label>
                      <select
                        id="pending-material-scope"
                        className="input"
                        value={pendingMaterialApproval.unit_ref}
                        onChange={(event) =>
                          setPendingMaterialApproval((prev) =>
                            prev ? { ...prev, unit_ref: event.target.value } : prev,
                          )
                        }
                      >
                        <option value="">Classroom-wide (no specific unit)</option>
                        {syllabusUnits.length ? (
                          <optgroup label="Whole unit">
                            {syllabusUnits.map((unit) => (
                              <option key={unit.id} value={String(unit.unit_no)}>
                                Unit {unit.unit_no} · {unit.title}
                              </option>
                            ))}
                          </optgroup>
                        ) : null}
                        {syllabusTopics.length ? (
                          <optgroup label="Specific topic">
                            {syllabusTopics.map((topic) => (
                              <option key={topic.id} value={topic.id}>
                                Unit {topic.unit_no} · {topic.title}
                              </option>
                            ))}
                          </optgroup>
                        ) : null}
                      </select>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      className="btn btn-primary text-xs"
                      type="submit"
                      disabled={busy || isAiBusy}
                    >
                      <Icon name="check" size={14} />
                      <span>Confirm, index &amp; sync</span>
                    </button>
                    <button
                      className="btn btn-danger text-xs"
                      type="button"
                      onClick={cancelPendingMaterial}
                      disabled={busy || isAiBusy}
                    >
                      <Icon name="close" size={14} />
                      <span>Discard upload</span>
                    </button>
                  </div>
                </form>
              ) : null}

              <div className="card overflow-hidden">
                {materialResources.length ? (
                  <ul className="max-h-[32rem] divide-y divide-line overflow-y-auto px-4">
                    {materialResources.map((resource) => {
                      const isEditingThis = editingResource?.id === resource.id;
                      const isPendingIndex = Boolean(resource.material_meta?.pending_index);
                      return (
                        <li className="space-y-3 py-3" key={resource.id}>
                          <div className="flex flex-wrap items-center justify-between gap-3">
                            <div className="min-w-40 flex-1">
                              <div className="flex flex-wrap items-center gap-2">
                                <p className="font-medium text-ink">{resource.title}</p>
                                {isPendingIndex ? (
                                  <span className="inline-flex items-center rounded-full border border-warn/40 bg-warn-soft px-2 py-0.5 text-[0.68rem] font-semibold text-warn">
                                    Awaiting confirmation
                                  </span>
                                ) : null}
                              </div>
                              <p className="text-xs text-faint">
                                {resource.kind}
                                {resource.size
                                  ? ` · ${(resource.size / 1024).toFixed(0)} KB`
                                  : ""}
                                {resource.unit_label ? ` · ${resource.unit_label}` : ""}
                              </p>
                              {resource.material_meta?.matched_unit_no ? (
                                <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[0.72rem] text-soft">
                                  <span className="inline-flex items-center rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 font-medium text-emerald-700 dark:text-emerald-300">
                                    {resource.material_meta.scope === "UNIT"
                                      ? `Unit ${resource.material_meta.matched_unit_no} · All topics`
                                      : `Unit ${resource.material_meta.matched_unit_no} · ${(resource.material_meta.covered_topic_titles || []).length} topic(s)`}
                                  </span>
                                  {resource.material_meta.covered_topic_titles?.length ? (
                                    <span
                                      className="max-w-md truncate"
                                      title={resource.material_meta.covered_topic_titles.join(", ")}
                                    >
                                      {resource.material_meta.covered_topic_titles
                                        .slice(0, 2)
                                        .join(", ")}
                                      {resource.material_meta.covered_topic_titles.length > 2
                                        ? ` +${resource.material_meta.covered_topic_titles.length - 2} more`
                                        : ""}
                                    </span>
                                  ) : null}
                                </div>
                              ) : resource.material_meta?.match_reason ? (
                                <p className="mt-1 text-[0.72rem] text-soft">
                                  {resource.material_meta.match_reason}
                                </p>
                              ) : null}
                            </div>
                            <div className="flex flex-wrap items-center gap-2">
                              {faculty && isPendingIndex ? (
                                <button
                                  className="btn btn-primary px-3 py-1.5 text-xs"
                                  type="button"
                                  onClick={() =>
                                    setPendingMaterialApproval({
                                      id: resource.id,
                                      title: resource.title || "",
                                      unit_ref: resource.unit_ref || "",
                                      match_reason: resource.material_meta?.match_reason || "",
                                      matched_unit_no: resource.material_meta?.matched_unit_no || null,
                                      scope: resource.material_meta?.scope || "",
                                      covered_topic_titles:
                                        resource.material_meta?.covered_topic_titles || [],
                                    })
                                  }
                                  disabled={busy || isAiBusy}
                                >
                                  <Icon name="check" size={13} />
                                  <span>Review &amp; index</span>
                                </button>
                              ) : null}
                              {faculty && resource.download_url && !isPendingIndex ? (
                                <button
                                  className="btn btn-primary px-3 py-1.5 text-xs"
                                  type="button"
                                  onClick={() => generateAIQuizFromResource(resource)}
                                  disabled={busy || isAiBusy}
                                >
                                  <Icon name="spark" size={13} />
                                  <span>Create quiz from file</span>
                                </button>
                              ) : null}
                              {resource.url ? (
                                <a
                                  className="btn btn-quiet px-3 py-1.5 text-xs"
                                  href={resource.url}
                                  target="_blank"
                                  rel="noreferrer"
                                >
                                  <Icon name="external" size={13} />
                                  <span>Open link</span>
                                </a>
                              ) : resource.download_url ? (
                                <button
                                  className="btn btn-quiet px-3 py-1.5 text-xs"
                                  type="button"
                                  onClick={() => downloadResource(resource)}
                                >
                                  <Icon name="download" size={13} />
                                  <span>Download</span>
                                </button>
                              ) : null}
                              {faculty ? (
                                <>
                                  <button
                                    className="btn btn-quiet px-3 py-1.5 text-xs"
                                    type="button"
                                    onClick={() =>
                                      setEditingResource(
                                        isEditingThis
                                          ? null
                                          : {
                                              id: resource.id,
                                              title: resource.title || "",
                                              unit_ref: resource.unit_ref || "",
                                            },
                                      )
                                    }
                                    disabled={busy || isAiBusy}
                                  >
                                    <Icon name="edit" size={13} />
                                    <span>{isEditingThis ? "Close" : "Edit"}</span>
                                  </button>
                                  <button
                                    className="btn btn-danger px-3 py-1.5 text-xs"
                                    type="button"
                                    onClick={() => deleteMaterialResource(resource)}
                                    disabled={busy || isAiBusy}
                                  >
                                    <Icon name="trash" size={13} />
                                    <span>Delete</span>
                                  </button>
                                </>
                              ) : null}
                            </div>
                          </div>

                          {faculty && isEditingThis ? (
                            <form
                              className="grid gap-3 rounded-xl border border-line bg-paper p-3 sm:grid-cols-[1fr_1fr_auto]"
                              onSubmit={saveEditedResource}
                            >
                              <div>
                                <label className="label" htmlFor={`edit-res-title-${resource.id}`}>
                                  Title
                                </label>
                                <input
                                  id={`edit-res-title-${resource.id}`}
                                  className="input"
                                  value={editingResource.title}
                                  onChange={(event) =>
                                    setEditingResource((prev) =>
                                      prev ? { ...prev, title: event.target.value } : prev,
                                    )
                                  }
                                  required
                                  maxLength={200}
                                />
                              </div>
                              <div>
                                <label className="label" htmlFor={`edit-res-scope-${resource.id}`}>
                                  Unit or topic
                                </label>
                                <select
                                  id={`edit-res-scope-${resource.id}`}
                                  className="input"
                                  value={editingResource.unit_ref}
                                  onChange={(event) =>
                                    setEditingResource((prev) =>
                                      prev ? { ...prev, unit_ref: event.target.value } : prev,
                                    )
                                  }
                                >
                                  <option value="">Classroom-wide (no specific unit)</option>
                                  {syllabusUnits.length ? (
                                    <optgroup label="Whole unit">
                                      {syllabusUnits.map((unit) => (
                                        <option key={unit.id} value={String(unit.unit_no)}>
                                          Unit {unit.unit_no} · {unit.title}
                                        </option>
                                      ))}
                                    </optgroup>
                                  ) : null}
                                  {syllabusTopics.length ? (
                                    <optgroup label="Specific topic">
                                      {syllabusTopics.map((topic) => (
                                        <option key={topic.id} value={topic.id}>
                                          Unit {topic.unit_no} · {topic.title}
                                        </option>
                                      ))}
                                    </optgroup>
                                  ) : null}
                                </select>
                              </div>
                              <div className="flex items-end gap-2">
                                <button
                                  className="btn btn-primary text-xs"
                                  type="submit"
                                  disabled={busy || isAiBusy}
                                >
                                  Save
                                </button>
                                <button
                                  className="btn btn-quiet text-xs"
                                  type="button"
                                  onClick={() => setEditingResource(null)}
                                  disabled={busy || isAiBusy}
                                >
                                  Cancel
                                </button>
                              </div>
                            </form>
                          ) : null}
                        </li>
                      );
                    })}
                  </ul>
                ) : (
                  <p className="p-5 text-sm text-soft">
                    No notes or materials uploaded yet.{" "}
                    {faculty ? "Click Add material above to share PDFs, notes, or links." : ""}
                  </p>
                )}
              </div>
            </div>
          )}
        </section>
      ) : null}

      {/* MARKS TAB */}
      {tab === "Marks" ? (
        <section className="space-y-4">
          {faculty ? (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-2">
                <button
                  className="btn btn-quiet text-xs"
                  type="button"
                  disabled={busy}
                  onClick={() => downloadMarksList("csv")}
                >
                  <Icon name="download" size={14} />
                  <span>Download CSV</span>
                </button>
                <button
                  className="btn btn-quiet text-xs"
                  type="button"
                  disabled={busy}
                  onClick={() => downloadMarksList("xlsx")}
                >
                  <Icon name="download" size={14} />
                  <span>Download Excel</span>
                </button>
              </div>
              <button
                type="button"
                className="btn btn-primary text-xs"
                onClick={() => setMarksImportOpen((v) => !v)}
              >
                <Icon name="upload" size={14} />
                <span>{marksImportOpen ? "Close import" : "Import marks sheet"}</span>
              </button>
            </div>
          ) : null}

          {faculty && marksImportOpen ? (
            <div className="card card-pad space-y-3">
              <div>
                <h3 className="text-base font-semibold">Upload marks sheet (.csv or .xlsx)</h3>
                <p className="mt-0.5 text-xs text-soft">
                  Assessment columns include Baseline, Mid 1 and Mid 2; mismatched subjects or
                  students are safely rejected.
                </p>
              </div>
              <div className="flex flex-wrap items-end gap-2">
                <input
                  className="input min-w-[14rem] flex-1"
                  type="file"
                  accept=".csv,.xlsx"
                  onChange={(event) => {
                    setMarksFile(event.target.files?.[0] || null);
                    setMapping("");
                  }}
                />
                <button
                  className="btn btn-ghost"
                  type="button"
                  disabled={busy || !marksFile}
                  onClick={inspectMarks}
                >
                  Suggest column mapping
                </button>
              </div>
              {mapping ? (
                <form className="space-y-2" onSubmit={importMarks}>
                  <label className="label" htmlFor="marks-mapping">
                    Review column mapping (JSON)
                  </label>
                  <textarea
                    id="marks-mapping"
                    className="input min-h-28 font-mono text-xs"
                    value={mapping}
                    onChange={(event) => setMapping(event.target.value)}
                  />
                  <button className="btn btn-primary" disabled={busy}>
                    {busy ? "Importing..." : "Import marks"}
                  </button>
                </form>
              ) : null}
            </div>
          ) : null}

          {marks.distribution?.length ? (
            <div className="card card-pad space-y-2">
              <h3 className="text-base font-semibold">Class distribution</h3>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[30rem] border-collapse text-sm">
                  <thead>
                    <tr className="border-b border-line text-left">
                      <th className="table-head py-2 pr-3">Assessment</th>
                      <th className="table-head py-2 pr-3">Students</th>
                      <th className="table-head py-2 pr-3">Average</th>
                      <th className="table-head py-2 pr-3">Range</th>
                    </tr>
                  </thead>
                  <tbody>
                    {marks.distribution.map((row) => (
                      <tr className="border-b border-line last:border-0" key={row.assessment}>
                        <td className="py-2 pr-3 font-medium">{row.assessment}</td>
                        <td className="num py-2 pr-3">{row.count}</td>
                        <td className="num py-2 pr-3">{row.average_percent}%</td>
                        <td className="num py-2 pr-3">
                          {row.minimum_percent}–{row.maximum_percent}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : (
            <p className="card card-pad text-sm text-soft">
              No assessment marks have been imported for this term yet.
            </p>
          )}

          {marks.marks?.length ? (
            <div className="card overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2.5">
                <h3 className="text-base font-semibold">
                  {faculty ? "Assessment breakdown" : "Your assessment marks"}
                </h3>
                {faculty ? (
                  <input
                    className="input max-w-xs py-1 text-xs"
                    placeholder="Filter by student, roll, or exam..."
                    value={marksSearch}
                    onChange={(event) => setMarksSearch(event.target.value)}
                  />
                ) : null}
              </div>
              <div className="max-h-[24rem] overflow-auto">
                <table className="w-full min-w-[34rem] border-collapse text-sm">
                  <thead className="sticky top-0 bg-surface">
                    <tr className="border-b border-line text-left">
                      <th className="table-head px-4 py-2">Student</th>
                      <th className="table-head px-4 py-2">Roll number</th>
                      <th className="table-head px-4 py-2">Assessment</th>
                      <th className="table-head px-4 py-2">Marks</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredMarks.map((row, index) => (
                      <tr
                        className="border-b border-line last:border-0"
                        key={`${row.student_id}-${row.assessment}-${index}`}
                      >
                        <td className="px-4 py-2">{row.student_name}</td>
                        <td className="num px-4 py-2 text-xs text-soft">{row.roll_number}</td>
                        <td className="px-4 py-2">{row.assessment}</td>
                        <td className="num px-4 py-2">
                          {row.marks ?? "-"} / {row.max_marks ?? "-"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : null}
        </section>
      ) : null}

      {/* FOLLOW-UP TAB */}
      {tab === "Follow-up" && faculty && !isLockedTab ? (
        <section className="space-y-4">
          <header className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <p className="eyebrow">Deterministic · stored evidence</p>
              <h3 className="text-lg">Weekly classroom follow-up</h3>
              <p className="mt-0.5 text-xs text-soft">
                Snapshots the cohort, test progress, topic improvement, and intervention tasks.
              </p>
            </div>
            <button
              className="btn btn-primary"
              type="button"
              onClick={generateFollowUp}
              disabled={busy || isAiBusy}
            >
              <Icon name="report" size={15} />
              <span>Generate this week&apos;s report</span>
            </button>
          </header>

          {followUpReports.length ? (
            <div className="space-y-4">
              {followUpReports.map((report) => (
                <article className="card card-pad space-y-3" key={report.id}>
                  <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-3">
                    <div>
                      <p className="eyebrow">
                        {report.period} · generated{" "}
                        {new Date(report.generated_at).toLocaleString()}
                      </p>
                      <p className="mt-1 text-sm">{report.summary}</p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        className="btn btn-quiet text-xs"
                        type="button"
                        onClick={() => downloadFollowUpPdf(report)}
                        disabled={busy}
                      >
                        <Icon name="download" size={13} />
                        <span>Download PDF</span>
                      </button>
                      {report.shared_at ? (
                        <Badge value="SHARED" label="Shared with class" />
                      ) : (
                        <button
                          className="btn btn-primary text-xs"
                          type="button"
                          onClick={() => shareFollowUp(report)}
                          disabled={busy}
                        >
                          Share notice
                        </button>
                      )}
                    </div>
                  </div>

                  {report.payload ? (
                    <div className="grid gap-3 sm:grid-cols-2">
                      <div className="rounded-xl border border-line bg-paper p-3">
                        <p className="eyebrow">Classification distribution</p>
                        <div className="mt-2 grid grid-cols-2 gap-2">
                          {Object.entries(report.payload.distribution || {}).map(
                            ([band, count]) => (
                              <p className="text-sm" key={band}>
                                {bandLabel(band)}: <strong>{count}</strong>
                              </p>
                            ),
                          )}
                        </div>
                        <p className="mt-2 text-xs text-faint">
                          Average score:{" "}
                          {report.payload.average_score == null
                            ? "not available"
                            : `${report.payload.average_score}%`}
                        </p>
                      </div>

                      <div className="rounded-xl border border-line bg-paper p-3">
                        <p className="eyebrow">Since baseline</p>
                        <p className="mt-2 text-sm">
                          {report.payload.progress_since_baseline?.students_with_baseline || 0}{" "}
                          students with baseline evidence
                        </p>
                        <p className="text-sm">
                          Average change:{" "}
                          {report.payload.progress_since_baseline?.average_change_points == null
                            ? "not available"
                            : `${
                                report.payload.progress_since_baseline.average_change_points > 0
                                  ? "+"
                                  : ""
                              }${report.payload.progress_since_baseline.average_change_points} pts`}
                        </p>
                        <p className="mt-2 text-xs text-faint">
                          Tasks: {report.payload.weekly_task_progress?.done_or_recovered || 0} done ·{" "}
                          {report.payload.weekly_task_progress?.missed || 0} missed ·{" "}
                          {report.payload.weekly_task_progress?.pending || 0} pending
                        </p>
                      </div>

                      <div className="rounded-xl border border-line bg-paper p-3">
                        <p className="eyebrow">Remaining weak areas</p>
                        {report.payload.remaining_weak_areas?.length ? (
                          <ul className="mt-2 max-h-36 space-y-1 overflow-y-auto text-xs">
                            {report.payload.remaining_weak_areas.map((area, index) => (
                              <li key={`${area.student_id}-${area.kind}-${area.unit_ref}-${index}`}>
                                {area.roll_number} · {area.kind.toLowerCase()} {area.focus} ·{" "}
                                {area.latest_percent}%
                              </li>
                            ))}
                          </ul>
                        ) : (
                          <p className="mt-2 text-xs text-soft">
                            No remaining low test results.
                          </p>
                        )}
                      </div>

                      <div className="rounded-xl border border-line bg-paper p-3">
                        <p className="eyebrow">Topic improvement</p>
                        {report.payload.topic_improvement?.length ||
                        report.payload.unit_improvement?.length ? (
                          <ul className="mt-2 max-h-36 space-y-1 overflow-y-auto text-xs">
                            {[
                              ...(report.payload.topic_improvement || []),
                              ...(report.payload.unit_improvement || []),
                            ].map((result, index) => (
                              <li key={`${result.test_id}-${result.student_id}-${index}`}>
                                {result.roll_number} · {result.focus}: {result.before_percent}% →{" "}
                                {result.after_percent}%
                                {result.gap_closed ? " · gap closed" : ""}
                              </li>
                            ))}
                          </ul>
                        ) : (
                          <p className="mt-2 text-xs text-soft">
                            No before/after quiz pair yet.
                          </p>
                        )}
                      </div>
                    </div>
                  ) : null}
                </article>
              ))}
            </div>
          ) : (
            <div className="card card-pad text-sm text-soft">
              No follow-up report has been generated for this classroom yet.
            </div>
          )}
        </section>
      ) : null}

      {/* Drawers to keep main tabs clean & free of vertical scrolling bloat */}
      <SyllabusDrawer
        open={syllabusDrawerOpen}
        onClose={() => setSyllabusDrawerOpen(false)}
        classroom={classroom}
        units={classwork.units || []}
        faculty={faculty}
        onToggleCoverage={toggleSyllabusCoverage}
        busy={busy}
        aiBusy={isAiBusy}
        setupProps={syllabusSetupProps}
      />

      <ClassworkDrawer
        open={Boolean(activeClassworkEntry && classworkContext) && !activeQuiz && !selectedTest}
        onClose={() => setActiveClassworkTaskId(null)}
        classroomId={classroomId}
        studentId={user?.id}
        faculty={faculty}
        entry={activeClassworkEntry}
        context={classworkContext}
        onTaskUpdated={loadStudentCycle}
        onOpenQuiz={openQuiz}
        onDownloadStudySheet={downloadTopicStudySheet}
        onDownloadResource={downloadResource}
        onCheckIn={checkIn}
        checkinDifficulty={checkinDifficulty}
        onChangeDifficulty={setCheckinDifficulty}
        checkinMinutes={checkinMinutes}
        onChangeMinutes={setCheckinMinutes}
        busy={busy}
        aiBusy={isAiBusy}
        runAiOperation={runAiOperation}
        toast={toast}
      />

      <QuizDrawer
        activeQuiz={activeQuiz}
        onCloseQuiz={closeQuiz}
        faculty={faculty}
        quizAnswers={quizAnswers}
        onAnswer={(qid, opt) => setQuizAnswers((curr) => ({ ...curr, [qid]: opt }))}
        onSubmitQuiz={submitQuiz}
        quizResult={quizResult}
        selectedTest={selectedTest}
        onCloseTest={() => setSelectedTest(null)}
        testMarks={testMarks}
        onChangeTestMark={(sid, val) => setTestMarks((curr) => ({ ...curr, [sid]: val }))}
        onSaveTestResults={saveTestResults}
        busy={busy}
      />

      <Drawer
        open={Boolean(cohortEvidenceRow)}
        onClose={() => setCohortEvidenceRow(null)}
        title={cohortEvidenceRow ? `${cohortEvidenceRow.full_name} · Evidence` : "Evidence"}
      >
        {cohortEvidenceRow ? (
          <div className="space-y-4 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line bg-surface p-3.5">
              <div>
                <p className="num text-xs text-faint">{cohortEvidenceRow.roll_number}</p>
                <p className="mt-0.5 text-lg font-semibold">
                  {cohortEvidenceRow.score == null
                    ? "Score unavailable"
                    : `${cohortEvidenceRow.score.toFixed(1)}%`}
                </p>
              </div>
              <Badge value={cohortEvidenceRow.band} label={bandLabel(cohortEvidenceRow.band)} />
            </div>

            <div className="rounded-xl border border-line bg-surface p-3.5">
              <p className="eyebrow">Classification reason</p>
              <p className="mt-1.5 leading-relaxed text-soft">{cohortEvidenceRow.reason}</p>
              {cohortEvidenceRow.trend_signal ? (
                <p className="mt-2 text-xs text-faint">{cohortEvidenceRow.trend_signal}</p>
              ) : null}
            </div>

            <div className="space-y-2">
              <p className="eyebrow">Assessment contributions</p>
              {(cohortEvidenceRow.contributions || []).map((subject) => (
                <div
                  key={subject.subject_id}
                  className="rounded-xl border border-line bg-surface p-3 text-xs space-y-1.5"
                >
                  <p className="font-semibold text-ink">
                    {subject.subject_code} · {subject.subject_name}
                  </p>
                  {subject.assessments?.length ? (
                    subject.assessments.map((assessment) => (
                      <p key={assessment.assessment} className="text-soft">
                        {assessment.assessment.replaceAll("_", " ")}:{" "}
                        {assessment.present
                          ? `${assessment.marks}/${assessment.max_marks} (${assessment.percent.toFixed(1)}%) x ${(assessment.applied_weight * 100).toFixed(0)}% = ${assessment.weighted_points.toFixed(1)} pts`
                          : "no marks"}
                      </p>
                    ))
                  ) : (
                    <p className="text-faint">Scored from AI topic quiz / combined evidence.</p>
                  )}
                </div>
              ))}
            </div>
          </div>
        ) : null}
      </Drawer>
    </div>
  );
}
