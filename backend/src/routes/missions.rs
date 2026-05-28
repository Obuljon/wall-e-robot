use axum::{
    Router,
    middleware::from_fn_with_state,
    routing::{get, post},
};

use crate::{handlers::mission, middleware::auth::require_auth, state::AppState};

pub fn router(state: AppState) -> Router<AppState> {
    Router::new()
        .route("/", post(mission::create_mission))
        .route("/robot/{robot_id}", get(mission::get_robot_mission))
        .route_layer(from_fn_with_state(state, require_auth))
}
