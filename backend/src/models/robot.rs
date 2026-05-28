use chrono::{DateTime, Utc};
use serde::Serialize;
use sqlx::FromRow;
use uuid::Uuid;

use crate::mission::robot_state::RobotRuntimeState;

#[derive(Debug, Clone, FromRow)]
pub struct RobotRecord {
    pub id: Uuid,
    pub name: String,
    pub secret_key: String,
    pub status: String,
    pub battery: i32,
    pub ip_address: Option<String>,
    pub last_seen: Option<DateTime<Utc>>,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize)]
pub struct RobotSummary {
    pub id: Uuid,
    pub name: String,
    pub status: String,
    pub battery: i32,
    pub ip_address: Option<String>,
    pub last_seen: Option<DateTime<Utc>>,
    pub created_at: DateTime<Utc>,
    pub claimed_by: Option<Uuid>,
    pub camera_count: Option<u8>,
    pub location: Option<RobotRuntimeState>,
}

#[derive(Debug, Clone, Serialize)]
pub struct RobotProvisioning {
    pub id: Uuid,
    pub name: String,
    pub secret_key: String,
    pub status: String,
    pub battery: i32,
    pub ip_address: Option<String>,
    pub last_seen: Option<DateTime<Utc>>,
    pub created_at: DateTime<Utc>,
}

impl RobotSummary {
    pub fn from_record(
        value: RobotRecord,
        claimed_by: Option<Uuid>,
        camera_count: Option<u8>,
        location: Option<RobotRuntimeState>,
    ) -> Self {
        Self {
            id: value.id,
            name: value.name,
            status: value.status,
            battery: value.battery,
            ip_address: value.ip_address,
            last_seen: value.last_seen,
            created_at: value.created_at,
            claimed_by,
            camera_count,
            location,
        }
    }
}

impl From<RobotRecord> for RobotProvisioning {
    fn from(value: RobotRecord) -> Self {
        Self {
            id: value.id,
            name: value.name,
            secret_key: value.secret_key,
            status: value.status,
            battery: value.battery,
            ip_address: value.ip_address,
            last_seen: value.last_seen,
            created_at: value.created_at,
        }
    }
}
