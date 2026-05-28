import { useState } from "react";
import { useNavigate } from "@tanstack/react-router";

import { apiClient } from "../lib/api";
import { useAuthStore } from "../store/auth";

export function LoginPage() {
  const navigate = useNavigate();
  const setSession = useAuthStore((state) => state.setSession);
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("admin123");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError(null);

    try {
      const session = await apiClient.login({ username, password });
      setSession(session.token, session.admin);
      await navigate({ to: "/dashboard" });
    } catch (requestError) {
      const message =
        requestError instanceof Error
          ? requestError.message
          : "Login failed unexpectedly";
      setError(message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="login-grid">
      <div className="login-copy card">
        <span className="eyebrow">Local-first setup</span>
        <h1>Mission control sign-in</h1>
        <p>
          Backend bootstrap creates a development superadmin automatically.
          These default credentials are prefilled so we can validate the stack
          quickly.
        </p>
        <ul className="mini-list">
          <li>REST auth for token issuance</li>
          <li>TanStack Router protected routes</li>
          <li>WebSocket live robot events after login</li>
        </ul>
      </div>

      <form className="card form" onSubmit={handleSubmit}>
        <label className="field">
          <span>Username</span>
          <input
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            placeholder="admin"
            autoComplete="username"
          />
        </label>

        <label className="field">
          <span>Password</span>
          <input
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            placeholder="admin123"
            autoComplete="current-password"
          />
        </label>

        {error ? <p className="form-error">{error}</p> : null}

        <button className="primary-button" type="submit" disabled={loading}>
          {loading ? "Signing in..." : "Open dashboard"}
        </button>
      </form>
    </section>
  );
}
