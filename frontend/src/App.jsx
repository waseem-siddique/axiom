import { Navigate, Route, Routes } from "react-router-dom";
import AppShell from "./components/AppShell.jsx";
import ProtectedRoute from "./components/ProtectedRoute.jsx";
import AdminPage from "./pages/AdminPage.jsx";
import AssessmentPage from "./pages/AssessmentPage.jsx";
import AgentConsolePage from "./pages/AgentConsolePage.jsx";
import ClassroomsPage from "./pages/ClassroomsPage.jsx";
import ClassroomPage from "./pages/ClassroomPage.jsx";
import FacultyDirectory from "./pages/FacultyDirectory.jsx";
import FacultyStudents from "./pages/FacultyStudents.jsx";
import FeedbackPage from "./pages/FeedbackPage.jsx";
import FollowUpPage from "./pages/FollowUpPage.jsx";
import ImportPage from "./pages/ImportPage.jsx";
import Landing from "./pages/Landing.jsx";
import Login from "./pages/Login.jsx";
import LoginChooser from "./pages/LoginChooser.jsx";
import FacultySignup from "./pages/FacultySignup.jsx";
import StudentSignup from "./pages/StudentSignup.jsx";
import NotesPage from "./pages/NotesPage.jsx";
import NoticesPage from "./pages/NoticesPage.jsx";
import NotFound from "./pages/NotFound.jsx";
import PlanPage from "./pages/PlanPage.jsx";
import ProfilePage from "./pages/ProfilePage.jsx";
import QualityPage from "./pages/QualityPage.jsx";
import ReportsPage from "./pages/ReportsPage.jsx";
import SearchPage from "./pages/SearchPage.jsx";
import SettingsPage from "./pages/SettingsPage.jsx";
import StudentDashboard from "./pages/StudentDashboard.jsx";
import SubjectsPage from "./pages/SubjectsPage.jsx";
import TargetPage from "./pages/TargetPage.jsx";
import TasksPage from "./pages/TasksPage.jsx";
import TestsPage from "./pages/TestsPage.jsx";

function Shell({ children }) {
  return <AppShell>{children}</AppShell>;
}

/** A signed-in page, optionally limited to one role. */
function Guarded({ role, children }) {
  return (
    <ProtectedRoute role={role}>
      <Shell>{children}</Shell>
    </ProtectedRoute>
  );
}

export default function App() {
  return (
    <Routes>
      {/* Public */}
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<LoginChooser />} />
      <Route path="/login/student" element={<Login portal="STUDENT" />} />
      <Route path="/login/faculty" element={<Login portal="FACULTY" />} />
      <Route path="/login/admin" element={<Login portal="ADMIN" />} />
      <Route path="/signup/faculty" element={<FacultySignup />} />
      <Route path="/signup/student" element={<StudentSignup />} />

      {/* Student */}
      <Route
        path="/student"
        element={
          <Guarded role="STUDENT">
            <ClassroomsPage />
          </Guarded>
        }
      />
      <Route path="/student/overview" element={<Guarded role="STUDENT"><StudentDashboard /></Guarded>} />
      <Route
        path="/student/tasks"
        element={
          <Guarded role="STUDENT">
            <TasksPage />
          </Guarded>
        }
      />
      <Route
        path="/student/plan"
        element={
          <Guarded role="STUDENT">
            <PlanPage />
          </Guarded>
        }
      />
      <Route
        path="/student/target"
        element={
          <Guarded role="STUDENT">
            <TargetPage />
          </Guarded>
        }
      />
      <Route
        path="/student/notes"
        element={
          <Guarded role="STUDENT">
            <NotesPage />
          </Guarded>
        }
      />
      <Route
        path="/student/tests"
        element={
          <Guarded role="STUDENT">
            <TestsPage />
          </Guarded>
        }
      />
      <Route
        path="/student/reports"
        element={
          <Guarded role="STUDENT">
            <ReportsPage />
          </Guarded>
        }
      />
      <Route
        path="/student/feedback"
        element={
          <Guarded role="STUDENT">
            <FeedbackPage />
          </Guarded>
        }
      />

      {/* Faculty */}
      <Route
        path="/faculty"
        element={
          <Guarded role="FACULTY">
            <FacultyStudents />
          </Guarded>
        }
      />
      <Route
        path="/faculty/import"
        element={
          <Guarded role="FACULTY">
            <ImportPage />
          </Guarded>
        }
      />
      <Route
        path="/faculty/notes"
        element={
          <Guarded role="FACULTY">
            <NotesPage />
          </Guarded>
        }
      />
      <Route
        path="/faculty/tests"
        element={
          <Guarded role="FACULTY">
            <TestsPage />
          </Guarded>
        }
      />
      <Route
        path="/faculty/reports"
        element={
          <Guarded role="FACULTY">
            <ReportsPage />
          </Guarded>
        }
      />
      <Route
        path="/faculty/follow-up"
        element={
          <Guarded role="FACULTY">
            <FollowUpPage />
          </Guarded>
        }
      />
      <Route
        path="/faculty/quality"
        element={
          <Guarded role="FACULTY">
            <QualityPage />
          </Guarded>
        }
      />
      <Route
        path="/faculty/feedback"
        element={
          <Guarded role="FACULTY">
            <FeedbackPage />
          </Guarded>
        }
      />
      <Route
        path="/agent"
        element={
          <Guarded role={["FACULTY", "ADMIN"]}>
            <AgentConsolePage />
          </Guarded>
        }
      />
      <Route
        path="/admin"
        element={
          <Guarded role="ADMIN">
            <AdminPage />
          </Guarded>
        }
      />

      {/* Both roles */}
      <Route
        path="/notices"
        element={
          <Guarded>
            <NoticesPage />
          </Guarded>
        }
      />
      <Route
        path="/subjects"
        element={
          <Guarded>
            <SubjectsPage />
          </Guarded>
        }
      />
      <Route
        path="/assessment"
        element={
          <Guarded>
            <AssessmentPage />
          </Guarded>
        }
      />

      <Route path="/settings" element={<Guarded><SettingsPage /></Guarded>} />
      <Route path="/profile" element={<Guarded><ProfilePage /></Guarded>} />
      <Route path="/search" element={<Guarded><SearchPage /></Guarded>} />
      <Route path="/classrooms" element={<Guarded><ClassroomsPage /></Guarded>} />
      <Route path="/classrooms/:classroomId" element={<Guarded><ClassroomPage /></Guarded>} />
      <Route path="/faculty-directory" element={<Guarded><FacultyDirectory /></Guarded>} />
      <Route path="/dashboard" element={<Navigate to="/" replace />} />
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
