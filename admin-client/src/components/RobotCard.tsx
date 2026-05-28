import { Link } from "@tanstack/react-router";

import type { Robot } from "../lib/types";
import { StatusBadge } from "./StatusBadge";

type Props = {
  robot: Robot;
};

export function RobotCard({ robot }: Props) {
  return (
    <article className="card robot-card">
      <div className="row row--spread">
        <div>
          <span className="eyebrow">Robot unit</span>
          <h2>{robot.name}</h2>
        </div>
        <StatusBadge status={robot.status} />
      </div>

      <div className="robot-card__meta">
        <div className="pill">
          <span className="pill__label">Battery</span>
          <strong>{robot.battery}%</strong>
        </div>
        <div className="pill">
          <span className="pill__label">IP</span>
          <strong>{robot.ip_address ?? "pending"}</strong>
        </div>
      </div>

      <p className="muted">
        Last seen: {robot.last_seen ? new Date(robot.last_seen).toLocaleString() : "never"}
      </p>
      {robot.location ? (
        <p className="muted">
          GPS: {robot.location.latitude.toFixed(6)}, {robot.location.longitude.toFixed(6)}
        </p>
      ) : null}

      <Link
        className="primary-button"
        to="/robot/$robotId"
        params={{ robotId: robot.id }}
      >
        Open controls
      </Link>
    </article>
  );
}
