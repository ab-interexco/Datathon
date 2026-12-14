import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import type { Plugin } from "vite";

/**
 * NFR-07 (local only): the production bundle must not contain external web addresses.
 * prop-types (used by Recharts) embeds the help link "http://fb.me/use-check-prop-types" in an
 * error message (text only, never fetched); replace it with plain text.
 */
function stripLibraryLinks(): Plugin {
  return {
    name: "aegis-strip-library-links",
    apply: "build",
    renderChunk(code) {
      const out = code.replace(/https?:\/\/fb\.me\/[A-Za-z0-9_-]+/g, "the prop-types documentation");
      return out === code ? null : { code: out, map: null };
    },
  };
}

// The built app (web/dist) is served by the FastAPI layer on http://127.0.0.1:8501 (D-040).
// In development, `npm run dev` proxies /api to that server.
export default defineConfig({
  base: "/",
  plugins: [react(), stripLibraryLinks()],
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
