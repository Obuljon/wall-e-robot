mod config;
mod db;
mod error;
mod handlers;
mod middleware;
mod mission;
mod models;
mod redis;
mod routes;
mod state;
mod websocket;

use std::net::SocketAddr;

use tokio::net::TcpListener;
use tower_http::trace::TraceLayer;
use tracing_subscriber::EnvFilter;

use crate::{
    config::Config,
    db::{connect_database, run_migrations},
    error::AppError,
    handlers::auth::ensure_bootstrap_admin,
    redis::connect_redis,
    routes::router,
    state::AppState,
};

#[tokio::main]
async fn main() -> Result<(), AppError> {
    dotenvy::from_filename(".env").ok();
    dotenvy::from_filename("../.env").ok();

    tracing_subscriber::fmt()
        .with_env_filter(
            EnvFilter::try_from_default_env()
                .unwrap_or_else(|_| EnvFilter::new("backend=debug,tower_http=info")),
        )
        .init();

    let config = Config::from_env()?;
    let database = connect_database(&config).await?;
    run_migrations(&database).await?;
    let redis = connect_redis(&config).await?;

    let state = AppState::new(config.clone(), database, redis);
    ensure_bootstrap_admin(&state).await?;

    let app = router(state.clone())
        .layer(middleware::cors::cors_layer(&config))
        .layer(TraceLayer::new_for_http())
        .with_state(state);

    let address = config.socket_addr()?;
    let listener = TcpListener::bind(address)
        .await
        .map_err(|error| AppError::internal(format!("could not bind to {address}: {error}")))?;

    tracing::info!("wall-e backend listening on http://{address}");

    axum::serve(
        listener,
        app.into_make_service_with_connect_info::<SocketAddr>(),
    )
    .await
    .map_err(|error| AppError::internal(format!("server exited unexpectedly: {error}")))?;

    Ok(())
}
