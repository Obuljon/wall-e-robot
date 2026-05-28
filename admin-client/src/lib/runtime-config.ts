function isLoopbackHost(hostname: string) {
  return hostname === "localhost" || hostname === "127.0.0.1";
}

function currentBackendHost() {
  if (typeof window === "undefined") {
    return "localhost";
  }

  return window.location.hostname || "localhost";
}

function backendProtocol(kind: "http" | "ws") {
  if (typeof window === "undefined") {
    return kind === "http" ? "http:" : "ws:";
  }

  const isSecure = window.location.protocol === "https:";
  if (kind === "http") {
    return isSecure ? "https:" : "http:";
  }

  return isSecure ? "wss:" : "ws:";
}

function resolveConfiguredUrl(
  configuredUrl: string | undefined,
  fallbackPath: string,
  kind: "http" | "ws",
) {
  const fallbackUrl = `${backendProtocol(kind)}//${currentBackendHost()}:8080${fallbackPath}`;
  if (!configuredUrl) {
    return fallbackUrl;
  }

  try {
    const url = new URL(configuredUrl);
    const browserHost = currentBackendHost();

    if (isLoopbackHost(url.hostname) && !isLoopbackHost(browserHost)) {
      url.hostname = browserHost;
    }

    if (kind === "http") {
      return url.toString().replace(/\/$/, "");
    }

    return url.toString();
  } catch {
    return configuredUrl;
  }
}

export function resolveApiBaseUrl() {
  return resolveConfiguredUrl(import.meta.env.VITE_API_URL, "", "http");
}

export function resolveAdminWsUrl() {
  return resolveConfiguredUrl(import.meta.env.VITE_WS_URL, "/ws/admin", "ws");
}
