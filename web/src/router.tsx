import type { QueryClient } from "@tanstack/react-query";
import {
  createMemoryHistory,
  createRootRouteWithContext,
  createRoute,
  createRouter,
  Outlet,
  redirect,
  type RouterHistory,
  type SearchSchemaInput,
} from "@tanstack/react-router";

import { makeQueryClient } from "./lib/query";
import { Shell } from "./components/shell/shell";
import { authStatusQuery } from "./lib/auth";
import { Login } from "./pages/login";
import { parseSessionSearch } from "./lib/sessions";
import { AccountsPage } from "./pages/accounts";
import { McpPage } from "./pages/mcp";
import { PackagePage } from "./pages/package";
import { HistoryPage } from "./pages/history";
import { SettingsPage } from "./pages/settings";
import { SkillPage } from "./pages/skill";
import { SkillsPage } from "./pages/skills";
import { SearchPage } from "./pages/search";
import { SessionViewer } from "./pages/session-viewer";
import { Sessions } from "./pages/sessions";
import { Setup } from "./pages/setup";
import { WelcomePage } from "./pages/welcome";

export interface RouterContext {
  queryClient: QueryClient;
}

/** Leave the route for another one. TanStack Router's way is to throw a redirect; it is not an Error object. */
function go(to: "/" | "/login" | "/setup"): never {
  // eslint-disable-next-line @typescript-eslint/only-throw-error
  throw redirect({ to });
}

const rootRoute = createRootRouteWithContext<RouterContext>()({ component: () => <Outlet /> });

/** /setup: only while there is no admin. */
const setupRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/setup",
  beforeLoad: async ({ context }) => {
    const status = await context.queryClient.query(authStatusQuery);
    if (!status.setup_required) go(status.authenticated ? "/" : "/login");
  },
  component: Setup,
});

/** /login: not while there is no admin, and not when already signed in. */
const loginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/login",
  beforeLoad: async ({ context }) => {
    const status = await context.queryClient.query(authStatusQuery);
    if (status.setup_required) go("/setup");
    if (status.authenticated) go("/");
  },
  component: Login,
});

/** The signed-in person, or a redirect to setup or sign-in. Asked on each navigation, so an ended sign-in is noticed. */
async function requireSignIn(queryClient: QueryClient): Promise<{ username: string }> {
  const status = await queryClient.query(authStatusQuery);
  if (status.setup_required) go("/setup");
  if (!status.authenticated || status.username === null) go("/login");
  return { username: status.username };
}

/** Every screen inside the shell needs a sign-in. */
const shellRoute = createRoute({
  getParentRoute: () => rootRoute,
  id: "shell",
  beforeLoad: ({ context }) => requireSignIn(context.queryClient),
  component: function ShellScreen() {
    const { username } = shellRoute.useRouteContext();
    return <Shell username={username} />;
  },
});

const sessionsRoute = createRoute({
  getParentRoute: () => shellRoute,
  path: "/",
  // `SearchSchemaInput` tells links the search is optional: a bare `/` is a valid address, parsed into the defaults.
  validateSearch: (raw: Record<string, unknown> & SearchSchemaInput) => parseSessionSearch(raw),
  component: function SessionsScreen() {
    const search = sessionsRoute.useSearch();
    const navigate = sessionsRoute.useNavigate();
    return (
      <Sessions
        search={search}
        onSearch={(next) => {
          void navigate({ search: next });
        }}
      />
    );
  },
});

const sessionRoute = createRoute({
  getParentRoute: () => shellRoute,
  path: "/sessions/$key",
  // `?m=<message id>` is a deep link to one message. A bare number in an address reads as a number, so both are taken.
  validateSearch: (raw: Record<string, unknown> & SearchSchemaInput): { m?: string } =>
    typeof raw.m === "string" && raw.m !== "" ? { m: raw.m } : typeof raw.m === "number" ? { m: String(raw.m) } : {},
  component: function SessionScreen() {
    const { key } = sessionRoute.useParams();
    const { m } = sessionRoute.useSearch();
    return <SessionViewer key={key} sessionKey={key} messageId={m} />;
  },
});

