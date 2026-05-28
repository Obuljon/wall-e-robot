use std::net::SocketAddr;

use axum::{
    extract::{
        ConnectInfo, State,
        ws::{Message, WebSocket, WebSocketUpgrade},
    },
    response::Response,
};
use chrono::Utc;
use futures::{SinkExt, StreamExt};
use serde::Deserialize;
use serde_json::{Value, json};
use tokio::sync::mpsc;
use uuid::Uuid;

use crate::{
    handlers::command::{
        authenticate_robot, forward_lidar_scan, forward_snapshot, forward_terrain_map,
        mark_robot_offline, mark_robot_online, update_robot_status,
    },
    mission::{
        RobotMissionProgressReport, current_instruction_for_robot, handle_location_update,
        handle_robot_progress, robot_state::RobotLocationUpdate,
    },
    models::vision::{DetectedObject, LidarScanPayload, TerrainMapPayload},
    state::AppState,
    websocket::events::{broadcast_mission_update, broadcast_robot_location},
};

#[derive(Debug, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
enum RobotIncomingMessage {
    RobotConnect {
        robot_name: String,
        secret_key: String,
        camera_count: Option<u8>,
    },
    Status {
        battery: Option<i32>,
        cpu_temp: Option<f32>,
        camera_count: Option<u8>,
    },
    Snapshot {
        cam_index: u8,
        data: String,
        timestamp: String,
        objects: Option<Vec<DetectedObject>>,
    },
    TerrainMap {
        #[serde(flatten)]
        payload: TerrainMapPayload,
    },
    LidarScan {
        #[serde(flatten)]
        payload: LidarScanPayload,
    },
    LocationUpdate {
        latitude: f64,
        longitude: f64,
        heading: Option<f64>,
        speed: Option<f64>,
        battery: Option<i32>,
        timestamp: chrono::DateTime<Utc>,
    },
    InstructionRequest,
    MissionProgress {
        mission_id: Uuid,
        event: crate::mission::RobotMissionEventType,
        waypoint_index: Option<usize>,
        cell: Option<crate::mission::grid::GridCoordinate>,
        reason: Option<String>,
    },
    Ping,
}

pub async fn handler(
    websocket: WebSocketUpgrade,
    State(state): State<AppState>,
    ConnectInfo(address): ConnectInfo<SocketAddr>,
) -> Response {
    websocket.on_upgrade(move |socket| handle_socket(state, socket, address))
}

