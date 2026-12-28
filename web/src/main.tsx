import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createHashHistory, createRootRoute, createRoute, createRouter, lazyRouteComponent, type RouteComponent, RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { ApiError, DEMO } from "./api";
import { ActivityPage } from "./pages/activity";
import { AppsPage } from "./pages/apps";
import { Create } from "./pages/create";
import { IncidentsPage } from "./pages/incidents";
import { Launch } from "./pages/launch";
import { PreviewsPage } from "./pages/previews";
import { SecurityPage } from "./pages/security";
import { ServicePage } from "./pages/service";
import { Services } from "./pages/services";
import { Healed, Refused, Welcome } from "./pages/tour";
import { Shell } from "./shell";
import "./style.css";
import { Go, Title } from "./ui";

const root = createRootRoute({
  component: Shell,
  notFoundComponent: () => <><Title text="The address may be old, or have a typing mistake.">There is no such page</Title><Go to="/services" className="btn">See my services</Go></>,
});
const page = (path: string, component: RouteComponent) => createRoute({ getParentRoute: () => root, path, component });
const routeTree = root.addChildren([
  page("/", DEMO ? Welcome : Services), ...(DEMO ? [page("/tour/refused", Refused), page("/tour/healed", Healed)] : []), page("/services", Services), page("/services/$name", ServicePage), page("/services/$name/$tab", ServicePage),
  page("/create", Create), page("/runs/$id", Launch), page("/activity", ActivityPage), page("/incidents", IncidentsPage), page("/apps", AppsPage), page("/previews", PreviewsPage), page("/security", SecurityPage), page("/map", lazyRouteComponent(() => import("./pages/map"), "MapPage")),
]);
// GitHub Pages knows only one page, so the demo keeps its address behind a #
const router = createRouter({ routeTree, scrollRestoration: true, ...(DEMO && { history: createHashHistory() }) });

const client: QueryClient = new QueryClient({
  defaultOptions: {
    queries: {
      networkMode: "always", // Launchpad runs on this laptop, so it works without internet
      retry: (count, error) => count < 1 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
    },
    mutations: { networkMode: "always" },
  },
});
// A session that has ended shows the front page at once, wherever that was noticed
client.getQueryCache().subscribe(({ query }) => {
  if (query.queryKey[0] !== "me" && query.state.error instanceof ApiError && query.state.error.status === 401 && client.getQueryState(["me"])?.status === "success")
    client.invalidateQueries({ queryKey: ["me"] });
});

createRoot(document.getElementById("root")!).render(
  <StrictMode><QueryClientProvider client={client}><RouterProvider router={router} /></QueryClientProvider></StrictMode>,
);
