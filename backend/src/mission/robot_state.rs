use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use uuid::Uuid;

use crate::error::AppError;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RobotRuntimeState {
    pub robot_id: Uuid,
    pub latitude: f64,
    pub longitude: f64,
    pub heading: Option<f64>,
    pub speed: Option<f64>,
    pub battery: Option<i32>,
    pub timestamp: DateTime<Utc>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct RobotLocationUpdate {
    pub latitude: f64,
    pub longitude: f64,
    pub heading: Option<f64>,
    pub speed: Option<f64>,
    pub battery: Option<i32>,
    pub timestamp: DateTime<Utc>,
}

impl RobotLocationUpdate {
    pub fn validate(&self) -> Result<(), AppError> {
        if !self.latitude.is_finite() || !(-90.0..=90.0).contains(&self.latitude) {
            return Err(AppError::bad_request(
                "latitude must be a finite value between -90 and 90",
            ));
        }

        if !self.longitude.is_finite() || !(-180.0..=180.0).contains(&self.longitude) {
            return Err(AppError::bad_request(
                "longitude must be a finite value between -180 and 180",
            ));
        }

        if let Some(heading) = self.heading {
            if !heading.is_finite() || !(0.0..=360.0).contains(&heading) {
                return Err(AppError::bad_request(
                    "heading must be a finite value between 0 and 360",
                ));
            }
        }

        if let Some(speed) = self.speed {
            if !speed.is_finite() || speed < 0.0 {
                return Err(AppError::bad_request(
                    "speed must be a finite value greater than or equal to zero",
                ));
            }
        }

        if let Some(battery) = self.battery {
            if !(0..=100).contains(&battery) {
                return Err(AppError::bad_request(
                    "battery must be between 0 and 100 when provided",
                ));
            }
        }

        Ok(())
    }

    pub fn into_runtime_state(self, robot_id: Uuid) -> RobotRuntimeState {
        RobotRuntimeState {
            robot_id,
            latitude: self.latitude,
            longitude: self.longitude,
            heading: self.heading,
            speed: self.speed,
            battery: self.battery,
            timestamp: self.timestamp,
        }
    }
}
