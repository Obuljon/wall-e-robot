import {
  DownloadIcon,
  MoveIcon,
  RotateCcwIcon,
  SearchMinusIcon,
  SearchPlusIcon,
} from "lucide-react";
import {
  type PointerEvent as ReactPointerEvent,
  type WheelEvent as ReactWheelEvent,
  useEffect,
  useEffectEvent,
  useRef,
  useState,
} from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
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

type Pan = {
  x: number;
  y: number;
};

const MIN_ZOOM = 2;
const MAX_ZOOM = 28;
const EXPORT_SCALE = 8;

export function MapCanvas({ snapshot, mapAgeMs }: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const bitmapRef = useRef<HTMLCanvasElement | null>(null);
  const dragRef = useRef<{
    pointerId: number;
    startX: number;
    startY: number;
    originX: number;
    originY: number;
  } | null>(null);
  const [zoom, setZoom] = useState(7);
  const [pan, setPan] = useState<Pan>({ x: 0, y: 0 });

  useEffect(() => {
    if (!snapshot) {
      bitmapRef.current = null;
      return;
    }

    const bitmap = document.createElement("canvas");
    bitmap.width = snapshot.width_cells;
    bitmap.height = snapshot.height_cells;
    const context = bitmap.getContext("2d");
    if (!context) {
      bitmapRef.current = null;
      return;
    }

    const image = context.createImageData(bitmap.width, bitmap.height);
    for (let row = 0; row < snapshot.height_cells; row += 1) {
      const cells = snapshot.grid[row] ?? [];
      for (let col = 0; col < snapshot.width_cells; col += 1) {
        const value = cells[col] ?? -1;
        const offset = (row * snapshot.width_cells + col) * 4;
        if (value >= 50) {
          image.data[offset] = 14;
          image.data[offset + 1] = 18;
          image.data[offset + 2] = 21;
          image.data[offset + 3] = 255;
        } else if (value >= 0) {
          image.data[offset] = 250;
          image.data[offset + 1] = 250;
          image.data[offset + 2] = 248;
          image.data[offset + 3] = 255;
        } else {
          image.data[offset] = 152;
          image.data[offset + 1] = 160;
          image.data[offset + 2] = 170;
          image.data[offset + 3] = 255;
        }
      }
    }
    context.putImageData(image, 0, 0);
    bitmapRef.current = bitmap;
  }, [snapshot]);

  const renderCanvas = useEffectEvent(() => {
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) {
      return;
    }

    const rect = container.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const nextWidth = Math.max(Math.floor(rect.width * dpr), 1);
    const nextHeight = Math.max(Math.floor(rect.height * dpr), 1);
    if (canvas.width !== nextWidth || canvas.height !== nextHeight) {
      canvas.width = nextWidth;
      canvas.height = nextHeight;
      canvas.style.width = `${rect.width}px`;
      canvas.style.height = `${rect.height}px`;
    }

    const context = canvas.getContext("2d");
    if (!context) {
      return;
    }

    context.setTransform(1, 0, 0, 1, 0, 0);
    context.clearRect(0, 0, canvas.width, canvas.height);
    context.scale(dpr, dpr);
    context.fillStyle = "rgba(244, 240, 232, 0.96)";
    context.fillRect(0, 0, rect.width, rect.height);

    drawBackdrop(context, rect.width, rect.height);

    if (!snapshot || !bitmapRef.current) {
      context.fillStyle = "rgba(57, 74, 87, 0.7)";
      context.font = '600 16px "IBM Plex Sans", sans-serif';
      context.fillText("Waiting for /map occupancy grid...", 28, rect.height / 2);
      return;
    }

    context.save();
    context.translate(rect.width / 2 + pan.x, rect.height / 2 + pan.y);
    context.rotate(-Math.PI / 2);
    context.scale(zoom, zoom);
    context.imageSmoothingEnabled = false;
    context.drawImage(
      bitmapRef.current,
      -snapshot.width_cells / 2,
      -snapshot.height_cells / 2
    );
    drawRobotMarker(context, snapshot.height_cells);
    context.restore();
  });

  useEffect(() => {
    renderCanvas();
  }, [mapAgeMs, pan, renderCanvas, snapshot, zoom]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) {
      return;
    }

    const observer = new ResizeObserver(() => {
      renderCanvas();
    });
    observer.observe(container);
    return () => observer.disconnect();
  }, [renderCanvas]);

  const handleWheel = (event: ReactWheelEvent<HTMLCanvasElement>) => {
    event.preventDefault();
    setZoom((current) =>
      clamp(current * (event.deltaY < 0 ? 1.1 : 0.9), MIN_ZOOM, MAX_ZOOM)
    );
  };

  const handlePointerDown = (event: ReactPointerEvent<HTMLCanvasElement>) => {
    dragRef.current = {
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      originX: pan.x,
      originY: pan.y,
    };
    event.currentTarget.setPointerCapture(event.pointerId);
  };

  const handlePointerMove = (event: ReactPointerEvent<HTMLCanvasElement>) => {
    if (!dragRef.current || dragRef.current.pointerId !== event.pointerId) {
      return;
    }

    setPan({
      x: dragRef.current.originX + (event.clientX - dragRef.current.startX),
      y: dragRef.current.originY + (event.clientY - dragRef.current.startY),
    });
  };

  const handlePointerUp = (event: ReactPointerEvent<HTMLCanvasElement>) => {
    if (dragRef.current?.pointerId === event.pointerId) {
      dragRef.current = null;
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
  };

  const exportPng = () => {
    if (!snapshot || !bitmapRef.current) {
      return;
    }

    const exportCanvas = document.createElement("canvas");
    exportCanvas.width = snapshot.width_cells * EXPORT_SCALE;
    exportCanvas.height = snapshot.height_cells * EXPORT_SCALE;
    const context = exportCanvas.getContext("2d");
    if (!context) {
      return;
    }

    context.translate(exportCanvas.width / 2, exportCanvas.height / 2);
    context.rotate(-Math.PI / 2);
    context.scale(EXPORT_SCALE, EXPORT_SCALE);
    context.imageSmoothingEnabled = false;
    context.drawImage(
      bitmapRef.current,
      -snapshot.width_cells / 2,
      -snapshot.height_cells / 2
    );
    const link = document.createElement("a");
    link.href = exportCanvas.toDataURL("image/png");
    link.download = `occupancy-map-${Date.now()}.png`;
    link.click();
  };

  return (
    <Card className="overflow-hidden">
      <CardHeader className="border-b border-border/70">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="grid gap-2">
            <CardTitle>Occupancy Grid Viewer</CardTitle>
            <CardDescription>
              Pan with drag, zoom with the mouse wheel, and export the current map.
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={mapAgeMs !== null && mapAgeMs < 1500 ? "success" : "warning"}>
              <MoveIcon className="size-3.5" />
              {mapAgeMs !== null && mapAgeMs < 1500 ? "Realtime" : "Waiting"}
            </Badge>
            <Button
              size="sm"
              variant="outline"
              onClick={() => setZoom((current) => clamp(current * 1.15, MIN_ZOOM, MAX_ZOOM))}
            >
              <SearchPlusIcon data-icon="inline-start" />
              Zoom In
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={() => setZoom((current) => clamp(current * 0.85, MIN_ZOOM, MAX_ZOOM))}
            >
              <SearchMinusIcon data-icon="inline-start" />
              Zoom Out
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                setZoom(7);
                setPan({ x: 0, y: 0 });
              }}
            >
              <RotateCcwIcon data-icon="inline-start" />
              Reset
            </Button>
            <Button size="sm" onClick={exportPng}>
              <DownloadIcon data-icon="inline-start" />
              Export PNG
            </Button>
          </div>
        </div>
      </CardHeader>

      <CardContent className="p-0">
        <div className="map-canvas-wrap h-[34rem] w-full p-4 md:h-[42rem]">
          <div
            className="relative h-full w-full overflow-hidden rounded-[28px] border border-border/70 bg-white/50"
            ref={containerRef}
          >
            <canvas
              className="h-full w-full cursor-grab active:cursor-grabbing"
              onPointerDown={handlePointerDown}
              onPointerMove={handlePointerMove}
              onPointerUp={handlePointerUp}
              onPointerCancel={handlePointerUp}
              onWheel={handleWheel}
              ref={canvasRef}
            />
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

