import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The /api proxy keeps the browser on one origin, so the httpOnly refresh
// cookie works without extra CORS setup during development.
export default defineConfig({
  plugins: [react()],
  preview: {
    port: 4173,
    proxy: {
      "/health": { target: "http://127.0.0.1:8000", changeOrigin: false },
      "/healthz": { target: "http://127.0.0.1:8000", changeOrigin: false },
      "/livez": { target: "http://127.0.0.1:8000", changeOrigin: false },
      "/readyz": { target: "http://127.0.0.1:8000", changeOrigin: false },
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: false,
      },
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/health": { target: "http://127.0.0.1:8000", changeOrigin: false },
      "/healthz": { target: "http://127.0.0.1:8000", changeOrigin: false },
      "/livez": { target: "http://127.0.0.1:8000", changeOrigin: false },
      "/readyz": { target: "http://127.0.0.1:8000", changeOrigin: false },
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: false,
      },
    },
  },
});
