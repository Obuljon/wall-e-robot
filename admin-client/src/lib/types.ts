export type AdminRole = "superadmin" | "admin";

export type AdminProfile = {
  id: string;
  username: string;
  role: AdminRole;
  created_at?: string;
};

export type LoginPayload = {
  username: string;
  password: string;
};

export type AdminSession = {
  token: string;
  admin: AdminProfile;
};

export type GeoPoint = {
  latitude: number;
  longitude: number;
};

export type GeoJsonPosition = [number, number];

export type GeoJsonPolygon = {
  type: "Polygon";
  coordinates: GeoJsonPosition[][];
};

export type BoundingBox = {
  min_latitude: number;
  min_longitude: number;
  max_latitude: number;
  max_longitude: number;
};

export type GridCoordinate = {
  row: number;
  col: number;
};

export type RobotRuntimeState = {
  robot_id: string;
  latitude: number;
  longitude: number;
  heading?: number | null;
  speed?: number | null;
  battery?: number | null;
  timestamp: string;
};

export type Robot = {
  id: string;
  name: string;
  status: string;
  battery: number;
  camera_count?: number | null;
  ip_address: string | null;
  last_seen: string | null;
  created_at?: string;
  claimed_by?: string | null;
  location?: RobotRuntimeState | null;
};

export type MissionStatus =
  | "pending"
  | "navigating_to_area"
  | "cleaning_area"
  | "paused"
  | "completed"
  | "failed";

export type MissionGridCellStatus =
  | "unknown"
  | "reachable"
  | "visited"
  | "blocked";

export type MissionGridCell = {
  cell_id: string;
  row: number;
  col: number;
  center_lat: number;
  center_lng: number;
  status: MissionGridCellStatus;
};

export type MissionGridSummary = {
  total_cells: number;
  unknown_cells: number;
  reachable_cells: number;
  visited_cells: number;
  blocked_cells: number;
};

export type MissionGrid = {
  rows: number;
  cols: number;
  cell_size_meters: number;
  origin: GeoPoint;
  bounds: BoundingBox;
  cells: MissionGridCell[];
  summary: MissionGridSummary;
};

export type MissionWaypoint = {
  index: number;
  kind: "navigate" | "coverage";
  latitude: number;
  longitude: number;
  cell?: GridCoordinate | null;
};

export type MissionProgress = {
  total_cells: number;
  remaining_reachable_cells: number;
  visited_cells: number;
  blocked_cells: number;
  percent_complete: number;
};

export type MissionSnapshot = {
  mission_id: string;
  robot_id: string;
  status: MissionStatus;
  target_area_geojson: GeoJsonPolygon;
  grid: MissionGrid;
  progress: MissionProgress;
  current_robot_cell?: GridCoordinate | null;
  current_waypoint?: MissionWaypoint | null;
  current_waypoint_index: number;
  total_waypoints: number;
  created_at: string;
  updated_at: string;
  failure_reason?: string | null;
};

export type CreateMissionPayload = {
  robot_id: string;
  target_area_geojson: GeoJsonPolygon;
  grid_cell_size_meters: number;
};

export type CameraStreamStatus =
  | "idle"
  | "requested"
  | "live"
  | "stopped"
  | "offline";

export type CameraStreamState = {
  status: CameraStreamStatus;
  reason?: string | null;
  updated_at: number;
};

export type SnapshotFrame = {
  type: "snapshot";
  robot_id: string;
  cam_index: number;
  data: string;
  timestamp: string;
  width?: number;
  height?: number;
  objects?: DetectedObject[];
};

export type DetectedObject = {
  label: string;
  confidence: number;
  distance_cm?: number | null;
  distance_m?: number | null;
  bbox: {
    x: number;
    y: number;
    width: number;
    height: number;
  };
};

export type TerrainDirection = "front" | "back" | "left" | "right";

export type TerrainMapFrame = {
  type: "terrain_map";
  robot_id: string;
  timestamp: string;
  radius_m: number;
  cell_size_m: number;
  width_cells: number;
  height_cells: number;
  origin: {
    row: number;
    col: number;
  };
  cells: number[];
  preview?: string | null;
  summary: {
    safe_cells: number;
    obstacle_cells: number;
    hole_cells: number;
    unknown_cells: number;
    coverage_ratio: number;
    observed_directions: TerrainDirection[];
    blocked_directions: TerrainDirection[];
    clearance_m: Record<string, number>;
    hazard_counts: Record<string, number>;
    recommended_direction: TerrainDirection;
    dominant_hazard: "none" | "obstacle" | "hole";
  };
};

export type AdminConnectedEvent = {
  type: "admin_connected";
  admin: AdminProfile;
  robots: Robot[];
  robot_states: RobotRuntimeState[];
  missions: MissionSnapshot[];
};

export type RobotStatusEvent = {
  type: "robot_status";
  robot_id: string;
  status: string;
  battery?: number;
  camera_count?: number | null;
  ip_address?: string | null;
  last_seen?: string | null;
};

export type RobotLocationEvent = {
  type: "robot_location";
  state: RobotRuntimeState;
};

export type RobotClaimedEvent = {
  type: "robot_claimed";
  robot_id: string;
  admin_id: string;
  username: string;
};

export type RobotReleasedEvent = {
  type: "robot_released";
  robot_id: string;
  admin_id: string;
};

export type MissionUpdatedEvent = {
  type: "mission_updated";
  mission: MissionSnapshot;
};

export type ErrorEvent = {
  type: "error";
  message: string;
};

export type CameraStreamStartedEvent = {
  type: "camera_stream_started";
  robot_id: string;
};

export type CameraStreamStoppedEvent = {
  type: "camera_stream_stopped";
  robot_id: string;
  reason?: string;
};

export type ServerEvent =
  | AdminConnectedEvent
  | RobotStatusEvent
  | RobotLocationEvent
  | RobotClaimedEvent
  | RobotReleasedEvent
  | MissionUpdatedEvent
  | CameraStreamStartedEvent
  | CameraStreamStoppedEvent
  | SnapshotFrame
  | TerrainMapFrame
  | ErrorEvent
  | { type: "command_ack"; robot_id: string }
  | { type: "pong" }
  | { type: "admin_disconnected"; admin_id: string };
