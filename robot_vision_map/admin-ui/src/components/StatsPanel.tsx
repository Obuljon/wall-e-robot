import type { ReactNode } from "react";
import { ActivityIcon, MapIcon, RulerIcon, TimerIcon } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import type { OccupancyMapSnapshot } from "@/lib/types";

type Props = {
  snapshot: OccupancyMapSnapshot | null;
  mapAgeMs: number | null;
};

function formatTimestamp(value: string) {
  return new Date(value).toLocaleString();
}

export function StatsPanel({ snapshot, mapAgeMs }: Props) {
  if (!snapshot) {
    return (
      <Card className="h-full">
        <CardHeader>
          <CardTitle>Map Stats</CardTitle>
          <CardDescription>
            Waiting for the first occupancy grid from `/map`.
          </CardDescription>
        </CardHeader>
      </Card>
    );
  }

  const knownCells = snapshot.free_cell_count + snapshot.occupied_cell_count;

  return (
    <Card className="h-full">
      <CardHeader>
        <div className="flex flex-wrap items-center gap-3">
          <CardTitle>Live Map Telemetry</CardTitle>
          <Badge variant={mapAgeMs !== null && mapAgeMs < 1500 ? "success" : "warning"}>
            <ActivityIcon className="size-3.5" />
            {mapAgeMs !== null && mapAgeMs < 1500 ? "Fresh" : "Stale"}
          </Badge>
        </div>
        <CardDescription>
          Full occupancy-grid metadata prepared for UI rendering and export.
        </CardDescription>
      </CardHeader>

      <CardContent className="grid gap-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <MetricCard
            icon={<RulerIcon className="size-4" />}
            label="Resolution"
            value={`${snapshot.resolution_m.toFixed(3)} m/cell`}
          />
          <MetricCard
            icon={<MapIcon className="size-4" />}
            label="Grid Size"
            value={`${snapshot.width_cells} × ${snapshot.height_cells}`}
          />
          <MetricCard
            icon={<ActivityIcon className="size-4" />}
            label="Coverage"
            value={`${snapshot.coverage_percentage.toFixed(1)}%`}
          />
          <MetricCard
            icon={<TimerIcon className="size-4" />}
            label="Map Age"
            value={mapAgeMs !== null ? `${(mapAgeMs / 1000).toFixed(2)} s` : "n/a"}
          />
        </div>

        <div className="grid gap-3 rounded-[24px] border border-border/80 bg-white/60 p-4">
          <span className="section-label">Cell Counts</span>
          <div className="grid gap-3 sm:grid-cols-2">
            <DataRow label="Occupied" value={snapshot.occupied_cell_count.toLocaleString()} />
            <DataRow label="Free" value={snapshot.free_cell_count.toLocaleString()} />
            <DataRow label="Unknown" value={snapshot.unknown_cell_count.toLocaleString()} />
            <DataRow label="Known total" value={knownCells.toLocaleString()} />
          </div>
        </div>

        <div className="grid gap-3 rounded-[24px] border border-border/80 bg-white/60 p-4">
          <span className="section-label">Pose & Timing</span>
          <DataRow
            label="Origin"
            value={`x ${snapshot.origin.x.toFixed(2)}, y ${snapshot.origin.y.toFixed(
              2
            )}, theta ${snapshot.origin.theta.toFixed(2)}`}
          />
          <DataRow label="Frame" value={snapshot.frame_id} />
          <DataRow label="Timestamp" value={formatTimestamp(snapshot.timestamp)} />
        </div>
      </CardContent>
    </Card>
  );
}

function MetricCard({
  icon,
  label,
  value,
}: {
  icon: ReactNode;
  label: string;
  value: string;
}) {
  return (
    <div className="rounded-[24px] border border-border/80 bg-white/70 p-4">
      <div className="mb-3 flex items-center gap-2 text-muted-foreground">
        {icon}
        <span className="section-label !text-[0.68rem]">{label}</span>
      </div>
      <strong className="text-lg font-semibold text-foreground">{value}</strong>
    </div>
  );
}

function DataRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-start justify-between gap-4 rounded-2xl border border-transparent bg-background/60 px-4 py-3">
      <span className="text-sm text-muted-foreground">{label}</span>
      <strong className="max-w-[16rem] text-right text-sm text-foreground">{value}</strong>
    </div>
  );
}
