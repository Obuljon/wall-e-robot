use redis::{Client, aio::ConnectionManager};

use crate::{config::Config, error::AppError};

pub async fn connect_redis(config: &Config) -> Result<ConnectionManager, AppError> {
    let client = Client::open(config.redis_url.as_str())
        .map_err(|error| AppError::internal(format!("invalid REDIS_URL value: {error}")))?;

    client
        .get_connection_manager()
        .await
        .map_err(AppError::from)
}
