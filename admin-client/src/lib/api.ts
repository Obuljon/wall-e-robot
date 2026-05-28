import type {
  AdminSession,
  CreateMissionPayload,
  LoginPayload,
  MissionSnapshot,
  Robot,
} from "./types";
import { resolveApiBaseUrl } from "./runtime-config";

const API_BASE_URL = resolveApiBaseUrl();

async function request<T>(
  path: string,
  init: RequestInit = {},
  token?: string,
): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json");

  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
  });

  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as
      | { error?: string }
      | null;
    throw new Error(payload?.error ?? `Request failed with ${response.status}`);
  }

  return (await response.json()) as T;
}

export const apiClient = {
  login: (payload: LoginPayload) =>
    request<AdminSession>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  me: (token: string) => request("/api/auth/me", {}, token),
  listRobots: (token: string) => request<Robot[]>("/api/robots", {}, token),
  robot: (robotId: string, token: string) =>
    request<Robot>(`/api/robots/${robotId}`, {}, token),
  createMission: (payload: CreateMissionPayload, token: string) =>
    request<{ mission: MissionSnapshot }>(
      "/api/missions",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      token,
    ),
};
