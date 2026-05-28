/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_MAP_WS_URL?: string;
  readonly VITE_MAP_BRIDGE_HOST?: string;
  readonly VITE_MAP_BRIDGE_PORT?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
