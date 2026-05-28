import { create } from "zustand";

import type {
  CameraStreamState,
  MissionSnapshot,
  Robot,
  RobotRuntimeState,
  SnapshotFrame,
  TerrainMapFrame,
} from "../lib/types";

type RobotStore = {
  robots: Robot[];
  robotStates: Record<string, RobotRuntimeState>;
  missions: Record<string, MissionSnapshot>;
  snapshots: Record<string, Record<number, SnapshotFrame>>;
  terrainMaps: Record<string, TerrainMapFrame>;
  cameraStreams: Record<string, CameraStreamState>;
  setRobots: (robots: Robot[]) => void;
  upsertRobot: (robot: Partial<Robot> & Pick<Robot, "id">) => void;
  setRobotStates: (states: RobotRuntimeState[]) => void;
  upsertRobotState: (state: RobotRuntimeState) => void;
  setMissions: (missions: MissionSnapshot[]) => void;
  upsertMission: (mission: MissionSnapshot) => void;
  claimRobot: (robotId: string, adminId: string) => void;
  releaseRobot: (robotId: string) => void;
  recordSnapshot: (frame: SnapshotFrame) => void;
  recordTerrainMap: (terrainMap: TerrainMapFrame) => void;
  setCameraStreamRequested: (robotId: string) => void;
  setCameraStreamStarted: (robotId: string) => void;
  setCameraStreamStopped: (robotId: string, reason?: string) => void;
  setCameraStreamOffline: (robotId: string) => void;
  clearRobotCameraState: (robotId: string) => void;
};

