import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In the dev stack the API runs in the `api` container (TETHER_API_URL); elsewhere on localhost.
const apiUrl = process.env.TETHER_API_URL ?? "http://127.0.0.1:8765";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: { "/api": { target: apiUrl, changeOrigin: false } },
  },
  build: { outDir: "dist", sourcemap: true },
});
