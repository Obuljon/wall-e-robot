import { useDeferredValue } from "react";
import {
  GaugeIcon,
  RadarIcon,
  RefreshCcwDotIcon,
  RouterIcon,
  TriangleAlertIcon,
} from "lucide-react";

import { MapCanvas } from "@/components/MapCanvas";
import { StatsPanel } from "@/components/StatsPanel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useRosMap } from "@/hooks/useRosMap";

export function Dashboard() {
  const { data, status, lastError, reconnect, wsUrl } = useRosMap();
  const deferredData = useDeferredValue(data);
  const snapshot = deferredData?.map ?? null;
  const mapAgeMs = deferredData?.map_age_ms ?? null;

  const bridgeBadgeVariant =
    status === "connected" ? "success" : status === "error" ? "danger" : "warning";

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-[1600px] flex-col gap-6 px-4 py-5 md:px-6 md:py-7">
      <section className="surface-panel relative overflow-hidden p-6 md:p-8">
        <div className="absolute inset-y-0 right-0 w-[32rem] bg-[radial-gradient(circle_at_center,rgba(250,204,21,0.16),transparent_58%)]" />
        <div className="relative z-10 grid gap-6 lg:grid-cols-[1.4fr_0.9fr]">
          <div className="grid gap-4">
            <div className="flex flex-wrap items-center gap-3">
              <Badge variant="default">
                <RadarIcon className="size-3.5" />
                Stereo Vision Mapping
              </Badge>
              <Badge variant={bridgeBadgeVariant}>
                <RouterIcon className="size-3.5" />
                {status}
              </Badge>
              <Badge variant={snapshot ? "success" : "muted"}>
                <GaugeIcon className="size-3.5" />
                {snapshot ? snapshot.frame_id : "No map yet"}
              </Badge>
            </div>

            <div className="grid gap-3">
              <p className="section-label">Admin Dashboard</p>
              <h1 className="max-w-4xl font-display text-4xl font-semibold tracking-tight text-foreground md:text-5xl">
                Live 2D occupancy mapping from stereo cameras, ready for the browser.
              </h1>
              <p className="max-w-3xl text-base leading-7 text-muted-foreground md:text-lg">
                This panel renders the current `/map` occupancy grid, exposes full grid
                metadata, and stays within a sub-second update loop through the FastAPI
                WebSocket bridge.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <Button size="sm" onClick={reconnect} variant="outline">
                <RefreshCcwDotIcon data-icon="inline-start" />
                Reconnect Bridge
              </Button>
              <div className="data-pill">
                <span className="section-label !tracking-[0.16em]">WS</span>
                <strong className="text-xs normal-case text-foreground">{wsUrl}</strong>
              </div>
            </div>
          </div>

          <Card className="bg-[linear-gradient(180deg,rgba(255,255,255,0.9),rgba(244,239,229,0.82))]">
            <CardHeader>
              <CardTitle>Bridge Status</CardTitle>
              <CardDescription>
                Health snapshot for the ROS to web transport layer.
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-4">
              <StatusRow
                label="WebSocket status"
                value={status}
                intent={bridgeBadgeVariant}
              />
              <StatusRow
                label="Map age"
                value={mapAgeMs !== null ? `${(mapAgeMs / 1000).toFixed(2)} s` : "n/a"}
                intent={mapAgeMs !== null && mapAgeMs < 1500 ? "success" : "warning"}
              />
              <StatusRow
                label="Grid payload"
                value={
                  snapshot
                    ? `${snapshot.width_cells}x${snapshot.height_cells} / ${(
                        snapshot.width_cells * snapshot.height_cells
                      ).toLocaleString()} cells`
                    : "waiting"
                }
                intent={snapshot ? "success" : "warning"}
              />
              <div className="rounded-[24px] border border-border/80 bg-white/75 p-4 text-sm text-muted-foreground">
                {lastError ? (
                  <div className="flex items-start gap-3 text-rose-700">
                    <TriangleAlertIcon className="mt-0.5 size-4 shrink-0" />
                    <span>{lastError}</span>
                  </div>
                ) : (
                  "The bridge is configured to refresh clients every 500 ms and can be exposed to the same LAN as the robot."
                )}
              </div>
            </CardContent>
          </Card>
        </div>
      </section>

      <section className="grid gap-6 xl:grid-cols-[1.3fr_0.7fr]">
        <MapCanvas snapshot={snapshot} mapAgeMs={mapAgeMs} />
        <StatsPanel snapshot={snapshot} mapAgeMs={mapAgeMs} />
      </section>
    </main>
  );
}

function StatusRow({
  label,
  value,
  intent,
}: {
  label: string;
  value: string;
  intent: "success" | "warning" | "danger" | "default" | "muted";
}) {
  return (
    <div className="flex items-center justify-between gap-4 rounded-[24px] border border-border/80 bg-white/75 px-4 py-4">
      <span className="text-sm text-muted-foreground">{label}</span>
      <Badge variant={intent}>{value}</Badge>
    </div>
  );
}
