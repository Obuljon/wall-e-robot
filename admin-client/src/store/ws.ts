import type { ServerEvent } from "../lib/types";
import { resolveAdminWsUrl } from "../lib/runtime-config";

const WS_URL = resolveAdminWsUrl();

type EventListener = (event: ServerEvent) => void;
type StatusListener = (connected: boolean) => void;

class AdminSocketManager {
  private socket: WebSocket | null = null;
  private reconnectTimer: number | null = null;
  private listeners = new Set<EventListener>();
  private statusListeners = new Set<StatusListener>();
  private token: string | null = null;

  connect(token: string) {
    this.token = token;

    if (
      this.socket &&
      (this.socket.readyState === WebSocket.OPEN ||
        this.socket.readyState === WebSocket.CONNECTING)
    ) {
      return;
    }

    this.socket = new WebSocket(WS_URL);

    this.socket.addEventListener("open", () => {
      this.notifyStatus(true);
      this.socket?.send(
        JSON.stringify({
          type: "admin_connect",
          token,
        }),
      );
    });

    this.socket.addEventListener("message", (event) => {
      try {
        const payload = JSON.parse(event.data) as ServerEvent;
        this.listeners.forEach((listener) => listener(payload));
      } catch (error) {
        console.warn("Could not parse websocket event", error);
      }
    });

    this.socket.addEventListener("close", () => {
      this.notifyStatus(false);
      this.socket = null;

      if (this.token) {
        this.scheduleReconnect();
      }
    });
  }

  disconnect() {
    this.token = null;

    if (this.reconnectTimer) {
      window.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }

    if (this.socket) {
      this.socket.close();
      this.socket = null;
    }

    this.notifyStatus(false);
  }

  send(payload: Record<string, unknown>) {
    if (this.socket?.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify(payload));
    }
  }

  subscribe(listener: EventListener) {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  onStatus(listener: StatusListener) {
    this.statusListeners.add(listener);
    return () => {
      this.statusListeners.delete(listener);
    };
  }

  private notifyStatus(connected: boolean) {
    this.statusListeners.forEach((listener) => listener(connected));
  }

  private scheduleReconnect() {
    if (this.reconnectTimer || !this.token) {
      return;
    }

    this.reconnectTimer = window.setTimeout(() => {
      this.reconnectTimer = null;
      if (this.token) {
        this.connect(this.token);
      }
    }, 2000);
  }
}

export const adminSocket = new AdminSocketManager();
