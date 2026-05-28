use axum::{
    extract::{Request, State},
    http::header::AUTHORIZATION,
    middleware::Next,
    response::Response,
};
use chrono::Utc;
use jsonwebtoken::{DecodingKey, EncodingKey, Header, Validation, decode, encode};
use serde::{Deserialize, Serialize};
use uuid::Uuid;

use crate::{error::AppError, models::admin::AdminRecord, state::AppState};

#[derive(Debug, Clone, Serialize, Deserialize)]
struct JwtClaims {
    sub: String,
    username: String,
    role: String,
    exp: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AdminIdentity {
    pub id: Uuid,
    pub username: String,
    pub role: String,
}

pub fn issue_token(secret: &str, expires_in: i64, admin: &AdminRecord) -> Result<String, AppError> {
    let expiration = (Utc::now().timestamp() + expires_in) as usize;
    let claims = JwtClaims {
        sub: admin.id.to_string(),
        username: admin.username.clone(),
        role: admin.role.clone(),
        exp: expiration,
    };

    encode(
        &Header::default(),
        &claims,
        &EncodingKey::from_secret(secret.as_bytes()),
    )
    .map_err(AppError::from)
}

pub fn decode_token(secret: &str, token: &str) -> Result<AdminIdentity, AppError> {
    let payload = decode::<JwtClaims>(
        token,
        &DecodingKey::from_secret(secret.as_bytes()),
        &Validation::default(),
    )?;

    let admin_id = payload
        .claims
        .sub
        .parse::<Uuid>()
        .map_err(|error| AppError::unauthorized(format!("invalid token subject: {error}")))?;

    Ok(AdminIdentity {
        id: admin_id,
        username: payload.claims.username,
        role: payload.claims.role,
    })
}

pub async fn require_auth(
    State(state): State<AppState>,
    mut request: Request,
    next: Next,
) -> Result<Response, AppError> {
    let token = extract_bearer_token(request.headers().get(AUTHORIZATION))?;
    let admin = decode_token(&state.config.jwt_secret, token)?;

    request.extensions_mut().insert(admin);

    Ok(next.run(request).await)
}

fn extract_bearer_token(header: Option<&axum::http::HeaderValue>) -> Result<&str, AppError> {
    let header = header.ok_or_else(|| AppError::unauthorized("missing authorization header"))?;
    let value = header
        .to_str()
        .map_err(|_| AppError::unauthorized("authorization header is not valid utf-8"))?;

    value
        .strip_prefix("Bearer ")
        .ok_or_else(|| AppError::unauthorized("authorization header must use Bearer token"))
}
