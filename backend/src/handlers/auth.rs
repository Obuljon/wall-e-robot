use axum::{Extension, Json, extract::State};
use bcrypt::{DEFAULT_COST, hash, verify};
use serde::{Deserialize, Serialize};
use uuid::Uuid;

use crate::{
    error::AppError,
    middleware::auth::{AdminIdentity, issue_token},
    models::admin::{AdminProfile, AdminRecord},
    state::AppState,
};

#[derive(Debug, Deserialize)]
pub struct LoginRequest {
    pub username: String,
    pub password: String,
}

#[derive(Debug, Serialize)]
pub struct LoginResponse {
    pub token: String,
    pub admin: AdminProfile,
}

#[derive(Debug, Serialize)]
pub struct MessageResponse {
    pub message: String,
}

pub async fn login(
    State(state): State<AppState>,
    Json(payload): Json<LoginRequest>,
) -> Result<Json<LoginResponse>, AppError> {
    let admin = sqlx::query_as::<_, AdminRecord>(
        r#"
        SELECT id, username, password_hash, role, created_at
        FROM admins
        WHERE username = $1
        "#,
    )
    .bind(payload.username.trim())
    .fetch_optional(&state.db)
    .await?
    .ok_or_else(|| AppError::unauthorized("invalid username or password"))?;

    let password_matches = verify(payload.password, &admin.password_hash)
        .map_err(|error| AppError::internal(format!("password verification failed: {error}")))?;

    if !password_matches {
        return Err(AppError::unauthorized("invalid username or password"));
    }

    let token = issue_token(
        &state.config.jwt_secret,
        state.config.jwt_expires_in,
        &admin,
    )?;

    Ok(Json(LoginResponse {
        token,
        admin: admin.into(),
    }))
}

pub async fn logout(
    Extension(admin): Extension<AdminIdentity>,
) -> Result<Json<MessageResponse>, AppError> {
    Ok(Json(MessageResponse {
        message: format!("{} signed out", admin.username),
    }))
}

pub async fn me(
    Extension(admin): Extension<AdminIdentity>,
) -> Result<Json<AdminIdentity>, AppError> {
    Ok(Json(admin))
}

pub async fn ensure_bootstrap_admin(state: &AppState) -> Result<(), AppError> {
    let exists = sqlx::query_scalar::<_, bool>(
        r#"
        SELECT EXISTS (
            SELECT 1
            FROM admins
            WHERE username = $1
        )
        "#,
    )
    .bind(&state.config.bootstrap_admin_username)
    .fetch_one(&state.db)
    .await?;

    if exists {
        return Ok(());
    }

    let password_hash = hash(&state.config.bootstrap_admin_password, DEFAULT_COST)?;

    sqlx::query(
        r#"
        INSERT INTO admins (id, username, password_hash, role)
        VALUES ($1, $2, $3, 'superadmin')
        "#,
    )
    .bind(Uuid::new_v4())
    .bind(&state.config.bootstrap_admin_username)
    .bind(password_hash)
    .execute(&state.db)
    .await?;

    tracing::info!(
        username = %state.config.bootstrap_admin_username,
        "bootstrap admin created"
    );

    Ok(())
}
