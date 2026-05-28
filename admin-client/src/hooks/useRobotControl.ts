import { adminSocket } from "../store/ws";

export function useRobotControl(robotId: string) {
  return {
    claimRobot: () =>
      adminSocket.send({
        type: "claim_robot",
        robot_id: robotId,
      }),
    releaseRobot: () =>
      adminSocket.send({
        type: "release_robot",
        robot_id: robotId,
      }),
    sendMove: (dir: "forward" | "backward" | "left" | "right", speed: number) =>
      adminSocket.send({
        type: "command",
        robot_id: robotId,
        cmd: "move",
        dir,
        speed,
      }),
    sendStop: () =>
      adminSocket.send({
        type: "command",
        robot_id: robotId,
        cmd: "stop",
      }),
    sendSnapshot: () =>
      adminSocket.send({
        type: "command",
        robot_id: robotId,
        cmd: "snapshot",
        all: true,
      }),
    startCameraStream: () =>
      adminSocket.send({
        type: "camera_stream",
        robot_id: robotId,
        action: "start",
      }),
    stopCameraStream: () =>
      adminSocket.send({
        type: "camera_stream",
        robot_id: robotId,
        action: "stop",
      }),
  };
}
