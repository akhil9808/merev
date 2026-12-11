"use client";

// ─────────────────────────────────────────────────────────────────────────────
// WEBSOCKET PROVIDER
// Boots both WS connections once at app root. Renders nothing itself.
// ─────────────────────────────────────────────────────────────────────────────

import { useWebSockets } from "@/lib/hooks/useWebSockets";

export function WebSocketProvider({
  children,
}: {
  children: React.ReactNode;
}) {
  useWebSockets();
  return <>{children}</>;
}
