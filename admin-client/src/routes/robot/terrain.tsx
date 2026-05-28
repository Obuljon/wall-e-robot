import { useParams } from "@tanstack/react-router";

import { RobotPageHeader } from "../../components/RobotPageHeader";
import { TerrainMapCard } from "../../components/TerrainMapCard";
import { useRobotStore } from "../../store/robots";

export function RobotTerrainPage() {
  const { robotId } = useParams({ from: "/robot/$robotId/terrain" });
  const robot = useRobotStore((state) =>
    state.robots.find((entry) => entry.id === robotId),
  );
  const terrainMap = useRobotStore((state) => state.terrainMaps[robotId]);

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
        eyebrow="Terrain view"
        subtitle="Lokal terrain map va clearance tahlili alohida ko‘rinishda."
        section="terrain"
      />

      {terrainMap?.summary.blocked_directions.length ? (
        <div className="terrain-alert terrain-alert--danger">
          Terrain ogohlantirish:{" "}
          {terrainMap.summary.blocked_directions.join(", ")} yo'nalishda yaqin xavf bor.
        </div>
      ) : null}

      <article className="card stack">
        <div className="row row--spread">
          <div>
            <h2>5m terrain map</h2>
            <p className="muted">
              Stereo juftliklardan yig'ilgan lokal xarita va yo'nalish clearance.
            </p>
          </div>
        </div>
        <TerrainMapCard
          terrainMap={terrainMap}
          robotStatus={robot.status}
        />
      </article>
    </section>
  );
}
