import { startTransition, useEffect, useEffectEvent, useState } from "react";

import type { BridgeConnectionStatus, MapEnvelope } from "@/lib/types";

function resolveWebSocketUrl() {
  const explicitUrl = import.meta.env.VITE_MAP_WS_URL;
  if (explicitUrl) {
    return explicitUrl;
  }

  const protocol = window.location.protocol === "https:" ? "wss" : "ws";
  const host = import.meta.env.VITE_MAP_BRIDGE_HOST || window.location.hostname;
  const port = import.meta.env.VITE_MAP_BRIDGE_PORT || "8000";
  return `${protocol}://${host}:${port}/ws/map`;
}

export function useRosMap() {
  const [data, setData] = useState<MapEnvelope | null>(null);
  const [status, setStatus] = useState<BridgeConnectionStatus>("connecting");
  const [lastError, setLastError] = useState<string | null>(null);
  const [reconnectSeed, setReconnectSeed] = useState(0);
  const wsUrl = resolveWebSocketUrl();

  const onMessage = useEffectEvent((event: MessageEvent<string>) => {
    try {
      const payload = JSON.parse(event.data) as MapEnvelope;
      startTransition(() => {
        setData(payload);
        setStatus("connected");
        setLastError(null);
      });
    } catch (error) {
      setStatus("error");
      setLastError(
        error instanceof Error ? error.message : "Failed to parse map payload"
      );
    }
  });

  useEffect(() => {
    let websocket: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let disposed = false;

    const connect = () => {
      if (disposed) {
        return;
      }

      setStatus("connecting");
      websocket = new WebSocket(wsUrl);

      websocket.onopen = () => {
        if (disposed) {
          return;
        }
        setStatus("connected");
        setLastError(null);
      };

      websocket.onmessage = onMessage;

      websocket.onerror = () => {
        if (disposed) {
          return;
        }
        setStatus("error");
        setLastError("WebSocket error while reading /map bridge");
      };

      websocket.onclose = () => {
        if (disposed) {
          return;
        }
        setStatus("disconnected");
        reconnectTimer = window.setTimeout(connect, 1500);
      };
    };

    connect();

    return () => {
      disposed = true;
      if (reconnectTimer !== null) {
        window.clearTimeout(reconnectTimer);
      }
      websocket?.close();
    };
  }, [onMessage, reconnectSeed, wsUrl]);

  return {
    data,
    status,
    lastError,
    wsUrl,
    reconnect: () => setReconnectSeed((current) => current + 1),
  };
}
