import { create } from "zustand";

import type { AdminProfile } from "../lib/types";

type AuthState = {
  token: string | null;
  admin: AdminProfile | null;
  wsConnected: boolean;
  setSession: (token: string, admin: AdminProfile) => void;
  clearSession: () => void;
  setWsConnected: (connected: boolean) => void;
};

const TOKEN_KEY = "wall-e.admin.token";
const ADMIN_KEY = "wall-e.admin.profile";

function readAdmin(): AdminProfile | null {
  const rawAdmin =
    typeof window !== "undefined" ? window.localStorage.getItem(ADMIN_KEY) : null;

  if (!rawAdmin) {
    return null;
  }

  try {
    return JSON.parse(rawAdmin) as AdminProfile;
  } catch {
    return null;
  }
}

export const useAuthStore = create<AuthState>((set) => ({
  token:
    typeof window !== "undefined"
      ? window.localStorage.getItem(TOKEN_KEY)
      : null,
  admin: readAdmin(),
  wsConnected: false,
  setSession: (token, admin) => {
    if (typeof window !== "undefined") {
      window.localStorage.setItem(TOKEN_KEY, token);
      window.localStorage.setItem(ADMIN_KEY, JSON.stringify(admin));
    }

    set({ token, admin });
  },
  clearSession: () => {
    if (typeof window !== "undefined") {
      window.localStorage.removeItem(TOKEN_KEY);
      window.localStorage.removeItem(ADMIN_KEY);
    }

    set({ token: null, admin: null, wsConnected: false });
  },
  setWsConnected: (wsConnected) => set({ wsConnected }),
}));
