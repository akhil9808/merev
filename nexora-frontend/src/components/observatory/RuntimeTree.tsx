"use client";

// ─────────────────────────────────────────────────────────────────────────────
// RUNTIME TREE
// Tree view of runtime events and state
// ─────────────────────────────────────────────────────────────────────────────

import { useObservatoryStore } from "@/lib/stores/observatoryStore";

export function RuntimeTree() {
  const rawEvents = useObservatoryStore((s) => s.rawEvents);

  // Group events by runtime_id
  const runtimes = new Map<
    string,
    { id: string; events: typeof rawEvents; status: string }
  >();

  rawEvents.forEach((ev) => {
    const payload = ev.payload as Record<string, string> | null;
    const rid = payload?.runtime_id;
    if (!rid) return;

    if (!runtimes.has(rid)) {
      runtimes.set(rid, { id: rid, events: [], status: "unknown" });
    }
    const rt = runtimes.get(rid)!;
    rt.events.push(ev);

    if (ev.event === "runtime_completed") rt.status = "completed";
    else if (ev.event === "runtime_failed") rt.status = "failed";
    else if (ev.event === "runtime_started") rt.status = "active";
    else if (ev.event === "runtime_created") rt.status = "created";
  });

  const rtList = Array.from(runtimes.values()).slice(0, 10);

  const STATUS_COLOR: Record<string, string> = {
    active: "#F59E0B",
    completed: "#34D399",
    failed: "#F87171",
    created: "#7DD3FC",
    unknown: "rgba(255,255,255,0.3)",
  };

  return (
    <div
      className="h-full overflow-y-auto"
      style={{
        background: "rgba(0,0,0,0.5)",
        border: "1px solid rgba(255,255,255,0.06)",
        borderRadius: 8,
      }}
    >
      <div
        className="px-3 py-2 border-b"
        style={{ borderColor: "rgba(255,255,255,0.06)" }}
      >
        <span
          style={{
            fontSize: 10,
            fontFamily: "'DM Mono', monospace",
            color: "rgba(255,255,255,0.3)",
            letterSpacing: "0.12em",
          }}
        >
          RUNTIME TREE
        </span>
      </div>

      {rtList.length === 0 ? (
        <div
          className="py-8 text-center"
          style={{
            fontSize: 11,
            fontFamily: "'DM Mono', monospace",
            color: "rgba(255,255,255,0.15)",
          }}
        >
          no runtimes observed
        </div>
      ) : (
        <div className="p-2 flex flex-col gap-1">
          {rtList.map((rt) => (
            <div
              key={rt.id}
              className="p-2 rounded"
              style={{
                background: "rgba(255,255,255,0.02)",
                border: "1px solid rgba(255,255,255,0.05)",
              }}
            >
              {/* Runtime header */}
              <div className="flex items-center gap-2 mb-1">
                <div
                  className="rounded-full"
                  style={{
                    width: 5,
                    height: 5,
                    background: STATUS_COLOR[rt.status],
                  }}
                />
                <span
                  style={{
                    fontSize: 10,
                    fontFamily: "'DM Mono', monospace",
                    color: STATUS_COLOR[rt.status],
                  }}
                >
                  …{rt.id.slice(-12)}
                </span>
                <span
                  style={{
                    fontSize: 9,
                    fontFamily: "'DM Mono', monospace",
                    color: "rgba(255,255,255,0.2)",
                    marginLeft: "auto",
                    textTransform: "uppercase",
                  }}
                >
                  {rt.status}
                </span>
              </div>

              {/* Child events */}
              <div className="pl-4 flex flex-col gap-0.5">
                {rt.events.slice(0, 5).map((ev) => (
                  <div
                    key={ev.id}
                    className="flex items-center gap-2"
                  >
                    <span
                      style={{
                        fontSize: 8,
                        fontFamily: "'DM Mono', monospace",
                        color: "rgba(255,255,255,0.15)",
                        minWidth: 50,
                      }}
                    >
                      {new Date(ev.timestamp * 1000).toLocaleTimeString(
                        "en-US",
                        { hour12: false, hour: "2-digit", minute: "2-digit", second: "2-digit" }
                      )}
                    </span>
                    <span
                      style={{
                        fontSize: 9,
                        fontFamily: "'DM Mono', monospace",
                        color: "rgba(255,255,255,0.3)",
                      }}
                    >
                      └ {ev.event}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
