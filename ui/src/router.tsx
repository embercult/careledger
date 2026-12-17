import { QueryClient } from "@tanstack/react-query";
import {
  createRootRouteWithContext, createRoute, createRouter, Outlet, redirect, type RouterHistory,
} from "@tanstack/react-router";
import { api, setUnauthorizedHandler, unwrap } from "./api/client";
import { BriefPage } from "./routes/brief";
import { InboxPage } from "./routes/inbox";
import { LoginPage } from "./routes/login";
import { ReviewPage } from "./routes/review";
import { Shell } from "./routes/shell";
import { TimelinePage } from "./routes/timeline";
import { TracePage } from "./routes/trace";

export interface RouterContext { queryClient: QueryClient }

export const meQuery = { queryKey: ["me"], queryFn: async () => unwrap(await api.GET("/api/me")) };

const rootRoute = createRootRouteWithContext<RouterContext>()({ component: () => <Outlet /> });

const loginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/login",
  validateSearch: (s: Record<string, unknown>) => ({ next: typeof s.next === "string" ? s.next : "/" }),
  component: LoginPage,
});

const shellRoute = createRoute({
  getParentRoute: () => rootRoute,
  id: "shell",
  beforeLoad: async ({ context, location }) => {
    try {
      await context.queryClient.ensureQueryData(meQuery);
    } catch {
      throw redirect({ to: "/login", search: { next: location.href } });
    }
  },
  component: Shell,
});

const inboxRoute = createRoute({ getParentRoute: () => shellRoute, path: "/", component: InboxPage });
const reviewRoute = createRoute({ getParentRoute: () => shellRoute, path: "/review", component: ReviewPage });
export const timelineRoute = createRoute({
  getParentRoute: () => shellRoute, path: "/patients/$patientId/timeline", component: TimelinePage,
});
export const briefRoute = createRoute({
  getParentRoute: () => shellRoute, path: "/patients/$patientId/brief", component: BriefPage,
});

export const traceRoute = createRoute({
  getParentRoute: () => shellRoute, path: "/documents/$documentId/trace", component: TracePage,
});

const routeTree = rootRoute.addChildren([
  loginRoute, shellRoute.addChildren([inboxRoute, reviewRoute, timelineRoute, briefRoute, traceRoute]),
]);

export function makeRouter(queryClient: QueryClient, history?: RouterHistory) {
  const router = createRouter({ routeTree, context: { queryClient }, ...(history ? { history } : {}) });
  setUnauthorizedHandler(() => {
    const here = router.state.location.href;
    if (router.state.location.pathname === "/login") return;
    queryClient.removeQueries({ queryKey: ["me"] });
    void router.navigate({ to: "/login", search: { next: here } });
  });
  return router;
}

declare module "@tanstack/react-router" {
  interface Register { router: ReturnType<typeof makeRouter> }
}
