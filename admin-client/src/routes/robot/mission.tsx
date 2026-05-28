import { useParams } from "@tanstack/react-router";

import { MissionGridCard } from "../../components/MissionGridCard";
import { MissionPlannerCard } from "../../components/MissionPlannerCard";
import { RobotPageHeader } from "../../components/RobotPageHeader";
import { useAuthStore } from "../../store/auth";
import { useRobotStore } from "../../store/robots";

export function RobotMissionPage() {
  const { robotId } = useParams({ from: "/robot/$robotId/mission" });
  const admin = useAuthStore((state) => state.admin);
  const robot = useRobotStore((state) =>
    state.robots.find((entry) => entry.id === robotId),
  );
  const robotState = useRobotStore((state) => state.robotStates[robotId]);
  const mission = useRobotStore((state) => state.missions[robotId]);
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
        eyebrow="Mission map"
        subtitle="Map selection, GeoJSON polygon va generated grid overlay shu yerda."
        section="mission"
      />

      <MissionPlannerCard
        robot={robot}
        robotState={robotState}
        mission={mission}
        isClaimedByCurrentAdmin={isClaimedByCurrentAdmin}
      />

      <MissionGridCard mission={mission} />
    </section>
  );
}
