// Small fetch wrapper. The access token lives in memory only; the refresh
// token is an httpOnly cookie the browser sends to /api/auth automatically.
const BASE = import.meta.env.VITE_API_BASE_URL || "/api";

let accessToken = null;

export function setAccessToken(token) {
  accessToken = token;
}

export function clearAccessToken() {
  accessToken = null;
}

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

function errorMessage(payload) {
  const detail = payload?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) return detail[0].msg || "Invalid request";
  return "Something went wrong";
}

async function request(path, { method = "GET", body, form, operationId = null, retry = true } = {}) {
  const headers = {};
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  if (body) headers["Content-Type"] = "application/json";
  if (operationId) headers["X-Axiom-Operation-Id"] = operationId;

  const response = await fetch(`${BASE}${path}`, {
    method,
    headers,
    credentials: "include",
    body: form ? form : body ? JSON.stringify(body) : undefined,
  });

  if (response.status === 401 && retry && !path.startsWith("/auth/")) {
    if (await tryRefresh()) {
      return request(path, { method, body, form, operationId, retry: false });
    }
  }

  const text = await response.text();
  let data = {};
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = {};
    }
  }
  if (!response.ok) throw new ApiError(errorMessage(data), response.status);
  return data;
}

let refreshInFlight = null;

function refreshSession() {
  // Sign-in restoration and a 401 retry share one rotation, including when
  // React runs mount effects twice in development.
  if (!refreshInFlight) {
    refreshInFlight = request("/auth/refresh", { method: "POST", retry: false })
      .then((data) => {
        accessToken = data.access_token;
        return data;
      })
      .finally(() => { refreshInFlight = null; });
  }
  return refreshInFlight;
}

async function tryRefresh() {
  try {
    await refreshSession();
    return true;
  } catch {
    return false;
  }
}

