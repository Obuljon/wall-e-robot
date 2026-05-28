use super::{
    grid::{GeoPoint, GridCellStatus, GridCoordinate, MissionGrid, distance_meters},
    robot_state::RobotRuntimeState,
};

pub fn build_lawnmower_path(
    grid: &MissionGrid,
    robot_state: Option<&RobotRuntimeState>,
) -> Vec<GridCoordinate> {
    let mut path = Vec::new();

    for row in 0..grid.rows {
        let mut row_cells = (0..grid.cols)
            .filter_map(|col| {
                let coordinate = GridCoordinate { row, col };
                matches!(
                    grid.cell_status(&coordinate),
                    Some(GridCellStatus::Reachable)
                )
                .then_some(coordinate)
            })
            .collect::<Vec<_>>();

        if row % 2 == 1 {
            row_cells.reverse();
        }

        path.extend(row_cells);
    }

    if path.len() > 1 {
        if let Some(robot_state) = robot_state {
            let robot_point = GeoPoint {
                latitude: robot_state.latitude,
                longitude: robot_state.longitude,
            };

            let first_distance = grid
                .cell_center(&path[0])
                .map(|point| distance_meters(&robot_point, &point))
                .unwrap_or(f64::INFINITY);
            let last_distance = grid
                .cell_center(path.last().expect("path length checked above"))
                .map(|point| distance_meters(&robot_point, &point))
                .unwrap_or(f64::INFINITY);

            if last_distance < first_distance {
                path.reverse();
            }
        }
    }

    path
}
