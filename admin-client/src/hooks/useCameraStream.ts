import { useEffect, useRef } from "react";

import { useAuthStore } from "../store/auth";
import { useRobotStore } from "../store/robots";
import { adminSocket } from "../store/ws";

export function useCameraStream(
  robotId: string,
  hasAccess: boolean,
  shouldStart: boolean,
) {
  const clearRobotCameraState = useRobotStore(
    (state) => state.clearRobotCameraState,
  );
  const setCameraStreamRequested = useRobotStore(
    (state) => state.setCameraStreamRequested,
  );
  const requestedRef = useRef(false);
  const activeRef = useRef(false);

  useEffect(() => {
    if (!hasAccess) {
      return;
    }

    activeRef.current = true;

    return () => {
      activeRef.current = false;
      if (requestedRef.current) {
        adminSocket.send({
          type: "camera_stream",
          robot_id: robotId,
          action: "stop",
        });
      }
      requestedRef.current = false;
      clearRobotCameraState(robotId);
    };
  }, [clearRobotCameraState, hasAccess, robotId]);

  useEffect(() => {
    if (!hasAccess || !shouldStart) {
      return;
    }

    let timer: number | null = null;

    const tryStart = () => {
      if (
        !activeRef.current ||
        requestedRef.current ||
        !useAuthStore.getState().wsConnected
      ) {
        return;
      }

      requestedRef.current = true;
      setCameraStreamRequested(robotId);
      adminSocket.send({
        type: "camera_stream",
        robot_id: robotId,
        action: "start",
      });

      if (timer !== null) {
        window.clearInterval(timer);
        timer = null;
      }
    };

    tryStart();

    if (!requestedRef.current) {
      timer = window.setInterval(tryStart, 250);
    }

    return () => {
      if (timer !== null) {
        window.clearInterval(timer);
      }
    };
  }, [hasAccess, robotId, setCameraStreamRequested, shouldStart]);
}
