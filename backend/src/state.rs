use std::{collections::HashMap, sync::Arc};

use redis::aio::ConnectionManager;
use serde_json::Value;
use sqlx::PgPool;
use tokio::sync::{RwLock, mpsc};
use uuid::Uuid;

use crate::{
    config::Config,
    error::AppError,
    mission::{MissionSnapshot, MissionState, robot_state::RobotRuntimeState},
    models::vision::LidarScanPayload,
};

pub type WsSender = mpsc::UnboundedSender<Value>;

#[derive(Clone)]
pub struct AppState {
    pub config: Config,
    pub db: PgPool,
    pub redis: ConnectionManager,
    pub robot_connections: Arc<RwLock<HashMap<Uuid, WsSender>>>,
    pub robot_camera_counts: Arc<RwLock<HashMap<Uuid, u8>>>,
    pub admin_connections: Arc<RwLock<HashMap<Uuid, WsSender>>>,
    pub claims: Arc<RwLock<HashMap<Uuid, Uuid>>>,
    pub camera_sessions: Arc<RwLock<HashMap<Uuid, Uuid>>>,
    pub robot_runtime_states: Arc<RwLock<HashMap<Uuid, RobotRuntimeState>>>,
    pub robot_lidar_scans: Arc<RwLock<HashMap<Uuid, LidarScanPayload>>>,
    pub missions: Arc<RwLock<HashMap<Uuid, MissionState>>>,
}

impl AppState {
    pub fn new(config: Config, db: PgPool, redis: ConnectionManager) -> Self {
        Self {
            config,
            db,
            redis,
            robot_connections: Arc::new(RwLock::new(HashMap::new())),
            robot_camera_counts: Arc::new(RwLock::new(HashMap::new())),
            admin_connections: Arc::new(RwLock::new(HashMap::new())),
            claims: Arc::new(RwLock::new(HashMap::new())),
            camera_sessions: Arc::new(RwLock::new(HashMap::new())),
            robot_runtime_states: Arc::new(RwLock::new(HashMap::new())),
            robot_lidar_scans: Arc::new(RwLock::new(HashMap::new())),
            missions: Arc::new(RwLock::new(HashMap::new())),
        }
    }

    pub async fn register_robot(&self, robot_id: Uuid, sender: WsSender) {
        self.robot_connections
            .write()
            .await
            .insert(robot_id, sender);
    }

    pub async fn unregister_robot(&self, robot_id: Uuid) {
        self.robot_connections.write().await.remove(&robot_id);
    }

    pub async fn register_admin(&self, admin_id: Uuid, sender: WsSender) {
        self.admin_connections
            .write()
            .await
            .insert(admin_id, sender);
    }

    pub async fn unregister_admin(&self, admin_id: Uuid) {
        self.admin_connections.write().await.remove(&admin_id);
    }

    pub async fn robot_sender(&self, robot_id: Uuid) -> Option<WsSender> {
        self.robot_connections.read().await.get(&robot_id).cloned()
    }

    pub async fn set_robot_camera_count(&self, robot_id: Uuid, camera_count: u8) {
        self.robot_camera_counts
            .write()
            .await
            .insert(robot_id, camera_count);
    }

    pub async fn robot_camera_count(&self, robot_id: Uuid) -> Option<u8> {
        self.robot_camera_counts
            .read()
            .await
            .get(&robot_id)
            .copied()
    }

    pub async fn admin_sender(&self, admin_id: Uuid) -> Option<WsSender> {
        self.admin_connections.read().await.get(&admin_id).cloned()
    }

    pub async fn admin_senders(&self) -> Vec<(Uuid, WsSender)> {
        self.admin_connections
            .read()
            .await
            .iter()
            .map(|(admin_id, sender)| (*admin_id, sender.clone()))
            .collect()
    }

    pub async fn broadcast_admin_payload(&self, payload: Value) {
        let senders = self.admin_senders().await;
        let mut stale_admins = Vec::new();

        for (admin_id, sender) in senders {
            if sender.send(payload.clone()).is_err() {
                stale_admins.push(admin_id);
            }
        }

        if !stale_admins.is_empty() {
            let mut admin_connections = self.admin_connections.write().await;
            for admin_id in stale_admins {
                admin_connections.remove(&admin_id);
            }
        }
    }

    pub async fn camera_viewer(&self, robot_id: Uuid) -> Option<Uuid> {
        self.camera_sessions.read().await.get(&robot_id).copied()
    }

    pub async fn camera_robot_for_admin(&self, admin_id: Uuid) -> Option<Uuid> {
        self.camera_sessions
            .read()
            .await
            .iter()
            .find_map(|(robot_id, viewer_id)| (*viewer_id == admin_id).then_some(*robot_id))
    }

    pub async fn set_camera_viewer(&self, robot_id: Uuid, admin_id: Uuid) {
        self.camera_sessions
            .write()
            .await
            .insert(robot_id, admin_id);
    }

    pub async fn clear_camera_viewer(&self, robot_id: Uuid) -> Option<Uuid> {
        self.camera_sessions.write().await.remove(&robot_id)
    }

    pub async fn send_robot_payload(&self, robot_id: Uuid, payload: Value) -> Result<(), AppError> {
        let sender = self
            .robot_sender(robot_id)
            .await
            .ok_or_else(|| AppError::conflict("robot is not connected"))?;

        sender
            .send(payload)
            .map_err(|_| AppError::internal("robot connection channel is closed"))
    }

    pub async fn set_robot_runtime_state(&self, robot_id: Uuid, state: RobotRuntimeState) {
        self.robot_runtime_states
            .write()
            .await
            .insert(robot_id, state);
    }

    pub async fn robot_runtime_state(&self, robot_id: Uuid) -> Option<RobotRuntimeState> {
        self.robot_runtime_states
            .read()
            .await
            .get(&robot_id)
            .cloned()
    }

    pub async fn robot_runtime_states(&self) -> Vec<RobotRuntimeState> {
        self.robot_runtime_states
            .read()
            .await
            .values()
            .cloned()
            .collect()
    }

    pub async fn set_robot_lidar_scan(&self, robot_id: Uuid, scan: LidarScanPayload) {
        self.robot_lidar_scans.write().await.insert(robot_id, scan);
    }

    pub async fn set_mission(&self, robot_id: Uuid, mission: MissionState) {
        self.missions.write().await.insert(robot_id, mission);
    }

    pub async fn mission(&self, robot_id: Uuid) -> Option<MissionState> {
        self.missions.read().await.get(&robot_id).cloned()
    }

    pub async fn mission_snapshot(&self, robot_id: Uuid) -> Option<MissionSnapshot> {
        self.mission(robot_id)
            .await
            .map(|mission| mission.snapshot())
    }

    pub async fn mission_snapshots(&self) -> Vec<MissionSnapshot> {
        self.missions
            .read()
            .await
            .values()
            .cloned()
            .map(|mission| mission.snapshot())
            .collect()
    }
}