const packageRoute = createRoute({
  getParentRoute: () => shellRoute,
  path: "/packages/$id",
  component: function PackageScreen() {
    const { id } = packageRoute.useParams();
    return <PackagePage key={id} id={id} />;
  },
});

const searchRoute = createRoute({
  getParentRoute: () => shellRoute,
  path: "/search",
  validateSearch: (raw: Record<string, unknown> & SearchSchemaInput): { q: string } => ({
    q: typeof raw.q === "string" ? raw.q : typeof raw.q === "number" ? String(raw.q) : "",
  }),
  component: function SearchScreen() {
    const { q } = searchRoute.useSearch();
    const navigate = searchRoute.useNavigate();
    return (
      <SearchPage
        q={q}
        onSearch={(next) => {
          void navigate({ search: { q: next } });
        }}
      />
    );
  },
});

const skillsRoute = createRoute({
  getParentRoute: () => shellRoute,
  path: "/skills",
  component: function SkillsScreen() {
    return <SkillsPage />;
  },
});

/** `?place=` is the column (the folder) of the skill to show, when its name is in more than one. */
const placeOnly = (raw: Record<string, unknown> & SearchSchemaInput): { place?: string } =>
  typeof raw.place === "string" && raw.place !== "" ? { place: raw.place } : {};

const skillRoute = createRoute({
  getParentRoute: () => shellRoute,
  path: "/skills/$name",
  validateSearch: placeOnly,
  component: function SkillScreen() {
    const { name } = skillRoute.useParams();
    const { place } = skillRoute.useSearch();
    return <SkillPage name={name} place={place} />;
  },
});

const mcpRoute = createRoute({
  getParentRoute: () => shellRoute,
  path: "/mcp",
  component: function McpScreen() {
    return <McpPage />;
  },
});

const mcpServerRoute = createRoute({
  getParentRoute: () => shellRoute,
  path: "/mcp/$name",
  validateSearch: placeOnly,
  component: function McpServerScreen() {
    const { name } = mcpServerRoute.useParams();
    const { place } = mcpServerRoute.useSearch();
    return <McpPage name={name} place={place} />;
  },
});

const accountsRoute = createRoute({ getParentRoute: () => shellRoute, path: "/accounts", component: AccountsPage });

const settingsRoute = createRoute({ getParentRoute: () => shellRoute, path: "/settings", component: SettingsPage });

const historyRoute = createRoute({ getParentRoute: () => shellRoute, path: "/history", component: HistoryPage });

/** The first screen after setup has the whole window to itself, like the sign-in, but needs a sign-in too. */
const welcomeRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/welcome",
  beforeLoad: ({ context }) => requireSignIn(context.queryClient),
  component: WelcomePage,
});

const routeTree = rootRoute.addChildren([
  setupRoute,
  loginRoute,
  shellRoute.addChildren([
    sessionsRoute,
    sessionRoute,
    packageRoute,
    searchRoute,
    skillsRoute,
    skillRoute,
    mcpRoute,
    mcpServerRoute,
    accountsRoute,
    historyRoute,
    settingsRoute,
  ]),
  welcomeRoute,
]);

/** The router. Tests pass a memory history so they can start at any address. */
export function createAppRouter(queryClient: QueryClient, history?: RouterHistory) {
  return createRouter({ routeTree, context: { queryClient }, ...(history ? { history } : {}) });
}

/**
 * The query client and the router, wired together: a query refused because the sign-in ended (idle, signed out in
 * another tab, password reset) clears what was loaded and goes to the sign-in screen.
 */
export function createApp(options: { history?: RouterHistory; retries?: number } = {}) {
  const queryClient = makeQueryClient({
    ...(options.retries === undefined ? {} : { retries: options.retries }),
    onSignedOut: () => {
      queryClient.clear();
      void router.navigate({ to: "/login" });
    },
  });
  const router = createAppRouter(queryClient, options.history);
  return { queryClient, router };
}

export function memoryHistory(path: string): RouterHistory {
  return createMemoryHistory({ initialEntries: [path] });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof createAppRouter>;
  }
}
