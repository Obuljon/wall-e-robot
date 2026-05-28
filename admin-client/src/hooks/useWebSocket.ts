import { useEffect } from "react";

import type { Robot, ServerEvent } from "../lib/types";
import { useAuthStore } from "../store/auth";
import { useRobotStore } from "../store/robots";
import { adminSocket } from "../store/ws";

function handleEvent(event: ServerEvent) {
  const robotStore = useRobotStore.getState();

  switch (event.type) {
    case "admin_connected":
      robotStore.setRobots(event.robots as Robot[]);
      robotStore.setRobotStates(event.robot_states);
      robotStore.setMissions(event.missions);
      break;
    case "robot_status":
      robotStore.upsertRobot({
        id: event.robot_id,
        status: event.status,
        battery: event.battery ?? 0,
        camera_count: event.camera_count ?? null,
        ip_address: event.ip_address ?? null,
        last_seen: event.last_seen ?? null,
      });
      if (event.status === "offline") {
        robotStore.setCameraStreamOffline(event.robot_id);
      }
      break;
    case "robot_location":
      robotStore.upsertRobotState(event.state);
      break;
    case "robot_claimed":
      robotStore.claimRobot(event.robot_id, event.admin_id);
      break;
    case "robot_released":
      robotStore.releaseRobot(event.robot_id);
      break;
    case "camera_stream_started":
      robotStore.setCameraStreamStarted(event.robot_id);
      break;
    case "camera_stream_stopped":
      robotStore.setCameraStreamStopped(event.robot_id, event.reason);
      break;
    case "snapshot":
      robotStore.recordSnapshot(event);
      break;
    case "terrain_map":
      robotStore.recordTerrainMap(event);
      break;
    case "mission_updated":
      robotStore.upsertMission(event.mission);
      break;
    case "error":
      console.warn(event.message);
      break;
    default:
      break;
  }
}

export function useWebSocket() {
  const token = useAuthStore((state) => state.token);
  const setWsConnected = useAuthStore((state) => state.setWsConnected);

  useEffect(() => {
    const unsubscribeEvents = adminSocket.subscribe(handleEvent);
    const unsubscribeStatus = adminSocket.onStatus(setWsConnected);

    if (token) {
      adminSocket.connect(token);
    } else {
      adminSocket.disconnect();
    }

    return () => {
      unsubscribeEvents();
      unsubscribeStatus();
    };
  }, [setWsConnected, token]);
}
