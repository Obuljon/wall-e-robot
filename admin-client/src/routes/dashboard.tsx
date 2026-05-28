import { useEffect, useState } from "react";

import { apiClient } from "../lib/api";
import { Robot } from "../lib/types";
import { RobotCard } from "../components/RobotCard";
import { useAuthStore } from "../store/auth";
import { useRobotStore } from "../store/robots";

export function DashboardPage() {
  const token = useAuthStore((state) => state.token);
  const robots = useRobotStore((state) => state.robots);
  const setRobots = useRobotStore((state) => state.setRobots);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const authToken = token;

    if (!authToken) {
      return;
    }

    let isActive = true;

    async function loadRobots(activeToken: string) {
      setLoading(true);
      setError(null);

      try {
        const response = await apiClient.listRobots(activeToken);
        if (isActive) {
          setRobots(response as Robot[]);
        }
      } catch (requestError) {
        if (isActive) {
          setError(
            requestError instanceof Error
              ? requestError.message
              : "Could not load robots",
          );
        }
      } finally {
        if (isActive) {
          setLoading(false);
        }
      }
    }

    void loadRobots(authToken);

    return () => {
      isActive = false;
    };
  }, [setRobots, token]);

  return (
    <section className="stack">
      <div className="section-head">
        <div>
          <span className="eyebrow">Fleet overview</span>
          <h1>Robots on the local network</h1>
        </div>
        <p className="section-copy">
          Status changes arrive over WebSocket, while this page falls back to
          REST for the initial load.
        </p>
      </div>

      {error ? <p className="form-error">{error}</p> : null}

      <div className="stats">
        <article className="card stat">
          <span className="stat__label">Total robots</span>
          <strong>{robots.length}</strong>
        </article>
        <article className="card stat">
          <span className="stat__label">Online now</span>
          <strong>{robots.filter((robot) => robot.status === "online").length}</strong>
        </article>
        <article className="card stat">
          <span className="stat__label">Claimed</span>
          <strong>{robots.filter((robot) => robot.claimed_by).length}</strong>
        </article>
      </div>

      {loading ? <p className="muted">Loading robots...</p> : null}

      <div className="robot-grid">
        {robots.length === 0 && !loading ? (
          <article className="card empty-state">
            <h2>No robots registered yet</h2>
            <p>
              Create one via backend `POST /api/robots` and then connect the
              Python client with its `secret_key`.
            </p>
          </article>
        ) : null}

        {robots.map((robot) => (
          <RobotCard key={robot.id} robot={robot} />
        ))}
      </div>
    </section>
  );
}
