use chrono::Utc;
use redis::AsyncCommands;
use serde_json::{Value, json};
use uuid::Uuid;

use crate::{
    error::AppError,
    middleware::auth::AdminIdentity,
    models::{
        robot::RobotRecord,
        vision::{DetectedObject, LidarScanPayload, TerrainMapPayload},
    },
    state::AppState,
};

const CAMERA_STREAM_MAX_COUNT: i32 = 6;

pub async fn authenticate_robot(
    state: &AppState,
    robot_name: &str,
    secret_key: &str,
) -> Result<RobotRecord, AppError> {
    sqlx::query_as::<_, RobotRecord>(
        r#"
        SELECT id, name, secret_key, status, battery, ip_address, last_seen, created_at
        FROM robots
        WHERE name = $1 AND secret_key = $2
        "#,
    )
    .bind(robot_name)
    .bind(secret_key)
    .fetch_optional(&state.db)
    .await?
    .ok_or_else(|| AppError::unauthorized("robot credentials are invalid"))
}

pub async fn mark_robot_online(
    state: &AppState,
    robot: &RobotRecord,
    ip_address: Option<String>,
    camera_count: Option<u8>,
) -> Result<(), AppError> {
    let effective_camera_count =
        normalize_camera_count(camera_count).or(state.robot_camera_count(robot.id).await);
    if let Some(camera_count) = effective_camera_count {
        state.set_robot_camera_count(robot.id, camera_count).await;
    }

    let now = Utc::now();
    sqlx::query(
        r#"
        UPDATE robots
        SET status = 'online', ip_address = $2, last_seen = $3
        WHERE id = $1
        "#,
    )
    .bind(robot.id)
    .bind(&ip_address)
    .bind(now)
    .execute(&state.db)
    .await?;

    cache_robot_state(
        state,
        robot.id,
        "online",
        Some(robot.battery),
        ip_address.clone(),
        Some(now),
    )
    .await?;

    broadcast_to_admins(
        state,
        json!({
            "type": "robot_status",
            "robot_id": robot.id,
            "name": robot.name,
            "status": "online",
            "battery": robot.battery,
            "ip_address": ip_address,
            "last_seen": now.to_rfc3339(),
            "camera_count": effective_camera_count,
        }),
    )
    .await;

    Ok(())
}

pub async fn mark_robot_offline(state: &AppState, robot_id: Uuid) -> Result<(), AppError> {
    force_stop_camera_stream(state, robot_id, "robot_offline").await;
    let camera_count = state.robot_camera_count(robot_id).await;

    let now = Utc::now();
    sqlx::query(
        r#"
        UPDATE robots
        SET status = 'offline', last_seen = $2
        WHERE id = $1
        "#,
    )
    .bind(robot_id)
    .bind(now)
    .execute(&state.db)
    .await?;

    cache_robot_state(state, robot_id, "offline", None, None, Some(now)).await?;
    broadcast_to_admins(
        state,
        json!({
            "type": "robot_status",
            "robot_id": robot_id,
            "status": "offline",
            "last_seen": now.to_rfc3339(),
            "camera_count": camera_count,
        }),
    )
    .await;

    Ok(())
}

pub async fn update_robot_status(
    state: &AppState,
    robot_id: Uuid,
    battery: Option<i32>,
    cpu_temp: Option<f32>,
    camera_count: Option<u8>,
) -> Result<(), AppError> {
    let effective_camera_count =
        normalize_camera_count(camera_count).or(state.robot_camera_count(robot_id).await);
    if let Some(camera_count) = effective_camera_count {
        state.set_robot_camera_count(robot_id, camera_count).await;
    }

    let now = Utc::now();
    sqlx::query(
        r#"
        UPDATE robots
        SET status = 'online',
            battery = COALESCE($2, battery),
            last_seen = $3
        WHERE id = $1
        "#,
    )
    .bind(robot_id)
    .bind(battery)
    .bind(now)
    .execute(&state.db)
    .await?;

    cache_robot_state(state, robot_id, "online", battery, None, Some(now)).await?;
    if let Some(cpu_temp) = cpu_temp {
        let mut redis = state.redis.clone();
        let _: () = redis
            .hset(format!("robot:{robot_id}"), "cpu_temp", cpu_temp)
            .await?;
    }

    broadcast_to_admins(
        state,
        json!({
            "type": "robot_status",
            "robot_id": robot_id,
            "status": "online",
            "battery": battery,
            "cpu_temp": cpu_temp,
            "last_seen": now.to_rfc3339(),
            "camera_count": effective_camera_count,
        }),
    )
    .await;

    Ok(())
}

