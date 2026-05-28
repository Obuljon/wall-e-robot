import "leaflet/dist/leaflet.css";

import { useEffect, useMemo, useState, type FormEvent } from "react";
import type {
  LatLngBoundsExpression,
  LatLngTuple,
  LeafletMouseEvent,
} from "leaflet";
import {
  CircleMarker,
  MapContainer,
  Polygon,
  Rectangle,
  TileLayer,
  Tooltip,
  useMap,
  useMapEvents,
} from "react-leaflet";

import { apiClient } from "../lib/api";
import type {
  BoundingBox,
  CreateMissionPayload,
  GeoJsonPolygon,
  GeoPoint,
  MissionGridCell,
  MissionSnapshot,
  Robot,
  RobotRuntimeState,
} from "../lib/types";
import { useAuthStore } from "../store/auth";
import { useRobotStore } from "../store/robots";

const DEFAULT_CENTER: LatLngTuple = [41.311081, 69.240562];
const GRID_SIZE_OPTIONS = [1, 2, 5];
const METERS_PER_DEGREE_LATITUDE = 111_320;

type Props = {
  robot: Robot;
  robotState?: RobotRuntimeState;
  mission?: MissionSnapshot;
  isClaimedByCurrentAdmin: boolean;
};

export function MissionPlannerCard({
  robot,
  robotState,
  mission,
  isClaimedByCurrentAdmin,
}: Props) {
  const token = useAuthStore((state) => state.token);
  const upsertMission = useRobotStore((state) => state.upsertMission);
  const [gridCellSizeMeters, setGridCellSizeMeters] = useState("2");
  const [selectionAnchor, setSelectionAnchor] = useState<GeoPoint | null>(null);
  const [selectedBounds, setSelectedBounds] = useState<BoundingBox | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const robotCenter = useMemo<LatLngTuple>(
    () =>
      robotState
        ? [robotState.latitude, robotState.longitude]
        : DEFAULT_CENTER,
    [robotState],
  );

  const selectedAreaGeoJson = useMemo(
    () => (selectedBounds ? boundingBoxToGeoJson(selectedBounds) : null),
    [selectedBounds],
  );
  const selectedAreaBounds = useMemo(
    () => (selectedBounds ? boundingBoxToLeafletBounds(selectedBounds) : null),
    [selectedBounds],
  );
  const missionPolygon = useMemo(
    () =>
      mission?.target_area_geojson.coordinates[0]?.map(
        ([longitude, latitude]) => [latitude, longitude] as LatLngTuple,
      ) ?? [],
    [mission],
  );
  const missionBounds = useMemo(
    () => (mission ? boundingBoxToLeafletBounds(mission.grid.bounds) : null),
    [mission],
  );
  const selectedAreaSizeSquareMeters = useMemo(
    () => (selectedBounds ? boundingBoxAreaSquareMeters(selectedBounds) : 0),
    [selectedBounds],
  );

  useEffect(() => {
    if (!mission) {
      return;
    }

    setSuccess(`Mission ${mission.mission_id.slice(0, 8)} ready.`);
  }, [mission?.mission_id]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!token) {
      setError("Login is required before creating a mission.");
      return;
    }

    if (!isClaimedByCurrentAdmin) {
      setError("Claim the robot before creating a mission.");
      return;
    }

    if (!robotState) {
      setError("Wait for the robot to publish a GPS location first.");
      return;
    }

    if (!selectedAreaGeoJson) {
      setError("Select a cleaning area on the map first.");
      return;
    }

    setLoading(true);
    setError(null);
    setSuccess(null);

    try {
      const payload: CreateMissionPayload = {
        robot_id: robot.id,
        target_area_geojson: selectedAreaGeoJson,
        grid_cell_size_meters: Number(gridCellSizeMeters),
      };

      const response = await apiClient.createMission(payload, token);
      upsertMission(response.mission);
      setSuccess(`Mission ${response.mission.mission_id.slice(0, 8)} created.`);
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Could not create mission",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <article className="card stack">
      <div className="row row--spread">
        <div>
          <h2>Mission map</h2>
          <p className="muted">
            Click one corner, then the opposite corner to draw a cleaning rectangle.
          </p>
        </div>
        <div className={`mission-status mission-status--${mission?.status ?? "pending"}`}>
          {mission?.status ?? "no mission"}
        </div>
      </div>

      <div className="mission-summary-grid">
        <div className="pill">
          <span className="pill__label">Robot GPS</span>
          <strong>
            {robotState
              ? `${robotState.latitude.toFixed(6)}, ${robotState.longitude.toFixed(6)}`
              : "waiting"}
          </strong>
        </div>
        <div className="pill">
          <span className="pill__label">Area size</span>
          <strong>
            {selectedBounds
              ? `${selectedAreaSizeSquareMeters.toFixed(1)} m²`
              : "not selected"}
          </strong>
        </div>
        <div className="pill">
          <span className="pill__label">Grid size</span>
          <strong>{gridCellSizeMeters}m</strong>
        </div>
        <div className="pill">
          <span className="pill__label">Grid overlay</span>
          <strong>{mission ? `${mission.grid.summary.total_cells} cells` : "none"}</strong>
        </div>
      </div>

      {!isClaimedByCurrentAdmin ? (
        <div className="camera-notice">
          Claim this robot first so only one admin can launch a mission at a time.
        </div>
      ) : null}

      <div className="mission-map">
        <MapContainer
          center={robotCenter}
          zoom={19}
          className="mission-map__canvas"
          doubleClickZoom={false}
        >
          <TileLayer
            attribution="&copy; OpenStreetMap contributors"
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          <MissionMapViewport
            robotState={robotState}
            selectedBounds={selectedAreaBounds}
            missionBounds={missionBounds}
          />
          <MissionMapSelection
            selectionAnchor={selectionAnchor}
            setSelectionAnchor={setSelectionAnchor}
            setSelectedBounds={setSelectedBounds}
          />

          {robotState ? (
            <CircleMarker
              center={[robotState.latitude, robotState.longitude]}
              radius={10}
              pathOptions={{
                color: "#173045",
                fillColor: "#f6b73c",
                fillOpacity: 0.92,
                weight: 3,
              }}
            >
              <Tooltip direction="top" offset={[0, -8]}>
                Robot position
              </Tooltip>
            </CircleMarker>
          ) : null}

          {selectionAnchor ? (
            <CircleMarker
              center={[selectionAnchor.latitude, selectionAnchor.longitude]}
              radius={6}
              pathOptions={{
                color: "#245ca9",
                fillColor: "#245ca9",
                fillOpacity: 0.8,
                weight: 2,
              }}
            >
              <Tooltip direction="top" offset={[0, -8]}>
                First corner
              </Tooltip>
            </CircleMarker>
          ) : null}

          {selectedAreaBounds ? (
            <Rectangle
              bounds={selectedAreaBounds}
              pathOptions={{
                color: "#245ca9",
                fillColor: "#7eb6ff",
                fillOpacity: 0.18,
                weight: 2,
              }}
            />
          ) : null}

          {missionPolygon.length >= 4 ? (
            <Polygon
              positions={missionPolygon}
              pathOptions={{
                color: "#0a7b40",
                fillColor: "#8cd89f",
                fillOpacity: 0.08,
                weight: 2,
              }}
            />
          ) : null}

          {mission?.grid.cells.map((cell) => (
            <Rectangle
              key={cell.cell_id}
              bounds={cellBounds(cell, mission.grid.cell_size_meters)}
              pathOptions={gridCellStyle(cell, mission.current_robot_cell)}
            />
          ))}
        </MapContainer>

        <form className="form mission-map__sidebar" onSubmit={handleSubmit}>
          <div className="camera-notice">
            {selectionAnchor
              ? "Second click bilan qarama-qarshi burchakni tanlang."
              : "Yangi area tanlash uchun map ustida ikki marta bosing."}
          </div>

          <label className="field">
            <span className="pill__label">Grid cell size</span>
            <select
              value={gridCellSizeMeters}
              onChange={(event) => setGridCellSizeMeters(event.target.value)}
            >
              {GRID_SIZE_OPTIONS.map((size) => (
                <option key={size} value={size}>
                  {size} meter
                </option>
              ))}
            </select>
          </label>

          <div className="mission-form__grid">
            <div className="pill">
              <span className="pill__label">Min lat</span>
              <strong>
                {selectedBounds ? selectedBounds.min_latitude.toFixed(6) : "n/a"}
              </strong>
            </div>
            <div className="pill">
              <span className="pill__label">Min lng</span>
              <strong>
                {selectedBounds ? selectedBounds.min_longitude.toFixed(6) : "n/a"}
              </strong>
            </div>
            <div className="pill">
              <span className="pill__label">Max lat</span>
              <strong>
                {selectedBounds ? selectedBounds.max_latitude.toFixed(6) : "n/a"}
              </strong>
            </div>
            <div className="pill">
              <span className="pill__label">Max lng</span>
              <strong>
                {selectedBounds ? selectedBounds.max_longitude.toFixed(6) : "n/a"}
              </strong>
            </div>
          </div>

          <label className="field">
            <span className="pill__label">GeoJSON Polygon</span>
            <textarea
              readOnly
              rows={10}
              value={
                selectedAreaGeoJson
                  ? JSON.stringify(selectedAreaGeoJson, null, 2)
                  : "Select an area on the map to generate GeoJSON."
              }
            />
          </label>

          {error ? <p className="form-error">{error}</p> : null}
          {success ? <p className="form-success">{success}</p> : null}

          <div className="overview-actions">
            <button
              className="primary-button"
              type="submit"
              disabled={loading || !selectedAreaGeoJson}
            >
              {loading ? "Creating mission..." : "Create mission"}
            </button>
            <button
              className="ghost-button"
              type="button"
              onClick={() => {
                setSelectionAnchor(null);
                setSelectedBounds(null);
                setError(null);
                setSuccess(null);
              }}
            >
              Clear selection
            </button>
          </div>
        </form>
      </div>
    </article>
  );
}

