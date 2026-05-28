use axum::{
    extract::{
        State,
        ws::{Message, WebSocket, WebSocketUpgrade},
    },
    response::Response,
};
use futures::{SinkExt, StreamExt};
use serde::Deserialize;
use serde_json::{Value, json};
use tokio::sync::mpsc;
use uuid::Uuid;

use crate::{
    handlers::command::{
        broadcast_to_admins, claim_robot, push_to_admin, relay_command, release_claims_for_admin,
        release_robot_claim, start_camera_stream, stop_camera_stream,
    },
    middleware::auth::{AdminIdentity, decode_token},
    models::robot::{RobotRecord, RobotSummary},
    state::AppState,
};

#[derive(Debug, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
enum AdminIncomingMessage {
    AdminConnect {
        token: String,
    },
    ClaimRobot {
        robot_id: Uuid,
    },
    ReleaseRobot {
        robot_id: Uuid,
    },
    CameraStream {
        robot_id: Uuid,
        action: String,
    },
    Command {
        robot_id: Uuid,
        cmd: String,
        dir: Option<String>,
        speed: Option<i32>,
        cam_index: Option<u8>,
        all: Option<bool>,
        action: Option<String>,
    },
    Ping,
}

pub async fn handler(websocket: WebSocketUpgrade, State(state): State<AppState>) -> Response {
    websocket.on_upgrade(move |socket| handle_socket(state, socket))
}

async fn handle_socket(state: AppState, mut socket: WebSocket) {
    let Some(Ok(Message::Text(first_message))) = socket.recv().await else {
        return;
    };

    let admin = match authenticate_admin(&state, &first_message) {
        Ok(admin) => admin,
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

    state.register_admin(admin.id, tx.clone()).await;

    let initial_robots = match fetch_robot_summaries(&state).await {
        Ok(robots) => robots,
        Err(error) => {
            tracing::error!(admin_id = %admin.id, %error, "failed to load initial robot list");
            Vec::new()
        }
    };

    let _ = tx.send(json!({
        "type": "admin_connected",
        "admin": admin,
        "robots": initial_robots,
        "robot_states": state.robot_runtime_states().await,
        "missions": state.mission_snapshots().await,
    }));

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
                tracing::warn!(admin_id = %admin.id, %error, "admin websocket read error");
                break;
            }
        };

        match message {
            Message::Text(text) => match serde_json::from_str::<AdminIncomingMessage>(&text) {
                Ok(AdminIncomingMessage::ClaimRobot { robot_id }) => {
                    if let Err(error) = claim_robot(&state, robot_id, &admin).await {
                        let _ = push_to_admin(
                            &state,
                            admin.id,
                            json!({ "type": "error", "message": error.to_string() }),
                        )
                        .await;
                    }
                }
                Ok(AdminIncomingMessage::ReleaseRobot { robot_id }) => {
                    if let Err(error) = release_robot_claim(&state, robot_id, &admin).await {
                        let _ = push_to_admin(
                            &state,
                            admin.id,
                            json!({ "type": "error", "message": error.to_string() }),
                        )
                        .await;
                    }
                }
                Ok(AdminIncomingMessage::CameraStream { robot_id, action }) => {
                    let result = match action.as_str() {
                        "start" => start_camera_stream(&state, robot_id, &admin).await,
                        "stop" => stop_camera_stream(&state, robot_id, &admin).await,
                        _ => Err(crate::error::AppError::bad_request(
                            "camera_stream action must be start or stop",
                        )),
                    };

                    if let Err(error) = result {
                        let _ = push_to_admin(
                            &state,
                            admin.id,
                            json!({ "type": "error", "message": error.to_string() }),
                        )
                        .await;
                    }
                }
                Ok(AdminIncomingMessage::Command {
                    robot_id,
                    cmd,
                    dir,
                    speed,
                    cam_index,
                    all,
                    action,
                }) => {
                    let command = build_command_payload(cmd, dir, speed, cam_index, all, action);
                    match relay_command(&state, robot_id, &admin, command.clone()).await {
                        Ok(()) => {
                            let _ = push_to_admin(
                                &state,
                                admin.id,
                                json!({
                                    "type": "command_ack",
                                    "robot_id": robot_id,
                                    "command": command,
                                }),
                            )
                            .await;
                        }
                        Err(error) => {
                            let _ = push_to_admin(
                                &state,
                                admin.id,
                                json!({ "type": "error", "message": error.to_string() }),
                            )
                            .await;
                        }
                    }
                }
                Ok(AdminIncomingMessage::Ping) => {
                    let _ = push_to_admin(&state, admin.id, json!({ "type": "pong" })).await;
                }
                Ok(AdminIncomingMessage::AdminConnect { .. }) => {
                    let _ = push_to_admin(
                        &state,
                        admin.id,
                        json!({
                            "type": "error",
                            "message": "admin_connect is only allowed as the first message",
                        }),
                    )
                    .await;
                }
                Err(error) => {
                    let _ = push_to_admin(
                        &state,
                        admin.id,
                        json!({
                            "type": "error",
                            "message": format!("invalid payload: {error}"),
                        }),
                    )
                    .await;
                }
            },
            Message::Close(_) => break,
            Message::Ping(_) | Message::Pong(_) | Message::Binary(_) => {}
        }
    }

    state.unregister_admin(admin.id).await;
    if let Err(error) = release_claims_for_admin(&state, admin.id).await {
        tracing::error!(admin_id = %admin.id, %error, "failed to release admin claims");
    }

    let _ = broadcast_to_admins(
        &state,
        json!({
            "type": "admin_disconnected",
            "admin_id": admin.id,
        }),
    )
    .await;

    writer.abort();
}

fn authenticate_admin(
    state: &AppState,
    payload: &str,
) -> Result<AdminIdentity, crate::error::AppError> {
    let AdminIncomingMessage::AdminConnect { token } =
        serde_json::from_str::<AdminIncomingMessage>(payload).map_err(|error| {
            crate::error::AppError::unauthorized(format!("invalid admin handshake: {error}"))
        })?
    else {
        return Err(crate::error::AppError::unauthorized(
            "first message must be admin_connect",
        ));
    };

    decode_token(&state.config.jwt_secret, &token)
}

fn build_command_payload(
    cmd: String,
    dir: Option<String>,
    speed: Option<i32>,
    cam_index: Option<u8>,
    all: Option<bool>,
    action: Option<String>,
) -> Value {
    let mut payload = serde_json::Map::new();
    payload.insert("type".to_string(), Value::String("command".to_string()));
    payload.insert("cmd".to_string(), Value::String(cmd));

    if let Some(dir) = dir {
        payload.insert("dir".to_string(), Value::String(dir));
    }

    if let Some(speed) = speed {
        payload.insert("speed".to_string(), Value::Number(speed.into()));
    }

    if let Some(cam_index) = cam_index {
        payload.insert("cam_index".to_string(), Value::Number(cam_index.into()));
    }

    if let Some(all) = all {
        payload.insert("all".to_string(), Value::Bool(all));
    }

    if let Some(action) = action {
        payload.insert("action".to_string(), Value::String(action));
    }

    Value::Object(payload)
}

async fn fetch_robot_summaries(
    state: &AppState,
) -> Result<Vec<RobotSummary>, crate::error::AppError> {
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

    Ok(robots
        .into_iter()
        .map(|robot| {
            let claimed_by = claims.get(&robot.id).copied();
            let camera_count = camera_counts.get(&robot.id).copied();
            let location = runtime_states.get(&robot.id).cloned();
            RobotSummary::from_record(robot, claimed_by, camera_count, location)
        })
        .collect())
}
