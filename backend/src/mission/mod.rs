pub mod grid;
pub mod path_planning;
pub mod robot_state;

use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use uuid::Uuid;

use crate::{error::AppError, state::AppState};

use self::{
    grid::{GeoJsonPolygon, GeoPoint, GridCellStatus, GridCoordinate, MissionGrid},
    path_planning::build_lawnmower_path,
    robot_state::{RobotLocationUpdate, RobotRuntimeState},
};

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum MissionStatus {
    Pending,
    NavigatingToArea,
    CleaningArea,
    Paused,
    Completed,
    Failed,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum MissionWaypointKind {
    Navigate,
    Coverage,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MissionWaypoint {
    pub index: usize,
    pub kind: MissionWaypointKind,
    pub latitude: f64,
    pub longitude: f64,
    pub cell: Option<GridCoordinate>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MissionProgress {
    pub total_cells: usize,
    pub remaining_reachable_cells: usize,
    pub visited_cells: usize,
    pub blocked_cells: usize,
    pub percent_complete: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MissionSnapshot {
    pub mission_id: Uuid,
    pub robot_id: Uuid,
    pub status: MissionStatus,
    pub target_area_geojson: GeoJsonPolygon,
    pub grid: MissionGrid,
    pub progress: MissionProgress,
    pub current_robot_cell: Option<GridCoordinate>,
    pub current_waypoint: Option<MissionWaypoint>,
    pub current_waypoint_index: usize,
    pub total_waypoints: usize,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
    pub failure_reason: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MissionInstruction {
    pub mission_id: Uuid,
    pub robot_id: Uuid,
    pub status: MissionStatus,
    pub waypoint: Option<MissionWaypoint>,
    pub remaining_waypoints: usize,
    pub current_robot_cell: Option<GridCoordinate>,
}

#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum RobotMissionEventType {
    ReachedWaypoint,
    VisitedCell,
    ObstacleDetected,
    MissionCompleted,
    MissionFailed,
}

#[derive(Debug, Clone, Deserialize)]
pub struct RobotMissionProgressReport {
    pub mission_id: Uuid,
    pub event: RobotMissionEventType,
    pub waypoint_index: Option<usize>,
    pub cell: Option<GridCoordinate>,
    pub reason: Option<String>,
}

#[derive(Debug, Clone)]
pub struct MissionState {
    pub mission_id: Uuid,
    pub robot_id: Uuid,
    pub status: MissionStatus,
    pub target_area_geojson: GeoJsonPolygon,
    pub grid: MissionGrid,
    pub path: Vec<MissionWaypoint>,
    pub current_waypoint_index: usize,
    pub current_robot_cell: Option<GridCoordinate>,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
    pub failure_reason: Option<String>,
}

impl MissionState {
    pub fn new(
        robot_id: Uuid,
        target_area_geojson: GeoJsonPolygon,
        cell_size_meters: f64,
        robot_state: &RobotRuntimeState,
        robot_connected: bool,
    ) -> Result<Self, AppError> {
        let grid = MissionGrid::build(&target_area_geojson, cell_size_meters)?;
        let current_robot_cell = grid.coordinate_for_point(&GeoPoint {
            latitude: robot_state.latitude,
            longitude: robot_state.longitude,
        });

        let path = build_lawnmower_path(&grid, Some(robot_state))
            .into_iter()
            .enumerate()
            .filter_map(|(index, coordinate)| {
                grid.cell_center(&coordinate).map(|center| MissionWaypoint {
                    index,
                    kind: MissionWaypointKind::Coverage,
                    latitude: center.latitude,
                    longitude: center.longitude,
                    cell: Some(coordinate),
                })
            })
            .collect::<Vec<_>>();

        if path.is_empty() {
            return Err(AppError::bad_request(
                "mission planner could not generate a coverage path",
            ));
        }

        let now = Utc::now();
        let mut mission = Self {
            mission_id: Uuid::new_v4(),
            robot_id,
            status: MissionStatus::Pending,
            target_area_geojson,
            grid,
            path,
            current_waypoint_index: 0,
            current_robot_cell,
            created_at: now,
            updated_at: now,
            failure_reason: None,
        };
        mission.refresh_status(robot_connected);

        Ok(mission)
    }

    pub fn snapshot(&self) -> MissionSnapshot {
        MissionSnapshot {
            mission_id: self.mission_id,
            robot_id: self.robot_id,
            status: self.status.clone(),
            target_area_geojson: self.target_area_geojson.clone(),
            grid: self.grid.clone(),
            progress: self.progress(),
            current_robot_cell: self.current_robot_cell,
            current_waypoint: self.current_waypoint().cloned(),
            current_waypoint_index: self.current_waypoint_index,
            total_waypoints: self.path.len(),
            created_at: self.created_at,
            updated_at: self.updated_at,
            failure_reason: self.failure_reason.clone(),
        }
    }

    pub fn instruction(&self) -> MissionInstruction {
        MissionInstruction {
            mission_id: self.mission_id,
            robot_id: self.robot_id,
            status: self.status.clone(),
            waypoint: self.current_waypoint().cloned(),
            remaining_waypoints: self.path.len().saturating_sub(self.current_waypoint_index),
            current_robot_cell: self.current_robot_cell,
        }
    }

    pub fn current_waypoint(&self) -> Option<&MissionWaypoint> {
        self.path.get(self.current_waypoint_index)
    }

    pub fn update_robot_position(
        &mut self,
        robot_state: &RobotRuntimeState,
        robot_connected: bool,
    ) -> bool {
        self.current_robot_cell = self.grid.coordinate_for_point(&GeoPoint {
            latitude: robot_state.latitude,
            longitude: robot_state.longitude,
        });
        self.updated_at = Utc::now();
        self.refresh_status(robot_connected);
        true
    }

    pub fn apply_progress_report(
        &mut self,
        report: RobotMissionProgressReport,
        robot_connected: bool,
    ) -> Result<(), AppError> {
        if report.mission_id != self.mission_id {
            return Err(AppError::conflict(
                "mission_id does not match active mission",
            ));
        }

        match report.event {
            RobotMissionEventType::ReachedWaypoint => {
                if let Some(expected_index) = report.waypoint_index {
                    if expected_index != self.current_waypoint_index {
                        return Err(AppError::conflict(
                            "robot reported a waypoint that is not currently active",
                        ));
                    }
                }

                if let Some(cell) = self.current_waypoint().and_then(|waypoint| waypoint.cell) {
                    self.mark_visited(cell);
                }
                self.current_waypoint_index = self.current_waypoint_index.saturating_add(1);
            }
            RobotMissionEventType::VisitedCell => {
                let cell = report.cell.ok_or_else(|| {
                    AppError::bad_request("visited_cell reports must include a cell")
                })?;
                self.mark_visited(cell);
            }
            RobotMissionEventType::ObstacleDetected => {
                let cell = report.cell.ok_or_else(|| {
                    AppError::bad_request("obstacle_detected reports must include a cell")
                })?;
                self.mark_blocked(cell);
            }
            RobotMissionEventType::MissionCompleted => {
                if self.grid.remaining_reachable_cells() > 0 {
                    return Err(AppError::conflict(
                        "mission cannot complete while reachable cells remain",
                    ));
                }
                self.status = MissionStatus::Completed;
            }
            RobotMissionEventType::MissionFailed => {
                self.status = MissionStatus::Failed;
                self.failure_reason = Some(
                    report
                        .reason
                        .unwrap_or_else(|| "robot reported mission failure".to_string()),
                );
            }
        }

        self.updated_at = Utc::now();
        self.refresh_status(robot_connected);
        Ok(())
    }

    fn mark_visited(&mut self, cell: GridCoordinate) {
        let _ = self.grid.set_cell_status(&cell, GridCellStatus::Visited);
    }

    fn mark_blocked(&mut self, cell: GridCoordinate) {
        if matches!(self.grid.cell_status(&cell), Some(GridCellStatus::Visited)) {
            return;
        }

        let _ = self.grid.set_cell_status(&cell, GridCellStatus::Blocked);
    }

    fn progress(&self) -> MissionProgress {
        let remaining_reachable_cells = self.grid.remaining_reachable_cells();
        let visited_cells = self.grid.visited_cells();
        let blocked_cells = self.grid.blocked_cells();
        let total_cells = self
            .grid
            .summary
            .total_cells
            .saturating_sub(self.grid.unknown_cells());
        let completed_cells = visited_cells + blocked_cells;
        let percent_complete = if total_cells == 0 {
            0.0
        } else {
            ((completed_cells as f64 / total_cells as f64) * 100.0).clamp(0.0, 100.0)
        };

        MissionProgress {
            total_cells,
            remaining_reachable_cells,
            visited_cells,
            blocked_cells,
            percent_complete,
        }
    }

    fn refresh_status(&mut self, robot_connected: bool) {
        self.skip_non_actionable_waypoints();

        if matches!(self.status, MissionStatus::Paused | MissionStatus::Failed) {
            return;
        }

        if self.grid.remaining_reachable_cells() == 0 {
            self.status = MissionStatus::Completed;
            return;
        }

        if self.current_waypoint_index >= self.path.len() {
            self.status = MissionStatus::Failed;
            self.failure_reason.get_or_insert_with(|| {
                "coverage path ended before all cells were resolved".to_string()
            });
            return;
        }

        if !robot_connected {
            self.status = MissionStatus::Pending;
            return;
        }

        let robot_inside_reachable_cell = self.current_robot_cell.is_some_and(|coordinate| {
            matches!(
                self.grid.cell_status(&coordinate),
                Some(GridCellStatus::Reachable) | Some(GridCellStatus::Visited)
            )
        });

        self.status = if robot_inside_reachable_cell {
            MissionStatus::CleaningArea
        } else {
            MissionStatus::NavigatingToArea
        };
    }

    fn skip_non_actionable_waypoints(&mut self) {
        while let Some(waypoint) = self.path.get(self.current_waypoint_index) {
            let Some(cell) = waypoint.cell else {
                break;
            };

            match self.grid.cell_status(&cell) {
                Some(GridCellStatus::Visited) | Some(GridCellStatus::Blocked) => {
                    self.current_waypoint_index += 1;
                }
                _ => break,
            }
        }
    }
}

pub async fn create_mission(
    state: &AppState,
    robot_id: Uuid,
    target_area_geojson: GeoJsonPolygon,
    grid_cell_size_meters: f64,
) -> Result<MissionSnapshot, AppError> {
    if let Some(existing) = state.mission(robot_id).await {
        if !matches!(
            existing.status,
            MissionStatus::Completed | MissionStatus::Failed
        ) {
            return Err(AppError::conflict(
                "robot already has an active mission; wait for it to finish or fail",
            ));
        }
    }

    let robot_state = state.robot_runtime_state(robot_id).await.ok_or_else(|| {
        AppError::conflict("robot must send at least one location update before creating a mission")
    })?;
    let robot_connected = state.robot_sender(robot_id).await.is_some();

    let mission = MissionState::new(
        robot_id,
        target_area_geojson,
        grid_cell_size_meters,
        &robot_state,
        robot_connected,
    )?;
    let snapshot = mission.snapshot();
    state.set_mission(robot_id, mission).await;

    Ok(snapshot)
}

pub async fn handle_location_update(
    state: &AppState,
    robot_id: Uuid,
    update: RobotLocationUpdate,
) -> Result<(RobotRuntimeState, Option<MissionSnapshot>), AppError> {
    update.validate()?;
    let runtime_state = update.into_runtime_state(robot_id);
    state
        .set_robot_runtime_state(robot_id, runtime_state.clone())
        .await;

    let robot_connected = state.robot_sender(robot_id).await.is_some();
    let mission_snapshot = if let Some(mut mission) = state.mission(robot_id).await {
        mission.update_robot_position(&runtime_state, robot_connected);
        let snapshot = mission.snapshot();
        state.set_mission(robot_id, mission).await;
        Some(snapshot)
    } else {
        None
    };

    Ok((runtime_state, mission_snapshot))
}

pub async fn current_instruction_for_robot(
    state: &AppState,
    robot_id: Uuid,
) -> Option<MissionInstruction> {
    let robot_connected = state.robot_sender(robot_id).await.is_some();
    let Some(mut mission) = state.mission(robot_id).await else {
        return None;
    };

    mission.refresh_status(robot_connected);
    let instruction = mission.instruction();
    state.set_mission(robot_id, mission).await;

    Some(instruction)
}

pub async fn handle_robot_progress(
    state: &AppState,
    robot_id: Uuid,
    report: RobotMissionProgressReport,
) -> Result<MissionSnapshot, AppError> {
    let mut mission = state
        .mission(robot_id)
        .await
        .ok_or_else(|| AppError::not_found("robot does not have an active mission"))?;
    let robot_connected = state.robot_sender(robot_id).await.is_some();

    mission.apply_progress_report(report, robot_connected)?;
    let snapshot = mission.snapshot();
    state.set_mission(robot_id, mission).await;

    Ok(snapshot)
}
