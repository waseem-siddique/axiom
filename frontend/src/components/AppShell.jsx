import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { useAxiom } from "../context/AxiomContext.jsx";
import { api } from "../lib/api.js";
import { EASE_GLIDE, SPRING_PANEL, SPRING_SNAPPY } from "../lib/motion.js";
import { useEscape, usePersistentState, useViewport } from "../lib/uiState.js";
import BrandMark from "./BrandMark.jsx";
import Icon from "./Icon.jsx";
import SiteFooter from "./SiteFooter.jsx";
import ThemeSwitch from "./ThemeSwitch.jsx";
import FloatingAskAxiom from "./FloatingAskAxiom.jsx";

const NAV = {
  STUDENT: [
    { to: "/student/overview", label: "Overview", icon: "overview" },
    { to: "/student", label: "Classrooms", icon: "book" },
    { to: "/student/plan", label: "Study plan", icon: "plan" },
    { to: "/notices", label: "Notices", icon: "bell" },
  ],
  FACULTY: [
    { to: "/faculty", label: "Overview", icon: "overview" },
    { to: "/classrooms", label: "My Classrooms", icon: "book" },
  ],
  ADMIN: [
    { to: "/admin", label: "Admin Console", icon: "overview" },
    { to: "/agent", label: "AI Agents", icon: "spark" },
    { to: "/search", label: "Search", icon: "filter" },
    { to: "/subjects", label: "Subjects", icon: "book" },
    { to: "/faculty-directory", label: "Directory", icon: "students" },
    { to: "/notices", label: "Notices", icon: "bell" },
    { to: "/assessment", label: "Assessment", icon: "scale" },
    { to: "/settings", label: "Settings", icon: "settings" },
  ],
};

const TITLES = {
  "/student": "My classrooms",
  "/student/overview": "Overview",
  "/classrooms": "My classrooms",
  "/student/tasks": "This week",
  "/student/plan": "My plan",
  "/student/target": "Target and gap",
  "/student/notes": "Faculty notes",
  "/student/tests": "Periodic tests",
  "/student/reports": "Reports",
  "/student/feedback": "Feedback",
  "/faculty": "My Students",
  "/faculty/import": "Import marks",
  "/faculty/notes": "Notes",
  "/faculty/tests": "Periodic tests",
  "/faculty/reports": "Reports",
  "/faculty/follow-up": "Follow-up",
  "/faculty/quality": "Data quality",
  "/faculty/feedback": "Feedback",
  "/agent": "AI Agent Console",
  "/admin": "Admin Console",
  "/search": "Search",
  "/notices": "Notices",
  "/subjects": "Subjects",
  "/faculty-directory": "Faculty directory",
  "/assessment": "Assessment pattern",
  "/settings": "Settings",
  "/profile": "Profile",
};

const CLASSROOM_NAV_ICONS = {
  Cohort: "cohort",
  Students: "students",
  Stream: "stream",
  Marks: "analysis",
  "Follow-up": "report",
  Classwork: "plan",
};

