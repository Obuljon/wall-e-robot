use axum::{
    Extension, Json,
    extract::{Path, State},
};
use serde::{Deserialize, Serialize};
use uuid::Uuid;

use crate::{
    error::AppError,
    middleware::auth::AdminIdentity,
    models::{
        robot::{RobotProvisioning, RobotRecord, RobotSummary},
        session::ControlSession,
    },
    state::AppState,
};

#[derive(Debug, Deserialize)]
pub struct CreateRobotRequest {
    pub name: String,
    pub secret_key: Option<String>,
}

#[derive(Debug, Serialize)]
pub struct RobotDetailsResponse {
    #[serde(flatten)]
    pub robot: RobotSummary,
}

pub async fn list_robots(
    State(state): State<AppState>,
) -> Result<Json<Vec<RobotSummary>>, AppError> {
    let robots = sqlx::query_as::<_, RobotRecord>(
        r#"
        SELECT id, name, secret_key, status, battery, ip_address, last_seen, created_at
        FROM robots
        ORDER BY created_at ASC
        "#,
    )
    .fetch_all(&state.db)
    .await?;

    let claims = state.claims.read().await;
    let camera_counts = state.robot_camera_counts.read().await;
    let runtime_states = state.robot_runtime_states.read().await;
    let robots = robots
        .into_iter()
        .map(|robot| {
            let claimed_by = claims.get(&robot.id).copied();
            let camera_count = camera_counts.get(&robot.id).copied();
            let location = runtime_states.get(&robot.id).cloned();
            RobotSummary::from_record(robot, claimed_by, camera_count, location)
        })
        .collect();

    Ok(Json(robots))
}

pub async fn get_robot(
    State(state): State<AppState>,
    Path(robot_id): Path<Uuid>,
) -> Result<Json<RobotDetailsResponse>, AppError> {
    let robot = sqlx::query_as::<_, RobotRecord>(
        r#"
        SELECT id, name, secret_key, status, battery, ip_address, last_seen, created_at
        FROM robots
        WHERE id = $1
        "#,
    )
    .bind(robot_id)
    .fetch_optional(&state.db)
    .await?
    .ok_or_else(|| AppError::not_found("robot not found"))?;

    let claimed_by = state.claims.read().await.get(&robot_id).copied();
    let camera_count = state
        .robot_camera_counts
        .read()
        .await
        .get(&robot_id)
        .copied();
    let location = state.robot_runtime_state(robot_id).await;

    Ok(Json(RobotDetailsResponse {
        robot: RobotSummary::from_record(robot, claimed_by, camera_count, location),
    }))
}

pub async fn create_robot(
    State(state): State<AppState>,
    Extension(admin): Extension<AdminIdentity>,
    Json(payload): Json<CreateRobotRequest>,
) -> Result<Json<RobotProvisioning>, AppError> {
    ensure_superadmin(&admin)?;

    let name = payload.name.trim();
    if name.is_empty() {
        return Err(AppError::bad_request("robot name cannot be empty"));
    }

    let secret_key = payload
        .secret_key
        .unwrap_or_else(|| Uuid::new_v4().simple().to_string());

    let robot = sqlx::query_as::<_, RobotRecord>(
        r#"
        INSERT INTO robots (id, name, secret_key)
        VALUES ($1, $2, $3)
        RETURNING id, name, secret_key, status, battery, ip_address, last_seen, created_at
        "#,
    )
    .bind(Uuid::new_v4())
    .bind(name)
    .bind(secret_key)
    .fetch_one(&state.db)
    .await?;

    Ok(Json(robot.into()))
}

pub async fn delete_robot(
    State(state): State<AppState>,
    Extension(admin): Extension<AdminIdentity>,
    Path(robot_id): Path<Uuid>,
) -> Result<Json<serde_json::Value>, AppError> {
    ensure_superadmin(&admin)?;

    let result = sqlx::query("DELETE FROM robots WHERE id = $1")
        .bind(robot_id)
        .execute(&state.db)
        .await?;

    if result.rows_affected() == 0 {
        return Err(AppError::not_found("robot not found"));
    }

    state.robot_connections.write().await.remove(&robot_id);
    state.claims.write().await.remove(&robot_id);
    state.camera_sessions.write().await.remove(&robot_id);
    state.robot_runtime_states.write().await.remove(&robot_id);
    state.missions.write().await.remove(&robot_id);

    Ok(Json(serde_json::json!({
        "message": "robot deleted",
        "robot_id": robot_id,
    })))
}

pub async fn list_sessions(
    State(state): State<AppState>,
    Path(robot_id): Path<Uuid>,
) -> Result<Json<Vec<ControlSession>>, AppError> {
    let sessions = sqlx::query_as::<_, ControlSession>(
        r#"
        SELECT
            control_sessions.id,
            control_sessions.robot_id,
            control_sessions.admin_id,
            admins.username AS admin_username,
            control_sessions.started_at,
            control_sessions.ended_at,
            control_sessions.is_active
        FROM control_sessions
        JOIN admins ON admins.id = control_sessions.admin_id
        WHERE control_sessions.robot_id = $1
        ORDER BY control_sessions.started_at DESC
        "#,
    )
    .bind(robot_id)
    .fetch_all(&state.db)
    .await?;

    Ok(Json(sessions))
}

fn ensure_superadmin(admin: &AdminIdentity) -> Result<(), AppError> {
    if admin.role != "superadmin" {
        return Err(AppError::forbidden("superadmin role is required"));
    }

    Ok(())
}
