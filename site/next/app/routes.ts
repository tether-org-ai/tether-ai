import { index, route, type RouteConfig } from "@react-router/dev/routes";

export default [
  index("routes/home.tsx"),
  route("docs/", "routes/docs/index.tsx"),
  route("*", "routes/not-found.tsx"),
] satisfies RouteConfig;
