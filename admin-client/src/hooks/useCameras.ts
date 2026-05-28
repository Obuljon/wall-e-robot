import { useMemo } from "react";

import { useRobotStore } from "../store/robots";

export function useCameras(robotId: string) {
  const snapshotMap = useRobotStore((state) => state.snapshots[robotId]);

  return useMemo(
    () =>
      Object.values(snapshotMap ?? {}).sort(
        (left, right) => left.cam_index - right.cam_index,
      ),
    [snapshotMap],
  );
}