export default function AppShell({ children }) {
  const { user, logout } = useAuth();
  const { classroomScope } = useAxiom();
  const location = useLocation();
  const navigate = useNavigate();
  const viewport = useViewport();
  const [rail, setRail] = usePersistentState("axiom:rail", "expanded");
  const [railHovered, setRailHovered] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [unread, setUnread] = useState(0);
  const [avatar, setAvatar] = useState("");
  const [quickSearch, setQuickSearch] = useState("");
  const profileRef = useRef(null);
  const hoverTimer = useRef(null);

  useEffect(() => {
    let live = true;
    const fetchAvatar = () => {
      api
        .avatar()
        .then((image) => {
          if (live) setAvatar(`data:${image.content_type};base64,${image.data}`);
        })
        .catch(() => {
          if (live) setAvatar("");
        });
    };
    const loadAvatar = () => {
      if (!user?.avatar_url) {
        setAvatar("");
        return;
      }
      fetchAvatar();
    };
    loadAvatar();
    window.addEventListener("axiom:avatar-updated", fetchAvatar);
    return () => {
      live = false;
      window.removeEventListener("axiom:avatar-updated", fetchAvatar);
    };
  }, [user?.id, user?.avatar_url]);

  useEffect(() => {
    let live = true;
    api
      .notices(true)
      .then((data) => {
        if (live) setUnread(data.unread || 0);
      })
      .catch(() => {});
    return () => {
      live = false;
    };
  }, [location.pathname, user?.id]);

  useEffect(() => {
    if (!viewport.compact && drawerOpen) setDrawerOpen(false);
  }, [viewport.compact, drawerOpen]);

  // Close profile popover on route change
  useEffect(() => {
    setProfileOpen(false);
  }, [location.pathname, location.search]);

  useEscape(() => setProfileOpen(false), profileOpen);

  useEffect(() => {
    if (!profileOpen) return undefined;
    const onPointerDown = (event) => {
      if (profileRef.current && !profileRef.current.contains(event.target)) {
        setProfileOpen(false);
      }
    };
    const onScroll = (event) => {
      if (profileRef.current && event.target instanceof Node && profileRef.current.contains(event.target)) {
        return;
      }
      setProfileOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    window.addEventListener("scroll", onScroll, true);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("scroll", onScroll, true);
    };
  }, [profileOpen]);

  useEffect(() => {
    return () => {
      if (hoverTimer.current) clearTimeout(hoverTimer.current);
    };
  }, []);

  const collapsed =
    rail === "collapsed" ? true : rail === "expanded" ? false : viewport.width < 900;
  const peeking = collapsed && railHovered;
  const effectiveCollapsed = collapsed && !peeking;
  const items = NAV[user?.role] || NAV.STUDENT;
  const inClassroom = Boolean(
    classroomScope?.classroomId && location.pathname.startsWith(`/classrooms/${classroomScope.classroomId}`),
  );
  const title = inClassroom
    ? classroomScope.label || "Classroom"
    : TITLES[location.pathname] || "AXIOM";

  const initials =
    user?.full_name
      ?.split(/\s+/)
      .map((part) => part[0])
      .slice(0, 2)
      .join("") || "A";

  const roleSubtitle =
    user?.role === "ADMIN"
      ? "Administrator"
      : user?.role === "FACULTY"
        ? "Faculty"
        : user?.roll_number || "Student";

  const openRailHover = () => {
    if (hoverTimer.current) {
      clearTimeout(hoverTimer.current);
      hoverTimer.current = null;
    }
    if (collapsed) setRailHovered(true);
  };

  const closeRailHover = () => {
    if (hoverTimer.current) clearTimeout(hoverTimer.current);
    hoverTimer.current = setTimeout(() => {
      setRailHovered(false);
    }, 115);
  };

  const toggleRail = () => {
    if (hoverTimer.current) clearTimeout(hoverTimer.current);
    if (collapsed) {
      setRail("expanded");
      setRailHovered(false);
    } else {
      setRailHovered(false);
      setRail("collapsed");
    }
  };

  const renderNavLinks = (navCollapsed) =>
    items.map((item) => (
      <NavLink
        key={item.to}
        to={item.to}
        end={
          item.to === "/faculty" ||
          item.to === "/student" ||
          item.to === "/classrooms" ||
          item.to === "/admin"
        }
        onClick={() => viewport.compact && setDrawerOpen(false)}
        className={({ isActive }) => {
          const active = isActive && !(item.to === "/classrooms" && inClassroom);
          return `rail-link ${navCollapsed ? "px-[1.125rem]" : "px-2.5"} ${
            active ? "rail-link-active" : ""
          }`;
        }}
        title={navCollapsed ? item.label : undefined}
      >
        <span className="grid h-6 w-6 shrink-0 place-items-center">
          <Icon name={item.icon} size={18} />
        </span>
        <span
          className={`min-w-0 overflow-hidden whitespace-nowrap transition-[margin,max-width,opacity,transform] duration-300 ease-out ${
            navCollapsed
              ? "ml-0 max-w-0 -translate-x-1 opacity-0"
              : "ml-2.5 max-w-[7.5rem] flex-1 translate-x-0 opacity-100"
          }`}
        >
          {item.label}
        </span>
        {item.to === "/notices" && unread > 0 && !navCollapsed ? (
          <span
            className="ml-1.5 grid h-[1.1rem] min-w-[1.1rem] shrink-0 place-items-center rounded-pill bg-accent px-1 text-[0.62rem] font-semibold text-on-accent"
            aria-label={`${unread} unread`}
          >
            {unread > 9 ? "9+" : unread}
          </span>
        ) : null}
      </NavLink>
    ));

  const renderClassroomNav = (navCollapsed) => {
    if (!inClassroom || !classroomScope?.tabs?.length) return null;
    return (
      <div className="mt-3 border-t border-line pt-2.5">
        <p
          className={`eyebrow mb-1 overflow-hidden truncate transition-[max-width,opacity,padding] duration-200 ${
            navCollapsed ? "max-w-0 px-0 opacity-0" : "max-w-full px-2.5 opacity-100"
          }`}
          style={{ height: "1.1rem" }}
        >
          {classroomScope.subjectCode || "Classroom"}
        </p>
        <div className="flex flex-col gap-0.5">
          {classroomScope.tabs.map((tabName) => {
            const active = classroomScope.activeTab === tabName;
            const locked = Boolean(classroomScope.lockedTabs?.includes(tabName));
            return (
              <button
                key={tabName}
                type="button"
                onClick={() => {
                  classroomScope.onSelectTab?.(tabName);
                  if (viewport.compact) setDrawerOpen(false);
                }}
                title={navCollapsed ? tabName : undefined}
                className={`rail-link w-full text-left ${navCollapsed ? "px-[1.125rem]" : "px-2.5"} ${
                  active ? "rail-link-active" : ""
                } ${locked ? "opacity-55" : ""}`}
              >
                <span className="grid h-6 w-6 shrink-0 place-items-center">
                  <Icon name={CLASSROOM_NAV_ICONS[tabName] || "overview"} size={17} />
                </span>
                <span
                  className={`min-w-0 overflow-hidden whitespace-nowrap transition-[margin,max-width,opacity,transform] duration-300 ease-out ${
                    navCollapsed
                      ? "ml-0 max-w-0 -translate-x-1 opacity-0"
                      : "ml-2.5 max-w-[7.5rem] flex-1 translate-x-0 opacity-100"
                  }`}
                >
                  {tabName}
                </span>
                {locked && !navCollapsed ? (
                  <Icon name="lock" size={12} className="ml-1 shrink-0 text-faint" />
                ) : null}
              </button>
            );
          })}
        </div>
      </div>
    );
  };

  const renderBrand = (navCollapsed) => (
    <Link
      to="/"
      className="flex min-w-0 items-center py-0.5"
      title="AXIOM home"
    >
      <BrandMark className="h-[1.625rem] w-[1.625rem]" />
      <div
        className={`min-w-0 overflow-hidden whitespace-nowrap transition-[margin,max-width,opacity,transform] duration-300 ease-out ${
          navCollapsed
            ? "ml-0 max-w-0 -translate-x-1 opacity-0"
            : "ml-2.5 max-w-[6.75rem] translate-x-0 opacity-100"
        }`}
      >
        <p className="truncate font-display text-[1rem] leading-tight tracking-tight">AXIOM</p>
        <p className="truncate text-[0.62rem] uppercase tracking-[0.11em] text-faint">
          KITS{user?.branch ? ` · ${user.branch}` : ""}
        </p>
      </div>
    </Link>
  );

  return (
    <div className="flex min-h-dvh w-full bg-grid-subtle">
      {/* Desktop expandable sidebar; outer aside only transitions on explicit pin/unpin,
          never on hover peek, so page content never jumps */}
      <aside
        className={`hidden shrink-0 transition-[width] duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] md:block ${
          collapsed ? "md:w-[4.75rem]" : "md:w-[11.25rem]"
        }`}
        aria-label="Main navigation"
        onMouseEnter={openRailHover}
        onMouseLeave={closeRailHover}
        onFocusCapture={openRailHover}
        onBlurCapture={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget)) setRailHovered(false);
        }}
      >
        <div
          className={`fixed left-0 top-0 z-30 flex h-dvh flex-col overflow-x-hidden border-r border-line bg-surface transition-[width,box-shadow] duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] ${
            effectiveCollapsed ? "w-[4.75rem]" : "w-[11.25rem]"
          }`}
          style={{ boxShadow: peeking ? "var(--shadow-elevated)" : "none" }}
        >
          {/* Invisible edge-approach zone when collapsed so approaching cursor smoothly reveals labels */}
          {collapsed && effectiveCollapsed ? (
            <div className="absolute -right-5 top-0 h-full w-5" aria-hidden="true" />
          ) : null}

          {/* Header row: always horizontal with clear spacing between AXIOM mark and collapse button */}
          <div className="flex h-14 shrink-0 items-center justify-between gap-2.5 border-b border-line px-2.5">
            {renderBrand(effectiveCollapsed)}
            <button
              type="button"
              className="btn-icon h-6 w-6 shrink-0 rounded-md"
              onClick={toggleRail}
              aria-label={collapsed ? "Expand navigation" : "Collapse navigation"}
              aria-expanded={!collapsed}
              title={collapsed ? "Pin sidebar open" : "Collapse sidebar"}
            >
              <Icon
                name="chevron"
                size={14}
                className={`transition-transform duration-300 ease-out ${
                  effectiveCollapsed ? "rotate-0" : "rotate-180"
                }`}
              />
            </button>
          </div>

          <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden px-2 pt-2.5">
            <p
              className={`eyebrow mb-1 overflow-hidden truncate transition-[max-width,opacity,padding] duration-200 ${
                effectiveCollapsed ? "max-w-0 px-0 opacity-0" : "max-w-full px-2.5 opacity-100"
              }`}
              style={{ height: "1.1rem" }}
            >
              Workspace
            </p>
            <nav className="flex flex-col gap-0.5">{renderNavLinks(effectiveCollapsed)}</nav>
            {renderClassroomNav(effectiveCollapsed)}
          </div>

          <div className="shrink-0 border-t border-line px-2 py-2.5">
            <div className="flex items-center gap-2.5 px-1.5">
              <span className="grid h-8 w-8 shrink-0 place-items-center overflow-hidden rounded-full border border-line bg-accent-soft text-xs font-semibold text-accent">
                {avatar ? (
                  <img src={avatar} alt="" className="h-full w-full object-cover" />
                ) : (
                  initials
                )}
              </span>
              <div
                className={`min-w-0 overflow-hidden whitespace-nowrap transition-[max-width,opacity] duration-300 ease-out ${
                  effectiveCollapsed ? "max-w-0 opacity-0" : "max-w-[8rem] flex-1 opacity-100"
                }`}
              >
                <p className="truncate text-[0.8rem] font-medium">{user?.full_name}</p>
                <p className="truncate text-[0.68rem] text-faint">{roleSubtitle}</p>
              </div>
            </div>
          </div>
        </div>
      </aside>

      {/* Mobile navigation drawer */}
      <AnimatePresence>
        {drawerOpen ? (
          <div className="fixed inset-0 z-40 flex md:hidden" role="dialog" aria-modal="true">
            <motion.button
              type="button"
              aria-label="Close navigation"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.16 }}
              className="absolute inset-0 bg-ink/40 backdrop-blur-[2px]"
              onClick={() => setDrawerOpen(false)}
            />
            <motion.div
              initial={{ x: "-100%" }}
              animate={{ x: 0 }}
              exit={{ x: "-100%" }}
              transition={SPRING_PANEL}
              className="relative flex h-full w-[min(84%,17rem)] flex-col border-r border-line bg-surface shadow-2xl"
            >
              <div className="flex h-14 items-center justify-between border-b border-line px-3">
                {renderBrand(false)}
                <button
                  type="button"
                  className="btn-icon h-8 w-8"
                  onClick={() => setDrawerOpen(false)}
                  aria-label="Close navigation"
                >
                  <Icon name="close" size={16} />
                </button>
              </div>
              <div className="min-h-0 flex-1 overflow-y-auto px-2 py-2.5">
                <p className="eyebrow mb-1 px-2.5">Workspace</p>
                <nav className="flex flex-col gap-0.5">{renderNavLinks(false)}</nav>
                {renderClassroomNav(false)}
              </div>
              <div className="border-t border-line px-4 py-3">
                <p className="truncate text-[0.85rem] font-medium">{user?.full_name}</p>
                <p className="truncate text-[0.72rem] text-faint">{roleSubtitle}</p>
                <div className="mt-3 flex items-center justify-between gap-2">
                  <ThemeSwitch />
                  <button type="button" className="btn btn-quiet px-3 py-1.5 text-xs" onClick={logout}>
                    <Icon name="logout" size={14} />
                    <span>Sign out</span>
                  </button>
                </div>
              </div>
            </motion.div>
          </div>
        ) : null}
      </AnimatePresence>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Frosted glass horizontal header */}
        <header className="glass-header sticky top-0 z-20 border-b border-line">
          <div className="mx-auto flex w-full max-w-page items-center gap-2.5 px-[clamp(0.75rem,2.5vw,2rem)] py-2.5">
            <button
              type="button"
              className="btn-icon h-8 w-8 md:hidden"
              onClick={() => setDrawerOpen(true)}
              aria-label="Open navigation"
            >
              <Icon name="menu" size={17} />
            </button>
            <h1 className="hidden min-w-0 flex-1 truncate text-[1.08rem] xs:block sm:text-[1.24rem]">
              {title}
            </h1>
            <p className="font-display text-[1.02rem] tracking-tight xs:hidden">AXIOM</p>
            <div className="flex-1 xs:hidden" />

            <form
              className="hidden items-center md:flex"
              onSubmit={(event) => {
                event.preventDefault();
                const q = quickSearch.trim();
                if (!q) return;
                navigate(`/search?q=${encodeURIComponent(q)}`);
              }}
            >
              <input
                type="search"
                className="input h-8 w-44 rounded-full bg-surface/80 px-3.5 text-xs transition-[width,border-color,box-shadow] duration-200 focus:w-56 lg:w-52 lg:focus:w-64"
                placeholder="Search subjects, notes..."
                aria-label="Global workspace search"
                value={quickSearch}
                onChange={(e) => setQuickSearch(e.target.value)}
              />
            </form>

            <div className="hidden xs:block">
              <ThemeSwitch />
            </div>

            <div className="hidden min-w-0 border-l border-line pl-3 text-right lg:block">
              <p className="truncate text-[0.82rem] font-medium leading-tight">{user?.full_name}</p>
              <p className="truncate text-[0.68rem] uppercase tracking-[0.08em] text-faint">
                {roleSubtitle}
              </p>
            </div>

            {/* Connected circular avatar & teardrop profile popover (no "Profile" text label) */}
            <div ref={profileRef} className="relative shrink-0">
              <button
                type="button"
                onClick={() => setProfileOpen((value) => !value)}
                aria-haspopup="menu"
                aria-expanded={profileOpen}
                aria-label="Account menu"
                title={user?.full_name || "Account menu"}
                className={`grid h-9 w-9 cursor-pointer place-items-center overflow-hidden rounded-full border-2 bg-accent-soft text-xs font-semibold text-accent transition-all duration-150 hover:scale-[1.04] hover:border-accent ${
                  profileOpen ? "border-accent ring-2 ring-accent/25" : "border-line-strong"
                }`}
              >
                {avatar ? (
                  <img src={avatar} alt="" className="h-full w-full object-cover" />
                ) : (
                  initials
                )}
              </button>

              <AnimatePresence>
                {profileOpen ? (
                  <motion.div
                    role="menu"
                    aria-label="Account options"
                    initial={{ opacity: 0, y: -5, scale: 0.95 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    exit={{ opacity: 0, y: -4, scale: 0.96 }}
                    transition={SPRING_SNAPPY}
                    className="absolute right-0 top-[calc(100%+0.6rem)] z-40 w-56 origin-top-right rounded-2xl rounded-tr-[5px] border border-line bg-surface p-1.5"
                    style={{
                      boxShadow: "var(--shadow-elevated), inset 0 1px 0 var(--bevel-top)",
                    }}
                  >
                    {/* Teardrop connector stem pointing seamlessly at the avatar circle */}
                    <span
                      aria-hidden="true"
                      className="absolute -top-[5px] right-3.5 h-2.5 w-2.5 rotate-45 border-l border-t border-line bg-surface"
                    />

                    <div className="relative rounded-xl bg-paper px-3 py-2">
                      <p className="truncate text-[0.84rem] font-semibold text-ink">
                        {user?.full_name}
                      </p>
                      <p className="truncate text-[0.71rem] text-faint">
                        {roleSubtitle}
                        {user?.email ? ` · ${user.email}` : ""}
                      </p>
                    </div>

                    <div className="mt-1.5 flex flex-col gap-0.5">
                      <Link
                        role="menuitem"
                        to="/profile"
                        onClick={() => setProfileOpen(false)}
                        className="flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[0.83rem] font-medium text-ink transition-colors hover:bg-accent-soft hover:text-accent"
                      >
                        <Icon name="user" size={15} />
                        <span>Profile</span>
                      </Link>
                      <Link
                        role="menuitem"
                        to="/settings"
                        onClick={() => setProfileOpen(false)}
                        className="flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[0.83rem] font-medium text-ink transition-colors hover:bg-accent-soft hover:text-accent"
                      >
                        <Icon name="settings" size={15} />
                        <span>Settings</span>
                      </Link>
                      <div className="my-1 border-t border-line" />
                      <button
                        type="button"
                        role="menuitem"
                        onClick={() => {
                          setProfileOpen(false);
                          logout();
                        }}
                        className="flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[0.83rem] font-medium text-danger transition-colors hover:bg-danger-soft"
                      >
                        <Icon name="logout" size={15} />
                        <span>Sign out</span>
                      </button>
                    </div>
                  </motion.div>
                ) : null}
              </AnimatePresence>
            </div>
          </div>
        </header>

        {user?.must_change_password && location.pathname !== "/settings" ? (
          <div className="border-b border-line" style={{ background: "var(--warn-soft)" }}>
            <div
              className="mx-auto flex w-full max-w-page flex-wrap items-center gap-x-2 gap-y-1 px-[clamp(0.75rem,2.5vw,2rem)] py-1.5 text-[0.78rem] leading-snug"
              style={{ color: "var(--warn)" }}
            >
              <Icon name="alert" size={14} />
              <span>Your account still needs a personal password.</span>
              <Link to="/settings" className="font-medium underline underline-offset-2">
                Set your own
              </Link>
            </div>
          </div>
        ) : null}

        <main className="mx-auto w-full max-w-page flex-1 px-[clamp(0.75rem,2.5vw,2rem)] py-[clamp(1rem,2.2vw,1.9rem)]">
          <AnimatePresence mode="popLayout" initial={false}>
            <motion.div
              key={location.pathname}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.24, ease: EASE_GLIDE }}
            >
              {children}
            </motion.div>
          </AnimatePresence>
        </main>

        <SiteFooter />
      </div>

      <FloatingAskAxiom role={user?.role || "STUDENT"} />
    </div>
  );
}
