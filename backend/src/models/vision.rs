use std::collections::HashMap;

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DetectionBox {
    pub x: i32,
    pub y: i32,
    pub width: i32,
    pub height: i32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DetectedObject {
    pub label: String,
    pub confidence: f32,
    pub distance_cm: Option<f32>,
    pub distance_m: Option<f32>,
    pub bbox: DetectionBox,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LidarReading {
    pub angle: f32,
    pub distance_m: f32,
    pub is_obstacle: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LidarScanPayload {
    pub scan_topic: String,
    pub frame_id: Option<String>,
    pub timestamp: String,
    pub min_distance_m: f32,
    pub max_distance_m: f32,
    pub range_min_m: f32,
    pub range_max_m: f32,
    pub reading_count: usize,
    pub obstacle_count: usize,
    pub obstacle_ratio: f32,
    pub nearest_obstacle_distance_m: Option<f32>,
    pub nearest_obstacle_angle: Option<f32>,
    pub readings: Vec<LidarReading>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TerrainMapOrigin {
    pub row: usize,
    pub col: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TerrainMapSummary {
    pub safe_cells: usize,
    pub obstacle_cells: usize,
    pub hole_cells: usize,
    pub unknown_cells: usize,
    pub coverage_ratio: f32,
    pub observed_directions: Vec<String>,
    pub blocked_directions: Vec<String>,
    pub clearance_m: HashMap<String, f32>,
    pub hazard_counts: HashMap<String, usize>,
    pub recommended_direction: String,
    pub dominant_hazard: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TerrainMapPayload {
    pub timestamp: String,
    pub radius_m: f32,
    pub cell_size_m: f32,
    pub width_cells: usize,
    pub height_cells: usize,
    pub origin: TerrainMapOrigin,
    pub cells: Vec<u8>,
    pub summary: TerrainMapSummary,
    pub preview: Option<String>,
}