function MissionMapSelection({
  selectionAnchor,
  setSelectionAnchor,
  setSelectedBounds,
}: {
  selectionAnchor: GeoPoint | null;
  setSelectionAnchor: (point: GeoPoint | null) => void;
  setSelectedBounds: (bounds: BoundingBox | null) => void;
}) {
  useMapEvents({
    click(event: LeafletMouseEvent) {
      const point = {
        latitude: event.latlng.lat,
        longitude: event.latlng.lng,
      };

      if (!selectionAnchor) {
        setSelectionAnchor(point);
        setSelectedBounds(null);
        return;
      }

      setSelectedBounds(normalizeBounds(selectionAnchor, point));
      setSelectionAnchor(null);
    },
  });

  return null;
}

function MissionMapViewport({
  robotState,
  selectedBounds,
  missionBounds,
}: {
  robotState?: RobotRuntimeState;
  selectedBounds: LatLngBoundsExpression | null;
  missionBounds: LatLngBoundsExpression | null;
}) {
  const map = useMap();

  useEffect(() => {
    if (selectedBounds) {
      map.fitBounds(selectedBounds, { padding: [24, 24] });
      return;
    }

    if (missionBounds) {
      map.fitBounds(missionBounds, { padding: [24, 24] });
      return;
    }

    if (robotState) {
      map.setView([robotState.latitude, robotState.longitude], 19);
    }
  }, [map, missionBounds, robotState?.latitude, robotState?.longitude, selectedBounds]);

  return null;
}

