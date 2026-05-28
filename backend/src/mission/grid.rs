use serde::{Deserialize, Serialize};

use crate::error::AppError;

const METERS_PER_DEGREE_LATITUDE: f64 = 111_320.0;
const MAX_GRID_CELLS: usize = 2_500;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GeoPoint {
    pub latitude: f64,
    pub longitude: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BoundingBox {
    pub min_latitude: f64,
    pub min_longitude: f64,
    pub max_latitude: f64,
    pub max_longitude: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GeoJsonPolygon {
    #[serde(rename = "type")]
    pub geo_type: String,
    pub coordinates: Vec<Vec<[f64; 2]>>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct GridCoordinate {
    pub row: usize,
    pub col: usize,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum GridCellStatus {
    Unknown,
    Reachable,
    Visited,
    Blocked,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MissionGridCell {
    pub cell_id: String,
    pub row: usize,
    pub col: usize,
    pub center_lat: f64,
    pub center_lng: f64,
    pub status: GridCellStatus,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MissionGridSummary {
    pub total_cells: usize,
    pub unknown_cells: usize,
    pub reachable_cells: usize,
    pub visited_cells: usize,
    pub blocked_cells: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MissionGrid {
    pub rows: usize,
    pub cols: usize,
    pub cell_size_meters: f64,
    pub origin: GeoPoint,
    pub bounds: BoundingBox,
    pub cells: Vec<MissionGridCell>,
    pub summary: MissionGridSummary,
}

impl GeoJsonPolygon {
    pub fn validate(&self) -> Result<(), AppError> {
        if self.geo_type != "Polygon" {
            return Err(AppError::bad_request(
                "target_area_geojson.type must be Polygon",
            ));
        }

        let outer_ring = self.normalized_outer_ring()?;
        let bounds = self.bounds()?;
        bounds.validate()?;

        if outer_ring.len() < 4 {
            return Err(AppError::bad_request(
                "target_area_geojson must contain at least four coordinates in its outer ring",
            ));
        }

        let mut unique_points = outer_ring
            .iter()
            .map(|point| {
                (
                    (point.latitude * 1_000_000.0).round() as i64,
                    (point.longitude * 1_000_000.0).round() as i64,
                )
            })
            .collect::<Vec<_>>();
        unique_points.sort_unstable();
        unique_points.dedup();

        if unique_points.len() < 3 {
            return Err(AppError::bad_request(
                "target_area_geojson outer ring must contain at least three unique points",
            ));
        }

        let reference_origin = outer_ring[0].clone();
        let ring_in_meters = outer_ring
            .iter()
            .map(|point| {
                (
                    (point.longitude - reference_origin.longitude)
                        * meters_per_degree_longitude(reference_origin.latitude),
                    (point.latitude - reference_origin.latitude) * METERS_PER_DEGREE_LATITUDE,
                )
            })
            .collect::<Vec<_>>();

        let area_square_meters = polygon_area_square_meters(&ring_in_meters);
        if area_square_meters <= 0.1 {
            return Err(AppError::bad_request(
                "target_area_geojson polygon area must be greater than zero",
            ));
        }

        Ok(())
    }

    pub fn bounds(&self) -> Result<BoundingBox, AppError> {
        let points = self.normalized_outer_ring()?;
        let mut min_latitude = f64::INFINITY;
        let mut min_longitude = f64::INFINITY;
        let mut max_latitude = f64::NEG_INFINITY;
        let mut max_longitude = f64::NEG_INFINITY;

        for point in points {
            min_latitude = min_latitude.min(point.latitude);
            min_longitude = min_longitude.min(point.longitude);
            max_latitude = max_latitude.max(point.latitude);
            max_longitude = max_longitude.max(point.longitude);
        }

        Ok(BoundingBox {
            min_latitude,
            min_longitude,
            max_latitude,
            max_longitude,
        })
    }

    pub fn normalized_outer_ring(&self) -> Result<Vec<GeoPoint>, AppError> {
        let outer_ring = self.coordinates.first().ok_or_else(|| {
            AppError::bad_request("target_area_geojson.coordinates cannot be empty")
        })?;

        let mut points = Vec::with_capacity(outer_ring.len() + 1);
        for coordinate in outer_ring {
            let [longitude, latitude] = *coordinate;
            validate_coordinate(latitude, longitude)?;
            points.push(GeoPoint {
                latitude,
                longitude,
            });
        }

        if points.len() < 3 {
            return Err(AppError::bad_request(
                "target_area_geojson outer ring must contain at least three points",
            ));
        }

        if !same_point(points.first(), points.last()) {
            let first = points
                .first()
                .cloned()
                .ok_or_else(|| AppError::bad_request("target_area_geojson outer ring is empty"))?;
            points.push(first);
        }

        Ok(points)
    }
}

impl BoundingBox {
    pub fn validate(&self) -> Result<(), AppError> {
        validate_coordinate(self.min_latitude, self.min_longitude)?;
        validate_coordinate(self.max_latitude, self.max_longitude)?;

        if self.max_latitude <= self.min_latitude {
            return Err(AppError::bad_request(
                "target area max_latitude must be greater than min_latitude",
            ));
        }

        if self.max_longitude <= self.min_longitude {
            return Err(AppError::bad_request(
                "target area max_longitude must be greater than min_longitude",
            ));
        }

        Ok(())
    }
}

impl MissionGrid {
    pub fn build(
        target_area_geojson: &GeoJsonPolygon,
        cell_size_meters: f64,
    ) -> Result<Self, AppError> {
        if !cell_size_meters.is_finite() || cell_size_meters <= 0.0 {
            return Err(AppError::bad_request(
                "grid_cell_size_meters must be greater than zero",
            ));
        }

        target_area_geojson.validate()?;
        let bounds = target_area_geojson.bounds()?;
        let reference_latitude = (bounds.min_latitude + bounds.max_latitude) / 2.0;
        let longitude_scale_meters = meters_per_degree_longitude(reference_latitude);
        let width_meters =
            (bounds.max_longitude - bounds.min_longitude).abs() * longitude_scale_meters;
        let height_meters =
            (bounds.max_latitude - bounds.min_latitude).abs() * METERS_PER_DEGREE_LATITUDE;

        let cols = ((width_meters / cell_size_meters).ceil() as usize).max(1);
        let rows = ((height_meters / cell_size_meters).ceil() as usize).max(1);

        if rows.saturating_mul(cols) > MAX_GRID_CELLS {
            return Err(AppError::bad_request(format!(
                "target area is too large for the MVP grid limit ({MAX_GRID_CELLS} cells max)"
            )));
        }

        let origin = GeoPoint {
            latitude: bounds.min_latitude,
            longitude: bounds.min_longitude,
        };

        let polygon_meters = target_area_geojson
            .normalized_outer_ring()?
            .into_iter()
            .map(|point| {
                (
                    (point.longitude - origin.longitude) * longitude_scale_meters,
                    (point.latitude - origin.latitude) * METERS_PER_DEGREE_LATITUDE,
                )
            })
            .collect::<Vec<_>>();

        let mut cells = Vec::with_capacity(rows * cols);
        for row in 0..rows {
            for col in 0..cols {
                let center_x = (col as f64 + 0.5) * cell_size_meters;
                let center_y = (row as f64 + 0.5) * cell_size_meters;
                let center_lat = origin.latitude + center_y / METERS_PER_DEGREE_LATITUDE;
                let center_lng = origin.longitude + center_x / longitude_scale_meters;

                let status = if point_in_polygon((center_x, center_y), &polygon_meters) {
                    GridCellStatus::Reachable
                } else {
                    GridCellStatus::Unknown
                };

                cells.push(MissionGridCell {
                    cell_id: format!("cell-{row}-{col}"),
                    row,
                    col,
                    center_lat,
                    center_lng,
                    status,
                });
            }
        }

        let summary = summarize_cells(&cells);
        if summary.reachable_cells == 0 {
            return Err(AppError::bad_request(
                "target_area_geojson did not produce any reachable cells",
            ));
        }

        Ok(Self {
            rows,
            cols,
            cell_size_meters,
            origin,
            bounds,
            cells,
            summary,
        })
    }

    pub fn index(&self, coordinate: &GridCoordinate) -> Option<usize> {
        if coordinate.row >= self.rows || coordinate.col >= self.cols {
            return None;
        }

        Some(coordinate.row * self.cols + coordinate.col)
    }

    pub fn cell(&self, coordinate: &GridCoordinate) -> Option<&MissionGridCell> {
        self.index(coordinate)
            .and_then(|index| self.cells.get(index))
    }

    pub fn cell_status(&self, coordinate: &GridCoordinate) -> Option<&GridCellStatus> {
        self.cell(coordinate).map(|cell| &cell.status)
    }

    pub fn set_cell_status(&mut self, coordinate: &GridCoordinate, status: GridCellStatus) -> bool {
        let Some(index) = self.index(coordinate) else {
            return false;
        };

        if self.cells[index].status == status {
            return false;
        }

        self.cells[index].status = status;
        self.summary = summarize_cells(&self.cells);
        true
    }

    pub fn cell_center(&self, coordinate: &GridCoordinate) -> Option<GeoPoint> {
        self.cell(coordinate).map(|cell| GeoPoint {
            latitude: cell.center_lat,
            longitude: cell.center_lng,
        })
    }

    pub fn coordinate_for_point(&self, point: &GeoPoint) -> Option<GridCoordinate> {
        let x = (point.longitude - self.origin.longitude)
            * meters_per_degree_longitude(self.reference_latitude());
        let y = (point.latitude - self.origin.latitude) * METERS_PER_DEGREE_LATITUDE;

        if x < 0.0 || y < 0.0 {
            return None;
        }

        let col = (x / self.cell_size_meters).floor() as usize;
        let row = (y / self.cell_size_meters).floor() as usize;

        (row < self.rows && col < self.cols).then_some(GridCoordinate { row, col })
    }

    pub fn remaining_reachable_cells(&self) -> usize {
        self.summary.reachable_cells
    }

    pub fn visited_cells(&self) -> usize {
        self.summary.visited_cells
    }

    pub fn blocked_cells(&self) -> usize {
        self.summary.blocked_cells
    }

    pub fn unknown_cells(&self) -> usize {
        self.summary.unknown_cells
    }

    fn reference_latitude(&self) -> f64 {
        (self.bounds.min_latitude + self.bounds.max_latitude) / 2.0
    }
}

pub fn distance_meters(a: &GeoPoint, b: &GeoPoint) -> f64 {
    let reference_latitude = (a.latitude + b.latitude) / 2.0;
    let x = (b.longitude - a.longitude) * meters_per_degree_longitude(reference_latitude);
    let y = (b.latitude - a.latitude) * METERS_PER_DEGREE_LATITUDE;
    (x.powi(2) + y.powi(2)).sqrt()
}

fn validate_coordinate(latitude: f64, longitude: f64) -> Result<(), AppError> {
    if !latitude.is_finite() || !(-90.0..=90.0).contains(&latitude) {
        return Err(AppError::bad_request(
            "latitude must be a finite value between -90 and 90",
        ));
    }

    if !longitude.is_finite() || !(-180.0..=180.0).contains(&longitude) {
        return Err(AppError::bad_request(
            "longitude must be a finite value between -180 and 180",
        ));
    }

    Ok(())
}

fn meters_per_degree_longitude(latitude: f64) -> f64 {
    let cosine = latitude.to_radians().cos().abs();
    METERS_PER_DEGREE_LATITUDE * cosine.max(0.01)
}

fn point_in_polygon(point: (f64, f64), polygon: &[(f64, f64)]) -> bool {
    let (x, y) = point;
    let mut is_inside = false;
    let mut previous_index = polygon.len() - 1;

    for (index, &(current_x, current_y)) in polygon.iter().enumerate() {
        let (previous_x, previous_y) = polygon[previous_index];
        let intersects = ((current_y > y) != (previous_y > y))
            && (x
                < (previous_x - current_x) * (y - current_y)
                    / ((previous_y - current_y) + f64::EPSILON)
                    + current_x);
        if intersects {
            is_inside = !is_inside;
        }
        previous_index = index;
    }

    is_inside
}

fn summarize_cells(cells: &[MissionGridCell]) -> MissionGridSummary {
    let mut summary = MissionGridSummary {
        total_cells: cells.len(),
        unknown_cells: 0,
        reachable_cells: 0,
        visited_cells: 0,
        blocked_cells: 0,
    };

    for cell in cells {
        match cell.status {
            GridCellStatus::Unknown => summary.unknown_cells += 1,
            GridCellStatus::Reachable => summary.reachable_cells += 1,
            GridCellStatus::Visited => summary.visited_cells += 1,
            GridCellStatus::Blocked => summary.blocked_cells += 1,
        }
    }

    summary
}

fn polygon_area_square_meters(points: &[(f64, f64)]) -> f64 {
    if points.len() < 4 {
        return 0.0;
    }

    let mut area = 0.0;
    for window in points.windows(2) {
        let (x1, y1) = window[0];
        let (x2, y2) = window[1];
        area += x1 * y2 - x2 * y1;
    }

    area.abs() / 2.0
}

fn same_point(first: Option<&GeoPoint>, last: Option<&GeoPoint>) -> bool {
    match (first, last) {
        (Some(first), Some(last)) => {
            (first.latitude - last.latitude).abs() < 1e-9
                && (first.longitude - last.longitude).abs() < 1e-9
        }
        _ => false,
    }
}
