import React from "react";
import ReactDOM from "react-dom/client";
import { MotionConfig } from "motion/react";
import { BrowserRouter } from "react-router-dom";
import App from "./App.jsx";
import { AuthProvider } from "./context/AuthContext.jsx";
import { AxiomProvider } from "./context/AxiomContext.jsx";
import { FeedbackProvider } from "./context/FeedbackContext.jsx";
import { ThemeProvider } from "./lib/theme.jsx";
import "./index.css";

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <MotionConfig reducedMotion="user">
      <ThemeProvider>
        <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
          <FeedbackProvider>
            <AuthProvider>
              <AxiomProvider>
                <App />
              </AxiomProvider>
            </AuthProvider>
          </FeedbackProvider>
        </BrowserRouter>
      </ThemeProvider>
    </MotionConfig>
  </React.StrictMode>,
);