pub async fn forward_snapshot(
    state: &AppState,
    robot_id: Uuid,
    cam_index: u8,
    data: String,
    timestamp: String,
    objects: Option<Vec<DetectedObject>>,
) {
    if cam_index >= CAMERA_STREAM_MAX_COUNT as u8 {
        return;
    }

    let Some(admin_id) = state.camera_viewer(robot_id).await else {
        return;
    };

    if push_to_admin(
        state,
        admin_id,
        json!({
            "type": "snapshot",
            "robot_id": robot_id,
            "cam_index": cam_index,
            "data": data,
            "timestamp": timestamp,
            "objects": objects,
        }),
    )
    .await
    .is_err()
    {
        let _ = state.clear_camera_viewer(robot_id).await;
    }
}

pub async fn forward_terrain_map(state: &AppState, robot_id: Uuid, terrain_map: TerrainMapPayload) {
    let Some(admin_id) = state.camera_viewer(robot_id).await else {
        return;
    };

    if push_to_admin(
        state,
        admin_id,
        json!({
            "type": "terrain_map",
            "robot_id": robot_id,
            "timestamp": terrain_map.timestamp,
            "radius_m": terrain_map.radius_m,
            "cell_size_m": terrain_map.cell_size_m,
            "width_cells": terrain_map.width_cells,
            "height_cells": terrain_map.height_cells,
            "origin": terrain_map.origin,
            "cells": terrain_map.cells,
            "summary": terrain_map.summary,
            "preview": terrain_map.preview,
        }),
    )
    .await
    .is_err()
    {
        let _ = state.clear_camera_viewer(robot_id).await;
    }
}

pub async fn forward_lidar_scan(state: &AppState, robot_id: Uuid, lidar_scan: LidarScanPayload) {
    state
        .set_robot_lidar_scan(robot_id, lidar_scan.clone())
        .await;

    broadcast_to_admins(
        state,
        json!({
            "type": "lidar_scan",
            "robot_id": robot_id,
            "scan_topic": lidar_scan.scan_topic,
            "frame_id": lidar_scan.frame_id,
            "timestamp": lidar_scan.timestamp,
            "min_distance_m": lidar_scan.min_distance_m,
            "max_distance_m": lidar_scan.max_distance_m,
            "range_min_m": lidar_scan.range_min_m,
            "range_max_m": lidar_scan.range_max_m,
            "reading_count": lidar_scan.reading_count,
            "obstacle_count": lidar_scan.obstacle_count,
            "obstacle_ratio": lidar_scan.obstacle_ratio,
            "nearest_obstacle_distance_m": lidar_scan.nearest_obstacle_distance_m,
            "nearest_obstacle_angle": lidar_scan.nearest_obstacle_angle,
            "readings": lidar_scan.readings,
        }),
    )
    .await;
}

