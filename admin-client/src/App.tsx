import {
  Link,
  Outlet,
  createRootRoute,
  createRoute,
  createRouter,
  redirect,
  useNavigate,
} from "@tanstack/react-router";

import { adminSocket } from "./store/ws";
import { useAuthStore } from "./store/auth";
import { useWebSocket } from "./hooks/useWebSocket";
import { DashboardPage } from "./routes/dashboard";
import { IndexPage } from "./routes/index";
import { LoginPage } from "./routes/login";
import { RobotDrivePage } from "./routes/robot/drive";
import { RobotMissionPage } from "./routes/robot/mission";
import { RobotTerrainPage } from "./routes/robot/terrain";
import { RobotCameraPage } from "./routes/robot/cameras";
import { RobotOverviewPage } from "./routes/robot/$robotId";

function requireAuth() {
  if (!useAuthStore.getState().token) {
    throw redirect({ to: "/login" });
  }
}

function redirectHome() {
  throw redirect({
    to: useAuthStore.getState().token ? "/dashboard" : "/login",
  });
}

function redirectAuthenticatedUsers() {
  if (useAuthStore.getState().token) {
    throw redirect({ to: "/dashboard" });
  }
}

const rootRoute = createRootRoute({
  component: RootLayout,
});

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/",
  beforeLoad: redirectHome,
  component: IndexPage,
});

const loginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/login",
  beforeLoad: redirectAuthenticatedUsers,
  component: LoginPage,
});

const dashboardRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/dashboard",
  beforeLoad: requireAuth,
  component: DashboardPage,
});

const robotRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/robot/$robotId",
  beforeLoad: requireAuth,
  component: RobotOverviewPage,
});

const driveRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/robot/$robotId/drive",
  beforeLoad: requireAuth,
  component: RobotDrivePage,
});

const missionRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/robot/$robotId/mission",
  beforeLoad: requireAuth,
  component: RobotMissionPage,
});

const terrainRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/robot/$robotId/terrain",
  beforeLoad: requireAuth,
  component: RobotTerrainPage,
});

const camerasRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/robot/$robotId/cameras",
  beforeLoad: requireAuth,
  component: RobotCameraPage,
});

const routeTree = rootRoute.addChildren([
  indexRoute,
  loginRoute,
  dashboardRoute,
  robotRoute,
  driveRoute,
  missionRoute,
  terrainRoute,
  camerasRoute,
]);

export const router = createRouter({
  routeTree,
  defaultPreload: "intent",
  scrollRestoration: true,
});

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}

function RootLayout() {
  useWebSocket();

  const navigate = useNavigate();
  const admin = useAuthStore((state) => state.admin);
  const wsConnected = useAuthStore((state) => state.wsConnected);
  const clearSession = useAuthStore((state) => state.clearSession);

  return (
    <div className="shell">
      <header className="topbar">
        <Link to="/dashboard" className="brand">
          <span className="brand__chip">W</span>
          <div>
            <strong>Wall-E Mission Control</strong>
            <p>Fleet dashboard for local development</p>
          </div>
        </Link>

        <div className="topbar__meta">
          <div className={`status status--${wsConnected ? "live" : "idle"}`}>
            <span className="status__dot" />
            {wsConnected ? "WS connected" : "WS offline"}
          </div>

          {admin ? (
            <>
              <div className="pill">
                <span className="pill__label">Admin</span>
                <strong>{admin.username}</strong>
              </div>
              <button
                className="ghost-button"
                type="button"
                onClick={async () => {
                  adminSocket.disconnect();
                  clearSession();
                  await navigate({ to: "/login" });
                }}
              >
                Logout
              </button>
            </>
          ) : (
            <Link to="/login" className="ghost-button">
              Login
            </Link>
          )}
        </div>
      </header>

      <main className="page">
        <Outlet />
      </main>
    </div>
  );
}
