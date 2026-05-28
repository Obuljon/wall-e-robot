use serde_json::json;
use uuid::Uuid;

use crate::{
    error::AppError,
    mission::{MissionSnapshot, robot_state::RobotRuntimeState},
    state::AppState,
};

pub async fn broadcast_robot_location(state: &AppState, runtime_state: &RobotRuntimeState) {
    state
        .broadcast_admin_payload(json!({
            "type": "robot_location",
            "state": runtime_state,
        }))
        .await;
}

pub async fn broadcast_mission_update(state: &AppState, mission: &MissionSnapshot) {
    state
        .broadcast_admin_payload(json!({
            "type": "mission_updated",
            "mission": mission,
        }))
        .await;
}

pub async fn send_robot_mission_assigned(
    state: &AppState,
    robot_id: Uuid,
    mission: &MissionSnapshot,
) -> Result<(), AppError> {
    state
        .send_robot_payload(
            robot_id,
            json!({
                "type": "mission_assigned",
                "mission": mission,
            }),
        )
        .await
}
