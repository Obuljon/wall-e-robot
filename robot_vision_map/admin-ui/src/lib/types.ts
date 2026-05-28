export type BridgeConnectionStatus =
  | "connecting"
  | "connected"
  | "disconnected"
  | "error";

export type OccupancyMapSnapshot = {
  frame_id: string;
  timestamp: string;
  resolution_m: number;
  width_cells: number;
  height_cells: number;
  origin: {
    x: number;
    y: number;
    theta: number;
  };
  occupied_cell_count: number;
  free_cell_count: number;
  unknown_cell_count: number;
  coverage_percentage: number;
  grid: number[][];
};

export type MapEnvelope = {
  type: "map_snapshot";
  bridge_connected: boolean;
  generated_at: string;
  map_age_ms: number | null;
  map: OccupancyMapSnapshot | null;
};
