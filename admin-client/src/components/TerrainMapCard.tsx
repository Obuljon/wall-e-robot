import { useEffect, useState } from "react";

import type { TerrainMapFrame } from "../lib/types";

type Props = {
  terrainMap?: TerrainMapFrame;
  robotStatus: string;
  compact?: boolean;
};

const DIRECTION_ORDER = ["front", "left", "right", "back"] as const;

export function TerrainMapCard({
  terrainMap,
  robotStatus,
  compact = false,
}: Props) {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => {
      window.clearInterval(timer);
    };
  }, []);

  if (!terrainMap) {
    return (
      <div className="terrain-empty">
        {robotStatus === "online"
          ? "Stereo terrain map live camera oqimi paytida paydo bo'ladi."
          : "Robot offline bo'lgani uchun terrain map yo'q."}
      </div>
    );
  }

  const ageMs = now - new Date(terrainMap.timestamp).getTime();
  const isStale = ageMs > 4_000;
  const blockedDirections = terrainMap.summary.blocked_directions;
  const observedDirections = terrainMap.summary.observed_directions;
  const clearanceEntries = DIRECTION_ORDER.map((direction) => ({
    direction,
    clearance: terrainMap.summary.clearance_m[direction] ?? terrainMap.radius_m,
    blocked: blockedDirections.includes(direction),
    observed: observedDirections.includes(direction),
  }));

  return (
    <div className={`terrain-card ${compact ? "terrain-card--compact" : ""}`}>
      <div className="terrain-card__preview">
        {terrainMap.preview ? (
          <img
            alt="Local terrain map"
            src={`data:image/png;base64,${terrainMap.preview}`}
          />
        ) : (
          <div className="terrain-empty">Terrain preview tayyorlanmadi.</div>
        )}
      </div>

      <div className="terrain-card__meta">
        <div className="terrain-card__badges">
          <span className="terrain-badge terrain-badge--safe">
            Safe {terrainMap.summary.safe_cells}
          </span>
          <span className="terrain-badge terrain-badge--obstacle">
            To'siq {terrainMap.summary.obstacle_cells}
          </span>
          <span className="terrain-badge terrain-badge--hole">
            Chuqurlik {terrainMap.summary.hole_cells}
          </span>
          <span className="terrain-badge terrain-badge--unknown">
            Coverage {(terrainMap.summary.coverage_ratio * 100).toFixed(0)}%
          </span>
        </div>

        <div
          className={`terrain-alert ${
            blockedDirections.length > 0
              ? "terrain-alert--danger"
              : "terrain-alert--safe"
          }`}
        >
          {blockedDirections.length > 0
            ? `Xavfli yo'nalishlar: ${blockedDirections.join(", ")}`
            : "5m lokal xaritada yaqin xavf topilmadi."}
        </div>

        <div className="terrain-clearance-grid">
          {clearanceEntries.map(({ direction, clearance, blocked, observed }) => (
            <div
              key={direction}
              className={`terrain-clearance ${
                blocked ? "terrain-clearance--blocked" : ""
              }`}
            >
              <span className="pill__label">{direction}</span>
              <strong>{observed ? `${clearance.toFixed(1)}m` : "unseen"}</strong>
            </div>
          ))}
        </div>

        <div className="terrain-summary">
          <span>
            Kuzatilgan tomonlar:{" "}
            <strong>{observedDirections.length ? observedDirections.join(", ") : "none"}</strong>
          </span>
          <span>
            Tavsiya: <strong>{terrainMap.summary.recommended_direction}</strong>
          </span>
          <span>
            Asosiy xavf: <strong>{terrainMap.summary.dominant_hazard}</strong>
          </span>
          <span>
            Holat: <strong>{isStale ? "stale" : "live"}</strong>
          </span>
        </div>
      </div>
    </div>
  );
}
