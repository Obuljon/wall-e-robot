use axum::{
    Extension, Json,
    extract::{Path, State},
};
use serde::{Deserialize, Serialize};
use uuid::Uuid;

use crate::{
    error::AppError,
    middleware::auth::AdminIdentity,
    mission::{MissionSnapshot, create_mission as create_mission_state, grid::GeoJsonPolygon},
    state::AppState,
    websocket::events::{broadcast_mission_update, send_robot_mission_assigned},
};

#[derive(Debug, Deserialize)]
pub struct CreateMissionRequest {
    pub robot_id: Uuid,
    pub target_area_geojson: GeoJsonPolygon,
    pub grid_cell_size_meters: f64,
}

#[derive(Debug, Serialize)]
pub struct MissionResponse {
    pub mission: MissionSnapshot,
}

pub async fn create_mission(
    State(state): State<AppState>,
    Extension(admin): Extension<AdminIdentity>,
    Json(payload): Json<CreateMissionRequest>,
) -> Result<Json<MissionResponse>, AppError> {
    ensure_robot_exists(&state, payload.robot_id).await?;
    ensure_robot_claimed_by_admin(&state, payload.robot_id, admin.id).await?;

    let mission = create_mission_state(
        &state,
        payload.robot_id,
        payload.target_area_geojson,
        payload.grid_cell_size_meters,
    )
    .await?;

    broadcast_mission_update(&state, &mission).await;

    if state.robot_sender(payload.robot_id).await.is_some() {
        send_robot_mission_assigned(&state, payload.robot_id, &mission).await?;
    }

    Ok(Json(MissionResponse { mission }))
}

pub async fn get_robot_mission(
    State(state): State<AppState>,
    Path(robot_id): Path<Uuid>,
) -> Result<Json<MissionResponse>, AppError> {
    let mission = state
        .mission_snapshot(robot_id)
        .await
        .ok_or_else(|| AppError::not_found("robot does not have an active mission"))?;

    Ok(Json(MissionResponse { mission }))
}

async fn ensure_robot_exists(state: &AppState, robot_id: Uuid) -> Result<(), AppError> {
    let exists = sqlx::query_scalar::<_, bool>(
        r#"
        SELECT EXISTS (
            SELECT 1
            FROM robots
            WHERE id = $1
        )
        "#,
    )
    .bind(robot_id)
    .fetch_one(&state.db)
    .await?;

    if exists {
        Ok(())
    } else {
        Err(AppError::not_found("robot not found"))
    }
}

async fn ensure_robot_claimed_by_admin(
    state: &AppState,
    robot_id: Uuid,
    admin_id: Uuid,
) -> Result<(), AppError> {
    let claims = state.claims.read().await;
    match claims.get(&robot_id) {
        Some(owner) if owner == &admin_id => Ok(()),
        Some(_) => Err(AppError::forbidden("robot is claimed by another admin")),
        None => Err(AppError::conflict(
            "claim the robot before creating a mission",
        )),
    }
}