pub async fn claim_robot(
    state: &AppState,
    robot_id: Uuid,
    admin: &AdminIdentity,
) -> Result<(), AppError> {
    let robot_exists = sqlx::query_scalar::<_, bool>(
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

    if !robot_exists {
        return Err(AppError::not_found("robot not found"));
    }

    {
        let mut claims = state.claims.write().await;
        if let Some(owner) = claims.get(&robot_id) {
            if owner != &admin.id {
                return Err(AppError::conflict(
                    "robot is already claimed by another admin",
                ));
            }

            return Ok(());
        }

        claims.insert(robot_id, admin.id);
    }

    if let Err(error) = sqlx::query(
        r#"
        UPDATE control_sessions
        SET ended_at = NOW(), is_active = FALSE
        WHERE robot_id = $1 AND is_active = TRUE
        "#,
    )
    .bind(robot_id)
    .execute(&state.db)
    .await
    {
        state.claims.write().await.remove(&robot_id);
        return Err(AppError::from(error));
    }

    if let Err(error) = sqlx::query(
        r#"
        INSERT INTO control_sessions (id, robot_id, admin_id)
        VALUES ($1, $2, $3)
        "#,
    )
    .bind(Uuid::new_v4())
    .bind(robot_id)
    .bind(admin.id)
    .execute(&state.db)
    .await
    {
        state.claims.write().await.remove(&robot_id);
        return Err(AppError::from(error));
    }

    broadcast_to_admins(
        state,
        json!({
            "type": "robot_claimed",
            "robot_id": robot_id,
            "admin_id": admin.id,
            "username": admin.username,
        }),
    )
    .await;

    Ok(())
}

pub async fn release_robot_claim(
    state: &AppState,
    robot_id: Uuid,
    admin: &AdminIdentity,
) -> Result<(), AppError> {
    let removed = {
        let mut claims = state.claims.write().await;
        match claims.get(&robot_id) {
            Some(owner) if owner == &admin.id => claims.remove(&robot_id).is_some(),
            Some(_) => {
                return Err(AppError::forbidden(
                    "only the admin who claimed the robot can release it",
                ));
            }
            None => false,
        }
    };

    if removed {
        force_stop_camera_stream(state, robot_id, "claim_released").await;

        sqlx::query(
            r#"
            UPDATE control_sessions
            SET ended_at = NOW(), is_active = FALSE
            WHERE robot_id = $1 AND admin_id = $2 AND is_active = TRUE
            "#,
        )
        .bind(robot_id)
        .bind(admin.id)
        .execute(&state.db)
        .await?;

        broadcast_to_admins(
            state,
            json!({
                "type": "robot_released",
                "robot_id": robot_id,
                "admin_id": admin.id,
            }),
        )
        .await;
    }

    Ok(())
}

pub async fn release_claims_for_admin(state: &AppState, admin_id: Uuid) -> Result<(), AppError> {
    let released_robot_ids = {
        let mut claims = state.claims.write().await;
        let robot_ids = claims
            .iter()
            .filter_map(|(robot_id, owner)| (*owner == admin_id).then_some(*robot_id))
            .collect::<Vec<_>>();

        for robot_id in &robot_ids {
            claims.remove(robot_id);
        }

        robot_ids
    };

    if released_robot_ids.is_empty() {
        return Ok(());
    }

    for robot_id in &released_robot_ids {
        force_stop_camera_stream(state, *robot_id, "admin_disconnected").await;
    }

    sqlx::query(
        r#"
        UPDATE control_sessions
        SET ended_at = NOW(), is_active = FALSE
        WHERE admin_id = $1 AND is_active = TRUE
        "#,
    )
    .bind(admin_id)
    .execute(&state.db)
    .await?;

    for robot_id in released_robot_ids {
        broadcast_to_admins(
            state,
            json!({
                "type": "robot_released",
                "robot_id": robot_id,
                "admin_id": admin_id,
            }),
        )
        .await;
    }

    Ok(())
}

pub async fn relay_command(
    state: &AppState,
    robot_id: Uuid,
    admin: &AdminIdentity,
    command: Value,
) -> Result<(), AppError> {
    ensure_robot_claimed_by(state, robot_id, admin.id).await?;
    send_robot_payload(state, robot_id, command.clone()).await?;
    log_robot_command(state, robot_id, admin.id, command).await?;

    Ok(())
}

pub async fn start_camera_stream(
    state: &AppState,
    robot_id: Uuid,
    admin: &AdminIdentity,
) -> Result<(), AppError> {
    ensure_robot_claimed_by(state, robot_id, admin.id).await?;
    ensure_robot_online(state, robot_id).await?;

    if let Some(previous_robot_id) = state.camera_robot_for_admin(admin.id).await {
        if previous_robot_id != robot_id {
            force_stop_camera_stream(state, previous_robot_id, "switched_robot").await;
        }
    }

    state.set_camera_viewer(robot_id, admin.id).await;
    let camera_count = state
        .robot_camera_count(robot_id)
        .await
        .map(i32::from)
        .unwrap_or(CAMERA_STREAM_MAX_COUNT)
        .clamp(1, CAMERA_STREAM_MAX_COUNT);

    let command = json!({
        "type": "command",
        "cmd": "camera_stream",
        "action": "start",
        "fps": state.config.camera_stream_fps,
        "width": state.config.camera_stream_width,
        "height": state.config.camera_stream_height,
        "camera_count": camera_count,
    });

    if let Err(error) = send_robot_payload(state, robot_id, command.clone()).await {
        let _ = state.clear_camera_viewer(robot_id).await;
        return Err(error);
    }

    if let Err(error) = log_robot_command(state, robot_id, admin.id, command).await {
        let _ = state.clear_camera_viewer(robot_id).await;
        return Err(error);
    }

    let _ = push_to_admin(
        state,
        admin.id,
        json!({
            "type": "camera_stream_started",
            "robot_id": robot_id,
        }),
    )
    .await;

    Ok(())
}

fn normalize_camera_count(camera_count: Option<u8>) -> Option<u8> {
    camera_count.map(|value| value.clamp(1, CAMERA_STREAM_MAX_COUNT as u8))
}

pub async fn stop_camera_stream(
    state: &AppState,
    robot_id: Uuid,
    admin: &AdminIdentity,
) -> Result<(), AppError> {
    match state.camera_viewer(robot_id).await {
        Some(owner_id) if owner_id != admin.id => {
            return Err(AppError::forbidden(
                "camera stream is active for another admin",
            ));
        }
        Some(_) => {
            force_stop_camera_stream(state, robot_id, "stopped").await;
            return Ok(());
        }
        None => {}
    }

    ensure_robot_claimed_by(state, robot_id, admin.id).await?;

    let command = json!({
        "type": "command",
        "cmd": "camera_stream",
        "action": "stop",
    });

    if send_robot_payload(state, robot_id, command.clone())
        .await
        .is_ok()
    {
        let _ = log_robot_command(state, robot_id, admin.id, command).await;
    }

    let _ = push_to_admin(
        state,
        admin.id,
        json!({
            "type": "camera_stream_stopped",
            "robot_id": robot_id,
            "reason": "stopped",
        }),
    )
    .await;

    Ok(())
}

pub async fn push_to_admin(
    state: &AppState,
    admin_id: Uuid,
    payload: Value,
) -> Result<(), AppError> {
    let sender = state
        .admin_sender(admin_id)
        .await
        .ok_or_else(|| AppError::not_found("admin socket is not connected"))?;

    sender
        .send(payload)
        .map_err(|_| AppError::internal("admin connection channel is closed"))
}

pub async fn broadcast_to_admins(state: &AppState, payload: Value) {
    let senders = state.admin_senders().await;
    let mut stale_admins = Vec::new();

    for (admin_id, sender) in senders {
        if sender.send(payload.clone()).is_err() {
            stale_admins.push(admin_id);
        }
    }

    if !stale_admins.is_empty() {
        let mut admin_connections = state.admin_connections.write().await;
        for admin_id in stale_admins {
            admin_connections.remove(&admin_id);
        }
    }
}

pub async fn force_stop_camera_stream(state: &AppState, robot_id: Uuid, reason: &str) {
    let Some(admin_id) = state.clear_camera_viewer(robot_id).await else {
        return;
    };

    let command = json!({
        "type": "command",
        "cmd": "camera_stream",
        "action": "stop",
    });

    let _ = send_robot_payload(state, robot_id, command).await;
    let _ = push_to_admin(
        state,
        admin_id,
        json!({
            "type": "camera_stream_stopped",
            "robot_id": robot_id,
            "reason": reason,
        }),
    )
    .await;
}

async fn ensure_robot_claimed_by(
    state: &AppState,
    robot_id: Uuid,
    admin_id: Uuid,
) -> Result<(), AppError> {
    let claims = state.claims.read().await;
    match claims.get(&robot_id) {
        Some(owner) if owner == &admin_id => Ok(()),
        Some(_) => Err(AppError::forbidden("robot is controlled by another admin")),
        None => Err(AppError::conflict(
            "robot must be claimed before sending commands",
        )),
    }
}

async fn ensure_robot_online(state: &AppState, robot_id: Uuid) -> Result<(), AppError> {
    let status = sqlx::query_scalar::<_, String>(
        r#"
        SELECT status
        FROM robots
        WHERE id = $1
        "#,
    )
    .bind(robot_id)
    .fetch_optional(&state.db)
    .await?
    .ok_or_else(|| AppError::not_found("robot not found"))?;

    if status != "online" {
        return Err(AppError::conflict(
            "robot must be online before starting a camera stream",
        ));
    }

    if state.robot_sender(robot_id).await.is_none() {
        return Err(AppError::conflict("robot is not connected"));
    }

    Ok(())
}

async fn send_robot_payload(
    state: &AppState,
    robot_id: Uuid,
    payload: Value,
) -> Result<(), AppError> {
    let sender = state
        .robot_sender(robot_id)
        .await
        .ok_or_else(|| AppError::conflict("robot is not connected"))?;

    sender
        .send(payload)
        .map_err(|_| AppError::internal("robot connection channel is closed"))
}

async fn log_robot_command(
    state: &AppState,
    robot_id: Uuid,
    admin_id: Uuid,
    command: Value,
) -> Result<(), AppError> {
    sqlx::query(
        r#"
        INSERT INTO command_logs (id, robot_id, admin_id, command)
        VALUES ($1, $2, $3, $4)
        "#,
    )
    .bind(Uuid::new_v4())
    .bind(robot_id)
    .bind(admin_id)
    .bind(sqlx::types::Json(command))
    .execute(&state.db)
    .await?;

    Ok(())
}

async fn cache_robot_state(
    state: &AppState,
    robot_id: Uuid,
    status: &str,
    battery: Option<i32>,
    ip_address: Option<String>,
    last_seen: Option<chrono::DateTime<Utc>>,
) -> Result<(), AppError> {
    let mut redis = state.redis.clone();
    let key = format!("robot:{robot_id}");

    let _: () = redis.hset(&key, "status", status).await?;

    if let Some(battery) = battery {
        let _: () = redis.hset(&key, "battery", battery).await?;
    }

    if let Some(ip_address) = ip_address {
        let _: () = redis.hset(&key, "ip_address", ip_address).await?;
    }

    if let Some(last_seen) = last_seen {
        let _: () = redis
            .hset(&key, "last_seen", last_seen.to_rfc3339())
            .await?;
    }

    Ok(())
}
