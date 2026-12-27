import { useEffect, useState } from "react";
import { Empty, ErrorNote, Loading, Notice, Section, formatDateTime } from "../components/PageBits.jsx";
import { api } from "../lib/api.js";

const TYPE_LABEL = {
  MISSING: "Missing",
  DUPLICATE: "Duplicate",
  STALE: "Stale",
  INVALID: "Invalid",
  UNKNOWN_STUDENT: "Unknown student",
  UNKNOWN_SUBJECT: "Unknown subject",
  OUT_OF_RANGE: "Out of range",
  UNKNOWN_COMPONENT: "Unknown component",
};

export default function QualityPage() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [busy, setBusy] = useState(false);
  const [showResolved, setShowResolved] = useState(false);

  function load() {
    api
      .quality(showResolved ? "true" : "false")
      .then(setData)
      .catch((problem) => setError(problem.message));
  }

  useEffect(() => {
    load();
  }, [showResolved]);

  async function scan() {
    setBusy(true);
    setError("");
    setSaved("");
    try {
      const result = await api.scanQuality();
      setSaved(
        result.created === 0
          ? `Checked the ${result.term} marks. Nothing new: ${result.open} finding(s) are already open.`
          : `${result.created} new finding(s) on the ${result.term} marks, ${result.open} open in total.`,
      );
      load();
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  async function resolve(id) {
    try {
      await api.resolveIssue(id);
      load();
    } catch (problem) {
      setError(problem.message);
    }
  }

  async function resolveAll() {
    setBusy(true);
    try {
      const result = await api.resolveAllIssues();
      setSaved(`${result.resolved} finding(s) marked resolved.`);
      load();
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  const summary = data?.summary;

  return (
    <div>
      <p className="eyebrow">Data quality</p>
      <h1 className="mt-0.5 text-[1.35rem]">The gaps that would make the analysis wrong</h1>
      <p className="mt-1 max-w-[70ch] text-[0.85rem] leading-relaxed text-soft">
        Marks outside the component's range, an attendance count that cannot be true, a student with
        nothing imported, a subject missing one of its components, attendance not refreshed in weeks.
        A scan does not repeat a finding that is still open.
      </p>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <button type="button" className="btn btn-primary" onClick={scan} disabled={busy}>
          {busy ? "Scanning..." : "Scan the marks"}
        </button>
        <button type="button" className="btn btn-ghost" onClick={resolveAll} disabled={busy || !summary?.open}>
          Resolve everything open
        </button>
        <label className="ml-auto flex items-center gap-2 text-[0.82rem] text-soft">
          <input
            type="checkbox"
            checked={showResolved}
            onChange={(event) => setShowResolved(event.target.checked)}
          />
          Show resolved
        </label>
      </div>

      <ErrorNote message={error} />
      <Notice message={saved} />

      {summary ? (
        <div className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-4">
          <div className="stat">
            <p className="eyebrow">Open</p>
            <p className="stat-value">{summary.open}</p>
          </div>
          <div className="stat">
            <p className="eyebrow">Resolved</p>
            <p className="stat-value">{summary.resolved}</p>
          </div>
          <div className="stat">
            <p className="eyebrow">Missing</p>
            <p className="stat-value">{summary.by_type?.MISSING || 0}</p>
          </div>
          <div className="stat">
            <p className="eyebrow">Out of range</p>
            <p className="stat-value">{summary.by_type?.OUT_OF_RANGE || 0}</p>
          </div>
        </div>
      ) : null}

      <Section eyebrow="Findings" title={data ? `${data.count} shown` : ""}>
        {!data ? (
          <Loading />
        ) : data.issues.length === 0 ? (
          <Empty>Nothing open. Run a scan after the next import.</Empty>
        ) : (
          <ul className="divide-y divide-line">
            {data.issues.map((issue) => (
              <li key={issue.id} className="py-2.5">
                <div className="flex flex-wrap items-baseline gap-2">
                  <span
                    className="shrink-0 text-[0.62rem] font-semibold uppercase tracking-[0.08em]"
                    style={{
                      color: issue.resolved_at ? "var(--ink-faint)" : "var(--danger)",
                    }}
                  >
                    {TYPE_LABEL[issue.issue_type] || issue.issue_type}
                  </span>
                  <p className="min-w-0 flex-1 text-[0.86rem] leading-relaxed">{issue.detail}</p>
                  <span className="num text-[0.7rem] text-faint">{formatDateTime(issue.detected_at)}</span>
                  {issue.resolved_at ? (
                    <span className="text-[0.72rem] text-faint">resolved</span>
                  ) : (
                    <button
                      type="button"
                      className="btn btn-quiet text-[0.74rem]"
                      onClick={() => resolve(issue.id)}
                    >
                      Mark resolved
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}
