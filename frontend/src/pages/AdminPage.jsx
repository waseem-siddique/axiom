import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import RuntimeModesPanel from "../components/RuntimeModesPanel.jsx";
import { ErrorNote, Notice } from "../components/PageBits.jsx";
import { api } from "../lib/api.js";

export default function AdminPage() {
  const [overview, setOverview] = useState(null);
  const [classrooms, setClassrooms] = useState([]);
  const [users, setUsers] = useState([]);
  const [usage, setUsage] = useState({ by_specialist: [], recent_runs: [] });
  const [quality, setQuality] = useState([]);
  const [audit, setAudit] = useState([]);

  const [userQuery, setUserQuery] = useState("");
  const [userRole, setUserRole] = useState("");
  const [subjectId, setSubjectId] = useState("");
  const [termId, setTermId] = useState("");
  const [ownerId, setOwnerId] = useState("");
  const [section, setSection] = useState("A");
  const [reassignDraft, setReassignDraft] = useState({});

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadAll = useCallback(async () => {
    setError("");
    const [ov, cls, usg, qual, aud] = await Promise.all([
      api.adminOverview(),
      api.adminClassrooms(),
      api.adminAgentUsage(),
      api.adminQuality(false),
      api.adminAudit(),
    ]);
    setOverview(ov);
    setClassrooms(cls.classrooms || []);
    setUsage(usg);
    setQuality(qual.issues || []);
    setAudit(aud.entries || []);
    if (!subjectId && ov.subjects?.length) setSubjectId(ov.subjects[0].id);
    if (!termId && ov.terms?.length) setTermId(ov.terms[0].id);
    if (!ownerId && ov.faculty_users?.length) setOwnerId(ov.faculty_users[0].id);
  }, [ownerId, subjectId, termId]);

  const loadUsers = useCallback(async () => {
    const res = await api.adminUsers(userQuery, userRole);
    setUsers(res.users || []);
  }, [userQuery, userRole]);

  useEffect(() => {
    loadAll().catch((p) => setError(p.message));
  }, [loadAll]);

  useEffect(() => {
    loadUsers().catch((p) => setError(p.message));
  }, [loadUsers]);

  async function provisionClass(event) {
    event.preventDefault();
    if (!subjectId || !termId || !ownerId) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await api.adminProvisionClassroom({
        subject_id: subjectId,
        term_id: termId,
        owner_id: ownerId,
        section,
      });
      setNotice(
        `Provisioned ${res.classroom.subject_code} Section ${res.classroom.section} (Join code: ${res.classroom.join_code}).`,
      );
      await loadAll();
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function reassignOwner(classroomId) {
    const targetOwner = reassignDraft[classroomId];
    if (!targetOwner) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await api.adminReassignClassroom(classroomId, targetOwner);
      setNotice(`Classroom reassigned to ${res.owner_name}.`);
      await loadAll();
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function runSchedulerJob(jobId) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await api.adminRunJob(jobId);
      setNotice(`Scheduler job '${jobId}' completed: ${JSON.stringify(res.result)}`);
      await loadAll();
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  const counts = overview?.counts || {};

  return (
    <div className="space-y-8">
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-line pb-4">
        <div>
          <p className="eyebrow">Administration</p>
          <h2 className="mt-1 text-[1.5rem] leading-tight">Institution console</h2>
          <p className="mt-1 max-w-[65ch] text-sm text-soft">
            Provision classrooms, reassign faculty ownership, review AI agent usage,
            and oversee data-quality &amp; background jobs.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link className="btn btn-quiet" to="/agent">
            Open AI Agent Console
          </Link>
        </div>
      </header>

      <ErrorNote message={error} />
      <Notice message={notice} />

      <section className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <div className="card card-pad">
          <p className="eyebrow">Students</p>
          <p className="stat-value mt-1">{counts.students ?? "-"}</p>
        </div>
        <div className="card card-pad">
          <p className="eyebrow">Faculty</p>
          <p className="stat-value mt-1">{counts.faculty ?? "-"}</p>
        </div>
        <div className="card card-pad">
          <p className="eyebrow">Classrooms</p>
          <p className="stat-value mt-1">{counts.classrooms ?? "-"}</p>
        </div>
        <div className="card card-pad">
          <p className="eyebrow">Quality backlog</p>
          <p className="stat-value mt-1">{counts.open_quality_issues ?? "-"}</p>
        </div>
        <div className="card card-pad">
          <p className="eyebrow">Agent runs</p>
          <p className="stat-value mt-1">{counts.agent_runs ?? "-"}</p>
          <p className="text-[0.7rem] text-faint">${(counts.agent_cost_usd ?? 0).toFixed(4)} est.</p>
        </div>
        <div className="card card-pad">
          <p className="eyebrow">RAG chunks</p>
          <p className="stat-value mt-1">{overview?.rag?.total_chunks ?? "-"}</p>
          <p className="text-[0.7rem] text-faint">{overview?.rag?.embedding_mode || ""}</p>
        </div>
      </section>

      <RuntimeModesPanel compact onChanged={() => loadAll().catch(() => {})} />

      <section className="card card-pad space-y-4">
        <div>
          <p className="eyebrow">Classrooms</p>
          <h3 className="text-lg">Provision &amp; reassign classrooms</h3>
        </div>
        <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5" onSubmit={provisionClass}>
          <div>
            <label className="label" htmlFor="prov-subject">Subject</label>
            <select id="prov-subject" className="input" value={subjectId} onChange={(e) => setSubjectId(e.target.value)}>
              {(overview?.subjects || []).map((s) => (
                <option key={s.id} value={s.id}>
                  {s.code} · {s.name} (Sem {s.semester})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="prov-term">Term</label>
            <select id="prov-term" className="input" value={termId} onChange={(e) => setTermId(e.target.value)}>
              {(overview?.terms || []).map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name} ({t.academic_year})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="prov-owner">Faculty owner</label>
            <select id="prov-owner" className="input" value={ownerId} onChange={(e) => setOwnerId(e.target.value)}>
              {(overview?.faculty_users || []).map((f) => (
                <option key={f.id} value={f.id}>
                  {f.full_name} ({f.employee_code || f.email})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="prov-section">Section</label>
            <input id="prov-section" className="input" value={section} onChange={(e) => setSection(e.target.value)} required maxLength={32} />
          </div>
          <div className="flex items-end">
            <button type="submit" className="btn btn-primary w-full" disabled={busy}>
              Provision classroom
            </button>
          </div>
        </form>

        <div className="overflow-x-auto border-t border-line pt-3">
          <table className="w-full min-w-[44rem] border-collapse text-sm">
            <thead>
              <tr className="border-b border-line text-left">
                <th className="py-2 pr-3">Classroom</th>
                <th className="py-2 pr-3">Join code</th>
                <th className="py-2 pr-3">Enrolled</th>
                <th className="py-2 pr-3">Current owner</th>
                <th className="py-2 pr-3">Reassign faculty</th>
              </tr>
            </thead>
            <tbody>
              {classrooms.map((c) => (
                <tr key={c.id} className="border-b border-line">
                  <td className="py-2 pr-3">
                    <span className="font-medium">{c.subject_code} · Sec {c.section}</span>
                    <p className="text-xs text-faint">{c.subject_name} · {c.term}</p>
                  </td>
                  <td className="py-2 pr-3 font-mono text-xs">{c.join_code}</td>
                  <td className="py-2 pr-3 num">{c.enrollment_count}</td>
                  <td className="py-2 pr-3">{c.owner_name}</td>
                  <td className="py-2 pr-3">
                    <div className="flex items-center gap-2">
                      <select
                        className="input w-auto"
                        aria-label={`New owner for ${c.subject_code} ${c.section}`}
                        value={reassignDraft[c.id] || c.owner_id}
                        onChange={(e) =>
                          setReassignDraft((cur) => ({ ...cur, [c.id]: e.target.value }))
                        }
                      >
                        {(overview?.faculty_users || []).map((f) => (
                          <option key={f.id} value={f.id}>{f.full_name}</option>
                        ))}
                      </select>
                      <button
                        type="button"
                        className="btn btn-quiet shrink-0"
                        disabled={busy || !reassignDraft[c.id] || reassignDraft[c.id] === c.owner_id}
                        onClick={() => reassignOwner(c.id)}
                      >
                        Reassign
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <RuntimeModesPanel compact onChanged={() => loadAll().catch(() => {})} />

      <section className="card card-pad space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="eyebrow">Accounts</p>
            <h3 className="text-lg">Registered accounts</h3>
          </div>
          <div className="flex flex-wrap gap-2">
            <input
              className="input w-56"
              placeholder="Search name, email, roll..."
              value={userQuery}
              onChange={(e) => setUserQuery(e.target.value)}
            />
            <select className="input w-auto" value={userRole} onChange={(e) => setUserRole(e.target.value)}>
              <option value="">All roles</option>
              <option value="STUDENT">Students</option>
              <option value="FACULTY">Faculty</option>
              <option value="ADMIN">Admin</option>
            </select>
          </div>
        </div>
        <div className="overflow-x-auto border-t border-line pt-2">
          <table className="w-full min-w-[40rem] border-collapse text-sm">
            <thead>
              <tr className="border-b border-line text-left">
                <th className="py-2 pr-3">Name</th>
                <th className="py-2 pr-3">Email</th>
                <th className="py-2 pr-3">Role / ID</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id} className="border-b border-line">
                  <td className="py-2 pr-3 font-medium">{u.full_name}</td>
                  <td className="py-2 pr-3 text-xs text-soft break-all">{u.email}</td>
                  <td className="py-2 pr-3 text-xs">
                    {u.role} {u.roll_number ? `· ${u.roll_number}` : u.employee_code ? `· ${u.employee_code}` : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="card card-pad space-y-3">
          <p className="eyebrow">AI Usage</p>
          <h3 className="text-lg">Agent specialist consumption</h3>
          {usage.by_specialist?.length ? (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-sm">
                <thead>
                  <tr className="border-b border-line text-left">
                    <th className="py-1.5 pr-2">Specialist</th>
                    <th className="py-1.5 pr-2">Mode</th>
                    <th className="py-1.5 pr-2 text-right">Runs</th>
                    <th className="py-1.5 pr-2 text-right">Tokens</th>
                    <th className="py-1.5 text-right">Est. USD</th>
                  </tr>
                </thead>
                <tbody>
                  {usage.by_specialist.map((row) => (
                    <tr key={`${row.specialist}-${row.mode}`} className="border-b border-line">
                      <td className="py-1.5 pr-2 font-medium">{row.specialist}</td>
                      <td className="py-1.5 pr-2 text-xs">{row.mode}</td>
                      <td className="py-1.5 pr-2 text-right num">{row.runs}</td>
                      <td className="py-1.5 pr-2 text-right num">{row.total_tokens}</td>
                      <td className="py-1.5 text-right num">${row.estimated_cost_usd.toFixed(4)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-sm text-soft">No agent runs recorded yet.</p>
          )}

          <div className="border-t border-line pt-3">
            <p className="eyebrow">APScheduler &amp; Mail</p>
            <p className="mt-1 text-xs text-soft">
              Email mode: <strong>{overview?.email?.mode || "outbox"}</strong> ·{" "}
              Scheduler: <strong>{overview?.scheduler?.running ? "running" : "idle/manual"}</strong>
            </p>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {(overview?.scheduler?.jobs || []).map((job) => (
                <button
                  key={job.id}
                  type="button"
                  className="chip"
                  disabled={busy}
                  onClick={() => runSchedulerJob(job.id)}
                >
                  Run {job.id}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="card card-pad space-y-3">
          <p className="eyebrow">Backlog &amp; Audit</p>
          <h3 className="text-lg">Data quality &amp; admin mutations</h3>
          <div className="max-h-56 overflow-y-auto divide-y divide-line border-y border-line">
            {quality.length ? (
              quality.map((issue) => (
                <div key={issue.id} className="py-2 text-xs">
                  <p className="font-medium">
                    {issue.issue_type} {issue.roll_number ? `· ${issue.roll_number}` : ""}
                  </p>
                  <p className="text-soft">{issue.issue_detail}</p>
                </div>
              ))
            ) : (
              <p className="py-3 text-sm text-soft">No open data-quality issues.</p>
            )}
          </div>
          <div className="max-h-44 overflow-y-auto divide-y divide-line border-b border-line">
            {audit.map((item) => (
              <div key={item.id} className="py-1.5 text-xs">
                <span className="font-medium">{item.action}</span> · {item.actor_name} ·{" "}
                <span className="text-faint">{item.created_at ? new Date(item.created_at).toLocaleString() : ""}</span>
              </div>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}
