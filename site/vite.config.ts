import { reactRouter } from "@react-router/dev/vite";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";

export default defineConfig({
  base: "/tether-ai/",
  server: { port: 4321, strictPort: true }, // the port `make docs` publishes
  plugins: [tailwindcss(), reactRouter()],
});
