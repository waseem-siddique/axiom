import { Navigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";

export default function ProtectedRoute({ role, children }) {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="flex min-h-dvh items-center justify-center text-sm text-faint">
        Loading AXIOM...
      </div>
    );
  }
  if (!user) {
    // Send the visitor to the door that matches the page they asked for.
    const door = role === "FACULTY" ? "/login/faculty" : role === "STUDENT" ? "/login/student" : role === "ADMIN" ? "/login/admin" : "/login";
    return <Navigate to={door} replace />;
  }
  const allowed = Array.isArray(role) ? role.includes(user.role) : user.role === role;
  if (role && !allowed) {
    const home = user.role === "ADMIN" ? "/admin" : user.role === "FACULTY" ? "/faculty" : "/student";
    return <Navigate to={home} replace />;
  }
  return children;
}
