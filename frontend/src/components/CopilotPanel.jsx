import { useEffect, useRef, useState } from "react";
import { motion } from "motion/react";
import { Link } from "react-router-dom";
import { useAxiom } from "../context/AxiomContext.jsx";
import { api } from "../lib/api.js";
import { EASE_GLIDE } from "../lib/motion.js";
import Icon from "./Icon.jsx";
import Markdown from "./Markdown.jsx";

const STUDENT_PROMPTS = [
  "Why am I marked critical and what should I focus on first?",
  "Search syllabus units and explain key study rules",
  "Summarize my recent marks and weekly progress",
];

const FACULTY_PROMPTS = [
  "Who needs attention this week, why, and what should I do?",
  "Summarize weak syllabus units and published study notes",
  "Draft weekly follow-up priorities from stored evidence",
];

function citationTarget(cite) {
  if (cite.subject_id) {
    const unitPart = cite.unit_no != null ? `&unit=${cite.unit_no}` : "";
    return `/subjects?subject=${cite.subject_id}${unitPart}`;
  }
  if (cite.classroom_id) {
    return `/classrooms/${cite.classroom_id}?tab=Cohort&sub=quizzes`;
  }
  return "/subjects";
}

export default function CopilotPanel({
  role = "STUDENT",
  classroomId = "",
  subjectId = "",
  classroomLabel = "",
  onClose,
}) {
  const { runtimeModes } = useAxiom();
  const isFaculty = role === "FACULTY" || role === "ADMIN";
  const isDemoMode = Boolean(runtimeModes?.demo_mode);
  const effectiveAgentMode = runtimeModes?.effective?.agent?.mode || runtimeModes?.agent_mode;
  const channel = isFaculty ? "MENTOR_COPILOT" : "ASK_AXIOM";
  const prompts = isFaculty ? FACULTY_PROMPTS : STUDENT_PROMPTS;

  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState("");
  const [statusNote, setStatusNote] = useState(null);
  const [showPrompts, setShowPrompts] = useState(false);
  const scrollRef = useRef(null);

  const activeStream = streaming
    ? [...messages].reverse().find((message) => message.role === "assistant")
    : null;
  const activeActivities = activeStream?.activities || [];
  const latestActivity = activeActivities.length
    ? activeActivities[activeActivities.length - 1]
    : null;

  useEffect(() => {
    let active = true;
    Promise.all([
      api.chatHistory(channel, classroomId).catch(() => ({ messages: [] })),
      api.ragStats().catch(() => null),
    ]).then(([hist, stats]) => {
      if (!active) return;
      setMessages(hist?.messages || []);
      if (stats) setStatusNote(stats);
    });
    return () => {
      active = false;
    };
  }, [channel, classroomId]);

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [messages, streaming, activeActivities.length]);

  async function sendQuestion(promptText) {
    const clean = (promptText ?? input).trim();
    if (!clean || streaming) return;

    setInput("");
    setError("");
    setShowPrompts(false);
    setStreaming(true);

    const tempUserId = `u-${Date.now()}`;
    const tempBotId = `a-${Date.now() + 1}`;
    setMessages((prev) => [
      ...prev,
      { id: tempUserId, role: "user", content: clean, citations: [] },
      {
        id: tempBotId,
        role: "assistant",
        content: "",
        citations: [],
        activities: [],
        activityComplete: false,
        providerKind: null,
        mode: "deterministic",
        mode_reason: "",
      },
    ]);

    try {
      await api.streamChat(
        isFaculty ? "faculty" : "student",
        {
          message: clean,
          classroom_id: classroomId || null,
          subject_id: subjectId || null,
          student_id: null,
          confirm_mutations: false,
        },
        {
          onActivity: (activity) => {
            const label = activity?.activity || activity?.label;
            if (!label) return;
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempBotId
                  ? {
                      ...m,
                      providerKind: activity?.provider_kind || m.providerKind,
                      activities: [
                        ...(m.activities || []),
                        {
                          label,
                          detail: activity?.detail || "",
                          status: activity?.status || "running",
                          providerKind: activity?.provider_kind || null,
                        },
                      ],
                    }
                  : m,
              ),
            );
          },
          onMeta: (meta) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempBotId
                  ? {
                      ...m,
                      run_id: meta.run_id,
                      mode: meta.mode,
                      mode_reason: meta.mode_reason,
                      citations: meta.citations || [],
                      activities: m.activities?.length
                        ? m.activities
                        : (meta.activities || []).map((label) => ({ label, detail: "", status: "done" })),
                      activityComplete: true,
                    }
                  : m,
              ),
            );
          },
          onDelta: (delta) => {
            const chunk = delta?.text || "";
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempBotId ? { ...m, content: (m.content || "") + chunk } : m,
              ),
            );
          },
          onDone: (done) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempBotId
                  ? {
                      ...m,
                      id: done.message_id || tempBotId,
                      run_id: done.run_id,
                      content: done.answer || m.content,
                      mode: done.mode || m.mode,
                      mode_reason: done.mode_reason || m.mode_reason,
                      citations: done.citations || m.citations || [],
                      activities: m.activities?.length
                        ? m.activities
                        : (done.activities || []).map((label) => ({ label, detail: "", status: "done" })),
                      activityComplete: true,
                    }
                  : m,
              ),
            );
          },
        },
      );
    } catch (problem) {
      setError(problem.message || "Unable to complete AI chat request.");
      setMessages((prev) => prev.filter((m) => m.id !== tempBotId || m.content));
    } finally {
      setStreaming(false);
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col bg-paper">
      {/* Header */}
      <header className="flex shrink-0 items-center justify-between gap-2 border-b border-line bg-surface px-4 py-3">
        <div className="flex min-w-0 items-center gap-2.5">
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-accent text-on-accent shadow-sm">
            <Icon name="spark" size={16} />
          </span>
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <p className="font-display text-[1.02rem] font-semibold leading-tight">Ask AXIOM</p>
              {isDemoMode ? (
                <span
                  className="inline-flex items-center gap-1 rounded-pill border px-1.5 py-0.5 text-[0.65rem] font-medium"
                  style={{ borderColor: "var(--warn)", background: "var(--warn-soft)", color: "var(--warn)" }}
                >
                  Demo mode
                </span>
              ) : effectiveAgentMode === "off" ? (
                <span
                  className="inline-flex items-center gap-1 rounded-pill border px-1.5 py-0.5 text-[0.65rem] font-medium"
                  style={{ borderColor: "var(--danger)", background: "var(--danger-soft)", color: "var(--danger)" }}
                >
                  Agent off
                </span>
              ) : null}
              {statusNote ? (
                <span className="inline-flex items-center gap-1 rounded-pill border border-line bg-paper px-1.5 py-0.5 text-[0.65rem] font-medium text-soft">
                  <span
                    className="h-1.5 w-1.5 rounded-full"
                    style={{
                      background:
                        statusNote.embedding_mode === "deterministic-tfidf"
                          ? "var(--warn)"
                          : "var(--good)",
                    }}
                  />
                  {statusNote.total_chunks} chunks
                </span>
              ) : null}
            </div>
            <p className="truncate text-[0.72rem] text-faint">
              {classroomLabel
                ? `Scoped to ${classroomLabel}`
                : isFaculty
                  ? "Faculty mentoring & classroom evidence"
                  : "Syllabus, marks & study assistant"}
            </p>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {messages.length > 0 ? (
            <button
              type="button"
              className="btn-icon h-8 w-8"
              onClick={() => setShowPrompts((v) => !v)}
              title="Suggested questions"
              aria-label="Toggle suggested questions"
              aria-pressed={showPrompts}
            >
              <Icon name="note" size={15} />
            </button>
          ) : null}
          {onClose ? (
            <button
              type="button"
              className="btn-icon h-8 w-8"
              onClick={onClose}
              aria-label="Minimize Ask AXIOM"
              title="Minimize"
            >
              <Icon name="chevronDown" size={16} />
            </button>
          ) : null}
        </div>
      </header>

      {/* Collapsible prompt suggestions */}
      {showPrompts && messages.length > 0 ? (
        <div className="shrink-0 border-b border-line bg-surface-sunk px-3 py-2">
          <p className="eyebrow mb-1.5">Suggested prompts</p>
          <div className="flex flex-wrap gap-1.5">
            {prompts.map((sample) => (
              <button
                key={sample}
                type="button"
                className="chip text-left text-[0.74rem]"
                disabled={streaming}
                onClick={() => sendQuestion(sample)}
              >
                {sample}
              </button>
            ))}
          </div>
        </div>
      ) : null}

      {/* Conversation feed */}
      <div ref={scrollRef} className="min-h-0 flex-1 space-y-3 overflow-y-auto px-3.5 py-3.5">
        {messages.length === 0 ? (
          <div className="flex h-full flex-col justify-between gap-4 py-2">
            <div className="rounded-2xl rounded-bl-sm border border-line bg-surface px-3.5 py-3 text-sm shadow-sm">
              <p className="font-medium text-ink">Hello! I&apos;m AXIOM.</p>
              <p className="mt-1 text-[0.83rem] leading-relaxed text-soft">
                {isFaculty
                  ? "Ask about students needing attention, weak syllabus topics, quiz insights, or weekly follow-ups."
                  : "Ask about your marks, weak areas, study priorities, or any unit in your R23 syllabus."}
              </p>
            </div>
            <div className="space-y-1.5">
              <p className="eyebrow px-1">Try asking</p>
              {prompts.map((sample) => (
                <button
                  key={sample}
                  type="button"
                  className="btn btn-quiet w-full justify-start rounded-xl px-3 py-2 text-left text-[0.8rem] leading-snug"
                  disabled={streaming}
                  onClick={() => sendQuestion(sample)}
                >
                  <Icon name="spark" size={14} className="text-accent" />
                  <span className="min-w-0 flex-1">{sample}</span>
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => {
            const isUser = msg.role === "user";
            const isActiveEmptyBot = streaming && activeStream?.id === msg.id && !msg.content;

            if (isUser) {
              return (
                <motion.div
                  key={msg.id}
                  initial={{ opacity: 0, y: 6, scale: 0.985 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  transition={{ duration: 0.16, ease: EASE_GLIDE }}
                  className="flex justify-end"
                >
                  <article
                    className="max-w-[84%] rounded-2xl rounded-br-sm bg-accent px-3.5 py-2.5 text-[0.86rem] leading-relaxed text-on-accent shadow-sm"
                    style={{ boxShadow: "inset 0 1px 0 var(--bevel-btn), 0 1px 3px rgba(20,25,20,0.12)" }}
                  >
                    <p className="whitespace-pre-wrap break-words">{msg.content}</p>
                  </article>
                </motion.div>
              );
            }

            if (isActiveEmptyBot) {
              return (
                <motion.div
                  key={msg.id}
                  initial={{ opacity: 0, y: 6, scale: 0.985 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  transition={{ duration: 0.16, ease: EASE_GLIDE }}
                  className="flex justify-start"
                  role="status"
                  aria-live="polite"
                >
                  <article className="max-w-[90%] rounded-2xl rounded-bl-sm border border-accent/40 bg-surface px-3.5 py-3 text-sm shadow-sm">
                    <div className="flex items-center gap-2.5">
                      <span className="axiom-think-dots" aria-hidden="true">
                        <i />
                        <i />
                        <i />
                      </span>
                      <span className="text-[0.83rem] font-semibold text-accent">
                        Axiom is thinking...
                      </span>
                    </div>
                    <p className="mt-1.5 text-[0.8rem] leading-snug text-soft">
                      {latestActivity?.label || "Understanding your question and checking permitted evidence..."}
                    </p>
                    {activeActivities.length > 0 ? (
                      <ul className="mt-2.5 space-y-1 border-t border-line pt-2 text-[0.75rem] text-soft">
                        {activeActivities.slice(-4).map((act, idx, arr) => {
                          const isCurrent = idx === arr.length - 1 && !activeStream?.activityComplete;
                          return (
                            <li key={`${idx}-${act.label}`} className="flex items-start gap-1.5">
                              {isCurrent ? (
                                <span className="axiom-step-spinner mt-0.5 shrink-0" aria-hidden="true" />
                              ) : (
                                <Icon name="checkCircle" size={13} className="mt-0.5 text-good" />
                              )}
                              <span className="min-w-0 leading-snug">
                                <span className={isCurrent ? "font-medium text-ink" : "text-soft"}>
                                  {act.label}
                                </span>
                              </span>
                            </li>
                          );
                        })}
                      </ul>
                    ) : null}
                  </article>
                </motion.div>
              );
            }

            return (
              <motion.div
                key={msg.id}
                initial={{ opacity: 0, y: 6, scale: 0.985 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                transition={{ duration: 0.18, ease: EASE_GLIDE }}
                className="flex justify-start"
              >
                <article
                  className="max-w-[90%] rounded-2xl rounded-bl-sm border border-line bg-surface px-3.5 py-2.5 text-[0.85rem] text-ink shadow-sm"
                  style={{ boxShadow: "var(--card-shadow)" }}
                >
                  <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-[0.68rem] font-semibold uppercase tracking-[0.08em] text-accent">
                      <Icon name="spark" size={11} />
                      AXIOM
                    </span>
                    {msg.mode ? (
                      <div className="flex items-center gap-2 text-[0.68rem] text-faint">
                        <span className="rounded-pill border border-line bg-paper px-1.5 py-0.5">
                          {msg.mode}
                        </span>
                        {msg.run_id && isFaculty ? (
                          <Link className="link-quiet font-medium" to={`/agent?run=${msg.run_id}`}>
                            Trace
                          </Link>
                        ) : null}
                      </div>
                    ) : null}
                  </div>

                  {msg.content ? (
                    <div className="leading-relaxed">
                      <Markdown content={msg.content} />
                    </div>
                  ) : null}

                  {msg.citations?.length ? (
                    <details className="mt-2.5 border-t border-line pt-2 text-xs">
                      <summary className="cursor-pointer font-medium text-soft hover:text-accent">
                        Sources ({msg.citations.length})
                      </summary>
                      <ul className="mt-1.5 space-y-1.5">
                        {msg.citations.map((cite, idx) => (
                          <li key={`${msg.id}-c-${idx}`} className="rounded-lg bg-paper p-2 text-[0.74rem] text-soft">
                            <Link className="link-quiet font-medium" to={citationTarget(cite)}>
                              {cite.document}
                              {cite.unit_no != null ? ` · Unit ${cite.unit_no}` : ""}
                              {cite.page != null ? ` · p.${cite.page}` : ""}
                            </Link>
                            {cite.score != null ? (
                              <span className="ml-1 text-faint">({Math.round(cite.score * 100)}%)</span>
                            ) : null}
                            {cite.snippet ? (
                              <p className="mt-0.5 line-clamp-2 text-[0.71rem] text-faint">{cite.snippet}</p>
                            ) : null}
                          </li>
                        ))}
                      </ul>
                    </details>
                  ) : null}
                </article>
              </motion.div>
            );
          })
        )}

        {streaming && activeStream?.content ? (
          <div className="flex items-center gap-2 px-1 text-[0.72rem] text-faint">
            <span className="axiom-think-dots" aria-hidden="true">
              <i />
              <i />
              <i />
            </span>
            <span>Preparing response...</span>
          </div>
        ) : null}
      </div>

      {error ? (
        <div
          className="mx-3 mb-2 rounded-lg border px-2.5 py-1.5 text-xs"
          style={{ borderColor: "var(--danger)", background: "var(--danger-soft)", color: "var(--danger)" }}
          role="alert"
        >
          {error}
        </div>
      ) : null}

      {/* Input composer */}
      <form
        className="flex shrink-0 items-center gap-2 border-t border-line bg-surface p-2.5"
        onSubmit={(event) => {
          event.preventDefault();
          sendQuestion();
        }}
      >
        <input
          className="input min-w-0 flex-1 rounded-full bg-paper py-2 pl-3.5 pr-3 text-[0.84rem]"
          placeholder={
            isFaculty
              ? "Ask about students, weak topics, marks..."
              : "Ask about marks, syllabus units, study plan..."
          }
          value={input}
          onChange={(event) => setInput(event.target.value)}
          disabled={streaming}
          maxLength={2000}
        />
        <button
          type="submit"
          className="btn btn-primary h-9 w-9 shrink-0 rounded-full p-0"
          disabled={streaming || !input.trim()}
          aria-label="Send message"
          title="Send message"
        >
          <Icon name="send" size={16} />
        </button>
      </form>
    </div>
  );
}
