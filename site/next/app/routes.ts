import { index, route, type RouteConfig } from "@react-router/dev/routes";
import { pages } from "./site-map";

export default [
  ...pages.map((p) => (p.path === "/" ? index(p.file, { id: p.id }) : route(p.path.slice(1), p.file, { id: p.id }))),
  route("*", "routes/not-found.tsx", { id: "not-found" }),
] satisfies RouteConfig;
