import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { api, clearAccessToken } from "../lib/api.js";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  // Try to restore the session from the refresh cookie on first load, but only
  // when this browser has signed in before: otherwise every visit to the login
  // page makes a request that is certain to fail.
  useEffect(() => {
    let cancelled = false;
    const known = (() => {
      try {
        return window.localStorage.getItem("axiom:session") === "1";
      } catch {
        return false;
      }
    })();
    if (!known) {
      setLoading(false);
      return () => {
        cancelled = true;
      };
    }
    (async () => {
      try {
        const data = await api.refresh();
        if (!cancelled) setUser(data.user);
      } catch {
        if (!cancelled) {
          setUser(null);
          window.localStorage.removeItem("axiom:session");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const value = useMemo(
    () => ({
      user,
      loading,
      setUser,
      login: async (email, password, portal) => {
        const data = await api.login(email, password, portal);
        try {
          window.localStorage.setItem("axiom:session", "1");
        } catch {
          /* ignore */
        }
        setUser(data.user);
        return data.user;
      },
      signupFaculty: async (details) => {
        const data = await api.signupFaculty(details);
        try {
          window.localStorage.setItem("axiom:session", "1");
        } catch {
          /* ignore */
        }
        setUser(data.user);
        return data.user;
      },
      signupStudent: async (details) => {
        const data = await api.signupStudent(details);
        try {
          window.localStorage.setItem("axiom:session", "1");
        } catch {
          /* ignore */
        }
        setUser(data.user);
        return data.user;
      },
      // Ends this browser's session without asking the server, for the case where
      // the server has already revoked every session (a password change).
      endSession: () => {
        clearAccessToken();
        try {
          window.localStorage.removeItem("axiom:session");
        } catch {
          /* ignore */
        }
        setUser(null);
      },
      logout: async () => {
        await api.logout();
        clearAccessToken();
        try {
          window.localStorage.removeItem("axiom:session");
        } catch {
          /* ignore */
        }
        setUser(null);
      },
    }),
    [user, loading],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
