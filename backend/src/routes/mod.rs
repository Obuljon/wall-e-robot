pub mod auth;
pub mod missions;
pub mod robots;
pub mod ws;

use axum::{Json, Router, routing::get};
use serde_json::json;

use crate::state::AppState;

pub fn router(state: AppState) -> Router<AppState> {
    Router::new()
        .route("/health", get(health))
        .nest("/api/auth", auth::router(state.clone()))
        .nest("/api/missions", missions::router(state.clone()))
        .nest("/api/robots", robots::router(state))
        .route("/ws/robot", get(ws::robot_ws::handler))
        .route("/ws/admin", get(ws::admin_ws::handler))
}

async fn health() -> Json<serde_json::Value> {
    Json(json!({
        "status": "ok",
        "service": "wall-e-backend",
    }))
}
