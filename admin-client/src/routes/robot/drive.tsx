import { Link, useParams } from "@tanstack/react-router";

import { Joystick } from "../../components/Joystick";
import { RobotPageHeader } from "../../components/RobotPageHeader";
import { useRobotControl } from "../../hooks/useRobotControl";
import { useAuthStore } from "../../store/auth";
import { useRobotStore } from "../../store/robots";

export function RobotDrivePage() {
  const { robotId } = useParams({ from: "/robot/$robotId/drive" });
  const admin = useAuthStore((state) => state.admin);
  const robot = useRobotStore((state) =>
    state.robots.find((entry) => entry.id === robotId),
  );
  const robotState = useRobotStore((state) => state.robotStates[robotId]);
  const terrainMap = useRobotStore((state) => state.terrainMaps[robotId]);
  const { claimRobot, releaseRobot, sendMove, sendStop } = useRobotControl(robotId);
  const isClaimedByCurrentAdmin = Boolean(admin && robot?.claimed_by === admin.id);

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
        eyebrow="Drive control"
        subtitle="Manual harakat, claim holati va live GPS shu sahifada."
        section="drive"
      />

      <article className="card stack">
        <div className="row row--spread">
          <div>
            <h2>Manual control</h2>
            <p className="muted">
              Claim first, then send move or stop commands.
            </p>
          </div>
          <div className="row">
            <button className="ghost-button" type="button" onClick={claimRobot}>
              Claim
            </button>
            <button className="ghost-button" type="button" onClick={releaseRobot}>
              Release
            </button>
          </div>
        </div>

        <Joystick
          onForward={() => sendMove("forward", 80)}
          onBackward={() => sendMove("backward", 70)}
          onLeft={() => sendMove("left", 60)}
          onRight={() => sendMove("right", 60)}
          onStop={sendStop}
        />

        {!isClaimedByCurrentAdmin ? (
          <div className="camera-notice">
            Joystick faollashishi uchun shu robotni claim qiling.
          </div>
        ) : null}

        {terrainMap?.summary.blocked_directions.length ? (
          <div className="terrain-alert terrain-alert--danger">
            Harakatdan oldin tekshiring:{" "}
            {terrainMap.summary.blocked_directions.join(", ")} tomonda yaqin xavf bor.
          </div>
        ) : null}

        <div className="row">
          <Link
            className="primary-button"
            to="/robot/$robotId/cameras"
            params={{ robotId }}
          >
            Open cameras
          </Link>
          <Link
            className="ghost-button"
            to="/robot/$robotId/terrain"
            params={{ robotId }}
          >
            Open terrain
          </Link>
        </div>
      </article>

      <article className="card stack">
        <div className="row row--spread">
          <div>
            <h2>Live robot state</h2>
            <p className="muted">GPS, heading va tezlik real vaqt holati.</p>
          </div>
        </div>

        <div className="robot-location-grid">
          <div className="pill">
            <span className="pill__label">Battery</span>
            <strong>{robot.battery}%</strong>
          </div>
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
            <span className="pill__label">Claim</span>
            <strong>{robot.claimed_by ? "claimed" : "free"}</strong>
          </div>
        </div>
      </article>
    </section>
  );
}
