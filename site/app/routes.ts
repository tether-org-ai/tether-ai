import { index, layout, route, type RouteConfig } from "@react-router/dev/routes";
import { arabicPages, pages, type PageEntry } from "./site-map";

const entry = (p: PageEntry) => (p.path === "/" ? index(p.file, { id: p.id }) : route(p.path.slice(1), p.file, { id: p.id }));

export default [
  ...pages.filter((p) => p.section === "site").map(entry),
  ...arabicPages.filter((p) => p.section === "site").map(entry),
  layout("routes/docs/layout.tsx", [...pages, ...arabicPages].filter((p) => p.section !== "site").map(entry)),
  route("*", "routes/not-found.tsx", { id: "not-found" }),
] satisfies RouteConfig;
