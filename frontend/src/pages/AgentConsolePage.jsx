import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useAxiom } from "../context/AxiomContext.jsx";
import { useFeedback } from "../context/FeedbackContext.jsx";
import { api } from "../lib/api.js";
import { ErrorNote, Loading, Notice, Section, formatDateTime } from "../components/PageBits.jsx";

export default function AgentConsolePage() {
  const [searchParams] = useSearchParams();
  const { runAiOperation, isAiBusy, runtimeModes } = useAxiom();
  const { toast } = useFeedback();
  const [statusInfo, setStatusInfo] = useState(null);
  const [classrooms, setClassrooms] = useState([]);
  const [classroomStudents, setClassroomStudents] = useState([]);
  const [runs, setRuns] = useState([]);
  const [selectedRun, setSelectedRun] = useState(null);

  const [specialist, setSpecialist] = useState(searchParams.get("specialist") || "supervisor");
  const [classroomId, setClassroomId] = useState(searchParams.get("classroom_id") || "");
  const [studentId, setStudentId] = useState(searchParams.get("student_id") || "");
  const [goal, setGoal] = useState("");
  const [confirmMutations, setConfirmMutations] = useState(false);

  const [rating, setRating] = useState(5);
  const [comment, setComment] = useState("");

  const [busy, setBusy] = useState(false);
  const [replaying, setReplaying] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const loadRuns = useCallback(async (selectId = "") => {
    const data = await api.agentRuns(classroomId);
    const list = data.runs || [];
    setRuns(list);
    const targetId = selectId || list[0]?.id;
    if (targetId) {
      const detail = await api.agentRun(targetId);
      setSelectedRun(detail);
    }
  }, [classroomId]);

  useEffect(() => {
    let active = true;
    Promise.all([api.agentStatus(), api.classrooms(), api.agentRuns()])
      .then(async ([st, roomsData, runsData]) => {
        if (!active) return;
        setStatusInfo(st);
        setClassrooms(roomsData.classrooms || []);
        const list = runsData.runs || [];
        setRuns(list);
        if (list[0]?.id) {
          const detail = await api.agentRun(list[0].id);
          if (active) setSelectedRun(detail);
        }
      })
      .catch((problem) => active && setError(problem.message));
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!runtimeModes) return;
    api.agentStatus().then(setStatusInfo).catch(() => {});
  }, [runtimeModes]);

  useEffect(() => {
    if (!classroomId) {
      setClassroomStudents([]);
      return;
    }
    let active = true;
    api.classroomPeople(classroomId)
      .then((data) => {
        if (active) setClassroomStudents(data.students || []);
      })
      .catch(() => { if (active) setClassroomStudents([]); });
    return () => { active = false; };
  }, [classroomId]);

  const activeSpec = statusInfo?.specialists?.find((item) => item.name === specialist);

  async function submitRun(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await runAiOperation({
        title: `Running ${specialist} agent`,
        subtitle: goal.trim() || activeSpec?.title || "",
        execute: async (opId) =>
          api.runAgent(
            {
              specialist,
              goal: goal.trim() || activeSpec?.goal_hint || "Analyze classroom evidence.",
              classroom_id: classroomId || null,
              student_id: studentId || null,
              confirm_mutations: confirmMutations,
            },
            opId,
          ),
        summarize: (res) =>
          `Completed ${res.specialist} run (${res.effective_mode}, ${res.steps_count} steps).`,
      });
      setSelectedRun(result);
      await loadRuns(result.id);
      setNotice(`Completed ${result.specialist} run in ${result.effective_mode} mode (${result.steps_count} steps).`);
      toast.success(`Agent run completed (${result.steps_count} steps).`);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function openRun(id) {
    setError("");
    try {
      const detail = await api.agentRun(id);
      setSelectedRun(detail);
    } catch (problem) {
      setError(problem.message);
    }
  }

  async function handleReplay() {
    if (!selectedRun) return;
    setReplaying(true);
    setError("");
    setNotice("");
    try {
      const replayed = await runAiOperation({
        title: `Replaying ${selectedRun.specialist} trace`,
        subtitle: selectedRun.goal?.slice(0, 90) || "",
        execute: async (opId) => api.replayAgentRun(selectedRun.id, false, opId),
        summarize: (res) =>
          `Replayed run (${res.replay_comparison?.identical_answer ? "identical grounded answer" : "updated state answer"}).`,
      });
      setSelectedRun(replayed);
      await loadRuns(replayed.id);
      const identical = replayed.replay_comparison?.identical_answer;
      const msg = `Replayed run (${identical ? "identical grounded answer" : "updated state answer"}).`;
      setNotice(msg);
      toast.success(msg);
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setReplaying(false);
    }
  }

  async function submitFeedback(event) {
    event.preventDefault();
    if (!selectedRun) return;
    setError("");
    try {
      await api.rateAgentRun(selectedRun.id, { rating: Number(rating), comment });
      const detail = await api.agentRun(selectedRun.id);
      setSelectedRun(detail);
      setComment("");
      setNotice("Feedback recorded for this agent trace.");
      toast.success("Feedback recorded for this agent trace.");
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    }
  }

  if (!statusInfo && !error) return <Loading label="Loading agent runtime..." />;

  return (
    <div className="space-y-7">
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-line pb-4">
        <div>
          <p className="eyebrow">AI Runtime</p>
          <h2 className="mt-1 text-[1.5rem] leading-tight">Faculty Agent Console</h2>
          <p className="mt-1 max-w-[68ch] text-sm text-soft">
            Run bounded specialists or the multi-agent supervisor (analyst → planner → scheduler), inspect every tool call, and replay traces. AI never alters deterministic D3 bands or invents marks.
          </p>
        </div>
        {statusInfo ? (
          <div className="rounded border border-line bg-surface px-3 py-2 text-right">
            <p className="eyebrow">Live Agent Mode</p>
            <p className="mt-0.5 font-medium">
              {statusInfo.mode.toUpperCase()} {statusInfo.llm_configured ? `· ${statusInfo.model}` : "· Offline"}
            </p>
            <p className="mt-0.5 max-w-[34ch] text-xs text-faint">{statusInfo.reason}</p>
          </div>
        ) : null}
      </header>

      <ErrorNote message={error} />
      <Notice message={notice} />

      <section className="card card-pad space-y-4">
        <div>
          <h3 className="text-[1.08rem]">Run a specialist</h3>
          {activeSpec ? (
            <p className="mt-1 text-xs text-soft">
              {activeSpec.description} · Tools: <span className="font-mono">{activeSpec.tools.join(", ")}</span>
            </p>
          ) : null}
        </div>
        <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" onSubmit={submitRun}>
          <div>
            <label className="label" htmlFor="agent-specialist">Specialist</label>
            <select
              id="agent-specialist"
              className="input"
              value={specialist}
              onChange={(event) => setSpecialist(event.target.value)}
            >
              {(statusInfo?.specialists || []).map((item) => (
                <option key={item.name} value={item.name}>{item.name} — {item.title}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="agent-classroom">Classroom scope</label>
            <select
              id="agent-classroom"
              className="input"
              value={classroomId}
              onChange={(event) => { setClassroomId(event.target.value); setStudentId(""); }}
            >
              <option value="">All accessible / mentor scope</option>
              {classrooms.map((room) => (
                <option key={room.id} value={room.id}>
                  {room.subject_code} · Sec {room.section} · {room.subject_name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="agent-student">Target student (optional)</label>
            <select
              id="agent-student"
              className="input"
              value={studentId}
              onChange={(event) => setStudentId(event.target.value)}
              disabled={!classroomId}
            >
              <option value="">Whole classroom / cohort</option>
              {classroomStudents.map((stu) => (
                <option key={stu.id} value={stu.id}>
                  {stu.roll_number} · {stu.full_name}{stu.band ? ` (${stu.band})` : ""}
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-end">
            <label className="flex cursor-pointer items-center gap-2 rounded border border-line px-3 py-2 text-sm">
              <input
                type="checkbox"
                checked={confirmMutations}
                onChange={(event) => setConfirmMutations(event.target.checked)}
              />
              <span>Confirm write tools (`confirm=true`)</span>
            </label>
          </div>
          <div className="sm:col-span-2 lg:col-span-3">
            <label className="label" htmlFor="agent-goal">Goal</label>
            <input
              id="agent-goal"
              className="input"
              value={goal}
              onChange={(event) => setGoal(event.target.value)}
              placeholder={activeSpec?.goal_hint || "Describe what you want the agent to analyze or prepare"}
              maxLength={2000}
            />
          </div>
          <div className="flex items-end">
            <button type="submit" className="btn btn-primary w-full" disabled={busy || isAiBusy}>
              {busy ? "Running agent..." : "Run agent"}
            </button>
          </div>
        </form>
      </section>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <Section eyebrow="History" title={`${runs.length} recent run(s)`}>
          {runs.length === 0 ? (
            <p className="text-sm text-soft">No agent runs recorded yet. Launch one above.</p>
          ) : (
            <div className="divide-y divide-line border-y border-line">
              {runs.map((run) => (
                <button
                  key={run.id}
                  type="button"
                  onClick={() => openRun(run.id)}
                  className={`block w-full px-2 py-3 text-left transition-colors hover:bg-accent-soft ${
                    selectedRun?.id === run.id ? "bg-accent-soft" : ""
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium">{run.specialist}</span>
                    <span className="rounded border border-line px-1.5 py-0.5 text-[0.68rem] uppercase">
                      {run.fell_back ? "Fell back to deterministic" : run.effective_mode}
                    </span>
                  </div>
                  <p className="mt-1 line-clamp-2 text-xs text-soft">{run.goal}</p>
                  <p className="mt-1 text-[0.7rem] text-faint">
                    {run.steps_count} steps · {run.tool_calls_count} tools · {run.latency_ms} ms · {formatDateTime(run.created_at)}
                  </p>
                </button>
              ))}
            </div>
          )}
        </Section>

        <Section
          eyebrow="Trace Viewer"
          title={selectedRun ? `${selectedRun.specialist} trace` : "Select a run"}
          action={selectedRun ? (
            <button type="button" className="btn btn-ghost" onClick={handleReplay} disabled={replaying || isAiBusy}>
              {replaying ? "Replaying..." : "Replay run"}
            </button>
          ) : null}
        >
          {!selectedRun ? (
            <p className="text-sm text-soft">Pick a run on the left to inspect its steps, tool calls, latency, tokens, and answer.</p>
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="rounded border border-line px-2 py-0.5 font-medium uppercase">
                  Mode: {selectedRun.effective_mode}
                </span>
                {selectedRun.fell_back ? (
                  <span className="rounded border px-2 py-0.5 font-medium" style={{ borderColor: "var(--warn)", background: "var(--warn-soft)", color: "var(--warn)" }}>
                    Fell back to deterministic
                  </span>
                ) : null}
                {selectedRun.replay_of_run_id ? (
                  <span className="rounded border border-line px-2 py-0.5 text-faint">
                    Replay of {selectedRun.replay_of_run_id.slice(0, 8)}
                  </span>
                ) : null}
                <span className="text-faint">
                  {selectedRun.total_tokens} tokens · est. ${Number(selectedRun.estimated_cost_usd || 0).toFixed(6)} · {selectedRun.latency_ms} ms
                </span>
              </div>

              {selectedRun.fallback_reason ? (
                <p className="rounded border border-line p-2 text-xs text-soft">
                  Fallback reason: {selectedRun.fallback_reason}
                </p>
              ) : null}

              <div className="rounded border border-line bg-surface p-3">
                <p className="eyebrow">Final Grounded Answer</p>
                <p className="mt-1 whitespace-pre-wrap text-sm leading-relaxed">{selectedRun.final_answer}</p>
              </div>

              <div>
                <p className="eyebrow mb-2">Execution Steps ({selectedRun.steps?.length || 0})</p>
                <div className="overflow-x-auto border-y border-line">
                  <table className="w-full min-w-[34rem] border-collapse text-xs">
                    <thead>
                      <tr className="border-b border-line text-left">
                        <th className="py-2 pr-2">#</th>
                        <th className="py-2 pr-2">Phase</th>
                        <th className="py-2 pr-2">Tool</th>
                        <th className="py-2 pr-2">Activity</th>
                        <th className="py-2 pr-2 text-right">Tokens</th>
                        <th className="py-2 text-right">Latency</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(selectedRun.steps || []).map((step) => (
                        <tr key={step.id} className="border-b border-line align-top">
                          <td className="num py-2 pr-2">{step.step_no}</td>
                          <td className="py-2 pr-2 font-medium">{step.phase}</td>
                          <td className="py-2 pr-2 font-mono">{step.tool_name || "—"}</td>
                          <td className="py-2 pr-2">
                            <p>{step.activity}</p>
                            {step.error ? <p style={{ color: "var(--danger)" }}>{step.error}</p> : null}
                            {step.tool_args ? (
                              <details className="mt-1">
                                <summary className="cursor-pointer text-faint">Args & result</summary>
                                <pre className="mt-1 max-h-40 overflow-auto rounded bg-paper p-2 text-[0.68rem]">
                                  {JSON.stringify({ args: step.tool_args, result: step.tool_result }, null, 2)}
                                </pre>
                              </details>
                            ) : null}
                          </td>
                          <td className="num py-2 pr-2 text-right">{step.tokens_used}</td>
                          <td className="num py-2 text-right">{step.latency_ms} ms</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <form onSubmit={submitFeedback} className="flex flex-wrap items-end gap-2 border-t border-line pt-3">
                <div>
                  <label className="label" htmlFor="agent-rating">Rate trace</label>
                  <select
                    id="agent-rating"
                    className="input w-28"
                    value={rating}
                    onChange={(event) => setRating(event.target.value)}
                  >
                    {[5, 4, 3, 2, 1].map((n) => (
                      <option key={n} value={n}>{n} / 5</option>
                    ))}
                  </select>
                </div>
                <div className="min-w-[14rem] flex-1">
                  <label className="label" htmlFor="agent-comment">Comment (optional)</label>
                  <input
                    id="agent-comment"
                    className="input"
                    value={comment}
                    onChange={(event) => setComment(event.target.value)}
                    placeholder="Helpful or missing evidence?"
                  />
                </div>
                <button type="submit" className="btn btn-quiet">Save feedback</button>
              </form>
            </div>
          )}
        </Section>
      </div>
    </div>
  );
}
