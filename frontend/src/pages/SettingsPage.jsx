import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import RuntimeModesPanel from "../components/RuntimeModesPanel.jsx";
import ThemeSwitch from "../components/ThemeSwitch.jsx";
import { ErrorNote, KeyValue, Notice } from "../components/PageBits.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useFeedback } from "../context/FeedbackContext.jsx";
import { api } from "../lib/api.js";

const MIN_LENGTH = 8;

export default function SettingsPage() {
  const { user, setUser, endSession } = useAuth();
  const { toast } = useFeedback();
  const navigate = useNavigate();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const prefs = user?.preferences || {};
  const [emailNotifications, setEmailNotifications] = useState(prefs.email_notifications ?? true);
  const [inAppNotices, setInAppNotices] = useState(prefs.in_app_notices ?? true);
  const [digestEnabled, setDigestEnabled] = useState(prefs.digest_enabled ?? true);
  const [prefNotice, setPrefNotice] = useState("");
  const [prefBusy, setPrefBusy] = useState(false);

  useEffect(() => {
    const p = user?.preferences || {};
    setEmailNotifications(p.email_notifications ?? true);
    setInAppNotices(p.in_app_notices ?? true);
    setDigestEnabled(p.digest_enabled ?? true);
  }, [user?.preferences]);

  const isFaculty = user?.role === "FACULTY";
  const isAdmin = user?.role === "ADMIN";
  const loginPath = isAdmin ? "/login/admin" : isFaculty ? "/login/faculty" : "/login/student";

  async function savePreferences(event) {
    event.preventDefault();
    setPrefBusy(true);
    setPrefNotice("");
    setError("");
    try {
      const themeNow = (() => {
        try {
          return window.localStorage.getItem("axiom:theme") || "auto";
        } catch {
          return "auto";
        }
      })();
      const updated = await api.updatePreferences({
        theme: ["light", "dark", "auto"].includes(themeNow) ? themeNow : "auto",
        email_notifications: emailNotifications,
        in_app_notices: inAppNotices,
        digest_enabled: digestEnabled,
      });
      setUser(updated);
      setPrefNotice("Preferences saved.");
      toast.success("Notification preferences saved.");
    } catch (problem) {
      setError(problem.message);
      toast.error(problem.message);
    } finally {
      setPrefBusy(false);
    }
  }

  async function submit(event) {
    event.preventDefault();
    setError("");
    if (next.length < MIN_LENGTH) {
      setError(`A password needs at least ${MIN_LENGTH} characters.`);
      return;
    }
    if (next !== confirm) {
      setError("The two new passwords do not match.");
      return;
    }
    if (next === current) {
      setError("The new password has to be different from the current one.");
      return;
    }
    setBusy(true);
    try {
      await api.changePassword({ current_password: current, new_password: next });
      // The server revoked every session, so this one ends here too.
      endSession();
      navigate(loginPath, {
        replace: true,
        state: { notice: "Password changed. Sign in again with the new one." },
      });
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-8">
      <header>
        <p className="eyebrow">Settings</p>
        <h2 className="mt-1 text-[1.5rem] leading-tight">Your account</h2>
        <p className="mt-1 max-w-[62ch] text-[0.85rem] text-soft">
          The details the college holds for you, and the password that opens them.
        </p>
      </header>

      <section className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="min-w-0">
          <h3 className="text-[1.05rem]">Who you are signed in as</h3>
          <dl className="mt-3 grid gap-x-6 gap-y-4 sm:grid-cols-2">
            <KeyValue label="Name" value={user?.full_name || "-"} />
            <KeyValue label="Email" value={<span className="break-all">{user?.email || "-"}</span>} />
            <KeyValue label="Role" value={isAdmin ? "Administrator" : isFaculty ? "Faculty" : "Student"} />
            {isFaculty ? (
              <KeyValue label="Employee code" value={user?.employee_code || "-"} />
            ) : !isAdmin ? (
              <KeyValue label="Roll number" value={user?.roll_number || "-"} />
            ) : null}
            <KeyValue
              label={isFaculty ? "Department" : isAdmin ? "Scope" : "Branch"}
              value={user?.department_name || user?.branch || (isAdmin ? "Institution-wide" : "-")}
            />
            {isFaculty ? (
              <KeyValue label="Designation" value={user?.designation || "-"} />
            ) : !isAdmin ? (
              <KeyValue label="Semester" value={user?.semester ? `Semester ${user.semester}` : "-"} />
            ) : null}
            {!isFaculty && !isAdmin && user?.batch_year ? (
              <KeyValue label="Batch" value={String(user.batch_year)} />
            ) : null}
          </dl>

          <p className="mt-6 max-w-[62ch] text-[0.82rem] leading-relaxed text-faint">
            These come from the college roster. If a name or a roll number is wrong, tell the
            department office: the app does not edit them, so the roster stays the one source.
          </p>

          <div className="mt-8 space-y-5 border-t border-line pt-6">
            <div>
              <h3 className="text-[1.05rem]">Appearance &amp; avatar</h3>
              <p className="mt-1 text-[0.82rem] text-soft">
                Choose light, dark, or system theme. Update your profile photo from{" "}
                <Link to="/profile" className="link-quiet">Profile</Link>.
              </p>
              <div className="mt-3">
                <ThemeSwitch />
              </div>
            </div>

            <form className="space-y-3 border-t border-line pt-5" onSubmit={savePreferences}>
              <h3 className="text-[1.05rem]">Notification preferences</h3>
              <Notice message={prefNotice} />
              <label className="flex items-center gap-2.5 text-sm">
                <input
                  type="checkbox"
                  checked={inAppNotices}
                  onChange={(e) => setInAppNotices(e.target.checked)}
                />
                <span>Receive in-app academic &amp; classroom notices</span>
              </label>
              <label className="flex items-center gap-2.5 text-sm">
                <input
                  type="checkbox"
                  checked={emailNotifications}
                  onChange={(e) => setEmailNotifications(e.target.checked)}
                />
                <span>Send shared reports and critical follow-up alerts by email</span>
              </label>
              <label className="flex items-center gap-2.5 text-sm">
                <input
                  type="checkbox"
                  checked={digestEnabled}
                  onChange={(e) => setDigestEnabled(e.target.checked)}
                />
                <span>Include unread notices in scheduled digest emails</span>
              </label>
              <button type="submit" className="btn btn-quiet" disabled={prefBusy}>
                {prefBusy ? "Saving..." : "Save notification preferences"}
              </button>
            </form>

            <RuntimeModesPanel />
          </div>
        </div>

        <aside className="min-w-0 border-t border-line pt-4 lg:border-l lg:border-t-0 lg:pl-6 lg:pt-0">
          <h3 className="text-[1.05rem]">Change your password</h3>
          {user?.must_change_password ? (
            <p
              className="mt-3 rounded-lg border px-3 py-2 text-[0.82rem] leading-relaxed"
              style={{ borderColor: "var(--warn)", background: "var(--warn-soft)", color: "var(--warn)" }}
            >
              Your account still needs a personal password. Set one now to protect your account.
            </p>
          ) : (
            <p className="mt-1 text-[0.82rem] leading-relaxed text-soft">
              Choose something only you know. Changing it signs you out everywhere, including
              this browser, so the next sign-in uses the new password.
            </p>
          )}

          <form className="mt-4 space-y-3" onSubmit={submit}>
            <div>
              <label className="label" htmlFor="current-password">
                Current password
              </label>
              <input
                id="current-password"
                className="input"
                type="password"
                autoComplete="current-password"
                value={current}
                onChange={(event) => setCurrent(event.target.value)}
                required
              />
            </div>
            <div>
              <label className="label" htmlFor="new-password">
                New password
              </label>
              <input
                id="new-password"
                className="input"
                type="password"
                autoComplete="new-password"
                value={next}
                onChange={(event) => setNext(event.target.value)}
                required
                minLength={MIN_LENGTH}
              />
            </div>
            <div>
              <label className="label" htmlFor="confirm-password">
                New password again
              </label>
              <input
                id="confirm-password"
                className="input"
                type="password"
                autoComplete="new-password"
                value={confirm}
                onChange={(event) => setConfirm(event.target.value)}
                required
                minLength={MIN_LENGTH}
              />
            </div>
            <p className="text-[0.75rem] text-faint">
              At least {MIN_LENGTH} characters. Choose a password you do not use elsewhere.
            </p>
            <ErrorNote message={error} />
            <button type="submit" className="btn btn-primary w-full" disabled={busy}>
              {busy ? "Saving..." : "Change password"}
            </button>
          </form>
        </aside>
      </section>
    </div>
  );
}
