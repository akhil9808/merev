// ─────────────────────────────────────────────────────────────────────────────
// useWebSockets HOOK
// Initializes and manages both core and observatory WebSocket connections
// Call once at the root layout level
// ─────────────────────────────────────────────────────────────────────────────

"use client";

import { useEffect, useRef } from "react";
import { NexoraWSClient } from "../websocket/client";
import { useCognitionStore } from "../stores/cognitionStore";
import { useObservatoryStore } from "../stores/observatoryStore";

const CORE_WS_URL =
  process.env.NEXT_PUBLIC_CORE_WS_URL ?? "ws://127.0.0.1:8000/ws/core";
const OBS_WS_URL =
  process.env.NEXT_PUBLIC_OBS_WS_URL ?? "ws://127.0.0.1:8000/ws/observatory";

export function useWebSockets() {
  const coreClientRef = useRef<NexoraWSClient | null>(null);
  const obsClientRef = useRef<NexoraWSClient | null>(null);

  const setCoreStatus = useCognitionStore((s) => s.setWsStatus);
  const ingestCore = useCognitionStore((s) => s.ingestEvent);

  const setObsStatus = useObservatoryStore((s) => s.setWsStatus);
  const ingestObs = useObservatoryStore((s) => s.ingestEvent);

  useEffect(() => {
    // ── Core WS ───────────────────────────────────────────────────────────
    coreClientRef.current = new NexoraWSClient({
      url: CORE_WS_URL,
      onMessage: ingestCore,
      onStatusChange: setCoreStatus,
    });
    coreClientRef.current.connect();

    // ── Observatory WS ────────────────────────────────────────────────────
    obsClientRef.current = new NexoraWSClient({
      url: OBS_WS_URL,
      onMessage: ingestObs,
      onStatusChange: setObsStatus,
    });
    obsClientRef.current.connect();

    return () => {
      coreClientRef.current?.destroy();
      obsClientRef.current?.destroy();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
}
