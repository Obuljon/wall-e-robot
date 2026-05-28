use axum::{Router, middleware::from_fn_with_state, routing::get};

use crate::{handlers::robot, middleware::auth::require_auth, state::AppState};

pub fn router(state: AppState) -> Router<AppState> {
    Router::new()
        .route("/", get(robot::list_robots).post(robot::create_robot))
        .route("/{id}", get(robot::get_robot).delete(robot::delete_robot))
        .route("/{id}/sessions", get(robot::list_sessions))
        .route_layer(from_fn_with_state(state, require_auth))
}
