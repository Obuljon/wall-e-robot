import { useEffect, useState } from "react";

import type {
  CameraStreamState,
  DetectedObject,
  SnapshotFrame,
} from "../lib/types";

type Props = {
  robotId: string;
  snapshots: SnapshotFrame[];
  cameraCount?: number | null;
  compact?: boolean;
  robotStatus: string;
  streamState?: CameraStreamState;
};

export function CameraGrid({
  robotId,
  snapshots,
  cameraCount,
  compact = false,
  robotStatus,
  streamState,
}: Props) {
  const frameCount = resolveFrameCount(cameraCount, snapshots.length, compact);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 500);
    return () => {
      window.clearInterval(timer);
    };
  }, []);

  return (
    <div className={`camera-grid ${compact ? "camera-grid--compact" : ""}`}>
      {Array.from({ length: frameCount }, (_, index) => {
        const frame = snapshots.find((entry) => entry.cam_index === index);
        const status = resolveSlotStatus(frame, robotStatus, streamState, now);
        const message = resolveSlotMessage(status, streamState);
        const detectedLabels = resolveDetectedLabels(frame?.objects);

        return (
          <article key={`${robotId}-${index}`} className="camera-card">
            <header className="camera-card__header">
              <strong>Cam {index + 1}</strong>
              <div className="camera-card__signals">
                {detectedLabels.length > 0 ? (
                  <span className="camera-detection">
                    Special object detected
                  </span>
                ) : null}
                <span className={`camera-state camera-state--${status}`}>
                  {status}
                </span>
              </div>
            </header>

            {frame ? (
              <img
                alt={`Robot ${robotId} camera ${index + 1}`}
                src={`data:image/jpeg;base64,${frame.data}`}
              />
            ) : (
              <div className="camera-placeholder">{message}</div>
            )}

            <footer className="camera-card__footer">
              {frame
                ? `${new Date(frame.timestamp).toLocaleTimeString()}${
                    detectedLabels.length > 0
                      ? ` • ${detectedLabels.join(", ")}`
                      : status === "stale"
                        ? " • stale frame"
                        : ""
                  }`
                : message}
            </footer>
          </article>
        );
      })}
    </div>
  );
}

function resolveFrameCount(
  cameraCount: number | null | undefined,
  snapshotCount: number,
  compact: boolean,
) {
  const fallbackCount = Math.max(snapshotCount, 2);
  const requestedCount = Math.max(cameraCount ?? fallbackCount, 1);
  const maxFrames = compact ? 4 : 6;
  return Math.min(requestedCount, maxFrames);
}

function resolveDetectedLabels(objects: DetectedObject[] | undefined) {
  return [...new Set((objects ?? []).map(formatDetectedObjectLabel))].filter(Boolean);
}

function formatDetectedObjectLabel(object: DetectedObject) {
  const label = object.label.trim();
  if (!label) {
    return "";
  }

  if (typeof object.distance_cm === "number" && Number.isFinite(object.distance_cm)) {
    if (object.distance_cm >= 100) {
      return `${label} ${((object.distance_cm / 100) as number).toFixed(2)}m`;
    }
    return `${label} ${Math.round(object.distance_cm)}cm`;
  }

  return label;
}

function resolveSlotStatus(
  frame: SnapshotFrame | undefined,
  robotStatus: string,
  streamState: CameraStreamState | undefined,
  now: number,
) {
  if (frame) {
    const frameAge = now - new Date(frame.timestamp).getTime();
    if (frameAge > 2_000) {
      return "stale";
    }

    return "live";
  }

  if (robotStatus !== "online") {
    return "offline";
  }

  if (streamState?.status === "stopped") {
    return "stopped";
  }

  if (streamState?.status === "offline") {
    return "offline";
  }

  if (streamState?.status === "requested") {
    return "starting";
  }

  return "idle";
}

function resolveSlotMessage(
  status: string,
  streamState: CameraStreamState | undefined,
) {
  switch (status) {
    case "starting":
      return "Opening live camera stream...";
    case "stopped":
      return streamState?.reason
        ? `Live stream stopped: ${streamState.reason.replaceAll("_", " ")}`
        : "Live stream stopped.";
    case "offline":
      return "Robot is offline.";
    case "idle":
      return "Waiting for snapshot event from the robot client.";
    default:
      return "Waiting for the next live frame.";
  }
}