export const api = {
  aiProviders: () => request("/ai/providers"),
  runtimeModes: () => request("/ai/modes"),
  updateRuntimeModes: (body) => request("/ai/modes", { method: "PUT", body }),
  resetRuntimeModes: () => request("/ai/modes/reset", { method: "POST" }),
  login: async (email, password, portal) => {
    const data = await request("/auth/login", { method: "POST", body: { email, password, portal } });
    accessToken = data.access_token;
    return data;
  },
  signupFaculty: async (body) => {
    const data = await request("/auth/signup/faculty", { method: "POST", body });
    accessToken = data.access_token;
    return data;
  },
  studentRoster: (classroomCode) => request(`/auth/student-roster?classroom_code=${encodeURIComponent(classroomCode)}`),
  signupStudent: async (body) => {
    const data = await request("/auth/signup/student", { method: "POST", body });
    accessToken = data.access_token;
    return data;
  },
  logout: async () => {
    try {
      await request("/auth/logout", { method: "POST" });
    } finally {
      accessToken = null;
    }
  },
  refresh: refreshSession,
  me: () => request("/auth/me"),
  uploadAvatar: (file) => {
    const form = new FormData();
    form.append("file", file);
    return request("/auth/avatar", { method: "PUT", form });
  },
  avatar: () => request("/auth/avatar"),
  changePassword: (body) => request("/auth/change-password", { method: "POST", body }),
  studentDashboard: () => request("/student/dashboard"),
  facultyStudents: (search = "", attention = "", branch = "") => {
    const params = new URLSearchParams();
    if (search) params.set("q", search);
    if (attention) params.set("attention", attention);
    if (branch) params.set("branch", branch);
    const query = params.toString();
    return request(`/faculty/students${query ? `?${query}` : ""}`);
  },
  facultyStudent: (id) => request(`/faculty/students/${id}`),
  studentAnalysis: () => request("/student/analysis"),
  studentPlan: () => request("/student/plan"),
  facultyAnalysis: (id) => request(`/faculty/students/${id}/analysis`),
  facultyPlan: (id) => request(`/faculty/students/${id}/plan`),
  generatePlan: (id, useLlm = null, operationId = null) =>
    request(`/faculty/students/${id}/plan`, { method: "POST", body: { use_llm: useLlm }, operationId }),
  recomputeAnalysis: (operationId = null) =>
    request("/faculty/analysis/recompute", { method: "POST", operationId }),
  planEngine: () => request("/analysis/engine"),
  studentTarget: () => request("/student/target"),
  setStudentTarget: (body) => request("/student/target", { method: "PUT", body }),
  studentWeek: (weekStart = null) =>
    request(`/student/study-plan${weekStart ? `?week_start=${weekStart}` : ""}`),
  buildWeek: (weekStart = null, operationId = null) =>
    request("/student/study-plan", { method: "POST", body: { week_start: weekStart }, operationId }),
  studentTasks: (start = null, end = null) => {
    const params = new URLSearchParams();
    if (start) params.set("start", start);
    if (end) params.set("end", end);
    const query = params.toString();
    return request(`/student/tasks${query ? `?${query}` : ""}`);
  },
  checkInTask: (taskId, body) =>
    request(`/student/tasks/${taskId}/check-in`, { method: "POST", body }),
  recoverTasks: (weekStart = null) =>
    request("/student/tasks/recover", { method: "POST", body: { week_start: weekStart } }),
  studentTasksHistory: (limit = 40) => request(`/student/tasks/history?limit=${limit}`),
  studentProgress: () => request("/student/progress"),
  facultyTarget: (id) => request(`/faculty/students/${id}/target`),
  setFacultyTarget: (id, body) =>
    request(`/faculty/students/${id}/target`, { method: "PUT", body }),
  facultyWeek: (id, weekStart = null) =>
    request(`/faculty/students/${id}/study-plan${weekStart ? `?week_start=${weekStart}` : ""}`),
  buildFacultyWeek: (id, weekStart = null, operationId = null) =>
    request(`/faculty/students/${id}/study-plan`, { method: "POST", body: { week_start: weekStart }, operationId }),
  facultyTasks: (id, start = null, end = null) => {
    const params = new URLSearchParams();
    if (start) params.set("start", start);
    if (end) params.set("end", end);
    const query = params.toString();
    return request(`/faculty/students/${id}/tasks${query ? `?${query}` : ""}`);
  },
  facultyProgress: (id) => request(`/faculty/students/${id}/progress`),
  branches: () => request("/catalog/branches"),
  classrooms: () => request("/classrooms"),
  classroomTerms: () => request("/classrooms/catalog/terms"),
  analyzeClassroomSyllabus: ({ file, subjectCode, operationId = null } = {}) => {
    const form = new FormData();
    if (file) form.append("file", file);
    if (subjectCode) form.append("subject_code", subjectCode);
    return request("/classrooms/syllabus/analyze", { method: "POST", form, operationId });
  },
  createClassroom: (body) => request("/classrooms", { method: "POST", body }),
  regenerateJoinCode: (id) => request(`/classrooms/${id}/join-code/regenerate`, { method: "POST" }),
  setClassroomJoinCode: (id, active) => request(`/classrooms/${id}/join-code`, { method: "PATCH", body: { active } }),
  archiveClassroom: (id) => request(`/classrooms/${id}/archive`, { method: "POST" }),
  joinClassroom: (code) => request("/classrooms/join", { method: "POST", body: { code } }),
  classroom: (id) => request(`/classrooms/${id}`),
  classroomStream: (id) => request(`/classrooms/${id}/stream`),
  postToClassroom: (id, body) => request(`/classrooms/${id}/posts`, { method: "POST", body }),
  classroomClasswork: (id) => request(`/classrooms/${id}/classwork`),
  classroomPeople: (id) => request(`/classrooms/${id}/people`),
  classroomMarks: (id) => request(`/classrooms/${id}/marks`),
  classroomClassification: (id) => request(`/classrooms/${id}/classification`),
  recomputeClassroomClassification: (id, operationId = null) =>
    request(`/classrooms/${id}/classification/recompute`, { method: "POST", operationId }),
  createCriticalClassroomPlans: (id, operationId = null) =>
    request(`/classrooms/${id}/intervention-plans`, { method: "POST", operationId }),
  classroomIntervention: (id, studentId) => request(`/classrooms/${id}/students/${studentId}/intervention`),
  createClassroomIntervention: (id, studentId, operationId = null) =>
    request(`/classrooms/${id}/students/${studentId}/intervention`, { method: "POST", operationId }),
  classroomWeek: (id, studentId, weekStart = null) =>
    request(`/classrooms/${id}/students/${studentId}/study-week${weekStart ? `?week_start=${weekStart}` : ""}`),
  createClassroomWeek: (id, studentId, weekStart = null, operationId = null) =>
    request(`/classrooms/${id}/students/${studentId}/study-week`, { method: "POST", body: { week_start: weekStart }, operationId }),
  classroomProgress: (id, studentId) => request(`/classrooms/${id}/students/${studentId}/progress`),
  classroomTaskClasswork: (id, studentId, taskId) =>
    request(`/classrooms/${id}/students/${studentId}/tasks/${taskId}/classwork`),
  generateClassroomTaskClasswork: (id, studentId, taskId, force = false, operationId = null) =>
    request(`/classrooms/${id}/students/${studentId}/tasks/${taskId}/classwork/generate`, {
      method: "POST",
      body: { force },
      operationId,
    }),
  submitClassroomTaskMastery: (id, studentId, taskId, answers) =>
    request(`/classrooms/${id}/students/${studentId}/tasks/${taskId}/classwork/mastery-check`, {
      method: "POST",
      body: { answers },
    }),
  checkInClassroomTask: (id, studentId, taskId, body) =>
    request(`/classrooms/${id}/students/${studentId}/tasks/${taskId}/check-in`, { method: "POST", body }),
  recoverClassroomTasks: (id, studentId, weekStart = null) =>
    request(`/classrooms/${id}/students/${studentId}/recover-tasks${weekStart ? `?week_start=${weekStart}` : ""}`, { method: "POST" }),
  scheduleClassroomTopicTest: (id, body) => request(`/classrooms/${id}/topic-tests`, { method: "POST", body }),
  updateSyllabusCoverage: (id, topicId, covered) =>
    request(`/classrooms/${id}/syllabus/coverage`, { method: "PATCH", body: { topic_id: topicId, covered } }),
  createAITopicQuiz: (id, body, operationId = null) =>
    request(`/classrooms/${id}/topic-quizzes`, { method: "POST", body, operationId }),
  evaluateCriticalStudents: (id, method, operationId = null) =>
    request(`/classrooms/${id}/critical-students/evaluate`, { method: "POST", body: { method }, operationId }),
  classroomQuiz: (id, testId) => request(`/classrooms/${id}/tests/${testId}/quiz`),
  submitClassroomQuiz: (id, testId, answers) =>
    request(`/classrooms/${id}/tests/${testId}/attempt`, { method: "POST", body: { answers } }),
  downloadTopicStudySheet: async (id, topicId, operationId = null) => {
    const path = `/classrooms/${id}/topics/${topicId}/study-sheet`;
    const send = () => fetch(`${BASE}${path}`, {
      method: "POST",
      headers: {
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
        ...(operationId ? { "X-Axiom-Operation-Id": operationId } : {}),
      },
      credentials: "include",
    });
    let response = await send();
    if (response.status === 401 && await tryRefresh()) response = await send();
    if (!response.ok) {
      let payload = {};
      try { payload = await response.json(); } catch { /* ignore error body */ }
      throw new ApiError(errorMessage(payload), response.status);
    }
    return response.blob();
  },
  classroomTest: (id, testId) => request(`/classrooms/${id}/tests/${testId}`),
  recordClassroomTestResults: (id, testId, results) =>
    request(`/classrooms/${id}/tests/${testId}/results`, { method: "POST", body: { results } }),
  classroomFollowUpReports: (id) => request(`/classrooms/${id}/follow-up-reports`),
  generateClassroomFollowUpReport: (id, period = null, operationId = null) =>
    request(`/classrooms/${id}/follow-up-reports`, { method: "POST", body: period ? { period } : {}, operationId }),
  shareClassroomFollowUpReport: (id, reportId) =>
    request(`/classrooms/${id}/follow-up-reports/${reportId}/share`, { method: "POST" }),
  scheduleClassroomBaseline: (id, body) => request(`/classrooms/${id}/baseline`, { method: "POST", body }),
  importClassRoster: (id, file) => {
    const form = new FormData(); form.append("file", file);
    return request(`/classrooms/${id}/enrollments/import`, { method: "POST", form });
  },
  scanClassroomSyllabus: (id, { file = null, resourceId = null, title = "", subjectCode, subjectName, operationId = null }) => {
    const form = new FormData();
    if (file) form.append("file", file);
    if (resourceId) form.append("resource_id", resourceId);
    if (title) form.append("title", title);
    form.append("subject_code", subjectCode);
    form.append("subject_name", subjectName);
    return request(`/classrooms/${id}/syllabus/scan`, { method: "POST", form, operationId });
  },
  registerClassroomSyllabus: (id, body, operationId = null) =>
    request(`/classrooms/${id}/syllabus/register`, { method: "POST", body, operationId }),
  downloadRosterTemplate: async () => {
    const path = "/classrooms/roster-template/download";
    const send = () => fetch(`${BASE}${path}`, {
      headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
      credentials: "include",
    });
    let response = await send();
    if (response.status === 401 && await tryRefresh()) response = await send();
    if (!response.ok) {
      let payload = {};
      try { payload = await response.json(); } catch { /* ignore error body */ }
      throw new ApiError(errorMessage(payload), response.status);
    }
    return response.blob();
  },
  downloadProvidedRoster: async () => {
    const path = "/classrooms/provided-roster/download";
    const send = () => fetch(`${BASE}${path}`, {
      headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
      credentials: "include",
    });
    let response = await send();
    if (response.status === 401 && await tryRefresh()) response = await send();
    if (!response.ok) {
      let payload = {};
      try { payload = await response.json(); } catch { /* ignore error body */ }
      throw new ApiError(errorMessage(payload), response.status);
    }
    return response.blob();
  },
  createClassroomResource: (id, body, operationId = null) =>
    request(`/classrooms/${id}/resources`, { method: "POST", body, operationId }),
  uploadClassroomResource: (id, file, title, kind, unitRef = "", operationId = null, confirmIndex = true) => {
    const form = new FormData(); form.append("file", file); form.append("title", title); form.append("kind", kind);
    if (unitRef) form.append("unit_ref", unitRef);
    form.append("confirm_index", confirmIndex ? "true" : "false");
    return request(`/classrooms/${id}/resources/upload`, { method: "POST", form, operationId });
  },
  updateClassroomResource: (id, resourceId, body, operationId = null) =>
    request(`/classrooms/${id}/resources/${resourceId}`, { method: "PATCH", body, operationId }),
  deleteClassroomResource: (id, resourceId) =>
    request(`/classrooms/${id}/resources/${resourceId}`, { method: "DELETE" }),
  setClassroomResourceTopic: (id, resourceId, value) => {
    const isUuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value || "");
    return request(`/classrooms/${id}/resources/${resourceId}/topic`, {
      method: "PATCH", body: isUuid ? { topic_id: value } : { unit_ref: value || null },
    });
  },
  downloadClassroomResource: async (id, resourceId) => {
    const path = `/classrooms/${id}/resources/${resourceId}/file`;
    const send = () => fetch(`${BASE}${path}`, {
      headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
      credentials: "include",
    });
    let response = await send();
    if (response.status === 401 && await tryRefresh()) response = await send();
    if (!response.ok) {
      let payload = {};
      try { payload = await response.json(); } catch { /* keep the normal API error */ }
      throw new ApiError(errorMessage(payload), response.status);
    }
    return response.blob();
  },
  inspectClassMarks: (id, file) => {
    const form = new FormData(); form.append("file", file);
    return request(`/classrooms/${id}/marks/import/inspect`, { method: "POST", form });
  },
  importClassMarks: (id, file, mapping) => {
    const form = new FormData(); form.append("file", file); form.append("mapping", JSON.stringify(mapping));
    return request(`/classrooms/${id}/marks/import`, { method: "POST", form });
  },
  downloadClassroomMarksList: (id, format = "csv") =>
    api.downloadBlob(`/classrooms/${id}/marks/template?format=${encodeURIComponent(format)}`),
  facultyDirectory: (department = "", search = "") => {
    const params = new URLSearchParams();
    if (department) params.set("department", department);
    if (search) params.set("search", search);
    const query = params.toString();
    return request(`/catalog/faculty-directory${query ? `?${query}` : ""}`);
  },
  subjects: (semester = "", search = "", branch = "") => {
    const params = new URLSearchParams();
    if (semester) params.set("semester", semester);
    if (branch) params.set("branch", branch);
    if (search) params.set("search", search);
    const query = params.toString();
    return request(`/catalog/subjects${query ? `?${query}` : ""}`);
  },
  subjectTopics: (id) => request(`/catalog/subjects/${id}/topics`),
  schemes: () => request("/catalog/schemes"),
  imports: () => request("/faculty/imports"),
  importTerms: () => request("/faculty/imports/terms"),
  importBatch: (id) => request(`/faculty/imports/${id}`),
  inspectImport: (file) => {
    const form = new FormData();
    form.append("file", file);
    return request("/faculty/imports/inspect", { method: "POST", form });
  },
  runImport: ({ file, mapping, term, kind, dryRun }) => {
    const form = new FormData();
    form.append("file", file);
    form.append("mapping", JSON.stringify(mapping));
    form.append("term", term || "");
    form.append("kind", kind);
    form.append("dry_run", dryRun ? "true" : "false");
    return request("/faculty/imports/run", { method: "POST", form });
  },

  // --- Module 9: reports, follow-up, notices --------------------------------
  facultyReports: (studentId = "") =>
    request(`/faculty/reports${studentId ? `?student_id=${studentId}` : ""}`),
  facultyReport: (id) => request(`/faculty/reports/${id}`),
  generateReport: (kind, body, operationId = null) =>
    request(`/faculty/reports/${kind}`, { method: "POST", body, operationId }),
  shareReport: (id) => request(`/faculty/reports/${id}/share`, { method: "POST" }),
  studentReports: () => request("/student/reports"),
  followUpDue: () => request("/faculty/follow-up"),
  studentFollowUp: (id) => request(`/faculty/students/${id}/follow-up`),
  addFollowUp: (id, body) =>
    request(`/faculty/students/${id}/follow-up`, { method: "POST", body }),
  notices: (unreadOnly = false) =>
    request(`/notifications${unreadOnly ? "?unread_only=true" : ""}`),
  readNotice: (id) => request(`/notifications/${id}/read`, { method: "POST" }),
  readAllNotices: () => request("/notifications/read-all", { method: "POST" }),

  // --- Faculty notes and periodic tests -------------------------------------
  subjectUnits: (id) => request(`/catalog/subjects/${id}/units`),
  facultyNotes: (subjectId = "", mine = false) => {
    const params = new URLSearchParams();
    if (subjectId) params.set("subject_id", subjectId);
    if (mine) params.set("mine", "true");
    const query = params.toString();
    return request(`/faculty/notes${query ? `?${query}` : ""}`);
  },
  createNote: (body) => request("/faculty/notes", { method: "POST", body }),
  updateNote: (id, body) => request(`/faculty/notes/${id}`, { method: "PUT", body }),
  publishNote: (id, published) =>
    request(`/faculty/notes/${id}/publish`, { method: "POST", body: { published } }),
  deleteNote: (id) => request(`/faculty/notes/${id}`, { method: "DELETE" }),
  studentNotes: () => request("/student/notes"),
  facultyTests: (subjectId = "") =>
    request(`/faculty/tests${subjectId ? `?subject_id=${subjectId}` : ""}`),
  facultyTest: (id) => request(`/faculty/tests/${id}`),
  subjectSnapshot: (id) => request(`/faculty/tests/subject/${id}/snapshot`),
  createTest: (body) => request("/faculty/tests", { method: "POST", body }),
  recordTestResults: (id, results) =>
    request(`/faculty/tests/${id}/results`, { method: "POST", body: { results } }),
  deleteTest: (id) => request(`/faculty/tests/${id}`, { method: "DELETE" }),
  studentTests: () => request("/student/tests"),

  // --- Module 10: feedback, data quality, adaptive --------------------------
  giveFeedback: (body) => request("/student/feedback", { method: "POST", body }),
  myFeedback: () => request("/student/feedback"),
  allFeedback: () => request("/faculty/feedback"),
  studentFeedback: (id) => request(`/faculty/students/${id}/feedback`),
  quality: (resolved = "") =>
    request(`/faculty/quality${resolved === "" ? "" : `?resolved=${resolved}`}`),
  scanQuality: () => request("/faculty/quality/scan", { method: "POST" }),
  resolveIssue: (id) => request(`/faculty/quality/${id}/resolve`, { method: "POST" }),
  resolveAllIssues: () => request("/faculty/quality/resolve-all", { method: "POST" }),
  myRecommendations: () => request("/student/recommendations"),
  studentRecommendations: (id) => request(`/faculty/students/${id}/recommendations`),
  applyRecommendations: (id) =>
    request(`/faculty/students/${id}/recommendations/apply`, { method: "POST" }),
  applyMyRecommendations: () =>
    request("/student/recommendations/apply", { method: "POST" }),

  // --- Phase 4: AI Agent Console --------------------------------------------
  agentStatus: () => request("/agent/status"),
  runAgent: (body, operationId = null) => request("/agent/runs", { method: "POST", body, operationId }),
  agentRuns: (classroomId = "", specialist = "") => {
    const params = new URLSearchParams();
    if (classroomId) params.set("classroom_id", classroomId);
    if (specialist) params.set("specialist", specialist);
    const query = params.toString();
    return request(`/agent/runs${query ? `?${query}` : ""}`);
  },
  agentRun: (id) => request(`/agent/runs/${id}`),
  replayAgentRun: (id, confirmMutations = false, operationId = null) =>
    request(`/agent/runs/${id}/replay`, { method: "POST", body: { confirm_mutations: confirmMutations }, operationId }),
  rateAgentRun: (id, body) =>
    request(`/agent/runs/${id}/feedback`, { method: "POST", body }),

  // --- Phase 5: Real RAG & SSE Streaming Chat -------------------------------
  ragStats: () => request("/rag/stats"),
  ragIngest: (body = {}) => request("/rag/ingest", { method: "POST", body }),
  ragIngestStatus: (params = {}) => {
    const query = new URLSearchParams();
    for (const [key, value] of Object.entries(params)) {
      if (value) query.set(key, value);
    }
    return request(`/rag/ingest/status${query.toString() ? `?${query}` : ""}`);
  },
  ragSearch: (q, { subjectId = "", classroomId = "", term = "", topK = 5 } = {}) => {
    const params = new URLSearchParams({ q });
    if (subjectId) params.set("subject_id", subjectId);
    if (classroomId) params.set("classroom_id", classroomId);
    if (term) params.set("term", term);
    if (topK) params.set("top_k", String(topK));
    return request(`/rag/search?${params.toString()}`);
  },
  chatHistory: (channel = "ASK_AXIOM", classroomId = "") => {
    const params = new URLSearchParams({ channel });
    if (classroomId) params.set("classroom_id", classroomId);
    return request(`/chat/history?${params.toString()}`);
  },
  streamChat: async (role, body, { onMeta, onActivity, onDelta, onDone } = {}) => {
    const path = role === "faculty" ? "/chat/faculty/stream" : "/chat/student/stream";
    const send = () =>
      fetch(`${BASE}${path}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
        },
        credentials: "include",
        body: JSON.stringify(body),
      });

    let response = await send();
    if (response.status === 401 && (await tryRefresh())) {
      response = await send();
    }
    if (!response.ok) {
      let payload = {};
      try { payload = await response.json(); } catch { /* ignore parse errors */ }
      throw new ApiError(errorMessage(payload), response.status);
    }

    const reader = response.body?.getReader();
    if (!reader) return null;
    const decoder = new TextDecoder();
    let buffer = "";
    let finalDone = null;

    const handleFrame = (frame) => {
      const lines = frame.split(/\r?\n/);
      let eventName = "message";
      const dataLines = [];
      for (const line of lines) {
        if (line.startsWith("event:")) eventName = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
      }
      if (!dataLines.length) return;
      const parsed = JSON.parse(dataLines.join("\n"));
      if (eventName === "meta" && onMeta) onMeta(parsed);
      else if (eventName === "activity" && onActivity) onActivity(parsed);
      else if (eventName === "delta" && onDelta) onDelta(parsed);
      else if (eventName === "error") throw new ApiError(parsed.message || "AXIOM could not complete that request.", 500);
      else if (eventName === "done") {
        finalDone = parsed;
        if (onDone) onDone(parsed);
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const frames = buffer.split(/\r?\n\r?\n/);
      buffer = frames.pop() || "";
      for (const frame of frames) {
        if (frame.trim()) handleFrame(frame);
      }
    }
    if (buffer.trim()) handleFrame(buffer);
    return finalDone;
  },

  // --- Phase 6: Preferences, PDF Exports, Search, Admin Console ------------
  updatePreferences: (body) => request("/auth/preferences", { method: "PUT", body }),
  globalSearch: (q, limit = 8) =>
    request(`/search?${new URLSearchParams({ q, limit: String(limit) }).toString()}`),
  downloadBlob: async (path) => {
    const send = () =>
      fetch(`${BASE}${path}`, {
        headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
        credentials: "include",
      });
    let response = await send();
    if (response.status === 401 && (await tryRefresh())) response = await send();
    if (!response.ok) {
      let payload = {};
      try { payload = await response.json(); } catch { /* ignore */ }
      throw new ApiError(errorMessage(payload), response.status);
    }
    return response.blob();
  },
  aiOperation: (opId) => request(`/ai/operations/${encodeURIComponent(opId)}`),
  streamAiOperation: async (opId, { onUpdate, signal } = {}) => {
    const path = `/ai/operations/${encodeURIComponent(opId)}/stream`;
    const send = () =>
      fetch(`${BASE}${path}`, {
        method: "GET",
        headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
        credentials: "include",
        signal,
      });
    let response = await send();
    if (response.status === 401 && (await tryRefresh())) {
      response = await send();
    }
    if (!response.ok || !response.body) return;
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    const handleFrame = (frame) => {
      const lines = frame.split(/\r?\n/);
      let eventName = "message";
      const dataLines = [];
      for (const line of lines) {
        if (line.startsWith("event:")) eventName = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
      }
      if (!dataLines.length) return;
      try {
        const parsed = JSON.parse(dataLines.join("\n"));
        if (eventName === "operation" && onUpdate) onUpdate(parsed);
      } catch {
        /* ignore malformed keepalive frames */
      }
    };
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const frames = buffer.split(/\r?\n\r?\n/);
      buffer = frames.pop() || "";
      for (const frame of frames) {
        if (frame.trim()) handleFrame(frame);
      }
    }
    if (buffer.trim()) handleFrame(buffer);
  },
  adminOverview: () => request("/admin/overview"),
  adminUsers: (q = "", role = "") => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (role) params.set("role", role);
    const qs = params.toString();
    return request(`/admin/users${qs ? `?${qs}` : ""}`);
  },
  adminClassrooms: () => request("/admin/classrooms"),
  adminProvisionClassroom: (body) =>
    request("/admin/classrooms/provision", { method: "POST", body }),
  adminReassignClassroom: (classroomId, ownerId) =>
    request(`/admin/classrooms/${classroomId}/reassign`, { method: "POST", body: { owner_id: ownerId } }),
  adminAgentUsage: () => request("/admin/agent-usage"),
  adminQuality: (resolved = false) =>
    request(`/admin/quality?resolved=${resolved ? "true" : "false"}`),
  adminRunJob: (jobId) =>
    request(`/admin/scheduler/run/${jobId}`, { method: "POST" }),
  adminAudit: () => request("/admin/audit"),
};