function normalizeBounds(first: GeoPoint, second: GeoPoint): BoundingBox {
  return {
    min_latitude: Math.min(first.latitude, second.latitude),
    min_longitude: Math.min(first.longitude, second.longitude),
    max_latitude: Math.max(first.latitude, second.latitude),
    max_longitude: Math.max(first.longitude, second.longitude),
  };
}

function boundingBoxToGeoJson(bounds: BoundingBox): GeoJsonPolygon {
  return {
    type: "Polygon",
    coordinates: [
      [
        [bounds.min_longitude, bounds.min_latitude],
        [bounds.max_longitude, bounds.min_latitude],
        [bounds.max_longitude, bounds.max_latitude],
        [bounds.min_longitude, bounds.max_latitude],
        [bounds.min_longitude, bounds.min_latitude],
      ],
    ],
  };
}

function boundingBoxToLeafletBounds(bounds: BoundingBox): LatLngBoundsExpression {
  return [
    [bounds.min_latitude, bounds.min_longitude],
    [bounds.max_latitude, bounds.max_longitude],
  ];
}

function boundingBoxAreaSquareMeters(bounds: BoundingBox): number {
  const centerLatitude = (bounds.min_latitude + bounds.max_latitude) / 2;
  const widthMeters =
    (bounds.max_longitude - bounds.min_longitude) * metersPerDegreeLongitude(centerLatitude);
  const heightMeters =
    (bounds.max_latitude - bounds.min_latitude) * METERS_PER_DEGREE_LATITUDE;
  return Math.abs(widthMeters * heightMeters);
}

function cellBounds(
  cell: MissionGridCell,
  cellSizeMeters: number,
): LatLngBoundsExpression {
  const halfLatDelta = (cellSizeMeters / 2) / METERS_PER_DEGREE_LATITUDE;
  const halfLngDelta =
    (cellSizeMeters / 2) / metersPerDegreeLongitude(cell.center_lat);

  return [
    [cell.center_lat - halfLatDelta, cell.center_lng - halfLngDelta],
    [cell.center_lat + halfLatDelta, cell.center_lng + halfLngDelta],
  ];
}

function metersPerDegreeLongitude(latitude: number): number {
  return METERS_PER_DEGREE_LATITUDE * Math.max(Math.abs(Math.cos((latitude * Math.PI) / 180)), 0.01);
}

function gridCellStyle(
  cell: MissionGridCell,
  currentRobotCell?: { row: number; col: number } | null,
) {
  const isRobotCell =
    currentRobotCell?.row === cell.row && currentRobotCell?.col === cell.col;
  const base = {
    unknown: {
      color: "#8da0af",
      fillColor: "#dce4ec",
      fillOpacity: 0.08,
    },
    reachable: {
      color: "#4f9f62",
      fillColor: "#8cd89f",
      fillOpacity: 0.2,
    },
    visited: {
      color: "#1e7d48",
      fillColor: "#1e7d48",
      fillOpacity: 0.45,
    },
    blocked: {
      color: "#b6491b",
      fillColor: "#e49b7c",
      fillOpacity: 0.42,
    },
  }[cell.status];

  return {
    ...base,
    weight: isRobotCell ? 3 : 1,
  };
}
