import { Link, useParams } from "@tanstack/react-router";

import { RobotPageHeader } from "../../components/RobotPageHeader";
import { useRobotStore } from "../../store/robots";

export function RobotOverviewPage() {
  const { robotId } = useParams({ from: "/robot/$robotId" });
  const robot = useRobotStore((state) =>
    state.robots.find((entry) => entry.id === robotId),
  );
  const robotState = useRobotStore((state) => state.robotStates[robotId]);
  const mission = useRobotStore((state) => state.missions[robotId]);
  const terrainMap = useRobotStore((state) => state.terrainMaps[robotId]);
  const cameraStream = useRobotStore((state) => state.cameraStreams[robotId]);

  if (!robot) {
    return (
      <article className="card empty-state">
        <h1>Robot not found</h1>
        <p>The dashboard list has not loaded this robot yet.</p>
      </article>
    );
  }

  return (
    <section className="stack">
      <RobotPageHeader
        robot={robot}
        robotId={robotId}
        eyebrow="Robot overview"
        subtitle="Asosiy holat shu yerda, boshqaruv bloklari esa alohida sahifalarga bo‘lingan."
        section="overview"
      />

      <div className="stats">
        <article className="card stat">
          <span className="stat__label">Battery</span>
          <strong>{robot.battery}%</strong>
        </article>
        <article className="card stat">
          <span className="stat__label">Mission</span>
          <strong>{mission?.status ?? "no mission"}</strong>
        </article>
        <article className="card stat">
          <span className="stat__label">Camera</span>
          <strong>{cameraStream?.status ?? "idle"}</strong>
        </article>
        <article className="card stat">
          <span className="stat__label">Terrain risk</span>
          <strong>{terrainMap?.summary.dominant_hazard ?? "none"}</strong>
        </article>
      </div>

      <div className="control-grid">
        <article className="card stack">
          <div>
            <h2>Robot state</h2>
            <p className="muted">Live GPS va tarmoq holati.</p>
          </div>
          <div className="robot-location-grid">
            <div className="pill">
              <span className="pill__label">Latitude</span>
              <strong>{robotState ? robotState.latitude.toFixed(6) : "waiting"}</strong>
            </div>
            <div className="pill">
              <span className="pill__label">Longitude</span>
              <strong>{robotState ? robotState.longitude.toFixed(6) : "waiting"}</strong>
            </div>
            <div className="pill">
              <span className="pill__label">Heading</span>
              <strong>
                {typeof robotState?.heading === "number"
                  ? `${robotState.heading.toFixed(0)}°`
                  : "n/a"}
              </strong>
            </div>
            <div className="pill">
              <span className="pill__label">Speed</span>
              <strong>
                {typeof robotState?.speed === "number"
                  ? `${robotState.speed.toFixed(1)} m/s`
                  : "n/a"}
              </strong>
            </div>
            <div className="pill">
              <span className="pill__label">IP</span>
              <strong>{robot.ip_address ?? "pending"}</strong>
            </div>
            <div className="pill">
              <span className="pill__label">Last seen</span>
              <strong>
                {robot.last_seen
                  ? new Date(robot.last_seen).toLocaleTimeString()
                  : "never"}
              </strong>
            </div>
          </div>
        </article>

        <article className="card stack">
          <div>
            <h2>Mission summary</h2>
            <p className="muted">Coverage jarayonining qisqa ko‘rinishi.</p>
          </div>
          <div className="mission-summary-grid">
            <div className="pill">
              <span className="pill__label">Status</span>
              <strong>{mission?.status ?? "no mission"}</strong>
            </div>
            <div className="pill">
              <span className="pill__label">Progress</span>
              <strong>
                {mission ? `${mission.progress.percent_complete.toFixed(0)}%` : "0%"}
              </strong>
            </div>
            <div className="pill">
              <span className="pill__label">Visited</span>
              <strong>{mission?.progress.visited_cells ?? 0}</strong>
            </div>
            <div className="pill">
              <span className="pill__label">Waypoint</span>
              <strong>
                {mission?.current_waypoint ? `#${mission.current_waypoint.index}` : "none"}
              </strong>
            </div>
          </div>
          <Link
            className="primary-button"
            to="/robot/$robotId/mission"
            params={{ robotId }}
          >
            Open mission page
          </Link>
        </article>

        <article className="card stack">
          <div>
            <h2>Navigation</h2>
            <p className="muted">Har bir blok endi alohida sahifada ochiladi.</p>
          </div>
          <div className="overview-actions">
            <Link
              className="primary-button"
              to="/robot/$robotId/drive"
              params={{ robotId }}
            >
              Drive controls
            </Link>
            <Link
              className="ghost-button"
              to="/robot/$robotId/cameras"
              params={{ robotId }}
            >
              Camera wall
            </Link>
            <Link
              className="ghost-button"
              to="/robot/$robotId/terrain"
              params={{ robotId }}
            >
              Terrain page
            </Link>
          </div>
        </article>
      </div>
    </section>
  );
}
