import { useEffect, useRef } from "react";
import { useParams } from "@tanstack/react-router";

import { CameraGrid } from "../../components/CameraGrid";
import { RobotPageHeader } from "../../components/RobotPageHeader";
import { useCameraStream } from "../../hooks/useCameraStream";
import { useCameras } from "../../hooks/useCameras";
import { useAuthStore } from "../../store/auth";
import { useRobotStore } from "../../store/robots";
import { adminSocket } from "../../store/ws";

export function RobotCameraPage() {
  const { robotId } = useParams({ from: "/robot/$robotId/cameras" });
  const admin = useAuthStore((state) => state.admin);
  const wsConnected = useAuthStore((state) => state.wsConnected);
  const robot = useRobotStore((state) =>
    state.robots.find((entry) => entry.id === robotId),
  );
  const cameraStream = useRobotStore((state) => state.cameraStreams[robotId]);
  const terrainMap = useRobotStore((state) => state.terrainMaps[robotId]);
  const cameras = useCameras(robotId);
  const autoClaimRequestedRef = useRef(false);
  const detectedObjects = [
    ...new Set(
      cameras.flatMap((frame) =>
        (frame.objects ?? []).map((object) => {
          const label = object.label.trim();
          if (!label) {
            return "";
          }
          if (
            typeof object.distance_cm === "number" &&
            Number.isFinite(object.distance_cm)
          ) {
            if (object.distance_cm >= 100) {
              return `${label} ${(object.distance_cm / 100).toFixed(2)}m`;
            }
            return `${label} ${Math.round(object.distance_cm)}cm`;
          }
          return label;
        }),
      ),
    ),
  ].filter(Boolean);
  const isClaimedByCurrentAdmin = Boolean(admin && robot?.claimed_by === admin.id);
  const isClaimedByAnotherAdmin = Boolean(
    admin && robot?.claimed_by && robot.claimed_by !== admin.id,
  );
  const canStream = Boolean(
    robot && robot.status === "online" && isClaimedByCurrentAdmin,
  );

  useEffect(() => {
    if (!wsConnected) {
      autoClaimRequestedRef.current = false;
      return;
    }

    if (!admin || !robot || robot.status !== "online") {
      return;
    }

    if (robot.claimed_by === admin.id || robot.claimed_by) {
      autoClaimRequestedRef.current = false;
      return;
    }

    if (autoClaimRequestedRef.current) {
      return;
    }

    autoClaimRequestedRef.current = true;
    adminSocket.send({
      type: "claim_robot",
      robot_id: robotId,
    });
  }, [admin, robot, robotId, wsConnected]);

  useCameraStream(robotId, isClaimedByCurrentAdmin, canStream);

  if (!robot) {
    return (
      <article className="card empty-state">
        <h1>Robot not found</h1>
        <p>The dashboard list has not loaded this robot yet.</p>
      </article>
    );
  }

  return (
    <section className="stack">
      <RobotPageHeader
        robot={robot}
        robotId={robotId}
        eyebrow="Camera wall"
        subtitle="Live camera oqimi boshqa bloklardan alohida sahifada."
        section="cameras"
      />

      <article className="card stack">
        {!isClaimedByCurrentAdmin ? (
          <div className="camera-notice">
            {isClaimedByAnotherAdmin
              ? "This robot is currently claimed by another admin, so the live camera is unavailable."
              : "Claiming this robot so the live camera can start."}
          </div>
        ) : null}

        {robot.status !== "online" ? (
          <div className="camera-notice">
            Robot offline. Camera wall will resume when the robot comes back online.
          </div>
        ) : null}

        {detectedObjects.length > 0 ? (
          <div className="camera-notice">
            Special object detected: {detectedObjects.join(", ")}.
          </div>
        ) : null}

        {terrainMap?.summary.blocked_directions.length ? (
          <div className="terrain-alert terrain-alert--danger">
            Terrain ogohlantirish:{" "}
            {terrainMap.summary.blocked_directions.join(", ")} yo'nalishda yaqin xavf bor.
          </div>
        ) : null}

        <p className="muted">
          {cameraStream?.status === "requested"
            ? "Opening the live camera stream..."
            : "Live camera feed runs only while this page is open."}
        </p>
        <CameraGrid
          robotId={robotId}
          snapshots={cameras}
          cameraCount={robot.camera_count ?? Math.max(cameras.length, 2)}
          robotStatus={robot.status}
          streamState={cameraStream}
        />
      </article>
    </section>
  );
}
