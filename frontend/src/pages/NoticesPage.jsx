import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { Empty, ErrorNote, Loading, Section, formatDateTime } from "../components/PageBits.jsx";
import { api } from "../lib/api.js";

const KIND_LABEL = {
  REPORT: "Report",
  TASK: "Task",
  REMINDER: "Reminder",
  FOLLOW_UP: "Follow-up",
};

export default function NoticesPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  function load() {
    api
      .notices()
      .then(setData)
      .catch((problem) => setError(problem.message));
  }

  useEffect(() => {
    load();
  }, []);

  async function markAll() {
    try {
      await api.readAllNotices();
      load();
    } catch (problem) {
      setError(problem.message);
    }
  }

  async function markOne(id) {
    try {
      await api.readNotice(id);
      load();
    } catch (problem) {
      setError(problem.message);
    }
  }

  function noticeTarget(notice) {
    if (notice.classroom_id && notice.test_id) {
      return `/classrooms/${notice.classroom_id}?tab=Classwork&quiz=${notice.test_id}`;
    }
    if (notice.classroom_id) {
      return `/classrooms/${notice.classroom_id}?tab=Classwork`;
    }
    if (notice.report_id) {
      return user?.role === "STUDENT" ? "/student/reports" : "/faculty/reports";
    }
    return null;
  }

  async function openNotice(notice) {
    const target = noticeTarget(notice);
    if (!notice.read) {
      try {
        await api.readNotice(notice.id);
      } catch {
        // Navigation is more useful than blocking on a read receipt.
      }
    }
    if (target) navigate(target);
    else load();
  }

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="eyebrow">Notices</p>
          <h1 className="mt-0.5 text-[1.35rem]">What changed since you last looked</h1>
          <p className="mt-1 max-w-[70ch] text-[0.85rem] leading-relaxed text-soft">
            A plan was written, a report was shared, a test was scheduled or marked, a review came
            due. Nothing here is a marketing message.
          </p>
        </div>
        <button type="button" className="btn btn-ghost" onClick={markAll} disabled={!data?.unread}>
          Mark all read{data?.unread ? ` (${data.unread})` : ""}
        </button>
      </div>

      <ErrorNote message={error} />

      <Section eyebrow="Inbox" title={data ? `${data.count} notice(s)` : ""}>
        {!data ? (
          <Loading />
        ) : data.notifications.length === 0 ? (
          <Empty>Nothing yet. A plan, a shared report or a scheduled test will appear here.</Empty>
        ) : (
          <ul className="divide-y divide-line">
            {data.notifications.map((notice) => {
              const target = noticeTarget(notice);
              return (
              <li key={notice.id} className="py-2.5">
                <div className="flex flex-wrap items-baseline gap-2">
                  <span
                    className="text-[0.62rem] font-semibold uppercase tracking-[0.08em]"
                    style={{ color: notice.read ? "var(--ink-faint)" : "var(--accent)" }}
                  >
                    {KIND_LABEL[notice.event_type] || notice.event_type}
                  </span>
                  {target ? (
                    <button
                      type="button"
                      className={`min-w-0 flex-1 text-left text-[0.9rem] hover:underline ${notice.read ? "text-soft" : "font-medium"}`}
                      onClick={() => openNotice(notice)}
                    >
                      {notice.title}
                    </button>
                  ) : (
                    <p className={`min-w-0 flex-1 text-[0.9rem] ${notice.read ? "text-soft" : "font-medium"}`}>
                      {notice.title}
                    </p>
                  )}
                  <span className="num text-[0.7rem] text-faint">{formatDateTime(notice.created_at)}</span>
                  {target ? (
                    <button type="button" className="btn btn-quiet text-[0.72rem]" onClick={() => openNotice(notice)}>
                      {notice.test_id ? "Open quiz" : "Open"}
                    </button>
                  ) : null}
                  {notice.read ? null : (
                    <button type="button" className="btn btn-quiet text-[0.72rem]" onClick={() => markOne(notice.id)}>
                      Mark read
                    </button>
                  )}
                </div>
                {notice.body ? (
                  <p className="mt-0.5 max-w-[80ch] text-[0.82rem] leading-relaxed text-soft">{notice.body}</p>
                ) : null}
              </li>
              );
            })}
          </ul>
        )}
      </Section>
    </div>
  );
}
