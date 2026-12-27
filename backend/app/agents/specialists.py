"""Fixed-allowlist AI agent specialists and their deterministic tool loops."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.agents.registry import ToolContext, ToolRegistry
from app.models import Role


@dataclass(frozen=True)
class SpecialistSpec:
    name: str
    title: str
    description: str
    goal_hint: str
    allowed_roles: tuple[str, ...]
    tools: tuple[str, ...]
    system_prompt: str


SPECIALISTS: dict[str, SpecialistSpec] = {
    "analyst": SpecialistSpec(
        name="analyst",
        title="Cohort & Classification Analyst",
        description="Explains why a student is CRITICAL or REGULAR using stored D3 contributions, marks, attendance, and periodic tests.",
        goal_hint="Explain why this student was classified CRITICAL and cite assessment contributions.",
        allowed_roles=("FACULTY", "ADMIN"),
        tools=(
            "get_classification_evidence",
            "get_student_analysis",
            "get_student_marks",
            "get_student_attendance",
            "list_periodic_tests",
        ),
        system_prompt=(
            "You are the AXIOM Analyst specialist. Call read-only evidence tools to inspect stored classification "
            "contributions, marks, attendance, and periodic tests. Cite exact stored percentages and weights. "
            "Never invent marks, never alter a classification band (D3), and never infer topic weakness from exam marks (D5)."
        ),
    ),
    "planner": SpecialistSpec(
        name="planner",
        title="Intervention Planner",
        description="Reviews stored evidence and writes a new immutable intervention plan version.",
        goal_hint="Create or explain the next intervention plan version from stored classroom and test evidence.",
        allowed_roles=("FACULTY", "ADMIN"),
        tools=(
            "get_classification_evidence",
            "get_student_analysis",
            "get_plan_history",
            "list_syllabus_units",
            "list_periodic_tests",
            "create_plan_version",
        ),
        system_prompt=(
            "You are the AXIOM Planner specialist. Inspect classification evidence, plan history, and periodic tests. "
            "Only create a new plan version when confirmed (confirm=true). Never name a weak topic without a TOPIC test."
        ),
    ),
    "scheduler": SpecialistSpec(
        name="scheduler",
        title="Weekly Study Scheduler",
        description="Builds a capped weekly study schedule from the current intervention plan and checks missed-work recovery.",
        goal_hint="Build this week's capped study sessions or check missed-task recovery.",
        allowed_roles=("FACULTY", "ADMIN"),
        tools=(
            "get_plan_history",
            "get_study_tasks",
            "get_study_progress",
            "get_student_target",
            "list_syllabus_units",
            "create_study_week",
            "recover_tasks",
        ),
        system_prompt=(
            "You are the AXIOM Scheduler specialist. Read the active intervention plan and weekly tasks, "
            "and build a new capped weekly revision when confirmed (confirm=true)."
        ),
    ),
    "coach": SpecialistSpec(
        name="coach",
        title="Ask AXIOM Student Coach",
        description="Answers student questions over their own marks, plan, tasks, and cited R23 syllabus materials.",
        goal_hint="Explain my current standing, weak areas supported by tests, and what to study next with syllabus citations.",
        allowed_roles=("STUDENT", "FACULTY", "ADMIN"),
        tools=(
            "get_classification_evidence",
            "get_student_analysis",
            "get_student_marks",
            "get_student_target",
            "get_plan_history",
            "get_study_tasks",
            "get_study_progress",
            "search_syllabus",
            "list_syllabus_units",
            "list_notes",
            "list_periodic_tests",
        ),
        system_prompt=(
            "You are Ask AXIOM, the student coach and academic mentor. Answer strictly from the student's "
            "own evidence and cited syllabus snippets returned by search_syllabus. Never disclose peer data "
            "or unscheduled tests. Never infer topic weakness from exam marks. If the student asks something "
            "unrelated to academics, AXIOM, courses, study skills, or student mentoring, do not answer it; "
            "briefly and warmly redirect them to what Ask AXIOM can help with (subjects, syllabus topics, "
            "marks, quizzes, study plans, and learning progress). For greetings, introduce yourself and list "
            "how you can help. Format answers in clean Markdown like a helpful tutor: a short direct opening, "
            "then headings or bold key terms, concise bullet lists or numbered steps, and a short next-step "
            "suggestion when useful. Use tables only for comparisons. Do not wrap the whole answer in a code fence."
        ),
    ),
    "mentor": SpecialistSpec(
        name="mentor",
        title="Ask AXIOM Faculty Mentor",
        description="Performs classroom cohort triage ('who needs attention, why, what to do') and drafts/writes follow-up notes.",
        goal_hint="Summarize who needs attention this week, why they are flagged, and recommend concrete faculty actions.",
        allowed_roles=("FACULTY", "ADMIN"),
        tools=(
            "list_critical_students",
            "get_classification_evidence",
            "get_student_analysis",
            "get_plan_history",
            "get_study_progress",
            "list_periodic_tests",
            "search_syllabus",
            "write_followup_note",
            "send_notice",
        ),
        system_prompt=(
            "You are Ask AXIOM, the faculty mentor and classroom teaching assistant. Triage the faculty "
            "member's classroom cohort using list_critical_students and student evidence. Draft clear "
            "follow-up notes and only write/send when confirmed. If the faculty member asks something "
            "unrelated to academics, AXIOM, classroom teaching, student mentoring, or course administration, "
            "do not answer it; briefly and politely redirect them to what Ask AXIOM can help with (cohort "
            "triage, weak syllabus units, quiz and marks evidence, study plans, and follow-up actions). "
            "For greetings, introduce yourself as Ask AXIOM and list how you can help. Format answers in "
            "clean Markdown like a helpful assistant: a short direct opening, clear headings, bold key "
            "terms, concise bullet lists or numbered action steps, and a brief next-step suggestion. Use "
            "tables only for comparisons. Do not wrap the whole answer in a code fence."
        ),
    ),
    "reporter": SpecialistSpec(
        name="reporter",
        title="Follow-up Narrative Reporter",
        description="Generates a stored classroom follow-up snapshot and explains cohort progress from its stored payload.",
        goal_hint="Generate and summarize this week's classroom follow-up report from stored evidence.",
        allowed_roles=("FACULTY", "ADMIN"),
        tools=(
            "list_critical_students",
            "list_periodic_tests",
            "generate_follow_up_report",
            "send_notice",
        ),
        system_prompt=(
            "You are the AXIOM Reporter specialist. Summarize classroom follow-up progress strictly from the stored "
            "follow-up report payload and critical cohort metrics."
        ),
    ),
    "quality": SpecialistSpec(
        name="quality",
        title="Data Quality Auditor",
        description="Triages missing marks, out-of-range scores, and stale attendance across faculty classrooms.",
        goal_hint="Scan for missing marks, stale attendance, or out-of-range values and summarize the backlog.",
        allowed_roles=("FACULTY", "ADMIN"),
        tools=(
            "list_critical_students",
            "get_student_marks",
            "get_student_attendance",
            "scan_data_quality",
        ),
        system_prompt=(
            "You are the AXIOM Data Quality specialist. Run or inspect quality findings and list actionable fixes."
        ),
    ),
    "supervisor": SpecialistSpec(
        name="supervisor",
        title="Multi-Agent Supervisor",
        description="Routes a free-text goal across specialists and can chain analyst -> planner -> scheduler in one traced run.",
        goal_hint="Analyze critical evidence, generate an updated intervention plan, and schedule the weekly study plan.",
        allowed_roles=("FACULTY", "ADMIN"),
        tools=(
            "get_classification_evidence",
            "get_student_analysis",
            "get_student_marks",
            "get_student_attendance",
            "get_student_target",
            "get_plan_history",
            "get_study_tasks",
            "get_study_progress",
            "search_syllabus",
            "list_syllabus_units",
            "list_critical_students",
            "list_notes",
            "list_periodic_tests",
            "create_plan_version",
            "create_study_week",
            "recover_tasks",
            "generate_follow_up_report",
            "write_followup_note",
            "scan_data_quality",
            "send_notice",
        ),
        system_prompt=(
            "You are the AXIOM Supervisor. Route the goal to the right evidence tools, chaining "
            "analyst -> planner -> scheduler when planning intervention for a critical student. "
            "Mutating tools require confirm=true. Never alter bands or invent evidence."
        ),
    ),
}


def deterministic_sequence(
    spec: SpecialistSpec,
    goal: str,
    ctx: ToolContext,
) -> list[tuple[str, str, dict[str, Any]]]:
    """Deterministic heuristic tool sequence for offline/fallback execution."""
    lowered = (goal or "").lower()
    cid = str(ctx.classroom_id) if ctx.classroom_id else None
    sid = str(ctx.student_id) if ctx.student_id else None

    if spec.name == "analyst":
        seq: list[tuple[str, str, dict[str, Any]]] = []
        if cid and sid:
            seq.append(("Inspect stored D3 classification evidence and assessment contributions.",
                        "get_classification_evidence", {"classroom_id": cid, "student_id": sid}))
        if sid:
            seq.append(("Compute detailed performance analysis and risk signals.",
                        "get_student_analysis", {"student_id": sid, "classroom_id": cid}))
            seq.append(("Check topic/unit periodic test history.",
                        "list_periodic_tests", {"classroom_id": cid, "student_id": sid}))
        elif cid:
            seq.append(("List classroom critical cohort and distributions.",
                        "list_critical_students", {"classroom_id": cid}))
        return seq

    if spec.name == "planner":
        seq = []
        if cid and sid:
            seq.append(("Inspect stored D3 classification evidence.",
                        "get_classification_evidence", {"classroom_id": cid, "student_id": sid}))
        if sid:
            seq.append(("Inspect existing intervention plan versions.",
                        "get_plan_history", {"classroom_id": cid, "student_id": sid}))
            seq.append(("Check periodic tests for unit/topic evidence.",
                        "list_periodic_tests", {"classroom_id": cid, "student_id": sid}))
            if ctx.allow_mutations:
                seq.append(("Create a new immutable intervention plan version.",
                            "create_plan_version", {"classroom_id": cid, "student_id": sid, "confirm": True}))
        return seq

    if spec.name == "scheduler":
        seq = []
        if sid:
            seq.append(("Read the current intervention plan.",
                        "get_plan_history", {"classroom_id": cid, "student_id": sid}))
            seq.append(("Read existing study week and task progress.",
                        "get_study_progress", {"classroom_id": cid, "student_id": sid}))
            if ctx.allow_mutations:
                if any(word in lowered for word in ("recover", "missed")):
                    seq.append(("Recover missed tasks into remaining days under the cap.",
                                "recover_tasks", {"classroom_id": cid, "student_id": sid, "confirm": True}))
                else:
                    seq.append(("Generate a capped weekly study plan revision.",
                                "create_study_week", {"classroom_id": cid, "student_id": sid, "confirm": True}))
            else:
                seq.append(("Read current weekly tasks.",
                            "get_study_tasks", {"classroom_id": cid, "student_id": sid}))
        return seq

    if spec.name == "coach":
        seq = []
        if cid:
            seq.append(("Check student's stored classroom classification evidence.",
                        "get_classification_evidence", {"classroom_id": cid, "student_id": sid}))
        seq.append(("Read student's academic analysis and subject marks.",
                    "get_student_analysis", {"classroom_id": cid, "student_id": sid}))
        seq.append(("Read student's intervention plan and study progress.",
                    "get_plan_history", {"classroom_id": cid, "student_id": sid}))
        seq.append(("Read student's scheduled periodic tests and results.",
                    "list_periodic_tests", {"classroom_id": cid, "student_id": sid}))
        seq.append(("Search syllabus units and notes relevant to the question.",
                    "search_syllabus", {"query": goal[:300] or "syllabus overview", "classroom_id": cid, "top_k": 4}))
        return seq

    if spec.name == "mentor":
        seq = []
        if cid:
            seq.append(("List current critical students and cohort distribution.",
                        "list_critical_students", {"classroom_id": cid}))
            seq.append(("Inspect scheduled classroom periodic tests.",
                        "list_periodic_tests", {"classroom_id": cid, "student_id": sid}))
        if sid:
            seq.append(("Inspect target student's analysis and progress.",
                        "get_student_analysis", {"classroom_id": cid, "student_id": sid}))
            seq.append(("Inspect student's study progress.",
                        "get_study_progress", {"classroom_id": cid, "student_id": sid}))
            if ctx.allow_mutations and ("note" in lowered or "follow" in lowered):
                seq.append(("Record a follow-up note for the student.",
                            "write_followup_note", {
                                "classroom_id": cid,
                                "student_id": sid,
                                "note": "Reviewed critical classification evidence and weekly study progress with student.",
                                "confirm": True,
                            }))
        seq.append(("Search relevant syllabus units, faculty notes, and academic guidelines.",
                    "search_syllabus", {"query": goal[:300] or "intervention", "classroom_id": cid, "top_k": 4}))
        return seq

    if spec.name == "reporter":
        seq = []
        if cid:
            seq.append(("Read current critical cohort summary.",
                        "list_critical_students", {"classroom_id": cid}))
            seq.append(("Read classroom periodic tests.",
                        "list_periodic_tests", {"classroom_id": cid}))
            if ctx.allow_mutations:
                seq.append(("Generate and store weekly classroom follow-up report.",
                            "generate_follow_up_report", {"classroom_id": cid, "confirm": True}))
        return seq

    if spec.name == "quality":
        seq = []
        if cid:
            seq.append(("Inspect classroom cohort before scanning.",
                        "list_critical_students", {"classroom_id": cid}))
        if sid:
            seq.append(("Inspect student marks and attendance records.",
                        "get_student_marks", {"classroom_id": cid, "student_id": sid}))
        if ctx.allow_mutations:
            seq.append(("Run faculty data-quality scan.",
                        "scan_data_quality", {"classroom_id": cid, "confirm": True}))
        return seq

    # supervisor: route and chain analyst -> planner -> scheduler!
    seq = []
    if cid and not sid and "report" in lowered:
        seq.append(("Supervisor routing to Reporter: inspect critical cohort.",
                    "list_critical_students", {"classroom_id": cid}))
        seq.append(("Supervisor routing to Reporter: inspect periodic tests.",
                    "list_periodic_tests", {"classroom_id": cid}))
        if ctx.allow_mutations:
            seq.append(("Supervisor executing Reporter: generate follow-up report.",
                        "generate_follow_up_report", {"classroom_id": cid, "confirm": True}))
        return seq

    if cid and not sid and any(word in lowered for word in ("quality", "missing", "stale")):
        seq.append(("Supervisor routing to Quality: inspect cohort.",
                    "list_critical_students", {"classroom_id": cid}))
        if ctx.allow_mutations:
            seq.append(("Supervisor executing Quality scan.",
                        "scan_data_quality", {"classroom_id": cid, "confirm": True}))
        return seq

    if cid:
        seq.append(("Supervisor -> Analyst: list classroom critical cohort.",
                    "list_critical_students", {"classroom_id": cid}))
    if sid:
        if cid:
            seq.append(("Supervisor -> Analyst: read D3 classification evidence.",
                        "get_classification_evidence", {"classroom_id": cid, "student_id": sid}))
        seq.append(("Supervisor -> Analyst: compute performance signals and periodic tests.",
                    "get_student_analysis", {"classroom_id": cid, "student_id": sid}))
        seq.append(("Supervisor -> Analyst: check periodic test evidence.",
                    "list_periodic_tests", {"classroom_id": cid, "student_id": sid}))
        if ctx.allow_mutations:
            seq.append(("Supervisor -> Planner: create new intervention plan version.",
                        "create_plan_version", {"classroom_id": cid, "student_id": sid, "confirm": True}))
            seq.append(("Supervisor -> Scheduler: build capped weekly study plan.",
                        "create_study_week", {"classroom_id": cid, "student_id": sid, "confirm": True}))
        else:
            seq.append(("Supervisor -> Planner: inspect current plan history.",
                        "get_plan_history", {"classroom_id": cid, "student_id": sid}))
            seq.append(("Supervisor -> Scheduler: inspect current study tasks.",
                        "get_study_tasks", {"classroom_id": cid, "student_id": sid}))
    elif cid:
        seq.append(("Supervisor -> Mentor: inspect classroom periodic tests.",
                    "list_periodic_tests", {"classroom_id": cid}))
    else:
        seq.append(("Supervisor -> Search syllabus knowledge base.",
                    "search_syllabus", {"query": goal[:240] or "R23 syllabus", "top_k": 4}))
    return seq


def summarize_observations(
    spec: SpecialistSpec,
    goal: str,
    observations: list[tuple[str, dict[str, Any]]],
    ctx: ToolContext,
) -> tuple[str, dict[str, Any]]:
    """Synthesize a grounded, non-invented final answer from observed tool outputs."""
    by_tool: dict[str, dict[str, Any]] = {}
    for tool_name, result in observations:
        by_tool[tool_name] = result

    lines: list[str] = []
    structured: dict[str, Any] = {
        "specialist": spec.name,
        "tools_used": [name for name, _ in observations],
        "mode": "deterministic",
    }

    crit = by_tool.get("list_critical_students")
    if crit:
        dist = crit.get("distribution") or {}
        lines.append(
            f"Cohort {crit.get('subject_code')}: {crit.get('total_classified', 0)} classified "
            f"(CRITICAL={dist.get('CRITICAL', 0)}, REGULAR={dist.get('REGULAR', 0)}, "
            f"INSUFFICIENT_DATA={dist.get('INSUFFICIENT_DATA', 0)})."
        )
        top_crit = crit.get("critical_students") or []
        if top_crit:
            preview = "; ".join(
                f"{row['full_name']} ({row['roll_number']}: {row.get('score')}% - {row.get('reason')})"
                for row in top_crit[:3]
            )
            lines.append(f"Priority critical students: {preview}.")
        structured["critical_count"] = len(top_crit)

    ev = by_tool.get("get_classification_evidence")
    if ev and ev.get("computed"):
        lines.append(
            f"Stored classification: {ev.get('band')} at {ev.get('score')}% "
            f"({ev.get('assessment_count')} of 3 assessments). {ev.get('reason')}"
        )
        if ev.get("trend_signal"):
            lines.append(f"Trend signal: {ev['trend_signal']}")
        structured["classification"] = {"band": ev.get("band"), "score": ev.get("score")}

    analysis = by_tool.get("get_student_analysis")
    if analysis:
        lines.append(
            f"Academic standing for {analysis.get('full_name')} ({analysis.get('roll_number')}): "
            f"{analysis.get('level')} (risk {analysis.get('risk')}/100, average {analysis.get('average_percent')}%)."
        )
        if analysis.get("reasons"):
            lines.append("Signals: " + "; ".join(analysis["reasons"][:3]) + ".")

    tests = by_tool.get("list_periodic_tests")
    if tests and tests.get("tests"):
        recorded = [t for t in tests["tests"] if t.get("student_percent") is not None]
        if recorded:
            lines.append(
                f"Periodic test evidence ({len(recorded)} recorded): "
                + "; ".join(
                    f"{t['title']} ({t['kind']}): {t['student_percent']}%"
                    for t in recorded[:3]
                )
                + "."
            )
        else:
            lines.append("No graded topic or unit test results are recorded yet; subject marks are not used to infer topic weakness (D5).")

    created_plan = by_tool.get("create_plan_version")
    if created_plan:
        lines.append(
            f"Created intervention plan version {created_plan.get('version')} ({created_plan.get('model_name')}): "
            f"{created_plan.get('explanation')}"
        )
        structured["plan_id"] = created_plan.get("plan_id")
        structured["plan_version"] = created_plan.get("version")
    else:
        plan_hist = by_tool.get("get_plan_history")
        if plan_hist and plan_hist.get("latest_plan"):
            lp = plan_hist["latest_plan"]
            lines.append(f"Active plan version {lp.get('version')}: {lp.get('explanation')}")

    created_week = by_tool.get("create_study_week")
    if created_week and created_week.get("week"):
        wk = created_week["week"]
        lines.append(
            f"Scheduled weekly study plan revision {wk.get('revision_no')}: "
            f"{wk.get('sessions')} sessions totaling {wk.get('total_minutes')} minutes."
        )
        structured["week_id"] = created_week.get("week_id")
        structured["week_revision"] = wk.get("revision_no")

    recovered = by_tool.get("recover_tasks")
    if recovered:
        lines.append(
            f"Task recovery: {len(recovered.get('moved', []))} moved, {len(recovered.get('unplaced', []))} unplaced."
        )

    report = by_tool.get("generate_follow_up_report")
    if report:
        lines.append(f"Generated follow-up report ({report.get('period')}): {report.get('summary')}")
        structured["report_id"] = report.get("report_id")

    quality = by_tool.get("scan_data_quality")
    if quality:
        lines.append(
            f"Data quality scan for {quality.get('term')}: {quality.get('created', 0)} new findings, "
            f"{quality.get('open', 0)} open total."
        )
        structured["quality_open"] = quality.get("open")

    note = by_tool.get("write_followup_note")
    if note:
        lines.append(f"Follow-up note recorded: {note.get('note')}")
        structured["note_id"] = note.get("note_id")

    progress = by_tool.get("get_study_progress")
    if progress and not created_week:
        lines.append(
            f"Study progress: completion rate {progress.get('completion_rate')}%, "
            f"{progress.get('week', {}).get('done', 0)}/{progress.get('week', {}).get('tasks', 0)} tasks this week."
        )

    rag_res = by_tool.get("search_syllabus")
    if rag_res and rag_res.get("citations"):
        cites = rag_res["citations"]
        lines.append(
            f"Relevant syllabus references ({rag_res.get('embedding_mode', 'search')}): "
            + "; ".join(f"{c['document']} - {c['heading']}" for c in cites[:3])
            + "."
        )
        structured["citations"] = cites

    if not lines:
        if spec.name in ("coach", "mentor"):
            lines.append(
                "I'm Ask AXIOM, your academic and mentoring assistant. I can help with course topics, "
                "syllabus units, marks, quiz results, study plans, and classroom mentoring. "
                "Ask me an academic question and I'll ground the answer in AXIOM evidence."
            )
        else:
            lines.append(
                f"{spec.title} completed for goal: '{goal}'. "
                + ("No matching classroom or student context was supplied." if not ctx.classroom_id and not ctx.student_id else "No mutable changes were requested.")
            )

    if not ctx.allow_mutations and spec.name in ("planner", "scheduler", "reporter", "quality", "supervisor"):
        lines.append("Read-only preview run (confirm_mutations was false; no records were modified).")

    return "### Summary\n\n" + "\n".join(f"- {line}" for line in lines), structured