export const useRobotStore = create<RobotStore>((set) => ({
  robots: [],
  robotStates: {},
  missions: {},
  snapshots: {},
  terrainMaps: {},
  cameraStreams: {},
  setRobots: (robots) =>
    set(() => ({
      robots,
      robotStates: robots.reduce<Record<string, RobotRuntimeState>>(
        (accumulator, robot) => {
          if (robot.location) {
            accumulator[robot.id] = robot.location;
          }
          return accumulator;
        },
        {},
      ),
    })),
  upsertRobot: (robot) =>
    set((state) => {
      const existing = state.robots.find((entry) => entry.id === robot.id);

      if (!existing) {
        return {
          robots: [...state.robots, robot as Robot],
        };
      }

      return {
        robots: state.robots.map((entry) =>
          entry.id === robot.id ? { ...entry, ...robot } : entry,
        ),
      };
    }),
  setRobotStates: (states) =>
    set(() => ({
      robotStates: states.reduce<Record<string, RobotRuntimeState>>(
        (accumulator, robotState) => {
          accumulator[robotState.robot_id] = robotState;
          return accumulator;
        },
        {},
      ),
    })),
  upsertRobotState: (robotState) =>
    set((state) => ({
      robotStates: {
        ...state.robotStates,
        [robotState.robot_id]: robotState,
      },
      robots: state.robots.map((robot) =>
        robot.id === robotState.robot_id
          ? {
              ...robot,
              location: robotState,
              battery:
                typeof robotState.battery === "number"
                  ? robotState.battery
                  : robot.battery,
            }
          : robot,
      ),
    })),
  setMissions: (missions) =>
    set(() => ({
      missions: missions.reduce<Record<string, MissionSnapshot>>(
        (accumulator, mission) => {
          accumulator[mission.robot_id] = mission;
          return accumulator;
        },
        {},
      ),
    })),
  upsertMission: (mission) =>
    set((state) => ({
      missions: {
        ...state.missions,
        [mission.robot_id]: mission,
      },
    })),
  claimRobot: (robotId, adminId) =>
    set((state) => ({
      robots: state.robots.map((robot) =>
        robot.id === robotId ? { ...robot, claimed_by: adminId } : robot,
      ),
    })),
  releaseRobot: (robotId) =>
    set((state) => {
      const nextRobots = state.robots.map((robot) =>
        robot.id === robotId ? { ...robot, claimed_by: null } : robot,
      );

      const nextRobotStates = omitKey(state.robotStates, robotId);
      const nextMissions = omitKey(state.missions, robotId);
      const nextSnapshots = omitKey(state.snapshots, robotId);
      const nextTerrainMaps = omitKey(state.terrainMaps, robotId);
      const nextCameraStreams = omitKey(state.cameraStreams, robotId);

      if (
        nextRobots === state.robots &&
        nextRobotStates === state.robotStates &&
        nextMissions === state.missions &&
        nextSnapshots === state.snapshots &&
        nextTerrainMaps === state.terrainMaps &&
        nextCameraStreams === state.cameraStreams
      ) {
        return state;
      }

      return {
        robots: nextRobots,
        robotStates: nextRobotStates,
        missions: nextMissions,
        snapshots: nextSnapshots,
        terrainMaps: nextTerrainMaps,
        cameraStreams: nextCameraStreams,
      };
    }),
  recordSnapshot: (frame) =>
    set((state) => ({
      snapshots: {
        ...state.snapshots,
        [frame.robot_id]: {
          ...(state.snapshots[frame.robot_id] ?? {}),
          [frame.cam_index]: frame,
        },
      },
      cameraStreams: {
        ...state.cameraStreams,
        [frame.robot_id]: {
          status: "live",
          updated_at: Date.now(),
        },
      },
    })),
  recordTerrainMap: (terrainMap) =>
    set((state) => ({
      terrainMaps: {
        ...state.terrainMaps,
        [terrainMap.robot_id]: terrainMap,
      },
    })),
  setCameraStreamRequested: (robotId) =>
    set((state) => {
      if (state.cameraStreams[robotId]?.status === "requested") {
        return state;
      }

      return {
        cameraStreams: {
          ...state.cameraStreams,
          [robotId]: {
            status: "requested",
            updated_at: Date.now(),
          },
        },
      };
    }),
  setCameraStreamStarted: (robotId) =>
    set((state) => {
      if (state.cameraStreams[robotId]?.status === "live") {
        return state;
      }

      return {
        cameraStreams: {
          ...state.cameraStreams,
          [robotId]: {
            status: "live",
            updated_at: Date.now(),
          },
        },
      };
    }),
  setCameraStreamStopped: (robotId, reason) =>
    set((state) => {
      const current = state.cameraStreams[robotId];
      const nextReason = reason ?? null;

      if (current?.status === "stopped" && current.reason === nextReason) {
        return state;
      }

      return {
        cameraStreams: {
          ...state.cameraStreams,
          [robotId]: {
            status: "stopped",
            reason: nextReason,
            updated_at: Date.now(),
          },
        },
      };
    }),
  setCameraStreamOffline: (robotId) =>
    set((state) => {
      if (state.cameraStreams[robotId]?.status === "offline") {
        return state;
      }

      return {
        cameraStreams: {
          ...state.cameraStreams,
          [robotId]: {
            status: "offline",
            updated_at: Date.now(),
          },
        },
      };
    }),
  clearRobotCameraState: (robotId) =>
    set((state) => {
      const nextSnapshots = omitKey(state.snapshots, robotId);
      const nextTerrainMaps = omitKey(state.terrainMaps, robotId);
      const nextCameraStreams = omitKey(state.cameraStreams, robotId);

      if (
        nextSnapshots === state.snapshots &&
        nextTerrainMaps === state.terrainMaps &&
        nextCameraStreams === state.cameraStreams
      ) {
        return state;
      }

      return {
        snapshots: nextSnapshots,
        terrainMaps: nextTerrainMaps,
        cameraStreams: nextCameraStreams,
      };
    }),
}));

function omitKey<T>(record: Record<string, T>, key: string) {
  if (!(key in record)) {
    return record;
  }

  const nextRecord = { ...record };
  delete nextRecord[key];
  return nextRecord;
}
