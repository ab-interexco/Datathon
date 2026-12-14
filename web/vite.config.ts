import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The built app (web/dist) is served by the FastAPI layer on http://127.0.0.1:8501 (D-040).
// In development, `npm run dev` proxies /api to that server.
export default defineConfig({
  base: "/",
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": { target: "http://127.0.0.1:8501", changeOrigin: true },
    },
  },
  preview: {
    proxy: {
      "/api": { target: "http://127.0.0.1:8501", changeOrigin: true },
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    sourcemap: false,
    chunkSizeWarningLimit: 900,
  },
});
