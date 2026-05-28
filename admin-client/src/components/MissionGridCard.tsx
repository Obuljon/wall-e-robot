import type { MissionSnapshot } from "../lib/types";

type Props = {
  mission?: MissionSnapshot;
};

export function MissionGridCard({ mission }: Props) {
  if (!mission) {
    return (
      <article className="card stack mission-grid-card mission-grid-card--empty">
        <div>
          <h2>Mission coverage grid</h2>
          <p className="muted">
            Create a mission to render the selected area as a grid.
          </p>
        </div>
      </article>
    );
  }

  const robotCellKey = mission.current_robot_cell
    ? `${mission.current_robot_cell.row}:${mission.current_robot_cell.col}`
    : null;
  const cellsByKey = new Map(
    mission.grid.cells.map((cell) => [`${cell.row}:${cell.col}`, cell] as const),
  );

  return (
    <article className="card stack mission-grid-card">
      <div className="row row--spread">
        <div>
          <h2>Mission coverage grid</h2>
          <p className="muted">
            {mission.grid.rows} x {mission.grid.cols} cells at{" "}
            {mission.grid.cell_size_meters}m resolution.
          </p>
        </div>
        <div className={`mission-status mission-status--${mission.status}`}>
          {mission.status}
        </div>
      </div>

      <div className="mission-summary-grid">
        <div className="pill">
          <span className="pill__label">Visited</span>
          <strong>{mission.progress.visited_cells}</strong>
        </div>
        <div className="pill">
          <span className="pill__label">Reachable left</span>
          <strong>{mission.progress.remaining_reachable_cells}</strong>
        </div>
        <div className="pill">
          <span className="pill__label">Blocked</span>
          <strong>{mission.progress.blocked_cells}</strong>
        </div>
        <div className="pill">
          <span className="pill__label">Unknown</span>
          <strong>{mission.grid.summary.unknown_cells}</strong>
        </div>
        <div className="pill">
          <span className="pill__label">Current waypoint</span>
          <strong>
            {mission.current_waypoint ? `#${mission.current_waypoint.index}` : "none"}
          </strong>
        </div>
      </div>

      <div className="mission-legend">
        {(["unknown", "reachable", "visited", "blocked"] as const).map((status) => (
          <div key={status} className="mission-legend__item">
            <span className={`mission-legend__swatch mission-cell--${status}`} />
            <span>{status}</span>
          </div>
        ))}
        <div className="mission-legend__item">
          <span className="mission-legend__swatch mission-legend__swatch--robot" />
          <span>robot</span>
        </div>
      </div>

      <div
        className="mission-grid"
        style={{
          gridTemplateColumns: `repeat(${mission.grid.cols}, minmax(0, 1fr))`,
        }}
      >
        {Array.from({ length: mission.grid.rows * mission.grid.cols }, (_, index) => {
          const row = Math.floor(index / mission.grid.cols);
          const col = index % mission.grid.cols;
          const cell = cellsByKey.get(`${row}:${col}`);
          const isRobotCell = robotCellKey === `${row}:${col}`;
          const status = cell?.status ?? "unknown";

          return (
            <div
              key={cell?.cell_id ?? `${row}-${col}`}
              className={[
                "mission-cell",
                `mission-cell--${status}`,
                isRobotCell ? "mission-cell--robot" : "",
              ]
                .filter(Boolean)
                .join(" ")}
              title={`${cell?.cell_id ?? "cell"} | row ${row}, col ${col}, ${status}${isRobotCell ? ", robot" : ""}`}
            />
          );
        })}
      </div>

      {mission.failure_reason ? (
        <div className="terrain-alert terrain-alert--danger">
          {mission.failure_reason}
        </div>
      ) : null}
    </article>
  );
}
