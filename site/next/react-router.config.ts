import type { Config } from "@react-router/dev/config";
import { pages } from "./app/site-map";

export default {
  ssr: false,
  prerender: () => pages.map((p) => p.path),
  basename: "/tether-ai/",
} satisfies Config;