async fn handle_socket(state: AppState, mut socket: WebSocket, address: SocketAddr) {
    let Some(Ok(Message::Text(first_message))) = socket.recv().await else {
        return;
    };

    let Ok(RobotIncomingMessage::RobotConnect {
        robot_name,
        secret_key,
        camera_count,
    }) = serde_json::from_str::<RobotIncomingMessage>(&first_message)
    else {
        let _ = socket
            .send(Message::Text(
                json!({
                    "type": "error",
                    "message": "first message must be robot_connect",
                })
                .to_string()
                .into(),
            ))
            .await;
        let _ = socket.close().await;
        return;
    };

    let robot = match authenticate_robot(&state, &robot_name, &secret_key).await {
        Ok(robot) => robot,
        Err(error) => {
            let _ = socket
                .send(Message::Text(
                    json!({
                        "type": "error",
                        "message": error.to_string(),
                    })
                    .to_string()
                    .into(),
                ))
                .await;
            let _ = socket.close().await;
            return;
        }
    };

    let (sender, mut receiver) = socket.split();
    let (tx, mut rx) = mpsc::unbounded_channel::<Value>();

    state.register_robot(robot.id, tx.clone()).await;

    if let Err(error) =
        mark_robot_online(&state, &robot, Some(address.ip().to_string()), camera_count).await
    {
        tracing::error!(robot_id = %robot.id, %error, "failed to mark robot online");
    }

    let _ = tx.send(json!({
        "type": "robot_connected",
        "robot_id": robot.id,
        "name": robot.name,
    }));

    let _ = current_instruction_for_robot(&state, robot.id).await;

    if let Some(mission) = state.mission_snapshot(robot.id).await {
        let _ = tx.send(json!({
            "type": "mission_assigned",
            "mission": mission,
        }));
    }

    let writer = tokio::spawn(async move {
        let mut sender = sender;
        while let Some(payload) = rx.recv().await {
            if sender
                .send(Message::Text(payload.to_string().into()))
                .await
                .is_err()
            {
                break;
            }
        }
    });

    while let Some(result) = receiver.next().await {
        let message = match result {
            Ok(message) => message,
            Err(error) => {
                tracing::warn!(robot_id = %robot.id, %error, "robot websocket read error");
                break;
            }
        };

        match message {
            Message::Text(text) => match serde_json::from_str::<RobotIncomingMessage>(&text) {
                Ok(RobotIncomingMessage::Status {
                    battery,
                    cpu_temp,
                    camera_count,
                }) => {
                    if let Err(error) =
                        update_robot_status(&state, robot.id, battery, cpu_temp, camera_count).await
                    {
                        tracing::error!(robot_id = %robot.id, %error, "failed to update status");
                    }
                }
                Ok(RobotIncomingMessage::Snapshot {
                    cam_index,
                    data,
                    timestamp,
                    objects,
                }) => {
                    forward_snapshot(&state, robot.id, cam_index, data, timestamp, objects).await;
                }
                Ok(RobotIncomingMessage::TerrainMap { payload }) => {
                    forward_terrain_map(&state, robot.id, payload).await;
                }
                Ok(RobotIncomingMessage::LidarScan { payload }) => {
                    forward_lidar_scan(&state, robot.id, payload).await;
                }
                Ok(RobotIncomingMessage::LocationUpdate {
                    latitude,
                    longitude,
                    heading,
                    speed,
                    battery,
                    timestamp,
                }) => {
                    match handle_location_update(
                        &state,
                        robot.id,
                        RobotLocationUpdate {
                            latitude,
                            longitude,
                            heading,
                            speed,
                            battery,
                            timestamp,
                        },
                    )
                    .await
                    {
                        Ok((runtime_state, mission)) => {
                            broadcast_robot_location(&state, &runtime_state).await;
                            if let Some(mission) = mission {
                                broadcast_mission_update(&state, &mission).await;
                            }
                        }
                        Err(error) => {
                            let _ = tx.send(json!({
                                "type": "error",
                                "message": error.to_string(),
                            }));
                        }
                    }
                }
                Ok(RobotIncomingMessage::InstructionRequest) => {
                    match current_instruction_for_robot(&state, robot.id).await {
                        Some(instruction) => {
                            let _ = tx.send(json!({
                                "type": "mission_instruction",
                                "instruction": instruction,
                            }));
                        }
                        None => {
                            let _ = tx.send(json!({
                                "type": "mission_idle",
                            }));
                        }
                    }
                }
                Ok(RobotIncomingMessage::MissionProgress {
                    mission_id,
                    event,
                    waypoint_index,
                    cell,
                    reason,
                }) => {
                    match handle_robot_progress(
                        &state,
                        robot.id,
                        RobotMissionProgressReport {
                            mission_id,
                            event,
                            waypoint_index,
                            cell,
                            reason,
                        },
                    )
                    .await
                    {
                        Ok(mission) => {
                            broadcast_mission_update(&state, &mission).await;

                            match current_instruction_for_robot(&state, robot.id).await {
                                Some(instruction) => {
                                    let _ = tx.send(json!({
                                        "type": "mission_instruction",
                                        "instruction": instruction,
                                    }));
                                }
                                None => {
                                    let _ = tx.send(json!({
                                        "type": "mission_idle",
                                    }));
                                }
                            }
                        }
                        Err(error) => {
                            let _ = tx.send(json!({
                                "type": "error",
                                "message": error.to_string(),
                            }));
                        }
                    }
                }
                Ok(RobotIncomingMessage::Ping) => {
                    let _ = tx.send(json!({ "type": "pong" }));
                }
                Ok(RobotIncomingMessage::RobotConnect { .. }) => {
                    let _ = tx.send(json!({
                        "type": "error",
                        "message": "robot_connect is only allowed as the first message",
                    }));
                }
                Err(error) => {
                    let _ = tx.send(json!({
                        "type": "error",
                        "message": format!("invalid payload: {error}"),
                    }));
                }
            },
            Message::Close(_) => break,
            Message::Ping(_) | Message::Pong(_) | Message::Binary(_) => {}
        }
    }

    state.unregister_robot(robot.id).await;

    if let Some(mut mission) = state.mission(robot.id).await {
        if !matches!(
            mission.status,
            crate::mission::MissionStatus::Completed | crate::mission::MissionStatus::Failed
        ) {
            mission.status = crate::mission::MissionStatus::Pending;
            mission.updated_at = chrono::Utc::now();
            let snapshot = mission.snapshot();
            state.set_mission(robot.id, mission).await;
            broadcast_mission_update(&state, &snapshot).await;
        }
    }

    if let Err(error) = mark_robot_offline(&state, robot.id).await {
        tracing::error!(robot_id = %robot.id, %error, "failed to mark robot offline");
    }

    writer.abort();
}