function drawBackdrop(
  context: CanvasRenderingContext2D,
  width: number,
  height: number
) {
  context.save();
  context.strokeStyle = "rgba(26, 50, 62, 0.08)";
  context.lineWidth = 1;
  for (let x = 0; x <= width; x += 24) {
    context.beginPath();
    context.moveTo(x, 0);
    context.lineTo(x, height);
    context.stroke();
  }
  for (let y = 0; y <= height; y += 24) {
    context.beginPath();
    context.moveTo(0, y);
    context.lineTo(width, y);
    context.stroke();
  }
  context.restore();
}

function drawRobotMarker(
  context: CanvasRenderingContext2D,
  heightCells: number
) {
  context.save();
  context.strokeStyle = "#f97316";
  context.fillStyle = "#f97316";
  context.lineWidth = 0.35;
  context.beginPath();
  context.arc(0, 0, 1.5, 0, Math.PI * 2);
  context.fill();
  context.beginPath();
  context.moveTo(0, -6);
  context.lineTo(0, 6);
  context.moveTo(-6, 0);
  context.lineTo(6, 0);
  context.stroke();
  context.beginPath();
  context.moveTo(0, 0);
  context.lineTo(0, -heightCells / 2 + 4);
  context.strokeStyle = "rgba(249, 115, 22, 0.55)";
  context.stroke();
  context.restore();
}

function clamp(value: number, min: number, max: number) {
  return Math.min(Math.max(value, min), max);
}
