import type { Config } from "@react-router/dev/config";
import { arabicPages, pages } from "./app/site-map";

export default {
  ssr: false,
  prerender: () => [...pages, ...arabicPages].map((p) => p.path),
  basename: "/tether-ai/",
} satisfies Config;
