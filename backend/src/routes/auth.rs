use axum::{
    Router,
    middleware::from_fn_with_state,
    routing::{get, post},
};

use crate::{handlers::auth, middleware::auth::require_auth, state::AppState};

pub fn router(state: AppState) -> Router<AppState> {
    Router::new()
        .route("/login", post(auth::login))
        .route(
            "/logout",
            post(auth::logout).route_layer(from_fn_with_state(state.clone(), require_auth)),
        )
        .route(
            "/me",
            get(auth::me).route_layer(from_fn_with_state(state, require_auth)),
        )
}
