import { Link } from "@tanstack/react-router";

import type { Robot } from "../lib/types";
import { StatusBadge } from "./StatusBadge";

type Section = "overview" | "drive" | "mission" | "terrain" | "cameras";

type Props = {
  robot: Robot;
  robotId: string;
  eyebrow: string;
  subtitle: string;
  section: Section;
};

const sections: Array<{
  key: Section;
  label: string;
  to: string;
}> = [
  { key: "overview", label: "Overview", to: "/robot/$robotId" },
  { key: "drive", label: "Drive", to: "/robot/$robotId/drive" },
  { key: "mission", label: "Mission", to: "/robot/$robotId/mission" },
  { key: "terrain", label: "Terrain", to: "/robot/$robotId/terrain" },
  { key: "cameras", label: "Cameras", to: "/robot/$robotId/cameras" },
];

export function RobotPageHeader({
  robot,
  robotId,
  eyebrow,
  subtitle,
  section,
}: Props) {
  return (
    <>
      <div className="section-head">
        <div>
          <span className="eyebrow">{eyebrow}</span>
          <h1>{robot.name}</h1>
          <p className="section-copy">{subtitle}</p>
        </div>
        <div className="row">
          <StatusBadge status={robot.status} />
          <Link className="ghost-button" to="/dashboard">
            Fleet
          </Link>
        </div>
      </div>

      <nav className="robot-subnav">
        {sections.map((entry) => (
          <Link
            key={entry.key}
            className={
              entry.key === section ? "primary-button robot-subnav__link" : "ghost-button robot-subnav__link"
            }
            to={entry.to}
            params={{ robotId }}
          >
            {entry.label}
          </Link>
        ))}
      </nav>
    </>
  );
}
