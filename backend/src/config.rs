use std::{
    env,
    net::{IpAddr, SocketAddr},
};

use crate::error::AppError;

#[derive(Clone, Debug)]
pub struct Config {
    pub database_url: String,
    pub database_schema: String,
    pub redis_url: String,
    pub jwt_secret: String,
    pub jwt_expires_in: i64,
    pub server_host: String,
    pub server_port: u16,
    pub cors_origins: Vec<String>,
    pub bootstrap_admin_username: String,
    pub bootstrap_admin_password: String,
    pub camera_stream_fps: i32,
    pub camera_stream_width: i32,
    pub camera_stream_height: i32,
}

impl Config {
    pub fn from_env() -> Result<Self, AppError> {
        let postgres_user = env::var("POSTGRES_USER").unwrap_or_else(|_| "obiljon".to_string());
        let postgres_password =
            env::var("POSTGRES_PASSWORD").unwrap_or_else(|_| "obiljon".to_string());
        let postgres_host = env::var("POSTGRES_HOST").unwrap_or_else(|_| "127.0.0.1".to_string());
        let postgres_port = env::var("POSTGRES_PORT").unwrap_or_else(|_| "5432".to_string());
        let postgres_db = env::var("POSTGRES_DB").unwrap_or_else(|_| "wallee".to_string());
        let database_schema = env::var("POSTGRES_SCHEMA").unwrap_or_else(|_| "wall_e".to_string());

        let database_url = env::var("DATABASE_URL").unwrap_or_else(|_| {
            format!(
                "postgresql://{postgres_user}:{postgres_password}@{postgres_host}:{postgres_port}/{postgres_db}"
            )
        });

        let redis_url =
            env::var("REDIS_URL").unwrap_or_else(|_| "redis://127.0.0.1:6379".to_string());
        let jwt_secret = env::var("JWT_SECRET")
            .unwrap_or_else(|_| "wall-e-local-development-secret".to_string());
        let jwt_expires_in = env::var("JWT_EXPIRES_IN")
            .unwrap_or_else(|_| "86400".to_string())
            .parse::<i64>()
            .map_err(|error| {
                AppError::bad_request(format!("invalid JWT_EXPIRES_IN value: {error}"))
            })?;
        let server_host = env::var("SERVER_HOST").unwrap_or_else(|_| "0.0.0.0".to_string());
        let server_port = env::var("SERVER_PORT")
            .unwrap_or_else(|_| "8080".to_string())
            .parse::<u16>()
            .map_err(|error| {
                AppError::bad_request(format!("invalid SERVER_PORT value: {error}"))
            })?;
        let cors_origins = parse_cors_origins();
        let bootstrap_admin_username =
            env::var("ADMIN_USERNAME").unwrap_or_else(|_| "admin".to_string());
        let bootstrap_admin_password =
            env::var("ADMIN_PASSWORD").unwrap_or_else(|_| "admin123".to_string());
        let camera_stream_fps = env::var("CAMERA_STREAM_FPS")
            .unwrap_or_else(|_| "6".to_string())
            .parse::<i32>()
            .map_err(|error| {
                AppError::bad_request(format!("invalid CAMERA_STREAM_FPS value: {error}"))
            })?;
        let camera_stream_width = env::var("CAMERA_STREAM_WIDTH")
            .unwrap_or_else(|_| "480".to_string())
            .parse::<i32>()
            .map_err(|error| {
                AppError::bad_request(format!("invalid CAMERA_STREAM_WIDTH value: {error}"))
            })?;
        let camera_stream_height = env::var("CAMERA_STREAM_HEIGHT")
            .unwrap_or_else(|_| "270".to_string())
            .parse::<i32>()
            .map_err(|error| {
                AppError::bad_request(format!("invalid CAMERA_STREAM_HEIGHT value: {error}"))
            })?;

        validate_identifier(&database_schema)?;
        validate_positive_i32(camera_stream_fps, "CAMERA_STREAM_FPS")?;
        validate_positive_i32(camera_stream_width, "CAMERA_STREAM_WIDTH")?;
        validate_positive_i32(camera_stream_height, "CAMERA_STREAM_HEIGHT")?;

        Ok(Self {
            database_url,
            database_schema,
            redis_url,
            jwt_secret,
            jwt_expires_in,
            server_host,
            server_port,
            cors_origins,
            bootstrap_admin_username,
            bootstrap_admin_password,
            camera_stream_fps,
            camera_stream_width,
            camera_stream_height,
        })
    }

    pub fn socket_addr(&self) -> Result<SocketAddr, AppError> {
        let host = self.server_host.parse::<IpAddr>().map_err(|error| {
            AppError::bad_request(format!("invalid SERVER_HOST value: {error}"))
        })?;

        Ok(SocketAddr::new(host, self.server_port))
    }
}

fn parse_cors_origins() -> Vec<String> {
    let configured = env::var("CORS_ORIGINS")
        .ok()
        .or_else(|| env::var("CORS_ORIGIN").ok())
        .unwrap_or_else(|| "*".to_string());

    let origins = configured
        .split(',')
        .map(str::trim)
        .filter(|value| !value.is_empty())
        .map(ToOwned::to_owned)
        .collect::<Vec<_>>();

    if origins.is_empty() {
        vec!["*".to_string()]
    } else {
        origins
    }
}

fn validate_identifier(value: &str) -> Result<(), AppError> {
    let is_valid = !value.is_empty()
        && value
            .chars()
            .all(|character| character.is_ascii_alphanumeric() || character == '_');

    if is_valid {
        Ok(())
    } else {
        Err(AppError::bad_request(
            "POSTGRES_SCHEMA must contain only ascii letters, numbers, or underscores",
        ))
    }
}

fn validate_positive_i32(value: i32, name: &str) -> Result<(), AppError> {
    if value > 0 {
        Ok(())
    } else {
        Err(AppError::bad_request(format!(
            "{name} must be greater than zero"
        )))
    }
}
